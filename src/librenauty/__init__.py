"""Canonical labelling, isomorphism and automorphism groups of NetworkX graphs.

librenauty is a wrapper around nauty and Traces by Brendan McKay and Adolfo
Piperno.
"""

from importlib.metadata import version

from librenauty._api import (
    automorphism_group,
    canonical_graph,
    canonical_labeling,
    canonicalize,
    certificate,
    is_isomorphic,
    isomorphism,
)
from librenauty._native import NAUTY_VERSION, NautyError, NautyTimeout
from librenauty._results import AutomorphismGroup, CanonicalForm, Certificate

__version__ = version("librenauty")

__all__ = [
    "NAUTY_VERSION",
    "AutomorphismGroup",
    "CanonicalForm",
    "Certificate",
    "NautyError",
    "NautyTimeout",
    "automorphism_group",
    "canonical_graph",
    "canonical_labeling",
    "canonicalize",
    "certificate",
    "is_isomorphic",
    "isomorphism",
]
