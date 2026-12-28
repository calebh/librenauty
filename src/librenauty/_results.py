"""The objects librenauty returns."""

from array import array
from collections.abc import Hashable
from dataclasses import dataclass
from functools import cached_property
from typing import Any

import networkx as nx


@dataclass(frozen=True, slots=True, repr=False)
class Certificate:
    """Equal for two graphs exactly when they are isomorphic.

    Compare certificates only if they were made with the same backend and the
    same version of nauty. Hashing one needs hashable node labels.
    """

    directed: bool
    #: (label, number of nodes) for each colour class, in order
    classes: tuple[tuple[Any, int], ...]
    #: the edges of the canonical graph, packed
    edges: bytes

    def __repr__(self):
        nodes = sum(size for _, size in self.classes)
        kind = "a directed" if self.directed else "an undirected"
        return f"<Certificate of {kind} graph with {nodes} nodes>"


class AutomorphismGroup:
    """The automorphism group of a graph, in terms of its own nodes."""

    def __init__(self, graph, search):
        self._factors = search.order_factors
        nodes = graph.nodes
        #: Automorphisms that generate the group. Each is a dict from node to
        #: image and leaves out the nodes that stay where they are.
        self.generators: list[dict[Hashable, Hashable]] = [
            {nodes[i]: nodes[j] for i, j in generator}
            for generator in search.generators
        ]
        orbits: dict[int, set] = {}
        for node, representative in zip(nodes, search.orbits):
            orbits.setdefault(representative, set()).add(node)
        #: Sets of nodes that automorphisms can map to one another.
        self.orbits: list[set[Hashable]] = list(orbits.values())

    @cached_property
    def order(self) -> int:
        """The number of automorphisms, exactly."""
        factors = self._factors or [1]
        while len(factors) > 1:  # multiply numbers of similar size
            paired = [a * b for a, b in zip(factors[::2], factors[1::2])]
            factors = paired + factors[len(paired) * 2 :]
        return factors[0]

    def __repr__(self):
        return (
            f"<AutomorphismGroup with {len(self.generators)} generators "
            f"and {len(self.orbits)} orbits>"
        )


class CanonicalForm:
    """Everything one canonical search finds."""

    def __init__(self, graph, search):
        self._graph = graph
        self._search = search

    @cached_property
    def labeling(self) -> dict[Hashable, int]:
        """Each node's position, 0 to n-1, in the canonical graph."""
        nodes = self._graph.nodes
        return {nodes[i]: place for place, i in enumerate(self._search.labelling)}

    @cached_property
    def graph(self) -> nx.Graph:
        """The canonical graph. Isomorphic graphs have equal ones.

        Its nodes are 0 to n-1. A node keeps its label, if it has one, as the
        ``label`` attribute; no other attributes are copied.
        """
        directed = self._graph.directed
        canonical = nx.DiGraph() if directed else nx.Graph()
        for label, size in self._graph.classes:
            start = len(canonical)
            attributes = {} if label is None else {"label": label}
            canonical.add_nodes_from(range(start, start + size), **attributes)
        packed = array("i")
        packed.frombytes(self._search.canonical_edges)
        n = end = len(canonical)
        for node, degree in enumerate(packed[:n]):
            row = packed[end : end + degree]
            end += degree
            canonical.add_edges_from(
                (node, other) for other in row if directed or node <= other
            )
        return canonical

    @cached_property
    def certificate(self) -> Certificate:
        """A value that is equal exactly for isomorphic graphs."""
        return Certificate(
            self._graph.directed, self._graph.classes, self._search.canonical_edges
        )

    @cached_property
    def automorphisms(self) -> AutomorphismGroup:
        """The automorphism group."""
        return AutomorphismGroup(self._graph, self._search)

    def __repr__(self):
        return f"<CanonicalForm of a graph with {len(self._graph.nodes)} nodes>"
