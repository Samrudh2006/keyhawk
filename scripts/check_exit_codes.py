#!/usr/bin/env python3
"""The exit code is the whole product when keyhawk gates a build.

A scanner that prints findings and exits zero is the failure that reports success: the pipeline goes
green, nobody reads the report, and the leak ships. So the codes are checked here, against trees
built for the purpose, not inferred from the source:

* a tree with a CRITICAL finding and --fail-on critical exits 1;
* a tree with a MEDIUM finding exits 1 at --fail-on medium and 0 at --fail-on high, because the
  threshold is the user's and a tool that failed every build over a medium finding would be
  turned off within a week;
* --fail-on never exits 0 over the same findings;
* a clean tree exits 0;
* a path that does not exist exits 2, because a scan that could not run is not a clean scan.

    python3 scripts/check_exit_codes.py
    python3 scripts/check_exit_codes.py --cli /tmp/always_zero.py   # prove it fails
"""

from __future__ import annotations

import argparse
import os
import shlex
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Assembled from parts: the tree is built at run time, so the checkout carries no
# credential-shaped literal and this file does not become the finding it plants.
CRITICAL_VALUE = "AKIA" + "QYLPMN5HHHFPZAM2"
MEDIUM_VALUE = "kR8vQ2mX7pL4nT9zB6wJ3sY1"


def build_tree(root: str, severity: str = "") -> str:
    os.makedirs(root, exist_ok=True)
    if severity == "critical":
        with open(os.path.join(root, "settings.py"), "w", encoding="utf-8") as handle:
            handle.write("AWS_ACCESS_KEY_ID = %r\n" % CRITICAL_VALUE)
    elif severity == "medium":
        # One MEDIUM finding and nothing else: a credential default passed to an environment lookup.
        with open(os.path.join(root, "app.py"), "w", encoding="utf-8") as handle:
            handle.write("import os\n")
            handle.write('SECRET = os.environ.get("JWT_SECRET", %r)\n' % MEDIUM_VALUE)
    else:
        with open(os.path.join(root, "settings.py"), "w", encoding="utf-8") as handle:
            handle.write("DEBUG = False\n")
    return root


def run(cli: list, args: list) -> int:
    env = dict(os.environ, PYTHONPATH=ROOT)
    return subprocess.run(cli + args, capture_output=True, text=True, env=env,
                          cwd=ROOT, timeout=300).returncode


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cli", default=None,
                    help="the command under test, so a deliberately broken one can be proven to fail")
    args = ap.parse_args(argv)
    # The default is a list, not a string split back apart: shlex.split in posix mode eats the
    # backslashes of a Windows interpreter path, so "C:\...\python.exe -m keyhawk" becomes a path
    # that does not exist. A value passed in is split in the mode of the platform it runs on, which
    # leaves an unquoted Windows path intact.
    cli = (shlex.split(args.cli, posix=os.name != "nt") if args.cli
           else [sys.executable, "-m", "keyhawk"])

    problems = []
    with tempfile.TemporaryDirectory(prefix="keyhawk-exit-") as tmp:
        critical = build_tree(os.path.join(tmp, "critical"), "critical")
        medium = build_tree(os.path.join(tmp, "medium"), "medium")
        clean = build_tree(os.path.join(tmp, "clean"))
        missing = os.path.join(tmp, "not-here")

        cases = [
            ("a CRITICAL finding at --fail-on critical", [critical, "--fail-on", "critical"], 1),
            ("a CRITICAL finding at --fail-on never", [critical, "--fail-on", "never"], 0),
            ("a MEDIUM finding at --fail-on medium", [medium, "--fail-on", "medium"], 1),
            ("a MEDIUM finding at --fail-on high", [medium, "--fail-on", "high"], 0),
            ("a clean tree", [clean, "--fail-on", "high"], 0),
            ("a path that does not exist", [missing, "--fail-on", "high"], 2),
        ]
        for what, tail, want in cases:
            got = run(cli, ["scan"] + tail + ["--quiet"])
            if got != want:
                problems.append("%s exits %d, expected %d" % (what, got, want))

    if problems:
        for problem in problems:
            print("exit codes: " + problem, file=sys.stderr)
        return 1
    print("exit codes: %d of %d cases exit as the gate requires" % (len(cases), len(cases)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
