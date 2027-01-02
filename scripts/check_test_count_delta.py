#!/usr/bin/env python3
"""The suite's size may not change without a reason, written in the commit that changed it.

A count that is only compared with itself is not a check. ioctrace lost thirteen tests of its
fetch boundary to a `cat >` over a file that already existed: the suite ran, the count guard ran,
and both agreed with the tree, because the tree was self-consistent. What was missing was a
comparison with the previous commit, and a person noticed the loss twenty minutes later by
accident.

So this collects the count the way CI does at HEAD, collects it again at HEAD~1 in a temporary
worktree, and when the two differ it requires the commit message of HEAD to carry

    tests: <old> -> <new> because <reason>

The reason lives in the commit that made the change, which is where a reader looks; a remembered
number in a file would only be another thing to drift.

    0  the count is unchanged, or it moved and the commit says why, with the numbers it names
    1  the count moved and the commit does not explain it, or explains it with other numbers
    3  cannot decide: no HEAD~1 (a shallow clone or the first commit), or a count that could
       not be read from either tree

    python3 scripts/check_test_count_delta.py
    python3 scripts/check_test_count_delta.py --self-test
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAN = re.compile(r"Ran (\d+) tests?")
REASON = re.compile(r"(?m)^tests:\s*(\d+)\s*->\s*(\d+)\s+because\s+(\S.*)$")


def collected(root: str) -> int | None:
    run = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests"],
                         cwd=root, capture_output=True, text=True)
    match = RAN.search(run.stderr) or RAN.search(run.stdout)
    return int(match.group(1)) if match else None


def previous_commit() -> str:
    out = subprocess.run(["git", "-C", ROOT, "rev-parse", "--verify", "HEAD~1^{commit}"],
                         capture_output=True, text=True)
    return out.stdout.strip() if out.returncode == 0 else ""


def previous_count(commit: str) -> int | None:
    scratch = tempfile.mkdtemp(prefix="count-delta-")
    worktree = os.path.join(scratch, "tree")
    added = subprocess.run(["git", "-C", ROOT, "worktree", "add", "--detach", worktree, commit],
                           capture_output=True, text=True)
    try:
        if added.returncode != 0:
            return None
        return collected(worktree)
    finally:
        subprocess.run(["git", "-C", ROOT, "worktree", "remove", "--force", worktree],
                       capture_output=True)
        shutil.rmtree(scratch, ignore_errors=True)


def head_message() -> str:
    out = subprocess.run(["git", "-C", ROOT, "log", "-1", "--format=%B"],
                         capture_output=True, text=True)
    return out.stdout if out.returncode == 0 else ""


def verdict(before: int, now: int, message: str) -> tuple:
    """(exit code, the line to print). Pure, so the cases can be run without a repository."""
    if before == now:
        return 0, "ok   the suite is %d tests at HEAD and %d at HEAD~1" % (now, before)
    match = REASON.search(message or "")
    if match is None:
        return 1, ("FAIL the suite moved %d -> %d and the commit does not say why: add a line "
                   "'tests: %d -> %d because <reason>' to the commit that changed it"
                   % (before, now, before, now))
    named_before, named_now, reason = int(match.group(1)), int(match.group(2)), match.group(3).strip()
    if (named_before, named_now) != (before, now):
        return 1, ("FAIL the suite moved %d -> %d and the commit explains %d -> %d, which are not "
                   "the numbers that moved" % (before, now, named_before, named_now))
    if len(reason) < 8:
        return 1, "FAIL the commit's reason for %d -> %d is too short to be a reason: %r" % (
            before, now, reason)
    return 0, "ok   the suite moved %d -> %d, and the commit says why: %s" % (
        before, now, reason)


def self_test(verbose: bool = True) -> int:
    cases = [
        ("an unchanged count", 528, 528, "", 0),
        ("a count that fell with no reason", 528, 515, "refactor the fetch boundary", 1),
        ("a count that rose with no reason", 528, 531, "", 1),
        ("a fall explained with the right numbers",
         528, 515, "fix the console\n\ntests: 528 -> 515 because the fetch-boundary tests moved "
                   "into the engine suite", 0),
        ("a fall explained with other numbers",
         528, 515, "tests: 534 -> 530 because thirteen tests were replaced", 1),
        ("a reason with nothing after 'because'", 528, 515, "tests: 528 -> 515 because ", 1),
    ]
    failed = 0
    for name, before, now, message, want in cases:
        code, line = verdict(before, now, message)
        ok = code == want
        failed += 0 if ok else 1
        if verbose or not ok:
            print("%s %s: expected exit %d, got %d - %s"
                  % ("ok  " if ok else "FAIL", name, want, code, line))
    print("%d of %d cases behaved as the guard claims" % (len(cases) - failed, len(cases)))
    return 0 if failed == 0 else 1


def main(argv=None) -> int:
    # A guard whose instrument is missing is cannot-decide, not red: it did not look, so it
    # cannot say a fault exists. 3 is the runner's undecided outcome and it names what is absent.
    import shutil
    if shutil.which("git") is None:
        print("CANNOT DECIDE: git is not on PATH, so this guard cannot read the repository")
        return 3
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args(argv)
    if args.self_test:
        return self_test()
    if self_test(verbose=False) != 0:
        print("FAIL the guard's own cases do not hold, so its verdict on the suite is not "
              "trustworthy")
        return 1
    now = collected(ROOT)
    if now is None:
        print("cannot decide: no test count could be read from this tree")
        return 3
    commit = previous_commit()
    if not commit:
        print("cannot decide: this checkout has no HEAD~1 to compare with (a shallow clone, or "
              "the first commit), so a change in the suite's size cannot be seen")
        return 3
    before = previous_count(commit)
    if before is None:
        print("cannot decide: the suite at %s could not be collected, so there is nothing to "
              "compare %d with" % (commit[:7], now))
        return 3
    code, line = verdict(before, now, head_message())
    print(line)
    return code


if __name__ == "__main__":
    sys.exit(main())
