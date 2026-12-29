#!/usr/bin/env python3
"""A scanner should be able to scan its own repository.

Two failures this catches, and the second is the dangerous one:

* the tool reports something on the tree that builds it - a finding it cannot defend in its own
  source, which is the same judgement a reader makes about every other finding it publishes;
* the scan reads nothing and reports nothing. A clean scan and a scan that could not look print
  the same two words, so the file count is checked as well as the finding count: zero findings over
  zero files is not a pass, it is a broken run.

    python3 scripts/check_self_scan.py
"""

from __future__ import annotations

import argparse
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from keyhawk.engine import scan_tree  # noqa: E402

# A repository is allowed to hold a fixture on purpose, and then the finding is real and named here
# with the reason. The suite assembles every other credential-shaped literal from parts, so the tree
# scans clean apart from the canaries, which hold a value because their finding is the point.
ALLOWED: dict = {
    # The canaries hold a credential-shaped value on purpose: their finding is the point, and
    # scripts/check_canary.py fails when it stops appearing.
    "canary/plain.py:credential-named-key": "canary: a rule must still catch this value",
    "canary/escaped.json:bearer-token": "canary: a rule must still catch this escaped shape",
    "canary/query.txt:query-string-credential": "canary: a rule must still catch this value",
    "canary/shipped.env:env-credential-assignment": "canary: a rule must still catch this value",
    "canary/token.jwt:generic-jwt": "canary: a rule must still catch this value",
}

FILES_FLOOR = 40


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    # A root other than this repository exists so the failure path can be proved in a temporary
    # tree: planting a credential in the real one while the suite runs would race this guard.
    ap.add_argument("--root", default=ROOT)
    args = ap.parse_args(argv)
    root = args.root
    findings, coverage = scan_tree(root, exclude=["node_modules", ".git", "dist", "build"])
    problems = []
    for found in findings:
        key = "%s:%s" % (found.path, found.rule_id)
        if key in ALLOWED:
            continue
        problems.append("%s:%s %s" % (found.path, found.line, found.rule_id))
    considered = coverage.get("files", 0)
    if considered < FILES_FLOOR:
        problems.append("the scan considered %d files, below the floor of %d: a clean scan over "
                        "nothing is not a pass" % (considered, FILES_FLOOR))
    if problems:
        for problem in problems:
            print("self-scan: " + problem, file=sys.stderr)
        return 1
    print("self-scan: the scanner reports nothing on its own tree, over %d files considered"
          % considered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
