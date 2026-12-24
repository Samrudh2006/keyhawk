#!/usr/bin/env python3
"""The page's figures must be the ones the committed run produces.

docs/index.html is hand-written and bench/results/public.json is machine-written, so
the two drift the moment either moves. This re-derives the figures the page states
and fails on any disagreement, and fails on any surviving claim the run does not
support - a removed comparison that lives on in a caption is still published.

    python3 scripts/check_page.py
"""

from __future__ import annotations

import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGE = os.path.join(ROOT, "docs", "index.html")
RESULTS = os.path.join(ROOT, "bench", "results", "public.json")

# Claims the recorded run does not support, in every form they took on this page.
FORBIDDEN = ["8 of 8", "4 of 11", "15 of 16", "1,500-file", "eight findings on 1,500",
             "9 unlabelled", "nine are unlabelled", "8 known real", "8 of 17",
             "0 false positives", "zero false positives"]
# A tool name may appear only where the page describes that tool, never beside a
# number attributed to it.
TOOLS = ["gitleaks", "trufflehog", "detect-secrets", "noseyparker"]
MEASURED_MARKERS = [" of 11", " of 16", "precision"]


def main() -> int:
    page = open(PAGE, encoding="utf-8").read()
    data = json.load(open(RESULTS, encoding="utf-8"))
    failures: list[str] = []
    checks = 0

    totals = data["totals"]
    checks += 1
    if totals["findings"] != sum(r.get("finding_count", 0) for r in data["repos"]):
        failures.append("results file disagrees with itself about the finding count")
    checks += 1
    if "keyhawk" not in data["tools"]:
        failures.append("the run did not record which scanner produced it")

    for text, why in ((f"{totals['findings']} findings", "total findings"),
                      (f"{totals['files']:,} files", "files scanned")):
        checks += 1
        if text not in page:
            failures.append(f"page is missing {text!r} ({why})")

    # The total is made of a breakdown, and the page states it: the counts it prints
    # must be the counts the run file's judged field produces.
    from collections import Counter
    counts = Counter(f.get("judged") for r in data["repos"] for f in r["findings"])
    words = {1: "One", 6: "Six", 7: "Seven", 8: "Eight", 9: "Nine", 10: "Ten", 11: "Eleven"}
    breakdown = [
        (counts["known-real"], f"{counts['known-real']} are real", "real credentials"),
        (counts["not-a-secret"], f"{words.get(counts['not-a-secret'], counts['not-a-secret'])} are not secrets",
         "findings that are not secrets"),
        (counts["false-positive"], f"{words.get(counts['false-positive'], counts['false-positive'])} is a false positive",
         "false positives"),
    ]
    for count, phrase, what in breakdown:
        checks += 1
        if phrase not in page:
            failures.append(f"page does not state the run's {what} as {phrase!r}")
    checks += 1
    if sum(counts.values()) != totals["findings"]:
        failures.append("the judged labels do not account for every finding")

    for text in FORBIDDEN:
        checks += 1
        if text in page:
            failures.append(f"page still carries {text!r}, which the run does not support")

    # A tool name may sit near a number only when the page is describing that tool's
    # own behaviour, so look at a window rather than the whole line.
    for m in re.finditer("|".join(TOOLS), page):
        window = page[m.start():m.start() + 120]
        checks += 1
        if any(k in window for k in MEASURED_MARKERS):
            failures.append(f"page attributes a measurement to another tool: {window[:110]}")

    for f in failures:
        print(f"FAIL {f}")
    if failures:
        print(f"{len(failures)} of {checks} checks failed")
        return 1
    print(f"page numbers match the committed run ({checks} checks)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
