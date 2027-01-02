#!/usr/bin/env python3
"""The index holds exactly what the commit holds - the third side of the triangle.

Two of the three pairwise states were covered and the third was not:

  scripts/check_staged.py                  working tree against the index
  scripts/check_worktree_matches_index.py  working tree against the blob git holds
  nothing                                  index against HEAD

The state that falls through is a file staged and then left out of the commit:

    git add engine.py cli.py
    git commit -o cli.py -m "cli only"     # engine.py stays staged and uncommitted
    git status                             # engine.py reads as "staged", not as missing

The working tree matches the index, so the staged check passes; the worktree guard skips the path
because git calls it dirty; and the commit that dropped a staged file is green. `git diff --cached
--quiet HEAD` is the whole check, and it is cheap: exit 0 means the index and the commit agree.

    python3 scripts/check_index_matches_head.py
    python3 scripts/check_index_matches_head.py --repo /tmp/copy

It runs a canary in a throwaway repository on every pass: stage two files, commit one with -o, and
require the check to name the other. A check nobody has watched fail is a number, not a check.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def git(repo: str, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", repo, "-c", "core.quotePath=false"] + list(args),
                          capture_output=True, text=True)


def compared(repo: str) -> int:
    """How many paths the comparison covers: everything in the index and in HEAD's tree."""
    index = {line for line in git(repo, "ls-files", "-z").stdout.split("\0") if line}
    head = {line for line in git(repo, "ls-tree", "-r", "-z", "--name-only", "HEAD").stdout
            .split("\0") if line}
    return len(index | head)


def staged_only(repo: str) -> list:
    """Paths the index holds differently from HEAD, with what kind of difference it is."""
    result = git(repo, "diff", "--cached", "--quiet", "HEAD")
    if result.returncode == 0:
        return []
    if result.returncode != 1:
        raise SystemExit("git diff --cached failed: %s" % (result.stderr.strip() or result.returncode))
    listed = git(repo, "diff", "--cached", "--name-status", "HEAD").stdout.splitlines()
    return [line for line in listed if line.strip()]


def canary() -> int:
    """Prove the check fails, in a throwaway repository, before trusting a pass on this one."""
    with tempfile.TemporaryDirectory() as tmp:
        def run(*args):
            result = git(tmp, "-c", "user.name=t", "-c", "user.email=t@e.invalid", *args)
            if result.returncode != 0:
                raise SystemExit("canary git %s failed: %s" % (" ".join(args), result.stderr))
            return result

        run("init", "-q")
        for name in ("a.txt", "b.txt"):
            with open(os.path.join(tmp, name), "w", encoding="utf-8") as handle:
                handle.write(name + "\n")
        run("add", "a.txt", "b.txt")
        run("commit", "-qm", "both")
        for name in ("a.txt", "b.txt"):
            with open(os.path.join(tmp, name), "w", encoding="utf-8") as handle:
                handle.write(name + " changed\n")
        run("add", "a.txt", "b.txt")
        # -o commits only the paths named, so b.txt stays staged and uncommitted.
        run("commit", "-q", "-o", "a.txt", "-m", "a only")
        found = staged_only(tmp)
        if not found or "b.txt" not in " ".join(found):
            print("FAIL the canary was not caught: %s" % (found or "nothing"), file=sys.stderr)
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
    parser.add_argument("--repo", default=ROOT)
    parser.add_argument("--no-canary", action="store_true")
    args = parser.parse_args(argv)
    repo = os.path.abspath(args.repo)

    if not args.no_canary and canary() != 0:
        return 1

    try:
        paths = compared(repo)
        found = staged_only(repo)
    except SystemExit as error:
        print("FAIL %s" % error, file=sys.stderr)
        return 1

    if not paths:
        print("EXAMINED NOTHING: the index and HEAD hold no path between them, so a clean result "
              "here would mean nothing", file=sys.stderr)
        return 1
    if found:
        for line in found:
            print("STAGED, NOT COMMITTED %s" % line, file=sys.stderr)
        print("FAIL %d path(s) differ between the index and HEAD; the commit did not carry what "
              "was staged" % len(found), file=sys.stderr)
        return 1
    print("index matches the commit: %d path(s) compared, 0 differ (canary: a staged file left "
          "out of the commit is caught)" % paths)
    return 0


if __name__ == "__main__":
    sys.exit(main())
