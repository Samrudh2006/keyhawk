#!/usr/bin/env python3
"""Which ways of "removing" a secret actually remove it.

Five scenarios, each a fresh repository holding one credential, each followed by a
different removal - or, for the first, by no removal at all, so the "present" verdict
is demonstrated rather than asserted. The report is taken before the removal, so `keyhawk prove` is
answering the question an incident responder actually has: I deleted it, is it
gone?

    python3 bench/run_removal.py --out bench/results/removal.json

The credential is assembled from parts so this script is not itself a credential
shaped literal, and every scenario is built in a temporary directory, so nothing
here depends on a repository that exists anywhere else.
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
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from keyhawk import prove as prove_mod
from keyhawk.engine import dedupe, scan_tree, sort_findings

AWS_ID = "AKIA" + "QYLPMN5HHHFPZAM2"
AWS_SECRET = ("wJalrXUtnFEMI/K7MDENG/bPxRfiCY" + "9Q4aTz8kLm")[:40]


def git(repo: str, *args: str) -> None:
    proc = subprocess.run(["git", "-C", repo] + list(args),
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if proc.returncode != 0:
        raise RuntimeError("git %s failed: %s" % (" ".join(args),
                                                  proc.stderr.decode("utf-8", "replace").strip()))


def make_repo(path: str) -> None:
    os.makedirs(path, exist_ok=True)
    git(path, "init", "-q")
    git(path, "config", "user.email", "bench@example.invalid")
    git(path, "config", "user.name", "bench")
    with open(os.path.join(path, "app.py"), "w", encoding="utf-8") as fh:
        fh.write("print('hello')\n")
    git(path, "add", ".")
    git(path, "commit", "-qm", "app")


def add_secret(path: str) -> None:
    with open(os.path.join(path, ".env"), "w", encoding="utf-8") as fh:
        fh.write("AWS_ACCESS_KEY_ID=%s\nAWS_SECRET_ACCESS_KEY=%s\n" % (AWS_ID, AWS_SECRET))
    git(path, "add", ".env")
    git(path, "commit", "-qm", "config")


def report_for(path: str) -> dict:
    findings, coverage = scan_tree(path)
    findings = sort_findings(dedupe(findings))
    return {"findings": [f.to_dict(False) for f in findings], "coverage": coverage.to_dict()}


def remove_nothing(path: str) -> None:
    """The control: nothing was done, so the credential is still in HEAD.

    Without this row the table shows three of the four verdicts the tool
    reports, and a reader has to take "present" on trust.
    """
    return None


def remove_by_commit(path: str) -> None:
    os.unlink(os.path.join(path, ".env"))
    git(path, "add", "-A")
    git(path, "commit", "-qm", "remove the config")


def remove_by_amend(path: str) -> None:
    """The commit that added the file is rewritten so it never mentions it."""
    git(path, "rm", "-q", ".env")
    git(path, "commit", "-q", "--amend", "--no-edit", "--allow-empty")


def remove_by_reset(path: str) -> None:
    git(path, "reset", "-q", "--hard", "HEAD~1")


def remove_by_gc(path: str) -> None:
    remove_by_amend(path)
    git(path, "reflog", "expire", "--expire=now", "--all")
    git(path, "gc", "-q", "--prune=now")


SCENARIOS = [
    ("still-in-head", "nothing: the file is still in HEAD", remove_nothing, "present"),
    ("delete-and-commit", "delete the file and commit the deletion", remove_by_commit, "in history"),
    ("amend-the-commit", "amend the commit that added it", remove_by_amend, "dangling"),
    ("reset-the-branch", "reset the branch past it", remove_by_reset, "dangling"),
    ("amend-then-gc", "amend, expire the reflog and prune", remove_by_gc, "gone"),
]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    results = []
    with tempfile.TemporaryDirectory() as tmp:
        for name, how, remove, expected in SCENARIOS:
            repo = os.path.join(tmp, name)
            make_repo(repo)
            add_secret(repo)
            report = report_for(repo)
            remove(repo)
            outcome = prove_mod.prove(repo, report)
            # File rules (a .env is a finding by its name) have no value to look
            # for, so they are not credentials this measurement can prove.
            credential = [r for r in outcome["results"] if r["rule_id"] != "env-file"]
            verdicts = sorted({r["verdict"] for r in credential})
            results.append({
                "scenario": name,
                "removal": how,
                "expected": expected,
                "verdicts": verdicts,
                "credentials_checked": len(credential),
                "gone": sum(1 for r in credential if r["verdict"] == "gone"),
                "matches_expectation": verdicts == [expected],
                "summary": prove_mod.summary_line(outcome),
            })
            print("%-20s %-38s -> %s%s" % (name, how, ", ".join(verdicts),
                                           "" if verdicts == [expected] else "  MISMATCH (expected %s)" % expected))

    payload = {"tool": "keyhawk", "measurement": "removal", "scenarios": results,
               "all_match": all(r["matches_expectation"] for r in results)}
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    atomic_io.write_text(args.out, json.dumps(payload, indent=2, sort_keys=True) + "\n")
    print("%d of %d scenarios behaved as expected" %
          (sum(1 for r in results if r["matches_expectation"]), len(results)))
    return 0 if payload["all_match"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
