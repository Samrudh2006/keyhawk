#!/usr/bin/env python3
"""A check that could not run does not report success.

Scripts here print a line when they cannot read their subject - no token, no network, a page
that would not load - and the message is honest while the exit code contradicts it. Measured in
vajra on 2026-12-31: ten branches across seven scripts printed an honest line and returned 0, so
anything reading the code treated "I could not look" as "nothing to report". This repository had
three, all in scripts/check_live.py.

Exit 3 means "the question could not be asked"; exit 1 means "the answer is wrong"; exit 0 means
"asked and answered". This guard holds the third one: a branch whose printed line begins with one
of the literals below must not `return 0` inside the same branch.

    python3 scripts/check_unverified_exit.py

A literal list is a list of the cases its author thought of, which is why this matches the first
word of what the branch prints rather than one phrase: vajra's guard knew only "unverified:" and
missed a branch printing "skip repo: bad ref" until it was found by hand.

Two things measured while porting it, worth keeping beside the rule:
  - a combined gate call can hit the 120-second shell cap mid-run; a kill at 120 s is the cap,
    not a guard failure, and the heavy gates want a call each
  - not every print-and-continue is a skip: a branch that prints why a second runner was not
    also run, and returns 0, is correct and should not be re-opened
"""

from __future__ import annotations

import argparse
import glob
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOOKAHEAD = 4
PREFIXES = ("unverified:", "skip ", "could not", "no token")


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
            # Not itself: its own refusal quotes the literals it looks for.
            continue
        lines = open(path, encoding="utf-8").read().split("\n")
        for index, line in enumerate(lines):
            # The match is on the printed string's first word, not on the line: a guard that
            # describes these branches in its own messages must not be read as one of them.
            printed = re.search(r'print\(\s*"([^"]*)"', line)
            if not printed:
                continue
            start = printed.group(1).lower()
            if not start.startswith(PREFIXES):
                continue
            examined += 1
            for ahead in range(index, min(index + LOOKAHEAD, len(lines))):
                if re.match(r"^\s*return 0\s*$", lines[ahead]):
                    problems.append("%s:%d prints %r and returns 0 within %d lines"
                                    % (name, index + 1, start.split(":")[0][:20], LOOKAHEAD))
                    break
    if examined == 0:
        # Zero is a failure, not a pass. kavacham ported this guard with a literal that occurred
        # nowhere in its repository, so it examined nothing and printed "ok 0 branch(es)" - a
        # guard with a floor of 0, indistinguishable from a guard whose pattern is wrong.
        print("REFUSED: no branch in this repository prints one of %s, so this guard examined "
              "nothing. Either the wording changed or the pattern is wrong; a guard that checks "
              "nothing does not report success." % ", ".join(repr(p) for p in PREFIXES),
              file=sys.stderr)
        return 3
    if problems:
        for problem in problems:
            print("FAIL " + problem, file=sys.stderr)
        print("FAIL %d of %d branch(es) report success for not running"
              % (len(problems), examined), file=sys.stderr)
        return 1
    print("ok  %d branch(es) say one of %s and none of them returns 0"
          % (examined, ", ".join(repr(p) for p in PREFIXES)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
