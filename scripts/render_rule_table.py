#!/usr/bin/env python3
"""The page's per-rule account is generated from the committed run, rule by rule.

The page promised, in the README, that each rule carried its own published error rate. It
could not: the run recorded a null on every finding's rule field, because the harness read the
report's `rule` and `id` and the report calls it `rule_id`. That is fixed and the corpus was
re-run, so the run now says which rule produced each finding, and this writes the table that
makes the promise true - for the rules that fired, with the number of rules that did not fire
stated plainly instead of a rate invented for them.

    python3 scripts/render_rule_table.py            # write the table into the page
    python3 scripts/render_rule_table.py --check    # fail if the page is not the run
"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import atomic_io  # noqa: E402  - the writer that cannot leave a partial file

import argparse
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGE = os.path.join(ROOT, "docs", "index.html")
RESULTS = os.path.join(ROOT, "bench", "results", "public.json")

BEGIN = "<!-- rule-table:begin -->"
END = "<!-- rule-table:end -->"

ORDER = ["known-real", "not-a-secret", "false-positive"]


def table(run: dict) -> str:
    sys.path.insert(0, ROOT)
    from keyhawk.rules import RULES

    rows: dict = {}
    for repo in run["repos"]:
        for finding in repo["findings"]:
            rule = finding.get("rule")
            if not rule:
                raise SystemExit("a finding carries no rule id, so no per-rule account can be written "
                                 "from this run: %s:%s" % (finding["path"], finding.get("line")))
            row = rows.setdefault(rule, {"known-real": 0, "not-a-secret": 0, "false-positive": 0,
                                         "findings": 0, "name": finding.get("rule_name") or rule})
            row["findings"] += 1
            row[finding.get("judged")] = row.get(finding.get("judged"), 0) + 1

    ordered = sorted(rows.items(), key=lambda item: (-item[1]["known-real"], -item[1]["findings"], item[0]))
    fired = len(ordered)
    total_rules = len(RULES)

    out = ['<div class="invscroll" style="overflow-x:auto"><table class="bench inv"><thead>'
           '<tr><th>rule</th><th>findings</th><th>real</th><th>not a secret</th><th>false positive</th>'
           '</tr></thead><tbody>']
    for rule, row in ordered:
        out.append('<tr><td class="fp">%s</td><td class="ln">%d</td><td class="ln">%d</td>'
                   '<td class="ln">%d</td><td class="ln">%d</td></tr>'
                   % (rule, row["findings"], row["known-real"], row["not-a-secret"],
                      row["false-positive"]))
    out.append("</tbody></table></div>")
    out.append('<p class="note">%d of the %d rules fired on this corpus and the other %d did not, so this '
               'table states a rate only where there is a finding to rate. A rule that never fired on ten '
               'repositories has no error rate here - not a perfect one.</p>' % (fired, total_rules,
                                                                                 total_rules - fired))
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--page", default=PAGE)
    ap.add_argument("--results", default=RESULTS)
    args = ap.parse_args(argv)

    run = json.load(open(args.results, encoding="utf-8"))
    want = table(run)
    page = open(args.page, encoding="utf-8").read()
    if BEGIN not in page or END not in page:
        print("FAIL %s has no rule-table markers, so the per-rule account is unchecked" % args.page)
        return 1
    have = page.split(BEGIN, 1)[1].split(END, 1)[0].strip()

    if args.check:
        if have != want.strip():
            print("FAIL the page's per-rule table is not the committed run")
            for line in want.strip().split("\n"):
                if line not in have:
                    print("FAIL missing from the page: " + line[:160])
                    break
            for line in have.split("\n"):
                if line.strip() and line not in want:
                    print("FAIL on the page and not in the run: " + line[:160])
                    break
            return 1
        rules = {f.get("rule") for r in run["repos"] for f in r["findings"]}
        print("the per-rule table is the run: %d rules fired, %d findings, every row a committed rule"
              % (len(rules), sum(len(r["findings"]) for r in run["repos"])))
        return 0

    page = page.split(BEGIN, 1)[0] + BEGIN + "\n" + want + "\n" + END + page.split(END, 1)[1]
    atomic_io.write_text(args.page, page)
    print("wrote the per-rule table: %d rules fired" % len({f.get("rule") for r in run["repos"]
                                                            for f in r["findings"]}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
