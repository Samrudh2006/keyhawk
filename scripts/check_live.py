#!/usr/bin/env python3
"""What GitHub Pages is serving, not what the repository contains.

Every other guard reads docs/index.html from disk. That proves the repository is
self-consistent and says nothing about the page a visitor gets: a deploy that did
not happen, or happened from an older commit, leaves stale numbers live while
every guard stays green.

This fetches the served page and compares it to the committed one. Two cases are
reported as unverified rather than failed, because failing on them would train
everyone to ignore the guard:

  * the served page differs and the newest commit touching docs/index.html on
    main is not in this checkout - Pages is deploying, or is ahead of us;
  * the fetch itself failed - no network is not a mismatched page.

Anything else that differs is a failure: the served page is behind this checkout.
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


def main() -> int:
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
    try:
        deployed = newest_page_commit()
    except Exception as exc:
        print("unverified: the served page differs and the deployment could not be asked which commit "
              "it was built from (%s)" % type(exc).__name__)
        return 3
    here = head()
    if deployed:
        # What does the deployed commit's copy of the file say? If the served page
        # matches that, the deployment is current with what is committed, and the
        # difference is in this working tree - which is a real failure, not a race.
        blob = subprocess.run(["git", "-C", ROOT, "show", "%s:docs/index.html" % deployed],
                              capture_output=True, text=True)
        if blob.returncode == 0 and normalise(blob.stdout) == served:
            print("FAIL the served page is the copy at %s but this checkout's docs/index.html differs, "
                  "so the page has changes that are not deployed" % deployed[:7])
            return 1
        print("unverified: GitHub Pages last deployed %s for docs/index.html and this checkout is %s, "
              "so the served page is not this checkout's page yet" % (deployed[:7], here[:7]))
        return 3
    print("FAIL the served page differs from docs/index.html at %s, so the deployment is behind this "
          "checkout" % here[:7])
    return 1


if __name__ == "__main__":
    sys.exit(main())
