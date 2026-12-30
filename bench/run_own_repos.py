#!/usr/bin/env python3
"""What the newest rules find in the user's own repositories, as a reproducible report.

A rule calibrated on ten public repositories is not calibrated on the code the user actually
writes. This walks his repositories with the same walker and the same rules, records what the
named rules report, and states its own limits: dependency trees are skipped by name, and a
repository is sampled at --max-files-per-repo with `truncated: true` recorded when the cap bites.

    python3 bench/run_own_repos.py --trees /path/to/repos --out bench/results/own-repos.json

No secret value is written to the result: path, line, rule id and confidence only, because the
report is committed.
"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))

import atomic_io  # noqa: E402  - the writer that cannot leave a partial file

import argparse
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "scripts"))
import stamp  # noqa: E402

from keyhawk.engine import decode_text, scan_text, walk_files  # noqa: E402

DEFAULT_SKIP = ("node_modules", "vendor", ".venv", "venv", "dist", "build", "site-packages",
                ".next", "coverage")


def scan_repo(root: str, rules: set, skip_dirs: set, max_files: int, budget_s: float) -> dict:
    started = time.time()
    findings, files, skipped = [], 0, 0
    truncated = False
    for rel, full, reason in walk_files(root, None, 2_000_000):
        if any(part in skip_dirs for part in rel.split(os.sep)):
            skipped += 1
            continue
        if files >= max_files or time.time() - started > budget_s:
            truncated = True
            break
        if reason is not None:
            continue
        try:
            with open(full, "rb") as fh:
                chunk = fh.read()
        except OSError:
            continue
        text, _encoding = decode_text(chunk)
        if not text:
            continue
        files += 1
        for finding in scan_text(text, path=rel):
            if rules and finding.rule_id not in rules:
                continue
            findings.append({"path": rel, "line": finding.line, "rule": finding.rule_id,
                             "confidence": round(finding.confidence, 2)})
    return {"files": files, "skipped_dependency_files": skipped, "truncated": truncated,
            "commit": _head(root), "findings": findings}


def _head(root: str):
    """The commit the tree is at, so a figure can be attributed to a HEAD and re-measured.

    Without it the report said how many files and findings each repository had and never
    which version of the repository it read, so the next run could not be compared to this one.
    """
    try:
        out = subprocess.run(["git", "-C", root, "rev-parse", "HEAD"],
                             capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout.strip() or None


def _write(out: str, repos: dict, rules: set, args, final: bool) -> None:
    by_rule = {}
    for repo in repos.values():
        for finding in repo["findings"]:
            by_rule[finding["rule"]] = by_rule.get(finding["rule"], 0) + 1
    _stamp = stamp.measurement_time()  # the probe ran now; that is the fact it records
    payload = {
        "tool": "keyhawk",
        "measurement": "own-repositories",
        "complete": final,
        "measured_at": _stamp["time"], "measured_at_from": _stamp["from"],
        "rules": sorted(rules) or ["every rule"],
        "limits": {
            "max_files_per_repo": args.max_files_per_repo,
            "budget_seconds_per_repo": args.budget_seconds_per_repo,
            "skipped_directories": sorted(d.strip() for d in args.skip_dirs.split(",") if d.strip()),
            "note": "A repository is sampled when the cap or the budget bites; truncated says so. "
                    "Dependency trees are skipped by name, so a finding inside one is not counted.",
        },
        "repos": repos,
        "totals": {
            "repos": len(repos),
            "files": sum(r["files"] for r in repos.values()),
            "findings": sum(len(r["findings"]) for r in repos.values()),
            "truncated_repos": sorted(n for n, r in repos.items() if r["truncated"]),
            "by_rule": by_rule,
        },
    }
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    atomic_io.write_text(out, json.dumps(payload, indent=2, sort_keys=True) + "\n")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--trees", required=True, help="directory holding one checkout per repository")
    ap.add_argument("--out", required=True)
    ap.add_argument("--rules", default="", help="comma-separated rule ids; empty means every rule")
    ap.add_argument("--max-files-per-repo", type=int, default=300)
    ap.add_argument("--budget-seconds-per-repo", type=float, default=40.0)
    ap.add_argument("--skip-dirs", default=",".join(DEFAULT_SKIP))
    ap.add_argument("--resume", action="store_true",
                    help="keep repositories already measured in --out and continue from there")
    args = ap.parse_args()

    rules = {r.strip() for r in args.rules.split(",") if r.strip()}
    skip_dirs = {d.strip() for d in args.skip_dirs.split(",") if d.strip()}
    repos = {}
    if args.resume and os.path.exists(args.out):
        repos = json.load(open(args.out, encoding="utf-8")).get("repos", {})
        print("resuming with %d repositories already measured" % len(repos), flush=True)
    for name in sorted(os.listdir(args.trees)):
        path = os.path.join(args.trees, name)
        if not os.path.isdir(path) or name in repos:
            continue
        repos[name] = scan_repo(path, rules, skip_dirs, args.max_files_per_repo,
                                args.budget_seconds_per_repo)
        print("%-24s %5d files  %2d findings%s" % (name, repos[name]["files"],
                                                   len(repos[name]["findings"]),
                                                   "  (sampled)" if repos[name]["truncated"] else ""),
              flush=True)
        _write(args.out, repos, rules, args, final=False)

    _write(args.out, repos, rules, args, final=True)
    payload = json.load(open(args.out, encoding="utf-8"))
    print(json.dumps(payload["totals"]["by_rule"]), payload["totals"]["findings"], "findings")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
