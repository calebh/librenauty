import pickle
import random

import networkx as nx
import pytest
from common import BACKENDS, backends_for, is_mapping, random_graph, shuffled

import librenauty as ln

KINDS = [
    {},
    {"labels": 3},
    {"loops": True},
    {"directed": True},
    {"directed": True, "loops": True, "labels": 2},
]


@pytest.mark.parametrize("kind", KINDS, ids=str)
def test_relabelling_does_not_change_the_canonical_form(kind):
    rng = random.Random(1)
    for _ in range(150):
        G = random_graph(rng, 20, **kind)
        H = shuffled(G, rng)
        for backend in backends_for(G):
            a = ln.canonicalize(G, backend=backend)
            b = ln.canonicalize(H, backend=backend)
            assert a.certificate == b.certificate
            assert hash(a.certificate) == hash(b.certificate)
            assert nx.utils.graphs_equal(a.graph, b.graph)
            assert is_mapping(G, a.graph, a.labeling)
        assert is_mapping(G, H, ln.isomorphism(G, H))


@pytest.mark.parametrize("kind", KINDS, ids=str)
def test_agrees_with_networkx(kind):
    rng = random.Random(2)
    outcomes = set()
    for _ in range(400):
        G, H = random_graph(rng, 5, **kind), random_graph(rng, 5, **kind)
        expected = nx.is_isomorphic(
            G, H, node_match=lambda a, b: a.get("label") == b.get("label")
        )
        assert ln.is_isomorphic(G, H) == expected
        assert (ln.certificate(G) == ln.certificate(H)) == expected
        assert (ln.isomorphism(G, H) is not None) == expected
        outcomes.add(expected)
    assert outcomes == {True, False}


@pytest.mark.parametrize("backend", BACKENDS)
def test_atlas_graphs_are_all_different(backend):
    # Every graph with up to 7 nodes, once each.
    atlas = nx.graph_atlas_g()
    assert len({ln.certificate(G, backend=backend) for G in atlas}) == len(atlas)


@pytest.mark.parametrize("backend", BACKENDS[1:])
def test_counts_directed_graphs(backend):
    # Digraphs on 3 nodes: 16 without loops, 104 with.
    pairs = [(a, b) for a in range(3) for b in range(3)]
    found = {False: set(), True: set()}
    for mask in range(2 ** len(pairs)):
        edges = [pair for i, pair in enumerate(pairs) if mask >> i & 1]
        G = nx.empty_graph(3, create_using=nx.DiGraph)
        G.add_edges_from(edges)
        loops = any(a == b for a, b in edges)
        found[loops].add(ln.certificate(G, backend=backend))
    assert len(found[False]) == 16
    assert len(found[False]) + len(found[True]) == 104


def test_similar_but_different_graphs():
    # Both are strongly regular with the same parameters.
    rook = nx.line_graph(nx.complete_bipartite_graph(4, 4))
    shrikhande = nx.Graph(
        ((a, b), ((a + x) % 4, (b + y) % 4))
        for a in range(4)
        for b in range(4)
        for x, y in ((0, 1), (1, 0), (1, 1))
    )
    assert nx.degree_histogram(rook) == nx.degree_histogram(shrikhande)
    for backend in BACKENDS:
        assert not ln.is_isomorphic(rook, shrikhande, backend=backend)


def test_undirected_and_directed_never_match():
    G = nx.path_graph(3)
    assert not ln.is_isomorphic(G, G.to_directed())
    assert ln.certificate(G) != ln.certificate(G.to_directed())
    # A loop is not mistaken for an edge.
    assert not ln.is_isomorphic(nx.Graph([(0, 0), (1, 2)]), nx.Graph([(0, 1), (2, 2), (2, 1)]))


def test_empty_and_single_node_graphs():
    for G in (nx.Graph(), nx.DiGraph()):
        form = ln.canonicalize(G)
        assert form.labeling == {} and len(form.graph) == 0
        assert form.automorphisms.order == 1 and form.automorphisms.orbits == []
        assert ln.isomorphism(G, G) == {}
    one = nx.empty_graph(["only"])
    assert ln.canonical_labeling(one) == {"only": 0}
    assert not ln.is_isomorphic(one, nx.Graph())


def test_graph_is_not_changed_and_edge_attributes_are_ignored():
    G = nx.cycle_graph(4)
    G.add_edge(0, 1, weight=5)
    before = G.copy()
    assert ln.is_isomorphic(G, nx.cycle_graph(4))
    assert nx.utils.graphs_equal(G, before)


def test_views_and_canonical_graph_type():
    G = nx.path_graph(6)
    assert ln.is_isomorphic(G.subgraph([1, 2, 3]), nx.path_graph(3))
    D = nx.DiGraph([(0, 1), (1, 2), (0, 2)])
    assert type(ln.canonical_graph(D)) is nx.DiGraph
    assert ln.is_isomorphic(D.reverse(copy=False), D)


def test_certificate_survives_pickling():
    c = ln.certificate(nx.petersen_graph())
    assert pickle.loads(pickle.dumps(c)) == c
    assert "10 nodes" in repr(c)


@pytest.mark.parametrize("read_first", [False, True])
def test_canonical_form_survives_pickling(read_first):
    G = nx.DiGraph([("a", "b"), ("b", "a"), ("b", "c"), ("b", "d")])
    form = ln.canonicalize(G)
    if read_first:
        assert form.certificate and form.graph and form.automorphisms.generators
    copy = pickle.loads(pickle.dumps(form))
    assert copy.certificate == form.certificate
    assert copy.labeling == form.labeling
    assert nx.utils.graphs_equal(copy.graph, form.graph)
    assert copy.automorphisms.generators == [{"c": "d", "d": "c"}]
    assert copy.automorphisms.orbits == form.automorphisms.orbits
    assert copy.automorphisms.order == 2


def test_canonical_form_does_not_see_later_changes():
    G = nx.path_graph(4)
    expected = ln.certificate(G)
    form = ln.canonicalize(G)
    G.add_edge(0, 3)
    G.add_edge(3, 4)
    assert form.certificate == expected
    assert nx.is_isomorphic(form.graph, nx.path_graph(4))
    assert form.automorphisms.orbits == [{0, 3}, {1, 2}]


def test_multigraphs_are_refused():
    for G in (nx.MultiGraph([(0, 1)]), nx.MultiDiGraph([(0, 1)])):
        with pytest.raises(nx.NetworkXNotImplemented, match="parallel"):
            ln.certificate(G)


def test_backend_is_checked():
    with pytest.raises(ValueError, match="backend must be one of"):
        ln.certificate(nx.path_graph(2), backend="bliss")
    for G in (nx.DiGraph([(0, 1)]), nx.Graph([(0, 0)])):
        with pytest.raises(ValueError, match="Traces cannot"):
            ln.certificate(G, backend="traces")
        with pytest.raises(ValueError, match="Traces cannot"):
            ln.is_isomorphic(G, nx.path_graph(9), backend="traces")
