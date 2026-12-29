#!/usr/bin/env python3
"""Every mechanism the page names must have something that demonstrates it.

The page said "Entropy pass: a high-entropy string is reported even when no rule matches it" for a
year of commits and no rule did that. Every guard here checks numbers, files and verdicts; none
checked the sentences that describe what the tool does, so a claim about a detector that did not exist
sat on the page the whole time.

Each mechanism now has to be demonstrated one of two ways, and the choice is written down:

* a canary - a committed file whose finding (or absence of one) is checked on every pass by
  scripts/check_canary.py, which names the rule beside its verdict;
* a proof - a committed file that implements the mechanism, plus the guard or test that exercises it.

A mechanism with neither fails, and so does a canary that check_canary.py does not run or a proof file
that does not exist. Adding a mechanism to the page without saying how it is demonstrated is the
change this guard exists to stop.

    python3 scripts/check_mechanisms.py
    python3 scripts/check_mechanisms.py --page /tmp/page.html   # prove it fails
"""

from __future__ import annotations

import argparse
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# heading on the page -> how it is demonstrated
DEMONSTRATIONS = {
    "Entropy floor": {
        "canary": "canary/low_entropy.txt",
        "why": "a low-entropy value after a credential name does not report, which is the floor at work",
    },
    "History walk": {
        "proof": "keyhawk/sources.py",
        "checked_by": "tests/test_prove.py",
        "why": "the history walker is exercised by the prove tests, which read commits",
    },
    "Hand-judged hits": {
        "proof": "bench/labels.json",
        "checked_by": "scripts/check_labels_match_findings.py",
        "why": "the labels and the run must be the same set, in both directions",
    },
    "Same corpus, three tools": {
        "proof": "bench/results/comparison-2026-12-28.json",
        "checked_by": "scripts/render_comparison_table.py",
        "why": "the comparison table is generated from the committed result file",
    },
    "Rule count, and the gap": {
        "proof": "keyhawk/rules.py",
        "checked_by": "scripts/check_page.py",
        "why": "the rule count on the page is read from the package, not typed",
    },
    "Verification is opt-in, and it is a canary": {
        "canary": "canary/plain.py",
        "why": "a finding is reported unverified; the canary proves detection still happens at all",
    },
    "No recall on the ten public repositories": {
        "proof": "bench/results/secret-corpus.json",
        "checked_by": "bench/run_secret_corpus.py",
        "why": "recall is measured on the secret-known corpus, whose entries each name a source",
    },
}


def mechanisms(page: str) -> list:
    block = re.search(r'<ol class="mech">(.*?)</ol>', page, re.S)
    if not block:
        return []
    return re.findall(r'<h3>(.*?)</h3>', block.group(1))


def canary_files() -> set:
    """The files scripts/check_canary.py actually runs, read from that script's own table."""
    path = os.path.join(ROOT, "scripts", "check_canary.py")
    body = open(path, encoding="utf-8").read()
    return set(re.findall(r'\("(canary/[^"]+)"', body))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--page", default=os.path.join(ROOT, "docs", "index.html"))
    args = ap.parse_args(argv)
    page = open(args.page, encoding="utf-8").read()

    named = mechanisms(page)
    problems = []
    if not named:
        problems.append("no mechanisms found on the page: the parser or the page changed")
    registered = canary_files()
    for heading in named:
        shown = re.sub(r"<[^>]+>", "", heading).strip()
        demo = DEMONSTRATIONS.get(shown)
        if not demo:
            problems.append("%r is on the page with no demonstration: add it to DEMONSTRATIONS with "
                            "a canary or a proof" % shown)
            continue
        if "canary" in demo:
            if not os.path.exists(os.path.join(ROOT, demo["canary"])):
                problems.append("%r names canary %s, which does not exist" % (shown, demo["canary"]))
            elif demo["canary"] not in registered:
                problems.append("%r names canary %s, which check_canary.py does not run"
                                % (shown, demo["canary"]))
        else:
            for key in ("proof", "checked_by"):
                if not os.path.exists(os.path.join(ROOT, demo[key])):
                    problems.append("%r names %s %s, which does not exist" % (shown, key, demo[key]))
        if not demo.get("why"):
            problems.append("%r has no reason written down" % shown)

    if problems:
        for problem in problems:
            print("mechanisms: " + problem, file=sys.stderr)
        return 1
    print("mechanisms: %d named on the page, each demonstrated by a canary or a proof" % len(named))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
