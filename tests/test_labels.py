import networkx as nx
import pytest

import librenauty as ln


def path(*labels, key="label"):
    G = nx.path_graph(len(labels))
    for node, label in enumerate(labels):
        if label is not None:
            G.nodes[node][key] = label
    return G


def test_label_attribute_is_used_by_default():
    assert ln.is_isomorphic(path("C", "C", "O"), path("O", "C", "C"))
    assert not ln.is_isomorphic(path("C", "C", "O"), path("C", "O", "C"))
    assert ln.automorphism_group(path("C", "O", "C")).order == 2
    assert ln.automorphism_group(path("C", "O", "N")).order == 1


def test_label_values_matter_not_only_their_order():
    assert not ln.is_isomorphic(path("C", "N"), path("C", "O"))
    assert ln.certificate(path("C", "N")) != ln.certificate(path("C", "O"))
    assert not ln.is_isomorphic(path("C", "C"), path("O", "O"))
    assert not ln.is_isomorphic(path("C", "C"), nx.path_graph(2))


def test_none_gives_every_node_the_same_colour():
    G, H = path("C", "C", "O"), path("C", "O", "C")
    assert ln.is_isomorphic(G, H, get_label1=None, get_label2=None)
    assert ln.certificate(G, get_label=None) == ln.certificate(nx.path_graph(3))
    assert ln.automorphism_group(G, get_label=None).order == 2


def test_custom_function_takes_the_node():
    G = path("x", "y", "x", key="element")
    seen = []

    def element(node):
        seen.append(node)
        return G.nodes[node]["element"]

    assert ln.automorphism_group(G, get_label=element).order == 2
    assert seen == [0, 1, 2]
    # The name itself can be the label.
    assert ln.automorphism_group(G, get_label=lambda node: node).order == 1


def test_each_graph_has_its_own_function():
    G, H = path("a", "b", key="p"), path("b", "a", key="q")
    match = ln.isomorphism(
        G,
        H,
        get_label1=lambda v: G.nodes[v]["p"],
        get_label2=lambda v: H.nodes[v]["q"],
    )
    assert match == {0: 1, 1: 0}


def test_canonical_order_follows_the_labels():
    G = path(10, 2, 7, 2)
    assert [G.nodes[v]["label"] for v in ln.canonical_labeling(G)] == [2, 2, 7, 10]
    canonical = ln.canonical_graph(G)
    assert list(canonical.nodes(data="label")) == [(0, 2), (1, 2), (2, 7), (3, 10)]
    # Descending labels reverse it.
    order = ln.canonical_labeling(G, get_label=lambda v: -G.nodes[v]["label"])
    assert [G.nodes[v]["label"] for v in order] == [10, 7, 2, 2]


def test_any_sortable_labels_work():
    ln.certificate(path((1, "a"), (1, "b"), (0, "z")))
    assert ln.is_isomorphic(path(1, 2.5), path(2.5, 1.0))
    # Lists sort but cannot be hashed: everything but hashing works.
    G = path([1], [2], [1])
    assert ln.automorphism_group(G).order == 2
    assert ln.certificate(G) == ln.certificate(path([1], [2], [1]))
    with pytest.raises(TypeError):
        hash(ln.certificate(G))


def test_labels_that_cannot_be_sorted():
    with pytest.raises(TypeError, match="comparable"):
        ln.certificate(path(1, "a"))
    with pytest.raises(TypeError, match="label None"):
        ln.certificate(path("C", None))  # one node has no label
    with pytest.raises(TypeError, match="total order"):
        ln.certificate(path({1}, {2}, {3}))
    with pytest.raises(TypeError, match="total order"):
        ln.certificate(path(1.0, float("nan"), 2.0))


def test_errors_in_get_label_are_passed_on():
    with pytest.raises(KeyError):
        ln.certificate(nx.path_graph(2), get_label=lambda node: {}[node])
