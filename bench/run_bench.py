#!/usr/bin/env python3
"""Benchmark keyhawk against other open-source secret scanners.

Corpus: a subset of CredData (Samsung Research), rebuilt from the upstream
repository URLs at the pinned commits, with CredData's own line-level labels
(T = looks like a real credential, F = looks like a false positive,
X = test/example/placeholder).

Every tool scans the same directory tree once, in its default configuration,
and its output is normalised to (file, line) pairs. A tool is credited with a
label when it reports a finding on that exact file and line.

Usage:
    python3 bench/run_bench.py --corpus /workspace/keyhawk-bench/corpus/creddata \
        --index /workspace/keyhawk-bench/corpus/creddata_index.json \
        --bin /workspace/keyhawk-bench/bin --out bench/results
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from collections import defaultdict
from typing import Dict, List, Set, Tuple

Hit = Tuple[str, int]


def run(cmd: List[str], cwd: str = ".", timeout: int = 1800) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout)


# --- tool adapters ---------------------------------------------------------

def hits_keyhawk(corpus: str, bin_dir: str) -> Set[Hit]:
    # No --min-confidence here. It used to pass 0.4, which suppressed six of
    # keyhawk's eleven findings on the public corpus (flask 0 instead of 1,
    # requests 0 instead of 7, axios 1 instead of 3) while every other tool ran
    # at its own default. A comparison in which one side is throttled is not a
    # comparison, and bench/run_public.py never passed the flag either.
    out = run([sys.executable, "-m", "keyhawk", "scan", corpus, "--format", "json",
               "--severity", "low", "--fail-on", "never"],
              cwd=os.path.join(os.path.dirname(__file__), ".."))
    data = json.loads(out.stdout)
    return {(f["path"], int(f["line"])) for f in data["findings"] if f["line"]}


def hits_gitleaks(corpus: str, bin_dir: str) -> Set[Hit]:
    with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as fh:
        report = fh.name
    run([os.path.join(bin_dir, "gitleaks"), "dir", corpus, "--no-banner", "--exit-code", "0",
         "--report-format", "json", "--report-path", report, "--max-target-megabytes", "5"])
    hits: Set[Hit] = set()
    try:
        with open(report) as fh:
            data = json.load(fh) or []
    except (OSError, json.JSONDecodeError):
        data = []
    for item in data:
        path = os.path.relpath(item.get("File", ""), corpus)
        hits.add((path.replace("\\", "/"), int(item.get("StartLine") or 0)))
    return hits


def hits_trufflehog(corpus: str, bin_dir: str) -> Set[Hit]:
    out = run([os.path.join(bin_dir, "trufflehog"), "filesystem", corpus, "--json",
               "--no-update", "--no-verification", "--concurrency", "8"])
    hits: Set[Hit] = set()
    for line in out.stdout.splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            continue
        meta = (item.get("SourceMetadata") or {}).get("Data", {}).get("Filesystem", {})
        path = meta.get("file") or ""
        lineno = int(meta.get("line") or 0)
        if path:
            hits.add((os.path.relpath(path, corpus).replace("\\", "/"), lineno))
    return hits


def hits_detect_secrets(corpus: str, bin_dir: str) -> Set[Hit]:
    exe = os.path.expanduser("~/.local/bin/detect-secrets")
    if not os.path.exists(exe):
        exe = "detect-secrets"
    out = run([exe, "scan", "--all-files", "--no-verify", corpus])
    try:
        data = json.loads(out.stdout or "{}")
    except json.JSONDecodeError:
        return set()
    hits: Set[Hit] = set()
    for path, items in (data.get("results") or {}).items():
        rel = os.path.relpath(path, corpus).replace("\\", "/")
        for item in items:
            hits.add((rel, int(item.get("line_number") or 0)))
    return hits


def hits_noseyparker(corpus: str, bin_dir: str) -> Set[Hit]:
    datastore = tempfile.mkdtemp(prefix="np-")
    run([os.path.join(bin_dir, "noseyparker"), "scan", "--datastore", datastore, corpus],
        timeout=3600)
    out = run([os.path.join(bin_dir, "noseyparker"), "report", "--datastore", datastore,
               "--format", "json"], timeout=1800)
    hits: Set[Hit] = set()
    for line in out.stdout.splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            continue
        for finding in item.get("findings", []):
            for loc in finding.get("location", {}).get("source_span", {}).get("start", {}).get("line", []) or []:
                pass
            start = finding.get("location", {}).get("source_span", {}).get("start", {})
            path = finding.get("location", {}).get("path", "")
            lineno = start.get("line")
            if path and lineno:
                hits.add((path.replace("\\", "/"), int(lineno)))
    return hits


ADAPTERS = {
    "keyhawk": hits_keyhawk,
    "gitleaks": hits_gitleaks,
    "trufflehog": hits_trufflehog,
    "detect-secrets": hits_detect_secrets,
    "noseyparker": hits_noseyparker,
}


# --- scoring ---------------------------------------------------------------

def score(hits: Set[Hit], truth: Dict[Hit, str]) -> Dict:
    tp = sum(1 for h in hits if truth.get(h) == "T")
    fp = sum(1 for h in hits if truth.get(h) == "F")
    unknown = sum(1 for h in hits if h not in truth)
    total_t = sum(1 for v in truth.values() if v == "T")
    total_f = sum(1 for v in truth.values() if v == "F")
    return {
        "true_labels": total_t,
        "false_labels": total_f,
        "found_true": tp,
        "found_false": fp,
        "unlabelled_hits": unknown,
        "recall": round(tp / total_t, 4) if total_t else 0.0,
        "labelled_precision": round(tp / (tp + fp), 4) if (tp + fp) else 0.0,
        "total_hits": len(hits),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--corpus", required=True)
    ap.add_argument("--index", required=True)
    ap.add_argument("--bin", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--tools", default="keyhawk,gitleaks,trufflehog,detect-secrets,noseyparker")
    args = ap.parse_args()

    index = json.load(open(args.index))
    truth: Dict[Hit, str] = {}
    for repo in index:
        for label in repo["labels"]:
            key = (f"{repo['repo_id']}/{label['path']}", int(label["line"]))
            # A line can carry several labels; a real secret wins over a fake one.
            if truth.get(key) != "T":
                truth[key] = label["gt"]

    os.makedirs(args.out, exist_ok=True)
    results = {}
    for tool in args.tools.split(","):
        tool = tool.strip()
        if tool not in ADAPTERS:
            continue
        started = time.time()
        try:
            hits = ADAPTERS[tool](args.corpus, args.bin)
        except Exception as exc:  # a tool that cannot run is a result too
            results[tool] = {"error": f"{type(exc).__name__}: {exc}"}
            print(f"{tool}: ERROR {exc}", file=sys.stderr)
            continue
        elapsed = time.time() - started
        scored = score(hits, truth)
        scored["seconds"] = round(elapsed, 1)
        results[tool] = scored
        print(f"{tool}: recall {scored['recall']:.3f} precision {scored['labelled_precision']:.3f} "
              f"hits {scored['total_hits']} in {scored['seconds']}s", flush=True)
        json.dump(sorted(list(hits))[:5000], open(os.path.join(args.out, f"hits-{tool}.json"), "w"))

    json.dump(results, open(os.path.join(args.out, "results.json"), "w"), indent=2)
    print(json.dumps(results, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
