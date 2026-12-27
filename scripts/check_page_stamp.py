#!/usr/bin/env python3
"""The page and its script have to be the same build.

GitHub Pages serves both with `max-age=600` and no header control, so a reader
who comes back inside that window can pair today's script with yesterday's
markup. `docs/system.js` carries the build it was written for and the markup
carries the build it was written against; when they differ the page says it is
an older cached copy and offers a reload.

This guard keeps that contract from rotting: the two strings have to match, the
markup has to carry one, and the mismatch path has to still be in the script.
"""

from __future__ import annotations

import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "docs", "system.js")
PAGE = os.path.join(ROOT, "docs", "index.html")
CSS = os.path.join(ROOT, "docs", "system.css")

BUILD_RE = re.compile(r"var BUILD = '([0-9a-z.-]+)';")
STAMP_RE = re.compile(r'<html[^>]*\sdata-build="([0-9a-z.-]+)"')

# what the mismatch path must still do
REQUIRED = [
    "document.documentElement.getAttribute('data-build')",
    "older cached copy",
    "location.reload()",
]


def main() -> int:
    fails = []
    js = open(SCRIPT, encoding="utf-8").read()
    html = open(PAGE, encoding="utf-8").read()
    css = open(CSS, encoding="utf-8").read()

    m = BUILD_RE.search(js)
    if not m:
        fails.append("docs/system.js does not declare a build stamp")
        build = None
    else:
        build = m.group(1)

    s = STAMP_RE.search(html)
    if not s:
        fails.append("docs/index.html does not carry data-build on <html>")
    elif build and s.group(1) != build:
        fails.append("docs/index.html is stamped %r but docs/system.js is build %r"
                     % (s.group(1), build))

    for needle in REQUIRED:
        if needle not in js:
            fails.append("docs/system.js no longer handles the stale pair (%r missing)" % needle)

    if ".sys-stale" not in css:
        fails.append("docs/system.css has no .sys-stale rule, so the notice would be unstyled")

    if fails:
        for f in fails:
            print("FAIL " + f)
        return 1
    print("page and script are the same build (%s), and a mismatched pair still says so" % build)
    return 0


if __name__ == "__main__":
    sys.exit(main())
