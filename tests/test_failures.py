import _thread
import random
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import networkx as nx
import pytest
from common import backends_for, random_graph

import librenauty as ln
from librenauty._native import lib


def slow_graph():
    # Sparse nauty needs far longer than any of these tests on this one.
    return nx.random_regular_graph(3, 6000, seed=1)


def works():
    return ln.automorphism_group(nx.petersen_graph(), backend="sparse").order == 120


def test_timeout():
    G = slow_graph()
    start = time.perf_counter()
    with pytest.raises(ln.NautyTimeout):
        ln.certificate(G, backend="sparse", timeout=0.3)
    assert time.perf_counter() - start < 5
    assert works()
    with pytest.raises(TimeoutError):
        ln.is_isomorphic(G, G, backend="sparse", timeout=0.1)
    assert ln.certificate(nx.path_graph(5), timeout=60) is not None


@pytest.mark.parametrize("timeout", [0, -1, float("nan")])
def test_bad_timeout(timeout):
    with pytest.raises(ValueError, match="positive"):
        ln.certificate(nx.path_graph(2), timeout=timeout)


def test_ctrl_c():
    G = slow_graph()
    timer = threading.Timer(0.3, _thread.interrupt_main)
    timer.start()
    # The timeout only keeps a failure from hanging the test run.
    with pytest.raises(KeyboardInterrupt):
        ln.certificate(G, backend="sparse", timeout=30)
    timer.join()
    assert works()


def test_threads_do_not_disturb_each_other():
    rng = random.Random(4)
    graphs = [random_graph(rng, 40, labels=2) for _ in range(60)]
    jobs = [(G, backend) for G in graphs for backend in backends_for(G)]

    def run(job):
        G, backend = job
        form = ln.canonicalize(G, backend=backend)
        return form.certificate, form.automorphisms.order

    expected = [run(job) for job in jobs]

    def interrupted():
        with pytest.raises(ln.NautyTimeout):
            ln.certificate(slow, backend="sparse", timeout=0.2)

    slow = slow_graph()
    with ThreadPoolExecutor(4) as pool:
        stopped = pool.submit(interrupted)
        assert list(pool.map(run, jobs * 3)) == expected * 3
        stopped.result()


@pytest.mark.parametrize(
    "G",
    [
        nx.disjoint_union(nx.random_regular_graph(3, 40, seed=1), nx.star_graph(8)),
        nx.gnp_random_graph(15, 0.3, seed=2, directed=True),
        nx.disjoint_union_all([nx.cycle_graph(5)] * 4),
    ],
    ids=["mixed", "directed", "cycles"],
)
def test_running_out_of_memory_anywhere(G):
    for backend in backends_for(G):
        expected = ln.canonicalize(G, backend=backend)
        failures = 0
        while True:
            lib.ln_fail_allocation(failures)
            try:
                ln.canonicalize(G, backend=backend)
            except MemoryError:
                failures += 1
            else:
                break
            finally:
                lib.ln_fail_allocation(-1)
            after = ln.canonicalize(G, backend=backend)
            assert after.certificate == expected.certificate
            assert after.automorphisms.order == expected.automorphisms.order
        assert failures > 10


def test_running_out_of_memory_after_the_search():
    G = nx.gnp_random_graph(15, 0.3, seed=2, directed=True)
    for backend in backends_for(G):
        expected = ln.certificate(G, backend=backend)
        form = ln.canonicalize(G, backend=backend)
        for name in ("certificate", "graph"):
            lib.ln_fail_allocation(0)
            try:
                with pytest.raises(MemoryError):
                    getattr(form, name)
            finally:
                lib.ln_fail_allocation(-1)
        # Reading it again works: the failure was not remembered.
        assert form.certificate == expected
        assert nx.is_isomorphic(form.graph, G)


def test_deep_recursion_is_an_error_not_a_crash():
    # nauty recurses once per node here. The graph is large because some
    # systems give the thread a bigger stack than it asks for.
    G = nx.empty_graph(30000)
    result = []

    def run():
        try:
            ln.automorphism_group(G, backend="sparse", timeout=60)
        except ln.NautyError as error:
            result.append(str(error))

    size = threading.stack_size(256 * 1024)
    try:
        thread = threading.Thread(target=run)
        thread.start()
    finally:
        threading.stack_size(size)
    thread.join()
    assert result and "stack" in result[0]
