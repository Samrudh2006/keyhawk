#!/usr/bin/env python3
"""The local suite has to be the suite CI runs, and say so.

unittest and pytest do not collect the same tests. A file with module-level test
functions, or a class that does not inherit from TestCase, runs under pytest and
is invisible to unittest - so a green local run can be missing the test that is
red in CI.

This compares the two counts when both runners are available, reports which one
ci.yml uses, and fails when they disagree. If the runner CI uses is not
installed here, that is a failure too: a suite that cannot be reproduced locally
should not read green.
"""

from __future__ import annotations

import glob
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def ci_command():
    for path in sorted(glob.glob(os.path.join(ROOT, ".github", "workflows", "*.yml"))):
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
        for match in re.finditer(r"run:\s*\|?\s*\n?\s*(python[^\n]*(?:unittest|pytest)[^\n]*)", text):
            return match.group(1).strip(), os.path.basename(path)
    return None, None


def unittest_count() -> int:
    out = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-q"],
                         cwd=ROOT, capture_output=True, text=True)
    found = re.search(r"Ran (\d+) test", out.stderr or out.stdout)
    if not found:
        raise SystemExit("FAIL unittest collected no count: " + (out.stderr or out.stdout)[-300:])
    return int(found.group(1))


def pytest_count():
    try:
        import pytest  # noqa: F401
    except ImportError:
        return None
    out = subprocess.run([sys.executable, "-m", "pytest", "tests", "-q", "--collect-only"],
                         cwd=ROOT, capture_output=True, text=True)
    found = re.search(r"(\d+) tests? collected", out.stdout)
    return int(found.group(1)) if found else None


def main() -> int:
    command, workflow = ci_command()
    runner = "pytest" if command and "pytest" in command else "unittest"
    local = unittest_count()
    other = pytest_count()

    if other is None:
        if runner == "pytest":
            print("FAIL %s runs pytest and pytest is not installed here, so the local suite "
                  "is not the suite CI runs" % (workflow or "CI"))
            return 1
        # The two runners agreeing is the whole claim, and pytest missing means half of it was
        # never measured. The unittest count alone is the half that was.
        print("cannot decide: %d tests under unittest, which is the runner %s uses, and pytest "
              "is not installed here, so the cross-check that both runners see the same suite "
              "did not run" % (local, workflow or "CI"), file=sys.stderr)
        return 3

    if other != local:
        print("FAIL unittest collects %d tests and pytest collects %d; %s runs %s, so the "
              "smaller suite is the one that looks green"
              % (local, other, workflow or "CI", runner))
        return 1

    print("%d tests under both runners (unittest and pytest agree; %s runs %s)"
          % (local, workflow or "CI", runner))
    return 0


if __name__ == "__main__":
    sys.exit(main())
