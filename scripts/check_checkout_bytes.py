#!/usr/bin/env python3
"""No tracked text file carries a CRLF, so a hash of it is the same on every platform.

GitHub Pages serves LF, and every hash this repository commits - the build stamp over the page and
its two stylesheets - is over bytes. A tracked file that carries CRLF in the repository makes those
hashes depend on the platform that wrote the file, which is the Windows shape that turned up in a
sibling repository this morning and in build_stamp here.

The comparison is about content, so a text file is checked for CRLF and a binary is not: a NUL in
its first 8 KiB, or bytes that are not UTF-8, mean the line endings are content rather than
formatting.

    python3 scripts/check_checkout_bytes.py
    python3 scripts/check_checkout_bytes.py --root /tmp/copy   # a copy, for the harness

It reads git when git can answer and walks the tree otherwise, because a mutation harness copies
the repository to a scratch directory and not every copy carries a .git. A guard that only knew
how to call git would examine nothing there and call it a pass.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def tracked(root: str) -> list:
    """Every tracked path, from git when this is a repository and from the tree when it is not."""
    result = subprocess.run(["git", "-C", root, "ls-files", "-z"], capture_output=True, text=True)
    if result.returncode == 0 and result.stdout.strip("\0"):
        return [p for p in result.stdout.split("\0") if p]
    found = []
    for folder, dirs, names in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in (".git", "__pycache__", "node_modules"))
        for name in sorted(names):
            found.append(os.path.relpath(os.path.join(folder, name), root).replace(os.sep, "/"))
    return found


def carries_crlf(path: str) -> bool:
    """Is this a text file whose bytes contain a CRLF?"""
    with open(path, "rb") as handle:
        raw = handle.read()
    if b"\0" in raw[:8192]:
        return False          # binary: its line endings are content, not formatting
    try:
        raw.decode("utf-8")
    except UnicodeDecodeError:
        return False          # not text either
    return b"\r\n" in raw


def main(argv=None) -> int:
    # A guard whose instrument is missing is cannot-decide, not red: it did not look, so it
    # cannot say a fault exists. 3 is the runner's undecided outcome and it names what is absent.
    import shutil
    if shutil.which("git") is None:
        print("CANNOT DECIDE: git is not on PATH, so this guard cannot read the repository")
        return 3
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", default=ROOT)
    args = parser.parse_args(argv)
    root = os.path.abspath(args.root)

    paths = tracked(root)
    if not paths:
        print("EXAMINED NOTHING: no tracked path and no file in the tree, so a clean result here "
              "would mean nothing", file=sys.stderr)
        return 1

    bad = [p for p in paths if os.path.exists(os.path.join(root, p))
           and carries_crlf(os.path.join(root, p))]
    if bad:
        for path in bad[:20]:
            print("CRLF %s" % path, file=sys.stderr)
        print("FAIL %d of %d file(s) carry a CRLF; every hash this repository commits would then "
              "depend on the platform that wrote them" % (len(bad), len(paths)), file=sys.stderr)
        return 1
    print("checkout bytes: %d file(s) examined, none carries a CRLF" % len(paths))
    return 0


if __name__ == "__main__":
    sys.exit(main())
