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
RESULTS = os.path.join(ROOT, "bench", "results", "public.json")
LABELS = os.path.join(ROOT, "bench", "labels.json")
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

    run = json.load(open(args.results, encoding="utf-8"))
    labels = json.load(open(args.labels, encoding="utf-8"))
    rp = runner()

    findings = [(repo["repo"], f) for repo in run["repos"] for f in repo["findings"]]
    keys = {rp.label_key(repo, f["path"]): (repo, f) for repo, f in findings}
    judged_labels = labels.get("labels", {})
    failures: list[str] = []

    # A label for a finding this run does not report.
    for key in judged_labels:
        if key not in keys:
            failures.append("bench/labels.json judges %r, which this run does not report: a label for a "
                            "finding that left the run is a claim about a run that no longer exists" % key)

    # A finding this run reports with no judgement behind it.
    for key, (repo, f) in keys.items():
        if key not in judged_labels:
            failures.append("the run reports %s:%s and bench/labels.json has no judgement for it "
                            "(expected key %r)" % (f["path"], f.get("line"), key))

    # The committed verdicts have to be the label file's verdicts, through the runner's own join.
    reproduced = 0
    for repo in run["repos"]:
        applied = copy.deepcopy(repo["findings"])
        rp.apply_labels(applied, judged_labels, labels.get("unlabelled_reason", ""), repo["repo"])
        for got, committed in zip(applied, repo["findings"]):
            if (got["judged"], got["judged_reason"]) != (committed["judged"], committed["judged_reason"]):
                failures.append("%s:%s is committed as %r and bench/labels.json says %r, so the run "
                                "cannot be reproduced from the judgements"
                                % (got["path"], got.get("line"), committed["judged"], got["judged"]))
            else:
                reproduced += 1

    tally: dict[str, int] = {}
    for _repo, f in findings:
        tally[f.get("judged")] = tally.get(f.get("judged"), 0) + 1

    for failure in failures:
        print("FAIL " + failure)
    if failures:
        print("%d of %d findings disagree with the judgements" % (len(failures), len(findings)))
        return 1
    print("bench/labels.json and the committed run are the same set: %d judgements cover %d findings "
          "(%s), and %d committed verdicts are reproduced from the label file"
          % (len(judged_labels), len(findings),
             ", ".join("%d %s" % (n, name) for name, n in sorted(tally.items())), reproduced))
    return 0


if __name__ == "__main__":
    sys.exit(main())
