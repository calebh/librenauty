"""Rebuild vendor/nauty from an upstream nauty release tarball.

    python vendor/update.py nauty2_9_3.tar.gz

Only the files that librenauty compiles are kept. Two headers that upstream
generates with ./configure are filled in here instead, so that no configure
script has to run when librenauty is built. Every other change is listed in
EDITS with its reason. An edit whose text is not found exactly once stops the
script, so an upstream change cannot be missed silently.

The complete set of changes is written to vendor/changes.diff.
"""

import difflib
import hashlib
import re
import sys
import tarfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
TARGET = HERE / "nauty"

# Copied from the tarball. Headers marked "-h.in" have placeholders filled in.
FILES = {
    "nauty.c": "nauty.c",
    "nautil.c": "nautil.c",
    "naugraph.c": "naugraph.c",
    "nautinv.c": "nautinv.c",
    "nausparse.c": "nausparse.c",
    "schreier.c": "schreier.c",
    "naurng.c": "naurng.c",
    "traces.c": "traces.c",
    "sorttemplates.c": "sorttemplates.c",
    "nauty.h": "nauty-h.in",
    "naututil.h": "naututil-h.in",
    "nausparse.h": "nausparse.h",
    "schreier.h": "schreier.h",
    "naurng.h": "naurng.h",
    "nautinv.h": "nautinv.h",
    "traces.h": "traces.h",
    "COPYRIGHT": "COPYRIGHT",
    "LICENSE-2.0.txt": "LICENSE-2.0.txt",
}

# Values for the @placeholders@. LN_ names are defined in csrc/ln_config.h.
PLACEHOLDERS = {
    "configure_input": "Filled in by librenauty's vendor/update.py.",
    "edit_msg": "Filled in by librenauty's vendor/update.py.",
    # headers
    "header_unistd_h": "LN_HAVE_UNISTD_H",
    "header_sys_types_h": "1",
    "header_stddef_h": "1",
    "header_stdlib_h": "1",
    "header_string_h": "1",
    "header_limits_h": "1",
    "header_stdint_h": "1",
    "malloc_dec": "1",
    # stdio tricks used only by nauty's command-line tools
    "have_flockfile": "0",
    "stdio_nolock": "0",
    "unlocked_dec": "1",
    "flockfile_dec": "1",
    "have_write": "0",
    "have_ansicontrols": "0",
    "nauty_largefile": "0",
    "ac_cv_sys_largefile_source": "0",
    # the same word size everywhere, and thread-local working storage
    "default_wordsize": "64",
    "tls_supported": "1",
    "use_tls": "#define USE_TLS",
    "ac_cv_tls": "LN_THREAD_LOCAL",
    "ac_cv_noret": "LN_NORETURN",
    "flex_array_ok": "1",
    # compiler builtins; safe on every CPU
    "have_hwlzcnt": "LN_GNU_BUILTINS",
    "have_clz": "LN_GNU_BUILTINS",
    "have_clzl": "LN_GNU_BUILTINS",
    "have_clzll": "LN_GNU_BUILTINS",
    "have_hwpopcnt": "0",
    "have_popcnt": "LN_GNU_BUILTINS",
    "have_popcntl": "LN_GNU_BUILTINS",
    "have_popcntll": "LN_GNU_BUILTINS",
    "have_mmpop32": "0",
    "have_mmpop64": "0",
    "is_ARM64": "LN_IS_ARM64",
    # sizes; nauty.h prefers <limits.h> where it can
    "ac_cv_sizeof_int": "4",
    "ac_cv_sizeof_long": "8",
    "ac_cv_sizeof_unsigned___int128": "0",
    "ac_cv_sizeof___uint128_t": "0",
    "ac_cv_sizeof_voidp": "8",
    # clocks, used only for Traces' verbose output
    "have_isatty": "0",
    "have_times": "0",
    "have_time": "1",
    "have_getrusage": "0",
    "have_gettimeofday": "0",
    "gettimeofday_dec": "0",
    "have_clock_gettime": "0",
    "have_clock": "1",
}

