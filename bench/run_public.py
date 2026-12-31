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
    ap.add_argument("--trees", help="a directory of prepared trees, one per repository, named "
                                    "owner__repo, each carrying a .keyhawk-sha marker naming the "
                                    "commit it was cut from")
    ap.add_argument("--labels", default=os.path.join(HERE, "bench", "labels.json"),
                    help="the judgement file for THIS corpus; one label file per corpus, because a "
                         "label belongs to a run and a merged file makes every figure compute over "
                         "both")
    ap.add_argument("--recorded", help="a results file to read each repository's recorded commit "
                                       "from, so a re-run scans the commit the page cites rather "
                                       "than today's default-branch HEAD")
    args = ap.parse_args()

    labels = json.load(open(args.labels, encoding="utf-8"))
    recorded = {}
    if args.recorded:
        with open(args.recorded, encoding="utf-8") as handle:
            recorded_run = json.load(handle)
        for entry in recorded_run.get("repos", []):
            if entry.get("commit"):
                recorded[entry["repo"]] = entry["commit"]
    root = tempfile.mkdtemp(prefix="keyhawk-public-")
    sys.path.insert(0, os.path.join(HERE, "scripts"))
    import stamp
    # The run's own inputs, not the clock: the label file is what every match is scored against,
    # and SOURCE_DATE_EPOCH pins it when a reproducible build asks. scripts/stamp.py says why.
    _stamp = stamp.measurement_time()  # the probe ran now; that is the fact it records
    result = {"measured_at": _stamp["time"], "measured_at_from": _stamp["from"],
              "cloned_at_head": not args.trees, "repos": [], "tools": ["keyhawk"],
              "rule_note": "keyhawk's JSON report carries a rule id on every finding, so .rule is "
                           "that id; the 2026-12-27 file beside this one recorded null on every "
                           "finding because the reader looked for a key the report never had",
              "labels_source": os.path.relpath(args.labels, HERE).replace(os.sep, "/")}
    try:
        for name in args.repos.split(","):
            name = name.strip()
            if not name:
                continue
            dest = os.path.join(root, name.replace("/", "__"))
            source = "git clone --depth 1 at the default-branch HEAD"
            if args.trees:
                # A re-run has to scan the commit the page cites, and the default branch has moved
                # since the first run. Cloning --depth 1 gives today's HEAD, which would change
                # the file count for a reason that has nothing to do with the scanner. So the
                # trees are prepared at the recorded commits and this checks the marker against
                # the record rather than trusting the directory name.
                dest = os.path.join(args.trees, name.replace("/", "__"))
                # The marker sits beside the tree, not inside it: a file inside is a file the
                # walker counts, and the first attempt at this re-run reported 12,635 files
                # against the recorded 12,625 because ten marker files were being scanned.
                marker = dest.rstrip("/\\") + ".sha"
                want = recorded.get(name)
                if not os.path.isdir(dest) or not os.path.exists(marker):
                    result["repos"].append({"repo": name, "error": "no prepared tree at %s" % dest})
                    continue
                with open(marker, encoding="utf-8") as handle:
                    got = handle.read().strip()
                if want and got != want:
                    result["repos"].append({"repo": name,
                                            "error": "tree is %s, the record says %s" % (got, want)})
                    continue
                commit = got
                source = "codeload tarball at the recorded commit"
            else:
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
                "repo": name, "commit": commit, "files": len(files), "tree_source": source,
                "commit_matches_record": (recorded.get(name) in (None, commit)),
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
