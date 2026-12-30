#!/usr/bin/env python3
"""The page's findings table is generated from the committed run, row for row.

The table is the page's central evidence: every finding, the file and line it sits on,
and the hand judgement behind it. It was hand-written, so it drifted twice without a
guard noticing - the tiangolo/fastapi group said "2 findings" while the run had three
(the telemetry test was missing entirely) and the django group said "3 findings" over
two rows, after the false-positive row was deleted and the count was not. Eighteen
findings were claimed above a table of seventeen, and every number in it was still a
number some committed file produced, so the figure guard had nothing to say.

So the rows are written by this script from bench/results/public.json and
bench/labels.json, and --check fails when the page disagrees with the run.

    python3 scripts/render_findings_table.py            # write the table into the page
    python3 scripts/render_findings_table.py --check    # fail if it is not the run
    python3 scripts/render_findings_table.py --check --page /tmp/old-index.html
"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import atomic_io  # noqa: E402  - the writer that cannot leave a partial file

import argparse
import importlib.util
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGE = os.path.join(ROOT, "docs", "index.html")
RESULTS = os.path.join(ROOT, "bench", "results", "public.json")
LABELS = os.path.join(ROOT, "bench", "labels.json")
RUNNER = os.path.join(ROOT, "bench", "run_public.py")

BEGIN = "<!-- findings-table:begin -->"
END = "<!-- findings-table:end -->"


def label_key(repo: str, path: str) -> str:
    """The join bench/run_public.py uses, imported rather than re-typed."""
    spec = importlib.util.spec_from_file_location("run_public", RUNNER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.label_key(repo, path)


def short_commit(commit: str) -> str:
    """Twelve characters, unless they are all digits: a figure guard reads digits as figures."""
    for length in range(12, len(commit) + 1):
        short = commit[:length]
        if any(c in "abcdef" for c in short):
            return short
    return commit


def table(run: dict, labels: dict) -> str:
    groups = []
    for repo in run["repos"]:
        findings = repo.get("findings") or []
        if not findings:
            continue
        real = sum(1 for f in findings if f.get("judged") == "known-real")
        groups.append((real, len(findings), repo["repo"], repo, findings))
    groups.sort(key=lambda g: (-g[0], -g[1], g[2]))

    rows = ['<div class="invscroll" style="overflow-x:auto"><table class="bench inv"><thead>'
            '<tr><th>file</th><th>line</th><th>severity</th><th>judged</th></tr></thead><tbody>']
    for _real, _count, _name, repo, findings in groups:
        rows.append('<tr class="grp"><th colspan="4"><b>%s</b> <span class="mono">%s</span> &middot; '
                    '%s files &middot; %d finding%s</th></tr>'
                    % (repo["repo"], short_commit(repo["commit"]), f"{repo['files']:,}",
                       len(findings), "" if len(findings) == 1 else "s"))
        for finding in findings:
            line = finding.get("line")
            shown = str(line) if line else "&ndash;"
            label = labels.get(label_key(repo["repo"], finding["path"]), {})
            verdict = label.get("short") or finding.get("judged", "")
            rows.append('<tr><td class="fp">%s</td><td class="ln">%s</td><td><span class="sev">%s</span>'
                        '</td><td class="jd"><b>%s</b></td></tr>'
                        % (finding["path"], shown, finding.get("severity", ""), verdict))
    rows.append("</tbody></table></div>")
    return "\n".join(rows)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--page", default=PAGE)
    ap.add_argument("--results", default=RESULTS)
    ap.add_argument("--labels", default=LABELS)
    args = ap.parse_args(argv)

    run = json.load(open(args.results, encoding="utf-8"))
    labels = json.load(open(args.labels, encoding="utf-8")).get("labels", {})
    want = table(run, labels)
    page = open(args.page, encoding="utf-8").read()
    findings = sum(len(r.get("findings") or []) for r in run["repos"])

    if BEGIN not in page or END not in page:
        print("FAIL %s has no findings-table markers, so the table is unchecked" % args.page)
        return 1
    have = page.split(BEGIN, 1)[1].split(END, 1)[0].strip()

    if args.check:
        if have != want.strip():
            have_rows = have.count('<tr><td class="fp">')
            want_rows = want.count('<tr><td class="fp">')
            print("FAIL the page's findings table is not the run: %d row%s on the page, %d finding%s in "
                  "the run" % (have_rows, "" if have_rows == 1 else "s", want_rows,
                               "" if want_rows == 1 else "s"))
            for line in want.strip().split("\n"):
                if line not in have:
                    print("FAIL missing from the page: " + line[:160])
                    break
            for line in have.split("\n"):
                if line.strip() and line not in want:
                    print("FAIL on the page and not in the run: " + line[:160])
                    break
            return 1
        print("the findings table is the run: %d findings in %d repositories, every row a committed finding"
              % (findings, sum(1 for r in run["repos"] if r.get("findings"))))
        return 0

    page = page.split(BEGIN, 1)[0] + BEGIN + "\n" + want + "\n" + END + page.split(END, 1)[1]
    atomic_io.write_text(args.page, page)
    print("wrote the findings table: %d findings in %d repositories"
          % (findings, sum(1 for r in run["repos"] if r.get("findings"))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
