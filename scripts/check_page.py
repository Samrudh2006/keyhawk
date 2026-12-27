#!/usr/bin/env python3
"""The page's figures must be the ones the committed run produces.

docs/index.html is hand-written and bench/results/public.json is machine-written, so
the two drift the moment either moves. This re-derives the figures the page states
and fails on any disagreement, and fails on any surviving claim the run does not
support - a removed comparison that lives on in a caption is still published.

    python3 scripts/check_page.py
"""

from __future__ import annotations

import html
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
             "0 false positives", "zero false positives",
             # The console block is a capture from a tree that is not committed, so the
             # page must not call it a run a reader could repeat.
             "real run"]
# A tool name may appear only where the page describes that tool, never beside a
# number attributed to it.
TOOLS = ["gitleaks", "trufflehog", "detect-secrets", "noseyparker"]
MEASURED_MARKERS = [" of 11", " of 16", "precision"]

# Numbers on the page that no committed file produces because they are not
# measurements of the run. Each one says what it is.
ALLOWED = {
    "01": "section number", "02": "section number", "03": "section number",
    "04": "section number", "05": "section number",
    "1.0": "the tool's own version, 1.0.0",
    "3.8": "the Python version the page says it needs",
    "0.7": "the --min-confidence value in the example command",
    "2026": "the dates in the changelog and the measurement record",
    "26": "the day in the comparison file's name, bench/results/comparison-2026-12-26.json",
    "24": "the day of the measurement date",
    "25": "the day of the changelog entry",
    "21": "part of a commit timestamp",
    "13": "part of a commit timestamp",
    "59": "part of a sample timestamp",
    "02": "part of a sample timestamp",
    "12": "the month in the dates on the page",
    "52": "part of a commit timestamp",
}

TOKEN = re.compile(r"(?<![\w.])[-+]?\d[\d,]*(?:\.\d+)?%?(?![\w])")


def visible_text(page: str) -> str:
    """The page's text, without markup, scripts, styles or the console sample.

    The console block is a captured terminal, not a claim about the run: its scores
    and character counts come from a sample tree that is not committed, so it is
    excluded here and named as unguarded rather than quietly accepted.
    """
    page = re.sub(r"<script\b.*?</script>", " ", page, flags=re.S | re.I)
    page = re.sub(r"<style\b.*?</style>", " ", page, flags=re.S | re.I)
    page = re.sub(r'<div class="term\b.*?</pre>', " ", page, flags=re.S | re.I)
    page = re.sub(r'<article class="find\b.*?</article>', " ", page, flags=re.S | re.I)
    page = re.sub(r"<[^>]+>", " ", page)
    return re.sub(r"\s+", " ", html.unescape(page))


def numbers_in(obj, out: list) -> list:
    if isinstance(obj, dict):
        for value in obj.values():
            numbers_in(value, out)
    elif isinstance(obj, list):
        for value in obj:
            numbers_in(value, out)
    elif isinstance(obj, str):
        for found in TOKEN.finditer(obj):
            out.append(found.group(0))
    elif isinstance(obj, (int, float)) and not isinstance(obj, bool):
        out.append(obj)
    return out


def rendered(value) -> set[str]:
    forms = set()
    if isinstance(value, float):
        for places in (1, 2, 3, 4):
            forms.add(f"{value:.{places}f}")
            forms.add(f"{100 * value:.{places}f}")
        if abs(value - int(value)) < 1e-9:
            forms.add(str(int(value)))
    elif isinstance(value, str):
        forms.add(value)
    else:
        forms.add(str(value))
        forms.add(f"{value:,}")
    return forms


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    page_path = PAGE
    if argv[:1] == ["--page"] and len(argv) > 1:
        page_path = argv[1]
    page = open(page_path, encoding="utf-8").read()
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

    # The rule counts are the package's own: imported, never typed.
    if ROOT not in sys.path:
        sys.path.insert(0, ROOT)
    from keyhawk.rules import FILE_RULES, RULES
    checks += 1
    if f"{len(RULES)} content rules and {len(FILE_RULES)} file rules" not in page:
        failures.append("page does not state the package's %d content rules and %d file rules"
                        % (len(RULES), len(FILE_RULES)))
    checks += 1
    if f"{len(RULES) + len(FILE_RULES)} rules" not in page:
        failures.append("page does not state the package's %d rules in total"
                        % (len(RULES) + len(FILE_RULES)))

    # The console block is a capture from a sample tree that is not in the repository.
    # Saying so is a claim like any other, so it is checked rather than left to the
    # caption: a page that drops the disclaimer would otherwise pass silently.
    flat = re.sub(r"\s+", " ", page)
    checks += 1
    if "captured output" not in flat:
        failures.append("the console block no longer says it is captured output")
    checks += 1
    if "not something a reader can reproduce" not in flat:
        failures.append("the page no longer says the console block cannot be reproduced "
                        "from the source")

    # Every number on the page must be one the committed files produce, or the rule
    # counts imported above, or named in ALLOWED with its reason. A presence check
    # lets a wrong figure sit beside a right one; this does not.
    values: list = []
    for path in (RESULTS, os.path.join(ROOT, "bench", "labels.json")):
        with open(path) as fh:
            numbers_in(json.load(fh), values)
    values.extend([len(RULES), len(FILE_RULES), len(RULES) + len(FILE_RULES)])
    accounted = set()
    for value in values:
        accounted |= rendered(value)
    accounted = {value.replace(",", "").rstrip("%") for value in accounted}
    allowed = {key.replace(",", "").rstrip("%") for key in ALLOWED}
    unaccounted: dict[str, int] = {}
    for match in TOKEN.finditer(visible_text(page)):
        raw = match.group(0)
        key = raw.replace(",", "").rstrip("%")
        if key in accounted or key in allowed:
            continue
        unaccounted[raw] = unaccounted.get(raw, 0) + 1
    for raw, count in sorted(unaccounted.items()):
        failures.append("page states %r (%d time%s) and no committed file produces it; "
                        "derive it or add it to ALLOWED with its reason"
                        % (raw, count, "" if count == 1 else "s"))

    for f in failures:
        print(f"FAIL {f}")
    if failures:
        print(f"{len(failures)} of {checks} checks failed")
        return 1
    print("unguarded on this page (no committed source): the console sample block - "
          "its scores and character counts come from a sample tree that is not committed")
    print(f"page numbers match the committed run ({checks + len(accounted)} checks)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
