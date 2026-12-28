"""Calls nauty through the compiled module. No other file touches C."""

import threading
from array import array
from typing import NamedTuple

from librenauty._nauty import ffi, lib

NAUTY_VERSION = ffi.string(lib.ln_nauty_version()).decode().split()[0]

BACKENDS = {
    "traces": lib.LN_TRACES,
    "sparse": lib.LN_SPARSE,
    "dense": lib.LN_DENSE,
}


class NautyError(RuntimeError):
    """nauty could not finish a search."""


class NautyTimeout(NautyError, TimeoutError):
    """The search took longer than the time allowed."""


class Search(NamedTuple):
    """What one run of nauty found. Nodes are numbers from 0."""

    labelling: array  # labelling[i] is the node in canonical position i
    orbits: array  # orbits[i] is the smallest node in the orbit of i
    generators: list  # each is a list of (node, image) pairs, moved nodes only
    order_factors: list  # the group order is their product
    canonical_edges: bytes  # degrees, then sorted rows, of the canonical graph


# Python runs signal handlers only between bytecodes, so a long search would
# ignore Ctrl-C. The shim calls ln_tick() now and then to give them a chance.
# If a handler raises, the shim stops and the exception is raised again below.
_raised = threading.local()


def _keep_exception(kind, exception, traceback):
    _raised.exception = exception


@ffi.def_extern(error=1, onerror=_keep_exception)
def ln_tick():
    return 0


def search(graph, backend, *, canon, group, timeout):
    """Run nauty on a graph from ``read_graph``."""
    n = len(graph.nodes)
    labelling = array("i", graph.colour_order)
    partition = array("i", graph.colour_ends)
    orbits = array("i", bytes(4 * n))
    in_main_thread = threading.current_thread() is threading.main_thread()

    # The buffers must stay referenced until ln_run() returns.
    buffers = {
        "offsets": ffi.from_buffer("size_t[]", graph.offsets),
        "degrees": ffi.from_buffer("int[]", graph.degrees),
        "neighbours": ffi.from_buffer("int[]", graph.neighbours or array("i", [0])),
        "lab": ffi.from_buffer("int[]", labelling),
        "ptn": ffi.from_buffer("int[]", partition),
        "orbits": ffi.from_buffer("int[]", orbits),
    }
    job = ffi.new(
        "ln_job *",
        {
            "n": n,
            "nde": len(graph.neighbours),
            "directed": graph.directed or graph.loops > 0,
            "backend": BACKENDS[backend],
            "want_canon": canon,
            "want_group": group,
            "timeout": -1.0 if timeout is None else timeout,
            "tick": lib.ln_tick if in_main_thread else ffi.NULL,
            **buffers,
        },
    )
    _raised.exception = None
    try:
        status = lib.ln_run(job)
        if status != lib.LN_OK:
            _raise(status, ffi.string(job.message).decode(errors="replace").strip())
        return Search(
            labelling,
            orbits,
            _generators(job) if group else [],
            ffi.unpack(job.factors, job.num_factors) if job.num_factors else [],
            _canonical_edges(job) if canon else b"",
        )
    finally:
        lib.ln_release(job)


def _raise(status, message):
    if status == lib.LN_INTERRUPTED:
        exception, _raised.exception = _raised.exception, None
        raise exception
    if status == lib.LN_TIMEOUT:
        raise NautyTimeout("the search did not finish within the time allowed")
    if status == lib.LN_NO_MEMORY:
        raise MemoryError("nauty ran out of memory")
    if status == lib.LN_TOO_DEEP:
        raise NautyError(
            "the search needs more stack than this thread has; "
            "try backend='traces', or a thread with a larger stack"
        )
    raise NautyError(message or "nauty failed")


def _canonical_edges(job):
    int_size = ffi.sizeof("int")
    return bytes(ffi.buffer(job.canon_degrees, job.n * int_size)) + bytes(
        ffi.buffer(job.canon_neighbours, job.nde * int_size)
    )


def _generators(job):
    count = job.num_generators
    if count == 0:
        return []
    ends = ffi.unpack(job.generator_ends, count)
    nodes = ffi.unpack(job.moved_from, ends[-1])
    images = ffi.unpack(job.moved_to, ends[-1])
    return [
        list(zip(nodes[start:end], images[start:end]))
        for start, end in zip([0, *ends], ends)
    ]
