#!/usr/bin/env python3
"""A tracked build artefact is a guard reading a tree nobody committed.

The failure this exists for, seen in two repositories on 2026-12-30: `build/lib/overmatch.py`
and a `*.egg-info` were committed, and `pip install .` rewrote them before the gate ran. The
same commit passed in a fresh clone and failed on the runner, because the guard read the copy
the install had just written rather than the copy in the index - and nothing in either
repository said which of the two it was looking at. One of those guards had never run in CI at
all, so the first run of the full suite was also the first time the two copies were compared.

So this reads the index, not the working tree: `git ls-files` is every path a clone gets, and a
tracked path under build/, dist/, an egg-info, __pycache__, node_modules or a virtualenv is a
path an install or a build writes. Tracked, it means the next install silently changes what
every other guard reads.

Committed results are not in scope, and the distinction is the point: bench/results/*.json is a
measurement written by a benchmark, cited by the page, and guarded by the checks that read it.
A build artefact is a copy of the source that the build regenerates from the source.

    python3 scripts/check_tracked_build_output.py              # the index of this repository
    python3 scripts/check_tracked_build_output.py --paths f    # a path list, for the self-test
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Directories a build, an install or a test run writes. A path with one of these as a segment
# is output, whatever it holds.
OUTPUT_DIRS = frozenset({
    "build", "dist", "node_modules", "__pycache__", "site-packages",
    ".pytest_cache", ".mypy_cache", ".ruff_cache", ".tox", "htmlcov",
    ".venv", "venv", "env", ".eggs",
})
# Suffixes only output carries. `.egg-info` and `.egg-link` are the two an install leaves behind.
OUTPUT_SUFFIXES = (".pyc", ".pyo", ".pyd", ".egg-info", ".egg-link", ".whl")


def tracked_paths() -> list:
    """Every path in the index, or nothing when git cannot answer."""
    result = subprocess.run(["git", "-C", ROOT, "ls-files", "-z"],
                            capture_output=True, text=True)
    if result.returncode != 0:
        return []
    return [p for p in result.stdout.split("\0") if p]


def is_output(path: str) -> str:
    """Why this tracked path is build or install output, or "" when it is a source file."""
    parts = path.replace("\\", "/").split("/")
    for part in parts[:-1]:
        if part.lower() in OUTPUT_DIRS or part.lower().endswith(".egg-info"):
            return "it sits under %s/, which a build or an install writes" % part
    if parts[-1].lower() in OUTPUT_DIRS:
        return "it is the output directory %s itself" % parts[-1]
    for suffix in OUTPUT_SUFFIXES:
        if path.lower().endswith(suffix):
            return "it carries the %s suffix an install or a build writes" % suffix
    return ""


def self_test() -> int:
    """Prove the matcher rejects a planted build path, in a temporary list, before trusting it."""
    planted = ["keyhawk/cli.py", "build/lib/keyhawk/cli.py", "keyhawk.egg-info/PKG-INFO",
               "keyhawk/__pycache__/cli.cpython-312.pyc", "docs/index.html"]
    caught = [p for p in planted if is_output(p)]
    if len(caught) != 3:
        print("FAIL the canary was not rejected: %d of 3 planted build paths caught (%s)"
              % (len(caught), ", ".join(caught) or "none"), file=sys.stderr)
        return 1
    return 0


def main(argv=None) -> int:
    # A guard whose instrument is missing is cannot-decide, not red: it did not look, so it
    # cannot say a fault exists. 3 is the runner's undecided outcome and it names what is absent.
    import shutil
    if shutil.which("git") is None:
        print("CANNOT DECIDE: git is not on PATH, so this guard cannot read the repository")
        return 3
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--paths", help="a file of paths, one per line, instead of the index")
    args = parser.parse_args(argv)

    if self_test() != 0:
        return 1

    if args.paths:
        with open(args.paths, encoding="utf-8") as fh:
            paths = [line.strip() for line in fh if line.strip()]
        where = args.paths
    else:
        paths = tracked_paths()
        where = "the index"

    if not paths:
        print("EXAMINED NOTHING: %s named no paths, so a clean result here would mean nothing"
              % where, file=sys.stderr)
        return 1

    bad = [(path, is_output(path)) for path in paths]
    bad = [(path, why) for path, why in bad if why]
    if bad:
        for path, why in bad:
            print("TRACKED OUTPUT %s  %s" % (path, why), file=sys.stderr)
        print("FAIL %d of %d tracked file(s) are build or install output; take them out of the "
              "index, add them to .gitignore, and let the build write them where it runs"
              % (len(bad), len(paths)), file=sys.stderr)
        return 1

    print("tracked build output: %d tracked file(s) examined, 0 build or install output "
          "(canary: 3 planted paths rejected)" % len(paths))
    return 0


if __name__ == "__main__":
    sys.exit(main())
