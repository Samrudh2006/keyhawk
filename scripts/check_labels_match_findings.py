#!/usr/bin/env python3
"""The judgements and the findings have to be the same set, not two lists that look alike.

`bench/labels.json` is hand-written and `bench/results/public.json` is machine-written.
They drifted on 2026-12-28 in a way nothing caught: a rule stopped reporting
`django/db/models/base.py`, the finding left the run, and its label stayed - so the
label file described a false positive the run no longer had, the page carried both
"no false positive" and "one is a false positive on a variable name" in different
paragraphs, and the hero image still counted 16 findings.

A label that matches nothing is a claim about a run that no longer exists. A finding
with no label is a claim the page makes and cannot support: it says every finding
carries a verdict and the reason it got one. So both directions are checked, and the
committed `judged` fields are re-derived from the label file through the same join the
runner uses, so a run and its judgements cannot disagree again.

    python3 scripts/check_labels_match_findings.py
    python3 scripts/check_labels_match_findings.py --labels /tmp/old-labels.json   # prove it fails
"""

from __future__ import annotations

import argparse
import copy
import importlib.util
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# The runs whose findings are current, so a label belongs to one of them rather than to a single
# file. Two corpora are measured now - ten repositories at recorded commits and six more at their
# commits on 2026-12-31 - and a label has to cover a finding in whichever run reports it, while a
# label no current run reports is still a claim about a run that no longer exists.
# Each run with the label file that judges it. One label file per corpus: merging them made the
# figure generators compute the ten-repository rows over sixteen repositories and publish
# "8 of 6", a precision no corpus can have.
RUNS = [
    (os.path.join(ROOT, "bench", "results", "public.json"),
     os.path.join(ROOT, "bench", "labels.json")),
    (os.path.join(ROOT, "bench", "results", "public-2026-12-31.json"),
     os.path.join(ROOT, "bench", "labels.json")),
    (os.path.join(ROOT, "bench", "results", "public-2026-12-31-narrowed.json"),
     os.path.join(ROOT, "bench", "labels.json")),
    (os.path.join(ROOT, "bench", "results", "public-larger-2026-12-31.json"),
     os.path.join(ROOT, "bench", "labels-larger-2026-12-31.json")),
    (os.path.join(ROOT, "bench", "results", "public-larger-2026-12-31-narrowed.json"),
     os.path.join(ROOT, "bench", "labels-larger-2026-12-31.json")),
]
RESULTS = RUNS[0][0]
LABELS = RUNS[0][1]
RUNNER = os.path.join(ROOT, "bench", "run_public.py")


def runner():
    """The label join the run itself uses, so a check cannot agree with a different one."""
    spec = importlib.util.spec_from_file_location("run_public", RUNNER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--labels", default=LABELS)
    ap.add_argument("--results", default=RESULTS)
    args = ap.parse_args(argv)

    if args.results == RESULTS:
        pairs = [(where, labels_path) for where, labels_path in RUNS if os.path.exists(where)]
    else:
        pairs = [(args.results, args.labels)]
    rp = runner()

    failures: list[str] = []
    reproduced = 0
    findings = []
    every_key: set = set()
    for where, labels_path in pairs:
        run = json.load(open(where, encoding="utf-8"))
        labels = json.load(open(labels_path, encoding="utf-8"))
        judged_labels = labels.get("labels", {})
        names = os.path.basename(where)
        keys = {rp.label_key(repo["repo"], f["path"]): (repo["repo"], f)
                for repo in run["repos"] for f in repo["findings"]}
        every_key |= set(keys)
        findings.extend([(repo["repo"], f, names) for repo in run["repos"] for f in repo["findings"]])
        # A finding this run reports with no judgement behind it.
        for key, (_repo, f) in keys.items():
            if key not in judged_labels:
                failures.append("%s reports %s:%s and bench/labels.json has no judgement for it "
                                "(expected key %r)" % (names, f["path"], f.get("line"), key))
        # The committed verdicts have to be the label file's verdicts, through the runner's join.
        for repo in run["repos"]:
            applied = copy.deepcopy(repo["findings"])
            rp.apply_labels(applied, judged_labels, labels.get("unlabelled_reason", ""), repo["repo"])
            for got, committed in zip(applied, repo["findings"]):
                if (got["judged"], got["judged_reason"]) != (committed["judged"], committed["judged_reason"]):
                    failures.append("%s:%s in %s is committed as %r and bench/labels.json says %r, so "
                                    "the run cannot be reproduced from the judgements"
                                    % (got["path"], got.get("line"), names, committed["judged"], got["judged"]))
                else:
                    reproduced += 1

    # A label for a finding no current run reports.
    for labels_path in {p for _w, p in pairs}:
        for key in json.load(open(labels_path, encoding="utf-8")).get("labels", {}):
            if key not in every_key:
                failures.append("bench/labels.json judges %r, which no current run reports: a label "
                                "for a finding that left the run is a claim about a run that no "
                                "longer exists" % key)

    tally: dict[str, int] = {}
    for _repo, f, _names in findings:
        tally[f.get("judged")] = tally.get(f.get("judged"), 0) + 1

    for failure in failures:
        print("FAIL " + failure)
    if failures:
        print("%d of %d findings disagree with the judgements" % (len(failures), len(findings)))
        return 1
    print("bench/labels.json and the committed runs are the same set: %d judgements cover %d findings "
          "(%s), and %d committed verdicts are reproduced from the label files"
          % (len(every_key), len(findings),
             ", ".join("%d %s" % (n, name) for name, n in sorted(tally.items())), reproduced))
    return 0


if __name__ == "__main__":
    sys.exit(main())
