import random
from itertools import permutations
from math import factorial

import networkx as nx
import pytest
from common import BACKENDS, backends_for, random_graph

import librenauty as ln

KNOWN = {
    "petersen": (nx.petersen_graph(), 120),
    "complete": (nx.complete_graph(30), factorial(30)),
    "empty": (nx.empty_graph(30), factorial(30)),
    "cycle": (nx.cycle_graph(17), 34),
    "hypercube": (nx.hypercube_graph(6), 2**6 * factorial(6)),
    "triangles": (nx.disjoint_union_all([nx.cycle_graph(3)] * 20), 6**20 * factorial(20)),
    "star": (nx.star_graph(60), factorial(60)),
    "binary tree": (nx.balanced_tree(2, 6), 2**63),
    "asymmetric": (nx.Graph([(0, 1), (1, 2), (2, 3), (3, 4), (4, 5), (2, 6)]), 1),
}
KNOWN["asymmetric"][0].add_edge(1, 6)


@pytest.mark.parametrize("backend", BACKENDS)
@pytest.mark.parametrize("name", KNOWN)
def test_known_orders(name, backend):
    G, order = KNOWN[name]
    group = ln.automorphism_group(G, backend=backend)
    assert group.order == order
    assert type(group.order) is int


def test_large_order_is_exact():
    assert ln.automorphism_group(nx.star_graph(3000)).order == factorial(3000)


@pytest.mark.parametrize("directed", [False, True])
@pytest.mark.parametrize("labels", [0, 2])
def test_against_brute_force(directed, labels):
    rng = random.Random(3)
    for _ in range(60):
        G = random_graph(
            rng, 6, directed=directed, loops=rng.random() < 0.5, labels=labels
        )
        automorphisms = [
            p
            for p in permutations(G)
            if all(G.has_edge(p[a], p[b]) for a, b in G.edges())
            and all(
                G.nodes[v].get("label") == G.nodes[p[v]].get("label") for v in G
            )
        ]
        orbits = {frozenset(p[v] for p in automorphisms) for v in G}
        for backend in backends_for(G):
            group = ln.automorphism_group(G, backend=backend)
            assert group.order == len(automorphisms)
            assert {frozenset(orbit) for orbit in group.orbits} == orbits
            assert _size_of_generated_group(group.generators, len(G)) == group.order


def _size_of_generated_group(generators, n):
    steps = [tuple(g.get(v, v) for v in range(n)) for g in generators]
    seen = {tuple(range(n))}
    queue = list(seen)
    while queue:
        p = queue.pop()
        for step in steps:
            q = tuple(step[v] for v in p)
            if q not in seen:
                seen.add(q)
                queue.append(q)
    return len(seen)


def test_generators_leave_out_fixed_nodes():
    G = nx.Graph([("hub", "a"), ("hub", "b"), ("hub", "tail"), ("tail", "end")])
    group = ln.automorphism_group(G)
    assert group.generators == [{"a": "b", "b": "a"}]
    assert {frozenset(orbit) for orbit in group.orbits} == {
        frozenset("ab"),
        frozenset(["hub"]),
        frozenset(["tail"]),
        frozenset(["end"]),
    }


def test_canonicalize_gives_the_same_group():
    G = nx.hypercube_graph(4)
    form = ln.canonicalize(G)
    assert form.automorphisms.order == ln.automorphism_group(G).order == 384
    assert form.certificate == ln.certificate(G)
    assert "16 nodes" in repr(form) and "1 orbits" in repr(form.automorphisms)
