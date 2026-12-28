# librenauty

Canonical labelling, isomorphism testing and automorphism groups for
[NetworkX](https://networkx.org) graphs.

librenauty is a Python wrapper around
[nauty and Traces](https://pallini.di.uniroma1.it/) by Brendan McKay and Adolfo
Piperno. nauty 2.9.3 is included, and both projects use the Apache License 2.0.

```python
import networkx as nx
import librenauty as ln

G = nx.petersen_graph()
H = nx.relabel_nodes(G, lambda v: f"node{v}")

ln.is_isomorphic(G, H)              # True
ln.isomorphism(G, H)                # a dict from G's nodes to H's, or None

ln.canonical_labeling(G)            # {node: position}, positions 0 to n-1
ln.canonical_graph(G)               # G with its nodes renamed to positions
ln.certificate(G)                   # equal for two graphs if and only if they
                                    # are isomorphic; use it as a dict key

group = ln.automorphism_group(G)
group.order                         # 120, always exact
group.orbits                        # [{0, 1, ..., 9}]
group.generators                    # dicts from node to image, moved nodes only
```

`ln.canonicalize(G)` finds all of these in one search. The object it returns has
`labeling`, `graph`, `certificate` and `automorphisms`.

## Install

librenauty needs Python 3.12 or later and runs on CPython and PyPy. Releases are
installed from PyPI:

```
pip install librenauty
```

To build the latest source instead, you need a C compiler:

```
pip install git+https://github.com/calebh/librenauty
```

## Node labels

Nodes are only matched with nodes that have an equal label. By default the label
is the node's `label` attribute, so graphs without that attribute are treated as
unlabelled.

```python
water = nx.Graph([(0, 1), (0, 2)])
nx.set_node_attributes(water, {0: "O", 1: "H", 2: "H"}, "label")

ln.canonical_labeling(water)        # {1: 0, 2: 1, 0: 2}: H comes before O
```

To take labels from somewhere else, pass `get_label`, a function that takes a
node and returns its label:

```python
ln.automorphism_group(G, get_label=lambda node: G.nodes[node]["element"])
ln.automorphism_group(G, get_label=None)    # ignore labels altogether
```

- **Labels must be sortable.** The canonical graph lists nodes in the order of
  their labels, so the labels need `<` and `==`, and any two must be comparable.
  A node without a `label` attribute has the label `None`, which cannot be
  compared with a string or number. Label all nodes or none.
- **Two graphs take two functions.** `is_isomorphic` and `isomorphism` have
  `get_label1` for the first graph and `get_label2` for the second, because the
  same node name can mean different nodes in each.
- **Hashing a certificate needs hashable labels.** Comparing two does not.

## Which graphs work

`Graph` and `DiGraph` are supported, with or without self-loops. nauty has no
notion of parallel edges or edge labels, so multigraphs raise an error and edge
attributes are ignored.

| `backend` | Algorithm | Directed edges and loops |
| --- | --- | --- |
| `"auto"` (default) | Traces if it can, otherwise sparse nauty | yes |
| `"traces"` | Traces | no |
| `"sparse"` | nauty on adjacency lists | yes |
| `"dense"` | nauty on an adjacency matrix | yes |

Traces is usually much the fastest on large sparse graphs. Dense nauty can win
on small or dense ones.

**Canonical forms are only comparable within one setup.** Each backend has its
own canonical form, and a new version of nauty may change them. Do not compare
certificates from different backends, or stored ones from another nauty version
(`ln.NAUTY_VERSION`).

## Long searches

Some graphs take very long. Every function accepts `timeout`, in seconds, and
raises `ln.NautyTimeout` when it runs out. Ctrl-C works too. Searches release the
GIL, so they can run in parallel in threads.

## Development

```
pip install -e '.[test]'
pytest
```

| Path | Contents |
| --- | --- |
| `src/librenauty/` | the Python package |
| `csrc/` | the C layer that runs nauty safely inside Python |
| `vendor/` | nauty's source and the script that imports it |
| `build_ffi.py` | the CFFI build description |

To move to a new nauty release, run `python vendor/update.py ARCHIVE` with its
tarball. It applies librenauty's few changes and stops if one no longer fits.

To publish a release, set the version in `pyproject.toml`, then push a tag with
the same version, such as `v0.1.0`. CI tests it, builds the wheels and uploads
them to PyPI.

## Licence and citation

Apache License 2.0. See `LICENSE`, `NOTICE` and `vendor/nauty/COPYRIGHT`. The
authors of nauty and Traces ask that research using them cites:

> B. D. McKay and A. Piperno, Practical Graph Isomorphism, II, *Journal of
> Symbolic Computation* 60 (2014), pp. 94-112.
> <https://doi.org/10.1016/j.jsc.2013.09.003>
