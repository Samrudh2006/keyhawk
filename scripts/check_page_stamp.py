#!/usr/bin/env python3
"""The page and its script have to be the same build.

GitHub Pages serves both with `max-age=600` and no header control, so a reader
who comes back inside that window can pair today's script with yesterday's
markup. `docs/system.js` carries the build it was written for and the markup
carries the build it was written against; when they differ the page says it is
an older cached copy and offers a reload.

This guard keeps that contract from rotting: the two strings have to match, the
markup has to carry one, and the mismatch path has to still be in the script.

It also holds the other contract in this pair, the one that had no guard: the
safety net's delay is one number in one place, and the header does not restate
it. The net was written 450 ms in two places and "1.2 s" in a third, in the
header, and nothing measured the gap - so the page shipped with a stagger the
timer ended before the fold had cleared, while the file said otherwise. The
header now says what the timer does and `NET_MS` says how long it waits, and a
second copy of that number, or a timer that reveals the whole page instead of
what is on screen, fails here.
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

# the net's delay: declared once, used once, and not restated in the header
NET_RE = re.compile(r"var NET_MS = (\d+);")
DELAY_IN_PROSE = re.compile(r"\b\d+(?:\.\d+)?\s*(?:ms|s)\b")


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

    net = NET_RE.findall(js)
    if len(net) != 1:
        fails.append("docs/system.js declares the net delay %d times; it may only be declared once"
                     % len(net))
    elif js.count(net[0]) != 1:
        fails.append("the net delay %s appears %d times in docs/system.js; one number, one place"
                     % (net[0], js.count(net[0])))

    header = js.split("*/", 1)[0]
    said = DELAY_IN_PROSE.search(header)
    if said:
        fails.append("the header of docs/system.js states a delay (%r) that NET_MS owns; a figure "
                     "in a comment is a claim about the code, and this one was wrong by 750 ms"
                     % said.group(0))

    if js.count("setTimeout(net") != 1:
        fails.append("docs/system.js schedules the net %d times; the second one revealed the "
                     "whole page again and was the second place the delay lived"
                     % js.count("setTimeout(net"))
    if "setTimeout(net, NET_MS)" not in js:
        fails.append("docs/system.js does not schedule the net from NET_MS")
    if re.search(r"setTimeout\(\s*finishAll", js):
        fails.append("docs/system.js finishes the whole page on a timer, which ends every "
                     "stagger below the fold before the reader reaches it")

    if fails:
        for f in fails:
            print("FAIL " + f)
        return 1
    print("page and script are the same build (%s), the net is one number in one place, and a "
          "mismatched pair still says so" % build)
    return 0


if __name__ == "__main__":
    sys.exit(main())
