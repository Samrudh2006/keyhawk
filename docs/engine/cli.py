"""Command line interface.

One command runs everywhere Python 3.8+ runs: Windows cmd or PowerShell, any
Linux (including Kali), and Termux. No compiled dependency, no network call, no
config file required.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import tempfile
from typing import List, Optional

from . import __version__
from .engine import (
    Coverage,
    Finding,
    apply_baseline,
    dedupe,
    load_baseline,
    scan_path,
    scan_text,
    scan_tree,
    sort_findings,
)
from . import verify
from .report import summary, table, to_csv, to_json, to_markdown, to_sarif
from .rules import FILE_RULES, RULES, SEVERITY_ORDER
from .sources import clone_shallow, looks_like_git_url, scan_git_history


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="keyhawk",
        description="Find leaked credentials in a repository, a directory or a paste.",
        epilog="Exit status: 0 clean, 1 findings at or above the threshold, 2 error.",
    )
    p.add_argument("--version", action="version", version=f"keyhawk {__version__}")
    sub = p.add_subparsers(dest="command")

    scan = sub.add_parser("scan", help="scan a path, a git history or stdin")
    scan.add_argument("target", nargs="?", default=".", help="directory, file, git URL, or - for stdin")
    scan.add_argument("-f", "--format", default="table",
                      choices=["table", "json", "sarif", "markdown", "csv"], help="output format")
    scan.add_argument("-o", "--output", help="write the report to a file instead of stdout")
    scan.add_argument("--min-confidence", type=float, default=0.4,
                      help="drop findings below this confidence (0-1, default 0.4)")
    scan.add_argument("--severity", default="low", choices=["critical", "high", "medium", "low"],
                      help="only report findings at or above this severity")
    scan.add_argument("--git", action="store_true", help="scan the full git history, not just the working tree")
    scan.add_argument("--max-commits", type=int, default=None, help="limit git history depth")
    scan.add_argument("--baseline", help="JSON report from an earlier run; matching findings are suppressed")
    scan.add_argument("--exclude", action="append", default=[], metavar="GLOB",
                      help="skip paths matching this glob (repeatable)")
    scan.add_argument("--no-entropy", action="store_true", help="disable entropy thresholds")
    scan.add_argument("--verify-canary", default=None, metavar="URL",
                      help="verify only the canary value, against this endpoint you control")
    scan.add_argument("--canary-file", default=None, metavar="PATH",
                      help="file holding the canary value; nothing else is ever sent")
    scan.add_argument("--show-secrets", action="store_true",
                      help="print full values instead of redacting them")
    scan.add_argument("--max-file-size", type=int, default=2_000_000, help="skip files larger than this many bytes")
    scan.add_argument("--fail-on", default="high", choices=["critical", "high", "medium", "low", "never"],
                      help="exit 1 when a finding at or above this severity exists (default high)")
    scan.add_argument("--quiet", action="store_true", help="print only the summary line")

    prove = sub.add_parser("prove", help="check whether the credentials in an earlier report are gone")
    prove.add_argument("--repo", default=".", help="the repository to look in (default: .)")
    prove.add_argument("--report", required=True, help="a keyhawk JSON report from an earlier run")
    prove.add_argument("-f", "--format", default="table", choices=["table", "json"], help="output format")
    prove.add_argument("--min-confidence", type=float, default=0.4, help="how sure a match has to be")

    rules = sub.add_parser("rules", help="list the detection rules")
    rules.add_argument("--json", action="store_true", help="emit JSON")

    return p


def _filter_severity(findings: List[Finding], minimum: str) -> List[Finding]:
    floor = SEVERITY_ORDER[minimum]
    return [f for f in findings if SEVERITY_ORDER.get(f.severity, 0) >= floor]


def _run_scan(args: argparse.Namespace) -> int:
    target = args.target
    use_entropy = not args.no_entropy
    findings: List[Finding] = []
    coverage: Optional[Coverage] = None
    tmpdir: Optional[str] = None

    try:
        if target == "-":
            text = sys.stdin.read()
            findings = scan_text(text, path="<stdin>", min_confidence=args.min_confidence,
                                 use_entropy=use_entropy)
        elif looks_like_git_url(target):
            tmpdir = tempfile.mkdtemp(prefix="keyhawk-")
            dest = os.path.join(tmpdir, "repo")
            clone_shallow(target, dest)
            findings, coverage = scan_tree(dest, min_confidence=args.min_confidence,
                                           use_entropy=use_entropy, exclude=args.exclude,
                                           max_bytes=args.max_file_size)
            for f in findings:
                f.path = f.path.lstrip("./")
        elif not os.path.exists(target):
            print(f"keyhawk: no such path: {target}", file=sys.stderr)
            return 2
        elif args.git:
            if not os.path.isdir(os.path.join(target, ".git")):
                print(f"keyhawk: {target} is not a git repository", file=sys.stderr)
                return 2
            findings = scan_git_history(target, min_confidence=args.min_confidence,
                                        use_entropy=use_entropy, max_commits=args.max_commits)
        else:
            findings, coverage = scan_tree(target, min_confidence=args.min_confidence,
                                           use_entropy=use_entropy, exclude=args.exclude,
                                           max_bytes=args.max_file_size)
    finally:
        if tmpdir:
            shutil.rmtree(tmpdir, ignore_errors=True)

    findings = sort_findings(dedupe(findings))
    findings = _filter_severity(findings, args.severity)
    canary = None
    if args.canary_file:
        with open(args.canary_file, encoding="utf-8") as fh:
            canary = fh.read().strip()
    # every finding carries a verification state, so a report that never asked for
    # verification says so instead of leaving the field empty
    findings = verify.annotate(findings, args.verify_canary, canary)

    if args.baseline:
        try:
            findings = apply_baseline(findings, load_baseline(args.baseline))
        except (OSError, json.JSONDecodeError) as exc:
            print(f"keyhawk: could not read baseline: {exc}", file=sys.stderr)
            return 2

    if args.format == "table":
        body = "" if args.quiet else table(findings, args.show_secrets) + "\n\n"
        body += summary(findings)
        if coverage is not None:
            body += "\n" + coverage.line()
    elif args.format == "json":
        body = to_json(findings, args.show_secrets, coverage)
    elif args.format == "sarif":
        body = to_sarif(findings, coverage)
    elif args.format == "markdown":
        body = to_markdown(findings, coverage=coverage)
    else:
        body = to_csv(findings, args.show_secrets, coverage)

    if args.output:
        with open(args.output, "w", encoding="utf-8") as fh:
            fh.write(body + ("\n" if not body.endswith("\n") else ""))
        if args.format == "table":
            print(summary(findings))
            if coverage is not None:
                print(coverage.line())
            print(f"report written to {args.output}")
    else:
        print(body)

    if args.fail_on == "never" or not findings:
        return 0
    floor = SEVERITY_ORDER[args.fail_on]
    return 1 if any(SEVERITY_ORDER.get(f.severity, 0) >= floor for f in findings) else 0


def _run_prove(args: argparse.Namespace) -> int:
    from . import prove as prove_mod

    try:
        with open(args.report, encoding="utf-8") as fh:
            report = json.load(fh)
    except (OSError, json.JSONDecodeError) as exc:
        print("keyhawk: could not read the report: %s" % exc, file=sys.stderr)
        return 2
    if not prove_mod.is_git_repo(args.repo):
        print("keyhawk: %s is not a git repository, and what is gone from a working "
              "tree says nothing about what is gone from the history" % args.repo, file=sys.stderr)
        return 2
    try:
        result = prove_mod.prove(args.repo, report, args.min_confidence)
    except prove_mod.GitError as exc:
        print("keyhawk: %s" % exc, file=sys.stderr)
        return 2
    if args.format == "json":
        print(json.dumps(result, indent=2))
    else:
        print(prove_mod.table(result))
        print()
        print(prove_mod.summary_line(result))
        if result["summary"]["checked"] and result["summary"]["gone"] != result["summary"]["checked"]:
            print("A credential that is still recoverable is still leaked: deleting the file does not remove it "
                  "from the object database, and a baseline that suppresses it does not either.")
    return 0 if result["summary"]["gone"] == result["summary"]["checked"] else 1


def _run_rules(args: argparse.Namespace) -> int:
    if args.json:
        payload = [
            {
                "id": r.id,
                "name": r.name,
                "severity": r.severity,
                "base_confidence": r.base_confidence,
                "entropy_min": r.entropy_min,
                "note": r.note,
            }
            for r in RULES
        ] + [
            {
                "id": r.id,
                "name": r.name,
                "severity": r.severity,
                "base_confidence": r.base_confidence,
                "entropy_min": r.entropy_min,
                "note": r.note,
                "kind": "file",
            }
            for r in FILE_RULES
        ]
        print(json.dumps(payload, indent=2))
        return 0
    print(f"{len(RULES)} content rules, {len(FILE_RULES)} file rules\n")
    for r in RULES + FILE_RULES:
        print(f"{r.severity:<8} {r.id:<28} {r.name}")
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "scan":
        return _run_scan(args)
    if args.command == "prove":
        return _run_prove(args)
    if args.command == "rules":
        return _run_rules(args)
    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
