"""Turns a NetworkX graph into the numbered, coloured graph nauty works on."""

from array import array
from typing import Any, NamedTuple

import networkx as nx


class Default:
    """Marks a ``get_label`` argument that was not given."""

    def __repr__(self):
        return "<the node's 'label' attribute>"


NODE_LABEL = Default()


class ColouredGraph(NamedTuple):
    nodes: list  # nodes[i] is the NetworkX node numbered i
    directed: bool
    loops: int  # number of self-loops
    # Compressed sparse rows: the neighbours of i are the degrees[i] entries of
    # neighbours that start at offsets[i].
    offsets: array
    degrees: array
    neighbours: array
    # The colouring in nauty's format: node numbers sorted by colour, and for
    # each position 0 if it is the last of its colour, otherwise 1.
    colour_order: list
    colour_ends: list
    classes: tuple  # (label, number of nodes) for each colour, in order


def read_graph(G, get_label=NODE_LABEL):
    """Number the nodes of ``G`` and sort them into colour classes."""
    if G.is_multigraph():
        raise nx.NetworkXNotImplemented(
            "nauty has no parallel edges, so multigraphs are not supported"
        )
    nodes = list(G)
    number = {node: i for i, node in enumerate(nodes)}
    offsets, degrees, neighbours = array("Q"), array("i"), array("i")
    loops = 0
    for node, adjacent in G.adjacency():
        offsets.append(len(neighbours))
        degrees.append(len(adjacent))
        neighbours.extend([number[other] for other in adjacent])
        if node in adjacent:
            loops += 1
    if get_label is NODE_LABEL:
        attributes = G.nodes
        labels = [attributes[node].get("label") for node in nodes]
    elif get_label is None:
        labels = None
    else:
        labels = [get_label(node) for node in nodes]
    return ColouredGraph(
        nodes,
        G.is_directed(),
        loops,
        offsets,
        degrees,
        neighbours,
        *colour_classes(labels, len(nodes)),
    )


def colour_classes(labels: list[Any] | None, n: int):
    """Sort nodes 0 to n-1 by label.

    Returns ``(order, ends, classes)`` as described in ``ColouredGraph``. Only
    ``<`` and ``==`` are used on the labels, so the colours follow the order
    that the labels themselves define.
    """
    if n == 0:
        return [], [], ()
    if labels is None:
        labels = [None] * n
    first = labels[0]
    if all(label == first for label in labels):
        # One colour. This also covers unlabelled graphs, where every label is
        # None and could not be sorted.
        return list(range(n)), [1] * (n - 1) + [0], ((first, n),)

    try:
        order = sorted(range(n), key=labels.__getitem__)
    except TypeError as error:
        raise TypeError(
            f"node labels must be comparable with each other: {error}. "
            "A node without a 'label' attribute has the label None."
        ) from None
    ends = [1] * n
    classes = []
    start = 0
    for i in range(1, n + 1):
        label = labels[order[i - 1]]
        if i < n:
            following = labels[order[i]]
            if label == following:
                continue
            if not label < following:
                # Sets and NaN get here: < exists but does not order them.
                raise TypeError(
                    f"node labels must have a total order, but {label!r} and "
                    f"{following!r} are neither equal nor ordered"
                )
        ends[i - 1] = 0
        classes.append((label, i - start))
        start = i
    return order, ends, tuple(classes)
