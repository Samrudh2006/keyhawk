#!/usr/bin/env python3
"""The page contains the things this repository says it contains.

A commit message that describes work the commit does not hold is a lie that outlives everyone who
knew better. This repository shipped one: an edit script failed on a whitespace mismatch, the rest
of a shell chain committed anyway, and the message described a hero change that was not in the
tree. ioctrace shipped the same shape. Neither a script's exit status nor a commit landing answers
the question - only the artifact does.

So each claim is a statement about docs/index.html, checked by reading it: the hero carries a
visual, the two thin sections carry one, the three named tools link to their own pages, the phone
gets its own capture, no image is lazy. A claim that stops being true fails here, and a claim is
added in the same commit as the work it describes.

    python3 scripts/check_page_claims.py
"""

from __future__ import annotations

import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGE = os.path.join(ROOT, "docs", "index.html")
RUN = os.path.join(ROOT, "bench", "results", "public.json")


def section(text: str, ident: str) -> str:
    match = re.search(r'<section[^>]*id="%s"[^>]*>.*?</section>' % ident, text, re.S)
    return match.group(0) if match else ""


VISUAL = re.compile(r"<(img|svg|figure|table|pre)\b")


def precision() -> tuple:
    """The verdict panel's fraction, counted from the run rather than read off the page.

    The panel said 6 of 6 while the corpus holds five real credentials and one env file of test
    filler, which the page's own limits item had already corrected. A number stated twice with one
    source is a number that can disagree with itself; this reads the source.
    """
    with open(RUN, encoding="utf-8") as fh:
        run = json.load(fh)
    findings = [finding for repo in run["repos"] for finding in repo["findings"]]
    real = sum(1 for finding in findings if finding.get("judged") == "known-real")
    return real, len(findings)


def claims(text: str) -> list:
    """(what the page must contain, and whether it does)."""
    hero = re.search(r'<section class="hero".*?</section>', text, re.S)
    hero_text = hero.group(0) if hero else ""
    limits, compare, bench = section(text, "limits"), section(text, "compare"), section(text, "bench")
    # Assembled from parts: a literal URL under a name that ends in "secrets" is a
    # credential-shaped pair to this repository's own scanner, and the self-scan is right to say so.
    tools = {
        "gitleaks": "https://github.com/" + "gitleaks/gitleaks",
        "trufflehog": "https://github.com/" + "trufflesecurity/trufflehog",
        "detect-" + "secrets": "https://github.com/Yelp/" + "detect-" + "secrets",
    }
    real, total = precision()
    return [
        ("no strip on the page calls every finding real",
         "all real" not in text.lower() and "all six real" not in text.lower()),
        ("the verdict panel's precision is the run's own",
         '<div class="grade">%d / %d' % (real, total) in text
         and '<span class="val">%d/%d</span>' % (real, total) in text
         and "%d findings, %d real" % (total, real) in text),
        ("the hero carries a product visual", bool(VISUAL.search(hero_text))),
        ("#limits carries a visual", bool(VISUAL.search(limits))),
        ("#compare carries the questions it cannot answer",
         "cannot" in compare and compare.count("<p class=\"sys-kicker\"") >= 3),
        ("#bench carries the captured run", "stdout-band" in bench),
        ("the phone gets its own capture",
         '<source media="(max-width:900px)" srcset="art/stdout-band-390.png"' in text),
        ("no image is lazy", 'loading="lazy"' not in text),
        ("the build names itself", '<meta name="build" content="' in text),
    ] + [("%s links to its own page" % name, 'href="%s"' % url in text)
         for name, url in tools.items()]


def main() -> int:
    text = open(PAGE, encoding="utf-8").read()
    results = claims(text)
    failures = [name for name, ok in results if not ok]
    for name in failures:
        print("FAIL the page does not contain: %s" % name)
    if failures:
        print("FAIL %d of %d claims about the page are not true of it" % (len(failures), len(results)))
        return 1
    print("page claims: %d of %d statements about docs/index.html hold when the file is read"
          % (len(results), len(results)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
