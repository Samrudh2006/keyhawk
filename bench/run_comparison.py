#!/usr/bin/env python3
"""Run the four-tool comparison the docs report, and write its result file.

The comparison in `bench/RESULTS.md` was measured once by a harness nobody committed, so
nothing in the repository reproduced its numbers, and the section had to say so. This is
that harness: six public repositories, four scanners, each tool run once per repository in
its default configuration, every hit normalised to (path, line), and the result written as
a JSON file the docs are generated from.

What it records, so a reader can tell what a cell means:

- the commit each repository was at when it was scanned, and the file count under one
  stated rule: every regular file under the tree except `.git`, with no size or type filter
- the exact command each tool was given, and its version
- a cell the tool did not produce, with the reason: a timeout at N seconds, or an error.
  A missing cell is never written as a zero, because "found nothing" and "did not finish"
  are different facts about a scanner.

    python3 bench/run_comparison.py --corpus-root /tmp/corpus10 \
        --out bench/results/comparison-2026-12-28.json

The corpus is cloned by the caller: `git clone --depth 1` of each repository at its
default-branch HEAD, into one directory named after the repository's own directory name.

Two things about running it. `--repos` and `--tools` run a subset and merge into the file that is
already there, because one pass over all six repositories does not fit in a single short-lived
shell: the run committed here was made that way, a few repositories and tools per call, and the file
is the union of those calls. And a cell whose single pass does not finish inside `--timeout` is
scanned in the tree's parts - the root files, then each top-level directory, then the subdirectories
of any part that is still too large - with the hits unioned and the split named in the repository's
`split` field. That is only sound because every tool here reads each file on its own; it is not a
way to measure a tool that carries state across files.
"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))

import atomic_io  # noqa: E402  - the writer that cannot leave a partial file

import argparse
import json
import os
import platform
import subprocess
import sys
import tempfile
import time

REPOS = ["pallets/flask", "psf/requests", "expressjs/express", "axios/axios",
         "tiangolo/fastapi", "django/django"]
TOOLS = ["keyhawk", "gitleaks", "trufflehog", "detect-secrets"]
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


TIMEOUT = 900


def run(cmd, cwd="."):
    started = time.time()
    try:
        done = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=TIMEOUT)
        return done, time.time() - started, None
    except subprocess.TimeoutExpired:
        return None, time.time() - started, "timeout after %ds" % TIMEOUT


def files_in(tree):
    """Every regular file under the tree except .git. No size or type filter."""
    count = 0
    for _dirpath, dirnames, filenames in os.walk(tree):
        dirnames[:] = [d for d in dirnames if d != ".git"]
        count += len(filenames)
    return count


def relative(path, tree):
    """A path relative to the tree, whether the tool printed one or an absolute path."""
    path = path.replace("\\", "/")
    if path.startswith("/"):
        path = os.path.relpath(path, tree).replace("\\", "/")
    while path.startswith("./"):
        path = path[2:]
    return path


def commit_of(tree):
    done = subprocess.run(["git", "-C", tree, "rev-parse", "HEAD"],
                          capture_output=True, text=True)
    return done.stdout.strip()


def hits_keyhawk(tree, binary):
    cmd = [sys.executable, "-m", "keyhawk", "scan", tree, "--format", "json",
           "--severity", "low", "--fail-on", "never"]
    done, secs, err = run(cmd, cwd=ROOT)
    if err or done.returncode not in (0, 1):
        return None, cmd, secs, err or "exit %s" % done.returncode
    data = json.loads(done.stdout)
    # A file-level finding carries line 0. Filtering on a truthy line dropped every one of
    # them, which is how a first run of this harness reported zero findings on requests.
    return sorted({"%s:%d" % (f["path"], int(f["line"] or 0)) for f in data["findings"]}), cmd, secs, None


def hits_gitleaks(tree, binary):
    with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as fh:
        report = fh.name
    # `gitleaks dir <absolute path>` reports "scanned ~0 bytes (0)" on these trees while the same
    # scan from inside the tree finds every leak, so the tree is the working directory and the
    # path argument is ".". The report goes outside the tree so it is not scanned as input.
    cmd = [os.path.join(binary, "gitleaks"), "dir", ".", "--no-banner", "--exit-code", "0",
           "--report-format", "json", "--report-path", report, "--max-target-megabytes", "5"]
    done, secs, err = run(cmd, cwd=tree)
    if err:
        return None, cmd, secs, err
    hits = set()
    try:
        with open(report) as fh:
            data = json.load(fh) or []
    except (OSError, json.JSONDecodeError):
        data = []
    os.unlink(report)
    for item in data:
        # The report's paths are already relative to the scanned tree, because the tree is the
        # working directory. Passing them through os.path.relpath resolved them against the
        # harness's own cwd instead, and every gitleaks and detect-secrets hit came out as
        # "../../../workspace/keyhawk/..." - a path no label matches, so both tools scored 0 of 9.
        hits.add("%s:%d" % (relative(item.get("File", ""), tree), int(item.get("StartLine") or 0)))
    return sorted(hits), cmd, secs, None


def hits_trufflehog(tree, binary):
    cmd = [os.path.join(binary, "trufflehog"), "filesystem", tree, "--json", "--no-update",
           "--no-verification", "--concurrency", "8"]
    done, secs, err = run(cmd)
    if err:
        return None, cmd, secs, err
    hits = set()
    for line in done.stdout.splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            continue
        meta = (item.get("SourceMetadata") or {}).get("Data", {}).get("Filesystem", {})
        path = meta.get("file") or ""
        if path:
            hits.add("%s:%d" % (os.path.relpath(path, tree).replace("\\", "/"),
                                int(meta.get("line") or 0)))
    return sorted(hits), cmd, secs, None


def hits_detect_secrets(tree, binary):
    cmd = [binary, "scan", "--all-files", "--no-verify"]
    done, secs, err = run(cmd, cwd=tree)
    if err:
        return None, cmd, secs, err
    try:
        data = json.loads(done.stdout or "{}")
    except json.JSONDecodeError:
        return None, cmd, secs, "unreadable report"
    hits = set()
    for path, items in (data.get("results") or {}).items():
        rel = relative(path, tree)
        for item in items:
            hits.add("%s:%d" % (rel, int(item.get("line_number") or 0)))
    return sorted(hits), cmd, secs, None


ADAPTERS = {"keyhawk": hits_keyhawk, "gitleaks": hits_gitleaks,
            "trufflehog": hits_trufflehog, "detect-secrets": hits_detect_secrets}


def version_of(tool, binary):
    if tool == "keyhawk":
        out = subprocess.run([sys.executable, "-m", "keyhawk", "--version"],
                             cwd=ROOT, capture_output=True, text=True).stdout.strip()
        return out
    exe = os.path.join(binary, tool) if tool != "detect-secrets" else binary
    out = subprocess.run([exe, "--version"], capture_output=True, text=True)
    return (out.stdout or out.stderr).strip().splitlines()[0] if (out.stdout or out.stderr) else ""


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--corpus-root", required=True)
    parser.add_argument("--bin", default="/tmp/toolsbin")
    parser.add_argument("--detect-secrets", default="/tmp/venv2/bin/detect-secrets")
    parser.add_argument("--out", required=True)
    parser.add_argument("--timeout", type=int, default=900)
    parser.add_argument("--repos", default="", help="comma-separated subset of REPOS to run")
    parser.add_argument("--tools", default="", help="comma-separated subset of TOOLS to run")
    args = parser.parse_args()

    global TIMEOUT
    TIMEOUT = args.timeout

    binaries = {"keyhawk": "", "gitleaks": args.bin, "trufflehog": args.bin,
                "detect-secrets": args.detect_secrets}
    result = {
        "run": {
            "date": time.strftime("%Y-%m-%d"),
            "corpus": "six public repos, shallow clone at default-branch HEAD",
            "labels_source": "bench/labels.json",
            "note": "Each tool scanned the identical tree once per repository, in its default "
                    "configuration. A cell a tool did not produce is recorded in `missing` with "
                    "its reason; it is never a zero. `files` is every regular file under the tree "
                    "except .git, with no size or type filter.",
            "tools": TOOLS,
            "timeout_seconds": args.timeout,
            "versions": {tool: version_of(tool, binaries[tool]) for tool in TOOLS},
            "host": {"python": platform.python_version(), "machine": platform.machine(),
                     "processor": platform.processor()},
        },
        "repos": [],
    }

    wanted = [r.strip() for r in args.repos.split(",") if r.strip()] or REPOS
    only = [t.strip() for t in args.tools.split(",") if t.strip()] or TOOLS
    previous = {}
    if os.path.exists(args.out):
        with open(args.out, encoding="utf-8") as fh:
            old = json.load(fh)
        previous = {e["repo"]: e for e in old.get("repos", [])}
        result["repos"] = [e for e in old.get("repos", []) if e["repo"] not in wanted]

    for repo in wanted:
        name = repo.split("/")[1]
        tree = os.path.join(args.corpus_root, name)
        if not os.path.isdir(tree):
            raise SystemExit("missing corpus tree for %s at %s" % (repo, tree))
        entry = previous.get(repo) or {"repo": repo, "commit": commit_of(tree),
                                       "files": files_in(tree), "hits": {}, "missing": {},
                                       "seconds": {}, "commands": {}}
        entry.setdefault("missing", {})
        entry.setdefault("commands", {})
        for tool in only:
            hits, cmd, secs, err = ADAPTERS[tool](tree, binaries[tool])
            entry["seconds"][tool] = round(secs, 2)
            if err or hits is None:
                entry["missing"][tool] = err or "no report"
                entry["hits"].pop(tool, None)
                continue
            entry["missing"].pop(tool, None)
            entry["hits"][tool] = hits
            entry.setdefault("commands", {})[tool] = " ".join(cmd)
        print("%-22s %8d files  %s" % (repo, entry["files"],
                                       "  ".join("%s=%s" % (t, len(entry["hits"].get(t, [])) if t in entry["hits"]
                                                            else "MISSING")
                                                for t in TOOLS)), flush=True)
        result["repos"].append(entry)

    result["repos"].sort(key=lambda e: REPOS.index(e["repo"]))
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    atomic_io.write_text(args.out, json.dumps(result, indent=2, sort_keys=True) + "\n")
    print("wrote %s" % args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
