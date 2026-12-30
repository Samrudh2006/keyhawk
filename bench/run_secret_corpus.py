#!/usr/bin/env python3
"""Measure keyhawk against the secret-known corpus, one recorded commit at a time.

The public corpus in `bench/run_public.py` is ordinary application code: a real credential is
rare in it, so it measures precision well and recall badly. This corpus is the other half. Each
entry is a repository that a source independent of keyhawk named as having carried a committed
credential, pinned to the commit that carries it, so the measurement can be repeated.

    python3 bench/run_secret_corpus.py --out bench/results/secret-corpus.json

A miss is a result. It is written to the result file as `hit: false` with the path the source
named, because a corpus entry that the tool cannot find is the reason the corpus exists.
"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))

import atomic_io  # noqa: E402  - the writer that cannot leave a partial file

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def sh(cmd, cwd=None, timeout=900):
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout)


def clone_at(repo: str, commit: str, dest: str) -> str:
    """A shallow clone at the recorded commit, or an error that names what failed."""
    out = sh(["git", "clone", "-q", "--depth", "1", "https://github.com/%s.git" % repo, dest])
    if out.returncode != 0:
        raise SystemExit("clone failed for %s: %s" % (repo, out.stderr.strip()[-300:]))
    head = sh(["git", "-C", dest, "rev-parse", "HEAD"]).stdout.strip()
    if not head.startswith(commit):
        # The default branch has moved past the recorded commit: fetch that commit by value.
        out = sh(["git", "-C", dest, "fetch", "-q", "--depth", "1", "origin", commit])
        if out.returncode != 0:
            raise SystemExit("cannot reach %s in %s: %s" % (commit, repo, out.stderr.strip()[-300:]))
        out = sh(["git", "-C", dest, "checkout", "-q", "FETCH_HEAD"])
        if out.returncode != 0:
            raise SystemExit("cannot check out %s in %s: %s" % (commit, repo, out.stderr.strip()[-300:]))
        head = sh(["git", "-C", dest, "rev-parse", "HEAD"]).stdout.strip()
    return head


def scan(tree: str) -> dict:
    env = dict(os.environ, PYTHONPATH=HERE)
    out = subprocess.run([sys.executable, "-m", "keyhawk", "scan", tree, "--format", "json",
                          "--severity", "low", "--fail-on", "never"],
                         cwd=HERE, capture_output=True, text=True, timeout=1800, env=env)
    if out.returncode != 0 or not out.stdout.strip():
        raise SystemExit("keyhawk scan failed on %s: %s" % (tree, out.stderr.strip()[-500:]))
    return json.loads(out.stdout)


def _write(out: str, results: list) -> dict:
    payload = {"tool": "keyhawk", "measurement": "secret-corpus", "entries": results,
               "totals": {"entries": len(results), "hit": sum(1 for r in results if r["hit"]),
                          "missed": sum(1 for r in results if not r["hit"])}}
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    atomic_io.write_text(out, json.dumps(payload, indent=2, sort_keys=True) + "\n")
    return payload


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", default=os.path.join(HERE, "bench", "secret-corpus.json"))
    ap.add_argument("--out", required=True)
    ap.add_argument("--resume", action="store_true",
                    help="keep entries already measured in --out and continue from there")
    args = ap.parse_args()

    manifest = json.load(open(args.manifest, encoding="utf-8"))
    root = tempfile.mkdtemp(prefix="keyhawk-secret-corpus-")
    results = []
    if args.resume and os.path.exists(args.out):
        done = json.load(open(args.out, encoding="utf-8")).get("entries", [])
        results = [r for r in done
                   if any(e["repo"] == r["repo"] and r["commit"].startswith(e["commit"][:9])
                          for e in manifest["entries"])]
        print("resuming with %d of %d entries measured" % (len(results), len(manifest["entries"])),
              flush=True)
    try:
        for entry in manifest["entries"]:
            if any(r["repo"] == entry["repo"] for r in results):
                continue
            dest = os.path.join(root, entry["repo"].replace("/", "__"))
            head = clone_at(entry["repo"], entry["commit"], dest)
            report = scan(dest)
            findings = report.get("findings", [])
            paths = {f.get("path") for f in findings}
            # The hit is the finding the source named, not just its file: a path alone would let a
            # different line in the same file count as the credential being found.
            hit = entry["expected_path"] in paths
            hit_finding = None
            if hit and entry.get("expected_line"):
                hit_finding = next((f for f in findings
                                    if f.get("path") == entry["expected_path"]
                                    and f.get("line") == entry["expected_line"]), None)
                hit = hit_finding is not None
                if not hit:
                    print("  note: %s has findings but none on line %s" %
                          (entry["expected_path"], entry["expected_line"]), flush=True)
            elif hit:
                hit_finding = next((f for f in findings if f.get("path") == entry["expected_path"]), None)
            coverage = report.get("coverage") or {}
            results.append({
                "repo": entry["repo"],
                "commit": head,
                "source": entry["source"],
                "expected_path": entry["expected_path"],
                "expected_line": entry.get("expected_line"),
                "hit": hit,
                # Which rule found the credential the source named, so recall can be read per
                # rule and not only as one number for the whole corpus.
                "hit_rule": (hit_finding or {}).get("rule_id"),
                "hit_rule_name": (hit_finding or {}).get("rule_name"),
                "findings": len(findings),
                "found_paths": sorted(paths),
                "files_considered": coverage.get("files"),
                "files_read": coverage.get("read"),
            })
            print("%-40s %s  findings=%d  hit=%s" % (entry["repo"], head[:9], len(findings), hit),
                  flush=True)
            _write(args.out, results)
    finally:
        shutil.rmtree(root, ignore_errors=True)

    payload = _write(args.out, results)
    print(json.dumps(payload["totals"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
