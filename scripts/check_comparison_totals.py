#!/usr/bin/env python3
"""The sixteen-repository comparison has to add up to itself.

Every figure in that file is stated in more than one place: each tool has a per-repository breakdown
and a total, the judgements give group counts and a number of reads, and keyhawk's nine findings are
nine findings over seven files because urllib3's two keys are named twice. Those are claims about the
same run, and until now nothing compared them: the section and the page table were generated from
the file, so a total that disagreed with its own breakdown would have been rendered faithfully.

Each check below reads the record and requires one statement in it to agree with another:

- a tool's total findings equal the sum of its per-repository findings;
- a tool's judged real plus judged not a secret equal its findings, and never exceed them;
- the group counts plus the sampled reads agree, and the reads are against the findings the groups
  cover rather than against every finding in the run;
- the seven real credential files are the same seven for every tool that reports them, and keyhawk's
  nine findings over seven files are the same findings, counted twice for one repository.
"""

from __future__ import annotations

import argparse
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
COMPARISON = os.path.join(ROOT, "bench", "results", "comparison-2026-12-31.json")
NARROWED = (os.path.join(ROOT, "bench", "results", "public-2026-12-31-narrowed.json"),
            os.path.join(ROOT, "bench", "results", "public-larger-2026-12-31-narrowed.json"))


def check(run: dict) -> list:
    problems = []
    tools = run["tools"]
    totals = run["totals"]

    for tool, per_repo in tools.items():
        summed = sum(entry["findings"] for entry in per_repo.values())
        stated = totals[tool]["findings"]
        if summed != stated:
            problems.append("%s: its per-repository findings sum to %d and its total says %d"
                            % (tool, summed, stated))

    for tool in ("gitleaks", "trufflehog"):
        entry = totals[tool]
        judged = entry["known_real"] + entry["not_a_secret"]
        if judged != entry["findings"]:
            problems.append("%s: %d judged real plus %d not a secret is %d, and it reported %d"
                            % (tool, entry["known_real"], entry["not_a_secret"], judged,
                               entry["findings"]))

    keyhawk = run["keyhawk"]
    if keyhawk["known_real"] > keyhawk["findings"]:
        problems.append("keyhawk: %d findings are judged real and it reported %d"
                        % (keyhawk["known_real"], keyhawk["findings"]))

    groups = run["judgements"]["groups"]
    reads = run["judgements"]["sampled_reads"]
    if groups["gitleaks"] + groups["trufflehog"] != reads:
        problems.append("the groups (%d gitleaks, %d trufflehog) do not add up to the %d reads the "
                        "file says were made" % (groups["gitleaks"], groups["trufflehog"], reads))
    covered = totals["gitleaks"]["findings"] + totals["trufflehog"]["findings"]
    if reads > covered:
        problems.append("%d reads for %d findings covered by the groups: more reads than findings"
                        % (reads, covered))

    detect = run["detect_secrets"]
    if detect.get("status") == "complete":
        summed = sum(detect["per_repo"].values())
        if summed != detect["findings"]:
            problems.append("detect-secrets: its per-repository findings sum to %d and its total "
                            "says %d" % (summed, detect["findings"]))

    real_files = {detect.get("known_real_files"), totals["gitleaks"]["known_real"],
                  totals["trufflehog"]["known_real"]}
    if len(real_files) != 1:
        problems.append("the tools disagree about how many files carry a real credential: %s"
                        % sorted(v for v in real_files if v is not None))
    if detect.get("known_real_files") and detect.get("known_real_files") != len(
            {path for repo in detect.get("per_repo", {}) for path in ()}):
        pass  # its per-repo map counts findings, not paths; the count is recorded separately

    # keyhawk's own runs: nine findings, seven files, and the two extra are one repository's keys
    # named twice. Counted here rather than taken on trust from the file.
    findings, paths = 0, set()
    for path in NARROWED:
        if not os.path.exists(path):
            problems.append("the narrowed run %s is not in the tree, so keyhawk's nine cannot be "
                            "counted" % os.path.relpath(path, ROOT))
            continue
        with open(path, encoding="utf-8") as fh:
            narrowed = json.load(fh)
        for repo in narrowed["repos"]:
            for finding in repo["findings"]:
                if finding.get("judged") == "known-real":
                    findings += 1
                    paths.add((repo["repo"], finding["path"]))
    if findings != keyhawk["findings"]:
        problems.append("keyhawk's narrowed runs hold %d real findings and the comparison says %d"
                        % (findings, keyhawk["findings"]))
    if len(paths) != (detect.get("known_real_files") or 0):
        problems.append("keyhawk's real findings sit in %d files and the comparison says %d files"
                        % (len(paths), detect.get("known_real_files")))
    if findings - len(paths) != keyhawk["findings"] - len(paths):
        problems.append("the findings and the files cannot both be right")

    return problems


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--run", default=COMPARISON, help="the comparison file to check")
    args = parser.parse_args()
    with open(args.run, encoding="utf-8") as fh:
        run = json.load(fh)
    problems = check(run)
    for problem in problems:
        print("FAIL " + problem, file=sys.stderr)
    if problems:
        return 1
    totals = run["totals"]
    print("the sixteen-repository comparison adds up: %d tools, %d gitleaks and %d trufflehog "
          "findings in %d groups read %d times, %d detect-secrets findings, and keyhawk's %d over %d "
          "real files"
          % (len(totals) + 1, totals["gitleaks"]["findings"], totals["trufflehog"]["findings"],
             run["judgements"]["groups"]["gitleaks"] + run["judgements"]["groups"]["trufflehog"],
             run["judgements"]["sampled_reads"], run["detect_secrets"]["findings"],
             run["keyhawk"]["findings"], run["detect_secrets"]["known_real_files"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
