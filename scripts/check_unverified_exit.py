#!/usr/bin/env python3
"""A check that could not run does not report success.

Several scripts here say "unverified:" when they cannot read their subject - no token, no
deployed site, a page that would not load. The message is honest; the exit code used to
contradict it. Vajra measured ten such branches across seven scripts on 2026-12-31, and this
repository has the same shape wherever a drive or a live check prints the word.

Exit 3 means "the question could not be asked"; exit 1 means "the answer is wrong"; exit 0
means "asked and answered". This guard holds the third one: a line that prints "unverified:"
must not be followed by `return 0` inside the same branch.

    python3 scripts/check_unverified_exit.py
"""

from __future__ import annotations

import argparse
import glob
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOOKAHEAD = 4
# This repository's own wording. The colon is part of the literal: a guard that talks about
# unverified branches in its own messages must not be read as one of them.
LITERALS = ("unverified:", "cannot check", "not measured")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.parse_args(argv)
    paths = sorted(glob.glob(os.path.join(ROOT, "scripts", "*.py")))
    if not paths:
        print("unverified: no script was found under scripts/, so nothing was checked",
              file=sys.stderr)
        return 3
    problems = []
    examined = 0
    for path in paths:
        name = os.path.relpath(path, ROOT).replace(os.sep, "/")
        if name == "scripts/check_unverified_exit.py":
            # Not itself: its own refusal messages quote the literal it looks for, so a run that
            # scans itself always finds one branch and calls it clean. Vajra hit this on its first
            # run; the fix there was the colon, which is not enough here because the message that
            # says "no script was found" also carries it.
            continue
        lines = open(path, encoding="utf-8").read().split("\n")
        for index, line in enumerate(lines):
            if not any(lit in line for lit in LITERALS) or "print(" not in line:
                continue
            examined += 1
            for ahead in range(index, min(index + LOOKAHEAD, len(lines))):
                if re.match(r"^\s*return 0\s*$", lines[ahead]):
                    problems.append("%s:%d says %r and returns 0 within %d lines"
                                    % (name, index + 1,
                                       next(lit for lit in LITERALS if lit in line), LOOKAHEAD))
                    break
    if problems:
        for problem in problems:
            print("FAIL " + problem, file=sys.stderr)
        print("FAIL %d of %d branch(es) report success for not running"
              % (len(problems), examined), file=sys.stderr)
        return 1
    print("ok  %d branch(es) say %s and none of them returns 0"
          % (examined, " or ".join(repr(lit) for lit in LITERALS)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
