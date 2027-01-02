#!/usr/bin/env python3
"""The fourth pairwise comparison: the local commit against the remote ref.

The other three guards read the tree and the index - working tree against the index, working tree
against the blob git holds, index against HEAD. None of them reads a remote, so none of them can
see a repository that is clean, committed, and unpushed. A lane reported "tree level with origin"
on exactly that state on 2026-12-30.

Three numbers, and what each one means here:

  diverged ahead and behind at once: this fails, always. It is where a force-push loses a commit,
           and no lane can see it by looking at its own tree.
  behind   the local commit is not what the remote holds, so the guards are reading code the
           remote has moved past. This does NOT fail on its own: every lane in this fleet sits
           behind a moving main, and a guard that is red for "you have not pulled" trains people
           to read red as noise. It is printed by name instead. --require-current is for a landing
           gate, where comparing against an old base actually matters.
  ahead    commits that are on this clone and nowhere else. This does NOT fail on its own either:
           a sandbox with no push credential is permanently ahead. They are printed by sha and
           subject, so a lane claiming it pushed has to contradict something specific.
           --require-pushed is for the lane that says it pushed.

Both flags turn the matching state into a failure and say that the claim is what failed.

    python3 scripts/check_remote_ahead.py
    python3 scripts/check_remote_ahead.py --require-pushed
    python3 scripts/check_remote_ahead.py --repo /tmp/clone

The comparison is against the remote-tracking ref, which is what the last fetch wrote: a clone that
has not fetched cannot know it is behind, and this says so rather than pretending to look at the
remote. So the age of that fetch is printed beside the counts - "behind 0, as of the last fetch, 3
days ago" is a number a lane can weigh; "behind 0" alone is a zero it cannot tell from a stale one.
Nothing here fetches: a guard whose result depends on the network goes red when the network does.

A detached HEAD has no local branch to compare with a remote - a CI checkout is exactly that - so
it prints that and passes: there is nothing there for this check to be about.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def git(repo: str, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", repo, "-c", "core.quotePath=false"] + list(args),
                          capture_output=True, text=True)


def upstream(repo: str) -> str:
    """The remote branch this clone tracks, or "" when it tracks none."""
    named = git(repo, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{upstream}")
    if named.returncode == 0 and named.stdout.strip():
        return named.stdout.strip()
    # No configured upstream: fall back to the default branch of the one remote, so a plain
    # clone still gets compared rather than silently skipped.
    remotes = [r for r in git(repo, "remote").stdout.split() if r]
    if len(remotes) == 1:
        for candidate in ("%s/HEAD" % remotes[0], "%s/main" % remotes[0],
                          "%s/master" % remotes[0]):
            if git(repo, "rev-parse", "--verify", "--quiet", candidate).returncode == 0:
                return candidate
    return ""


def age_of_last_fetch(repo: str, remote: str) -> str:
    """How old the comparison is, said in words a reader can weigh.

    A clone that never fetched sees "behind 0", and that zero is a fact about its own ref rather
    than about the remote. So the age is printed beside it: "behind 0, as of the last fetch, 3 days
    ago" tells a lane how much to trust the number. No fetch happens here - a guard whose result
    depends on the network is a guard that goes red when the network does.
    """
    path = git(repo, "rev-parse", "--git-path", "FETCH_HEAD").stdout.strip()
    if path:
        full = path if os.path.isabs(path) else os.path.join(repo, path)
        try:
            return "as of the last fetch, %s ago" % _human(time.time() - os.path.getmtime(full))
        except OSError:
            pass
    reflog = git(repo, "reflog", "show", "--date=unix", remote)
    stamps = [line.split()[-2] for line in reflog.stdout.splitlines()
              if len(line.split()) >= 2 and line.split()[-2].isdigit()]
    if stamps:
        return "as of the last fetch, %s ago" % _human(time.time() - int(stamps[0]))
    return "no fetch is recorded in this clone, so how old this comparison is cannot be said"


def _human(seconds: float) -> str:
    seconds = max(0.0, seconds)
    for limit, name in ((90, "seconds"), (5400, "minutes"), (172800, "hours")):
        if seconds < limit:
            value = seconds if name == "seconds" else seconds / (60 if name == "minutes" else 3600)
            return "%d %s" % (round(value), name)
    return "%d days" % round(seconds / 86400)


def count(repo: str, spec: str) -> int:
    result = git(repo, "rev-list", "--count", spec)
    if result.returncode != 0:
        raise SystemExit("git rev-list %s failed: %s" % (spec, result.stderr.strip()))
    return int(result.stdout.strip() or 0)


def commits(repo: str, spec: str) -> list:
    listed = git(repo, "log", "--format=%h %s", spec).stdout.strip().splitlines()
    return [line for line in listed if line.strip()]


def main(argv=None) -> int:
    # A guard whose instrument is missing is cannot-decide, not red: it did not look, so it
    # cannot say a fault exists. 3 is the runner's undecided outcome and it names what is absent.
    import shutil
    if shutil.which("git") is None:
        print("CANNOT DECIDE: git is not on PATH, so this guard cannot read the repository")
        return 3
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--repo", default=ROOT)
    parser.add_argument("--require-pushed", action="store_true",
                        help="the lane asserts its commits are on the remote: ahead then fails")
    parser.add_argument("--require-current", action="store_true",
                        help="the lane asserts it is comparing against the current base: behind "
                             "then fails")
    args = parser.parse_args(argv)
    repo = os.path.abspath(args.repo)

    branch = git(repo, "rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
    if branch in ("HEAD", ""):
        print("detached HEAD: no local branch to compare with a remote, so there is nothing here "
              "for this check to be about")
        return 0
    remote = upstream(repo)
    if not remote:
        # Nothing was compared, so this is cannot-decide and not a pass: the sentence already
        # said so and the exit code said otherwise.
        print("cannot decide: no remote branch to compare with %s against, so this clone cannot "
              "be ahead or behind anything" % branch, file=sys.stderr)
        return 3

    age = age_of_last_fetch(repo, remote)
    ahead = count(repo, "%s..HEAD" % remote)
    behind = count(repo, "HEAD..%s" % remote)
    unpushed = commits(repo, "%s..HEAD" % remote) if ahead else []

    for line in unpushed:
        print("NOT ON THE REMOTE %s" % line)

    failures = 0
    if behind and ahead:
        failures += 1
        print("FAIL %s has diverged from %s: %d commit(s) behind and %d ahead. A force-push here "
              "loses whichever side is not chosen, and no guard that reads this tree can see it"
              % (branch, remote, behind, ahead), file=sys.stderr)
    elif behind:
        print("BEHIND %s is %d commit(s) behind %s; this clone is not the tree the remote holds, "
              "so the guards here are reading an older one (%s)" % (branch, behind, remote, age))
        if args.require_current:
            failures += 1
            print("FAIL %d commit(s) behind %s and this run asserted it was comparing against the "
                  "current base (--require-current). The claim is what failed here: pull, or drop "
                  "the flag" % (behind, remote), file=sys.stderr)
    if ahead and args.require_pushed:
        failures += 1
        print("FAIL %d commit(s) are not on %s and this run was told they were pushed "
              "(--require-pushed). The claim is what failed here, not the code: push them, or drop "
              "the flag" % (ahead, remote), file=sys.stderr)
    if failures:
        return 1

    print("remote check: %s against %s, ahead %d (listed above when not zero), behind %d, %s"
          % (branch, remote, ahead, behind, age))
    return 0


if __name__ == "__main__":
    sys.exit(main())
