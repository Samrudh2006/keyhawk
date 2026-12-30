#!/usr/bin/env python3
"""Reproduce the six-repository comparison on public application code.

Six public repositories at their default-branch HEAD, cloned shallow, scanned by
each tool in its default configuration. Every finding is recorded as file:line so
a reader can re-run this and compare, and each repository's commit is recorded
because HEAD moves.

    python3 bench/run_public.py --out bench/results/public.json

Labels (which finding is a real secret and which is noise) are hand judgements and
are kept in bench/labels.json, separate from what the run measured.
"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import atomic_io  # noqa: E402  - the writer that cannot leave a partial file

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile

REPOS = ["pallets/flask", "psf/requests", "expressjs/express", "axios/axios",
         "tiangolo/fastapi", "django/django",
         # added 2026-12-28: four more maintained public repositories, chosen for being
         # widely used application code rather than for what the scanner found in them
         "encode/httpx", "pallets/click", "psf/black", "encode/starlette"]


def sh(cmd, cwd=None, timeout=1800):
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout)


HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def keyhawk_findings(corpus: str) -> list:
    """Scan one corpus with keyhawk, from this repository's own tree.

    A scan that could not run must not look like a scan that found nothing, so a
    failure raises instead of returning an empty list.
    """
    env = dict(os.environ, PYTHONPATH=HERE)
    out = subprocess.run([sys.executable, "-m", "keyhawk", "scan", corpus, "--format", "json",
                          "--severity", "low", "--fail-on", "never"],
                         cwd=HERE, capture_output=True, text=True, timeout=1800, env=env)
    if out.returncode != 0 or not out.stdout.strip():
        raise SystemExit(f"keyhawk scan failed on {corpus}: {out.stderr.strip()[-500:]}")
    data = json.loads(out.stdout)
    # The report calls it rule_id. Reading "rule" and "id" instead recorded a null on every
    # finding, which is why the committed run could not support a per-rule error rate at all.
    return [{"path": f.get("path"), "line": f.get("line"),
             "rule": f.get("rule_id") or f.get("rule") or f.get("id"),
             "rule_name": f.get("rule_name"),
             "severity": f.get("severity"), "confidence": f.get("confidence")} for f in data.get("findings", [])]


def label_key(repo: str, path: str) -> str:
    """The key a finding is judged under: its repository, then its path.

    The repository has to be in the key. Matching on the path alone let a judgement
    written for one repository reach any other repository that happened to report the
    same internal path - `tests/fixtures/.netrc` is a name ten projects could share -
    and nothing would say so, because both sides look right on their own.
    """
    return repo.replace("/", "__") + "/" + path


def apply_labels(findings: list, labels: dict, unlabelled_reason: str, repo: str) -> None:
    """Record the hand judgement with its reason, so a page reads it instead of guessing."""
    for f in findings:
        hit = labels.get(label_key(repo, f["path"]))
        if hit:
            f["judged"], f["judged_reason"] = hit["label"], hit["reason"]
        else:
            f["judged"], f["judged_reason"] = "unlabelled", unlabelled_reason


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--repos", default=",".join(REPOS))
    ap.add_argument("--keep", action="store_true", help="keep the clones for inspection")
    args = ap.parse_args()

    labels = json.load(open(os.path.join(HERE, "bench", "labels.json")))
    root = tempfile.mkdtemp(prefix="keyhawk-public-")
    sys.path.insert(0, os.path.join(HERE, "scripts"))
    import stamp
    # The run's own inputs, not the clock: the label file is what every match is scored against,
    # and SOURCE_DATE_EPOCH pins it when a reproducible build asks. scripts/stamp.py says why.
    _stamp = stamp.measurement_time()  # the probe ran now; that is the fact it records
    result = {"measured_at": _stamp["time"], "measured_at_from": _stamp["from"],
              "cloned_at_head": True, "repos": [], "tools": ["keyhawk"],
              "rule_note": "keyhawk's JSON report carries no rule id, so .rule is null on every finding",
              "labels_source": "bench/labels.json"}
    try:
        for name in args.repos.split(","):
            name = name.strip()
            if not name:
                continue
            dest = os.path.join(root, name.replace("/", "__"))
            clone = sh(["git", "clone", "--depth", "1", f"https://github.com/{name}.git", dest])
            if clone.returncode != 0:
                result["repos"].append({"repo": name, "error": clone.stderr.strip()[-300:]})
                continue
            commit = sh(["git", "rev-parse", "HEAD"], cwd=dest).stdout.strip()
            # Count with the scanner's own walker, so the "files" figure here is the same
            # number bench/run_coverage.py reports for the same tree. An os.walk with a
            # substring filter on ".git" silently dropped every .github directory and kept
            # files the scanner never opens, and the page then carried two different counts.
            sys.path.insert(0, HERE)
            from keyhawk.engine import walk_files
            files = [rel for rel, _full, _reason in walk_files(dest, None, 2_000_000)]
            findings = keyhawk_findings(dest)
            apply_labels(findings, labels.get("labels", {}), labels.get("unlabelled_reason", ""), name)
            result["repos"].append({
                "repo": name, "commit": commit, "files": len(files),
                "findings": findings, "finding_count": len(findings),
            })
            print(f"{name} @ {commit[:9]}: {len(files)} files, {len(findings)} findings", flush=True)
    finally:
        if args.keep:
            print(f"clones kept at {root}")
        else:
            shutil.rmtree(root, ignore_errors=True)

    result["totals"] = {
        "repos": len([r for r in result["repos"] if "error" not in r]),
        "files": sum(r.get("files", 0) for r in result["repos"]),
        "findings": sum(r.get("finding_count", 0) for r in result["repos"]),
    }
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    atomic_io.write_text(args.out, json.dumps(result, indent=2, sort_keys=True) + "\n")
    print(json.dumps(result["totals"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
