#!/usr/bin/env python3
"""What GitHub Pages is serving, not what the repository contains.

Every other guard reads docs/index.html from disk. That proves the repository is
self-consistent and says nothing about the page a visitor gets: a deploy that did
not happen, or happened from an older commit, leaves stale numbers live while
every guard stays green.

This fetches the served page and compares it to the committed one, and it keeps
"this is wrong" and "I cannot tell yet" apart, because a guard that calls a deploy
in flight a failure trains everyone to ignore it:

  0  the served page is this checkout's page.
  3  cannot decide yet: the fetch failed; or the served page names a commit that
     is older than this checkout, so the deploy has not picked it up yet; or the
     served page names no commit and no commit is recorded for the page.
  1  wrong: the served page names this checkout and is a different page; or it
     names a commit this repository does not have; or it differs, carries no
     stamp, and a commit is recorded for the page.

The commit the served page names is its own build stamp. A push that changes
docs/index.html creates exactly the third case for a minute or so, which is why
that case is 3 and not 1: on 2026-12-31 this returned 1 for a deploy in flight,
and the fix is the code, not a retry in the workflow.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIVE = "https://samrudh2006.github.io/keyhawk/"
API = "https://api.github.com/repos/Samrudh2006/keyhawk/commits?path=docs/index.html&per_page=1"
# <meta name="build" content="<sha>">, in either attribute order and either quote.
STAMP = re.compile(r"""<meta[^>]*\bname=["\']build["\'][^>]*\bcontent=["\']([0-9a-fA-F]{7,40})["\']""", re.I)


def normalise(html: str) -> str:
    return re.sub(r"\s+", " ", html).strip()


def fetch(url: str, timeout: int = 20) -> str:
    request = urllib.request.Request(url, headers={"User-Agent": "keyhawk-check-live"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read().decode("utf-8", "replace")


def head() -> str:
    return subprocess.run(["git", "-C", ROOT, "rev-parse", "HEAD"],
                          capture_output=True, text=True).stdout.strip()


def newest_page_commit() -> str:
    data = json.loads(fetch(API))
    return data[0]["sha"] if data else ""


def stamp_of(html: str) -> str:
    """The commit the served page says it was built from, lowercased, or ""."""
    match = STAMP.search(html)
    return match.group(1).lower() if match else ""


def has_commit(sha: str) -> bool:
    return subprocess.run(["git", "-C", ROOT, "cat-file", "-e", sha + "^{commit}"],
                          capture_output=True).returncode == 0


def shallow() -> bool:
    """A shallow clone cannot judge ancestry, so it may not call a missing commit a fault."""
    out = subprocess.run(["git", "-C", ROOT, "rev-parse", "--is-shallow-repository"],
                         capture_output=True, text=True).stdout.strip()
    return out == "true"


def is_ancestor(sha: str, other: str) -> bool:
    return subprocess.run(["git", "-C", ROOT, "merge-base", "--is-ancestor", sha, other],
                          capture_output=True).returncode == 0


def main() -> int:
    # A guard whose instrument is missing is cannot-decide, not red: it did not look, so it
    # cannot say a fault exists. 3 is the runner's undecided outcome and it names what is absent.
    import shutil
    if shutil.which("git") is None:
        print("CANNOT DECIDE: git is not on PATH, so this guard cannot read the repository")
        return 3
    with open(os.path.join(ROOT, "docs", "index.html"), encoding="utf-8") as fh:
        committed = normalise(fh.read())
    try:
        served = normalise(fetch(LIVE))
    except Exception as exc:
        # Could not ask the question, so this is 3, not 0: a check that reports success for not
        # running is the shape that never gets fixed by itself. Found by scripts/check_unverified_exit.py.
        print("unverified: could not fetch %s (%s)" % (LIVE, type(exc).__name__))
        return 3
    if served == committed:
        print("the served page is this checkout's page (%d characters)" % len(committed))
        return 0

    here = head()
    deployed = stamp_of(served)
    if not deployed:
        # No stamp on the served page, so ask the API which commit last touched it.
        try:
            deployed = newest_page_commit().lower()
        except Exception as exc:
            print("unverified: the served page differs, carries no build stamp, and the deployment could "
                  "not be asked which commit it was built from (%s)" % type(exc).__name__)
            return 3
        if not deployed:
            print("FAIL the served page differs from docs/index.html at %s, carries no build stamp, and no "
                  "commit is recorded for docs/index.html" % here[:7])
            return 1

    if not has_commit(deployed):
        if shallow():
            print("unverified: the served page names %s, which this shallow clone does not carry, so "
                  "ancestry cannot be judged here" % deployed[:7])
            return 3
        print("FAIL the served page names %s, a commit this repository does not have" % deployed[:7])
        return 1
    if here.startswith(deployed) or deployed.startswith(here):
        print("FAIL the deployment names this checkout (%s) and serves a different page, so what it "
              "published is not the page in this checkout" % here[:7])
        return 1
    if is_ancestor(deployed, here):
        print("unverified: the deploy is at %s and this checkout is %s, so the deploy has not picked "
              "this commit up yet" % (deployed[:7], here[:7]))
        return 3
    print("unverified: the deploy names %s, which is not an ancestor of this checkout (%s), so the "
          "served page cannot be this checkout's page yet" % (deployed[:7], here[:7]))
    return 3


if __name__ == "__main__":
    sys.exit(main())
