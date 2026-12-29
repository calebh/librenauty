"""The functions users call."""

import time
from array import array
from collections.abc import Callable, Hashable
from typing import Any, Literal

import networkx as nx

from librenauty._graph import NODE_LABEL, Default, read_graph
from librenauty._native import BACKENDS, NautyTimeout, Search, search
from librenauty._results import AutomorphismGroup, CanonicalForm, Certificate

GetLabel = Callable[[Any], Any] | Default | None
Backend = Literal["auto", "traces", "sparse", "dense"]


def is_isomorphic(
    G1: nx.Graph,
    G2: nx.Graph,
    *,
    get_label1: GetLabel = NODE_LABEL,
    get_label2: GetLabel = NODE_LABEL,
    backend: Backend = "auto",
    timeout: float | None = None,
) -> bool:
    """Whether some one-to-one map of nodes turns ``G1`` into ``G2``.

    The map must also keep labels: ``get_label1`` applies to the nodes of
    ``G1`` and ``get_label2`` to those of ``G2``. See ``canonicalize`` for the
    arguments.
    """
    return _match(G1, G2, get_label1, get_label2, backend, timeout) is not None


def isomorphism(
    G1: nx.Graph,
    G2: nx.Graph,
    *,
    get_label1: GetLabel = NODE_LABEL,
    get_label2: GetLabel = NODE_LABEL,
    backend: Backend = "auto",
    timeout: float | None = None,
) -> dict[Hashable, Hashable] | None:
    """A map from the nodes of ``G1`` to those of ``G2``, or None.

    Takes the same arguments as ``is_isomorphic``. When there are several
    isomorphisms, any one of them may be returned.
    """
    match = _match(G1, G2, get_label1, get_label2, backend, timeout)
    if match is None:
        return None
    first, second = match
    return dict(zip(first.labeling, second.labeling))


def canonicalize(
    G: nx.Graph,
    *,
    get_label: GetLabel = NODE_LABEL,
    backend: Backend = "auto",
    timeout: float | None = None,
) -> CanonicalForm:
    """Find the canonical form and the automorphism group in one search.

    Parameters
    ----------
    G
        A NetworkX ``Graph`` or ``DiGraph``. Self-loops are allowed, parallel
        edges are not. Edge attributes are ignored.
    get_label
        A function that takes a node and returns its label. Nodes are only
        matched with nodes that have an equal label, and the canonical graph
        lists them in the order of their labels, so labels must be sortable.
        The default reads the node's ``label`` attribute, and a node without
        one has the label None. Pass None to give all nodes the same colour.
    backend
        ``"traces"``, ``"sparse"`` (sparse nauty) or ``"dense"`` (dense nauty).
        ``"auto"`` uses Traces, or sparse nauty for graphs with directed edges
        or loops, which Traces cannot handle. Each backend has its own
        canonical form.
    timeout
        Seconds the search may take before ``NautyTimeout`` is raised.
    """
    return _canonicalize(read_graph(G, get_label), backend, timeout, group=True)


def canonical_labeling(
    G: nx.Graph,
    *,
    get_label: GetLabel = NODE_LABEL,
    backend: Backend = "auto",
    timeout: float | None = None,
) -> dict[Hashable, int]:
    """Each node's position, 0 to n-1, in the canonical graph.

    See ``canonicalize`` for the arguments.
    """
    return _canonicalize(read_graph(G, get_label), backend, timeout).labeling


def canonical_graph(
    G: nx.Graph,
    *,
    get_label: GetLabel = NODE_LABEL,
    backend: Backend = "auto",
    timeout: float | None = None,
) -> nx.Graph:
    """``G`` with its nodes renamed 0 to n-1 in canonical order.

    Isomorphic graphs give equal results. Nodes keep their label as the
    ``label`` attribute; other attributes are dropped. See ``canonicalize`` for
    the arguments.
    """
    return _canonicalize(read_graph(G, get_label), backend, timeout).graph


def certificate(
    G: nx.Graph,
    *,
    get_label: GetLabel = NODE_LABEL,
    backend: Backend = "auto",
    timeout: float | None = None,
) -> Certificate:
    """A value that is equal for two graphs exactly when they are isomorphic.

    Use it as a dictionary key or in a set to sort graphs into isomorphism
    classes. See ``canonicalize`` for the arguments.
    """
    return _canonicalize(read_graph(G, get_label), backend, timeout).certificate


def automorphism_group(
    G: nx.Graph,
    *,
    get_label: GetLabel = NODE_LABEL,
    backend: Backend = "auto",
    timeout: float | None = None,
) -> AutomorphismGroup:
    """The symmetries of ``G``: their exact number, generators and orbits.

    See ``canonicalize`` for the arguments.
    """
    graph = read_graph(G, get_label)
    found = _search(graph, backend, _check_timeout(timeout), canon=False, group=True)
    return AutomorphismGroup(graph, found)


def _match(G1, G2, get_label1, get_label2, backend, timeout):
    """The canonical forms of both graphs, or None if they differ."""
    limit = _check_timeout(timeout)
    first, second = read_graph(G1, get_label1), read_graph(G2, get_label2)
    _choose_backend(first, backend)
    _choose_backend(second, backend)
    if (
        first.directed != second.directed
        or first.loops != second.loops
        or len(first.neighbours) != len(second.neighbours)
        or first.classes != second.classes
    ):
        return None
    start = time.monotonic()
    form1 = _canonicalize(first, backend, limit)
    if limit is not None:
        limit -= time.monotonic() - start
        if limit <= 0:
            raise NautyTimeout("the search did not finish within the time allowed")
    form2 = _canonicalize(second, backend, limit)
    return (form1, form2) if form1.certificate == form2.certificate else None


def _canonicalize(graph, backend, timeout, group=False):
    timeout = _check_timeout(timeout)
    return CanonicalForm(
        graph, _search(graph, backend, timeout, canon=True, group=group)
    )


def _search(graph, backend, timeout, *, canon, group):
    backend = _choose_backend(graph, backend)
    if not graph.nodes:  # nauty needs at least one node
        return Search(array("i"), array("i"), (array("Q"), array("i"), array("i")), [])
    return search(graph, backend, canon=canon, group=group, timeout=timeout)


def _choose_backend(graph, backend):
    # The automatic choice depends only on properties that isomorphic graphs
    # share, so they always get the same backend and comparable forms.
    simple = not graph.directed and graph.loops == 0
    if backend == "auto":
        return "traces" if simple else "sparse"
    if backend not in BACKENDS:
        choices = ", ".join(repr(name) for name in ("auto", *BACKENDS))
        raise ValueError(f"backend must be one of {choices}, not {backend!r}")
    if backend == "traces" and not simple:
        raise ValueError(
            "Traces cannot handle directed edges or loops; "
            "use backend='sparse' or 'dense'"
        )
    return backend


def _check_timeout(timeout):
    if timeout is None:
        return None
    if not timeout > 0:
        raise ValueError(f"timeout must be a positive number, not {timeout!r}")
    return float(timeout)