# (file, reason, old text, new text)
EDITS = [
    (
        "nauty.h",
        "Platform settings come from librenauty.",
        "#define  _NAUTY_H_\n",
        '#define  _NAUTY_H_\n\n#include "ln_config.h"\n',
    ),
    (
        "nauty.h",
        "Send exit(), allocation and error output through librenauty.",
        "\n#endif  /* _NAUTY_H_ */",
        '\n#include "ln_hooks.h"\n\n#endif  /* _NAUTY_H_ */',
    ),
    (
        "nauty.h",
        "Report each integer factor of the group order, so that it is exact.",
        "#define MULTIPLY(s1,s2,i) if ((s1 *= i) >= 1e10) {s1 /= 1e10; s2 += 10;}",
        "#define MULTIPLY(s1,s2,i) do { int ln_i = (i); ln_factor(ln_i); \\\n"
        "  if ((s1 *= ln_i) >= 1e10) {s1 /= 1e10; s2 += 10;} } while (0)",
    ),
    (
        "nauty.h",
        "Replace the process-wide stop flag with a per-call check.",
        "extern volatile int nauty_kill_request;  /* Also declared in nautil.c */",
        "#define nauty_kill_request (ln_should_stop())",
    ),
    (
        "nautil.c",
        "The process-wide stop flag is gone.",
        "volatile int nauty_kill_request = 0;   /* no TLS_ATTR on purpose */\n",
        "",
    ),
    (
        "traces.c",
        "Forget this buffer too when a call was cut short.",
        "    /* Free the static dynamic memory used by Traces */\n#if !MAXN\n",
        "    /* Free the static dynamic memory used by Traces */\n#if !MAXN\n"
        "    SG_FREE(redgraph);\n",
    ),
]

NOTICE = "/* Modified for librenauty; see vendor/changes.diff in its source. */\n"


def main(tarball):
    data = Path(tarball).read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    with tarfile.open(tarball) as archive:
        root = archive.getnames()[0].split("/")[0]
        sources = {
            name: archive.extractfile(f"{root}/{upstream}").read().decode("utf-8")
            for name, upstream in FILES.items()
        }
    version = root.removeprefix("nauty").replace("_", ".")
    values = {**PLACEHOLDERS, "PACKAGE_VERSION": version}

    results = {}
    for name, text in sources.items():
        if FILES[name].endswith("-h.in"):
            text = re.sub(r"@(\w+)@", lambda match: values[match[1]], text)
        results[name] = text
    for name, reason, old, new in EDITS:
        found = results[name].count(old)
        if found != 1:
            sys.exit(f"{name}: expected one match, found {found}. Edit: {reason}")
        results[name] = results[name].replace(old, new)

    diff = []
    TARGET.mkdir(exist_ok=True)
    for old_file in TARGET.iterdir():
        old_file.unlink()
    for name, text in results.items():
        if text != sources[name]:
            text = NOTICE + text
            diff += difflib.unified_diff(
                sources[name].splitlines(keepends=True),
                text.splitlines(keepends=True),
                f"upstream/{FILES[name]}",
                f"vendor/nauty/{name}",
            )
        (TARGET / name).write_text(text, encoding="utf-8", newline="\n")
    (HERE / "changes.diff").write_text("".join(diff), encoding="utf-8", newline="\n")
    (HERE / "README.md").write_text(
        f"# Vendored nauty {version}\n\n"
        "`nauty/` holds the parts of nauty and Traces that librenauty compiles.\n"
        "They are Copyright Brendan McKay and Adolfo Piperno, under the Apache\n"
        "License 2.0; see `nauty/COPYRIGHT`.\n\n"
        f"- Upstream archive: `{root}.tar.gz`\n"
        f"- SHA-256: `{digest}`\n"
        "- Changes made here: `changes.diff`\n\n"
        "Do not edit these files by hand. Run `python vendor/update.py ARCHIVE`,\n"
        "which copies the files and applies the changes with a reason for each.\n",
        encoding="utf-8",
        newline="\n",
    )
    print(f"nauty {version}: {len(results)} files")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
