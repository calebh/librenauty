"""Describes the compiled module to CFFI. setup.py points here."""

import re
from pathlib import Path

from cffi import FFI

NAUTY_SOURCES = [
    "nauty.c",
    "nautil.c",
    "naugraph.c",
    "nautinv.c",
    "nausparse.c",
    "schreier.c",
    "naurng.c",
    "traces.c",
]


def declarations(header):
    """The part of shim.h that CFFI needs: no preprocessor lines or comments."""
    text = re.sub(r"/\*.*?\*/", "", header, flags=re.DOTALL)
    return "\n".join(line for line in text.splitlines() if not line.startswith("#"))


header = Path(__file__).resolve().parent / "csrc" / "shim.h"

ffibuilder = FFI()
ffibuilder.cdef(declarations(header.read_text(encoding="utf-8")))
ffibuilder.cdef('extern "Python" int ln_tick(void);')
ffibuilder.set_source(
    "librenauty._nauty",
    '#include "shim.h"',
    sources=[
        "csrc/shim.c",
        "csrc/platform.c",
        *(f"vendor/nauty/{name}" for name in NAUTY_SOURCES),
    ],
    include_dirs=["csrc", "vendor/nauty"],
)
