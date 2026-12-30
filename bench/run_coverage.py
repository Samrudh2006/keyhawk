#!/usr/bin/env python3
"""What keyhawk reads, and what it cannot, over a set of real trees.

A scan that reports "no findings" over files it never opened is telling a
comforting story. This walks the same files the scanner walks, using the same
skip rules and the same decoder, and records per repository how many files were
considered, how many were read, how many were skipped and why, and how many bytes
were actually inspected.

    python3 bench/run_coverage.py --trees /path/to/parent-of-repos --out bench/results/coverage.json

The trees must be git checkouts; the commit each one is at is recorded, so a
reader can clone the same repository and repeat the measurement.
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

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from keyhawk.engine import Coverage, decode_text, walk_files


def commit_of(repo: str) -> str:
    try:
        out = subprocess.run(["git", "-C", repo, "rev-parse", "HEAD"],
                             capture_output=True, text=True, timeout=20)
        return out.stdout.strip()[:12] if out.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError):
        return ""


def measure(repo: str, max_bytes: int = 2_000_000) -> Coverage:
    coverage = Coverage()
    for rel, full, reason in walk_files(repo, None, max_bytes):
        coverage.consider()
        try:
            size = os.path.getsize(full)
        except OSError:
            size = 0
        if reason is not None:
            coverage.skip(reason, size)
            continue
        try:
            with open(full, "rb") as fh:
                chunk = fh.read(max_bytes)
        except OSError:
            coverage.skip("unreadable", size)
            continue
        text, encoding = decode_text(chunk)
        if text is None:
            coverage.skip(encoding, size)
            continue
        coverage.keep(len(text.encode("utf-8", "replace")), encoding)
    return coverage


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--trees", required=True, help="directory holding one git checkout per repository")
    ap.add_argument("--out", required=True)
    ap.add_argument("--skip", default="", help="comma-separated repository names to leave out")
    args = ap.parse_args()

    skip = {n.strip() for n in args.skip.split(",") if n.strip()}
    repos = []
    for name in sorted(os.listdir(args.trees)):
        if name in skip:
            continue
        path = os.path.join(args.trees, name)
        if not os.path.isdir(os.path.join(path, ".git")):
            continue
        coverage = measure(path)
        repos.append({"repo": name, "commit": commit_of(path), "coverage": coverage.to_dict()})

    totals = {
        "files": sum(r["coverage"]["files"] for r in repos),
        "read": sum(r["coverage"]["read"] for r in repos),
        "skipped": {},
        "bytes_read": sum(r["coverage"]["bytes_read"] for r in repos),
        "bytes_skipped": sum(r["coverage"]["bytes_skipped"] for r in repos),
    }
    for r in repos:
        for reason, count in r["coverage"]["skipped"].items():
            totals["skipped"][reason] = totals["skipped"].get(reason, 0) + count
    totals["skipped_total"] = sum(totals["skipped"].values())
    totals["percent_read"] = round(100.0 * totals["read"] / totals["files"], 1) if totals["files"] else 0.0
    totals["encodings"] = {}
    for r in repos:
        for enc, count in r["coverage"]["encodings"].items():
            totals["encodings"][enc] = totals["encodings"].get(enc, 0) + count

    payload = {"tool": "keyhawk", "measurement": "coverage", "repos": repos, "totals": totals}
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    atomic_io.write_text(args.out, json.dumps(payload, indent=2, sort_keys=True) + "\n")
    print("%d repositories: %d files considered, %d read (%.1f%%), %d skipped, %d bytes inspected"
          % (len(repos), totals["files"], totals["read"], totals["percent_read"],
             totals["skipped_total"], totals["bytes_read"]))
    for reason, count in sorted(totals["skipped"].items(), key=lambda kv: -kv[1]):
        print("  %5d %s" % (count, reason))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
