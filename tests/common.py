import random

import networkx as nx

BACKENDS = ("traces", "sparse", "dense")


def backends_for(G):
    """The backends that can handle a graph."""
    simple = not G.is_directed() and nx.number_of_selfloops(G) == 0
    return BACKENDS if simple else BACKENDS[1:]


def random_graph(rng, max_nodes, *, directed=False, loops=False, labels=0):
    n = rng.randint(1, max_nodes)
    p = rng.choice((0.1, 0.3, 0.5, 0.8))
    G = nx.DiGraph() if directed else nx.Graph()
    G.add_nodes_from(range(n))
    for a in range(n):
        for b in range(n):
            if (a < b or (directed and a != b) or (loops and a == b)) and (
                rng.random() < p
            ):
                G.add_edge(a, b)
    if labels:
        for node in G:
            G.nodes[node]["label"] = rng.randrange(labels)
    return G


def shuffled(G, rng: random.Random):
    """The same graph with new node names, node order and edge order."""
    names = [f"n{i}" for i in range(len(G))]
    rng.shuffle(names)
    name = dict(zip(G, names))
    nodes, edges = list(G.nodes(data=True)), list(G.edges())
    rng.shuffle(nodes)
    rng.shuffle(edges)
    H = type(G)()
    H.add_nodes_from((name[node], dict(data)) for node, data in nodes)
    H.add_edges_from((name[a], name[b]) for a, b in edges)
    return H


def is_mapping(G, H, mapping):
    """Whether a dict really is an isomorphism from G to H, labels included."""
    return (
        sorted(mapping, key=repr) == sorted(G, key=repr)
        and set(mapping.values()) == set(H)
        and G.number_of_edges() == H.number_of_edges()
        and all(H.has_edge(mapping[a], mapping[b]) for a, b in G.edges())
        and all(
            G.nodes[v].get("label") == H.nodes[mapping[v]].get("label") for v in G
        )
    )
