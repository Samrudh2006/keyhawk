"""A guard whose instrument is missing says so and returns 3, rather than reporting a fault.

Measured 2027-01-02: with `git` off PATH, twelve of this repository's guards raised a traceback and
exited 1, which a runner reads as "this guard found a fault". They had not looked at anything. The
fleet rule is that a guard which cannot look returns 3 - cannot-decide - and names what is absent,
and only a guard that looked and found the fault is red.

These tests hold the two halves of that: the instrument-missing path, and the ordinary path still
being a real verdict rather than a constant 3.
"""

from __future__ import annotations

import os
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GUARDS = ["build_stamp.py", "check_live.py", "check_staged.py", "check_cited_sources.py", "check_commit_identity.py",
          "check_index_matches_head.py", "check_readme_row_numbers.py", "check_remote_ahead.py",
          "check_svg_claims.py", "check_tracked_build_output.py", "check_worktree_matches_index.py",
          "check_checkout_bytes.py", "check_test_count_delta.py", "check_guards_fail.py"]


def run(guard: str, path: str) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env["PATH"] = path
    env["PYTHONPATH"] = ROOT
    return subprocess.run([sys.executable, os.path.join(ROOT, "scripts", guard)],
                          cwd=ROOT, capture_output=True, text=True, env=env, timeout=120)


class CannotDecideTests(unittest.TestCase):
    def test_a_guard_with_no_git_says_cannot_decide(self):
        # An empty PATH is the missing instrument: python is already running, and the first thing
        # each of these guards does is ask whether git exists.
        for guard in GUARDS:
            result = run(guard, "")
            self.assertEqual(result.returncode, 3,
                             "%s returned %d with git off PATH, and its output was:\n%s"
                             % (guard, result.returncode, (result.stdout + result.stderr)[-400:]))
            self.assertIn("CANNOT DECIDE: git is not on PATH", result.stdout + result.stderr)

    def test_a_guard_that_falls_back_says_so(self):
        # The third shape, and the one no exit code can show: a guard that keeps answering with
        # less than its full instrument must name what it did without. check_assets reads the
        # tracked set when git is there and the working tree when it is not, and both runs return
        # 0 - so the only evidence a reader gets is the line.
        result = run("check_assets.py", "")
        self.assertEqual(result.returncode, 0, (result.stdout + result.stderr)[-400:])
        self.assertIn("reads the working tree rather than the tracked set", result.stdout)

    def test_one_guard_still_answers_when_the_instrument_is_there(self):
        # The other half: 3 must not be what these guards always say. check_staged on an untouched
        # tree compares the index with the working tree and answers.
        result = run("check_staged.py", os.environ.get("PATH", ""))
        self.assertIn(result.returncode, (0, 1))
        self.assertNotIn("CANNOT DECIDE", result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
