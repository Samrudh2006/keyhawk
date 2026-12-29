#!/usr/bin/env python3
"""A rule skipped for a literal its match cannot go around still reports every finding.

The scanner skips a rule before its pattern is called when a literal that every match of
that pattern must contain is absent from the line. That is only safe if the literal is
really required: one taken from an alternation, an optional group or a lookaround would
let a real finding go unreported, and the loss would be silent - a scan that finds less
looks exactly like a scan that had less to find.

So this checks the claim against text instead of against the argument for it. Every match
any rule makes over this repository's own files has to carry the literal the gate skips it
on, and the same lines scanned with the gate switched off have to produce the same
findings. It is the recall guard that the gate is landed beside.

    python3 scripts/check_literal_gate.py
    python3 scripts/check_literal_gate.py --file /tmp/some.txt   # a specific text file too
"""

from __future__ import annotations

import argparse
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from keyhawk import engine  # noqa: E402

TEXT_SUFFIXES = (".py", ".md", ".json", ".yml", ".yaml", ".txt", ".env", ".cfg", ".toml",
                 ".js", ".ts", ".html", ".css", ".sh", ".ini", ".xml", ".csv")
MAX_BYTES = 400_000


def repository_lines():
    """(path, lineno, line) for every line of this repository's own text files."""
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames if d not in engine.SKIP_DIRS]
        for name in sorted(filenames):
            full = os.path.join(dirpath, name)
            rel = os.path.relpath(full, ROOT).replace(os.sep, "/")
            if not (name.endswith(TEXT_SUFFIXES) or name.startswith(".env")):
                continue
            try:
                if os.path.getsize(full) > MAX_BYTES:
                    continue
                with open(full, encoding="utf-8", errors="replace") as fh:
                    text = fh.read()
            except OSError:
                continue
            for lineno, line in enumerate(text.splitlines(), start=1):
                yield rel, lineno, line


def check(lines) -> tuple[list, dict]:
    """Failures, and what the check covered."""
    failures = []
    gated = [(i, rule) for i, rule in enumerate(engine.RULES) if engine._RULE_LITERAL[i]]
    covered = {"rules_gated": len(gated), "rules_total": len(engine.RULES),
               "lines": 0, "matches": 0, "rules_matched": set()}
    ungated = [None] * len(engine.RULES)

    for path, lineno, line in lines:
        covered["lines"] += 1
        for index, rule in gated:
            if rule.pattern.search(line) is None:
                continue
            covered["matches"] += 1
            covered["rules_matched"].add(rule.id)
            literal, ignore_case = engine._RULE_LITERAL[index]
            haystack = line.lower() if ignore_case else line
            if literal not in haystack:
                failures.append(
                    "%s:%d matches %s but does not carry %r, so the gate would skip a real "
                    "finding" % (path, lineno, rule.id, literal))
        with_gate = engine.scan_line(line, path, lineno)
        engine._RULE_LITERAL, kept = ungated, engine._RULE_LITERAL
        try:
            without_gate = engine.scan_line(line, path, lineno)
        finally:
            engine._RULE_LITERAL = kept
        if [f.rule_id for f in with_gate] != [f.rule_id for f in without_gate]:
            failures.append(
                "%s:%d is reported as %s with the gate and %s without it"
                % (path, lineno, [f.rule_id for f in with_gate] or "nothing",
                   [f.rule_id for f in without_gate] or "nothing"))
    covered["rules_matched"] = len(covered["rules_matched"])
    return failures, covered


def self_test() -> str:
    """Give one rule a literal it does not need, and require this check to reject it.

    A guard nobody has seen fail is a number, not a guard. The first line in the repository
    that a gated rule matches is re-checked with that rule's gate replaced by a literal no
    line carries: the rule is then skipped on a line it really matches, which is exactly the
    failure this file exists to catch.
    """
    for path, lineno, line in repository_lines():
        for index, rule in enumerate(engine.RULES):
            if not engine._RULE_LITERAL[index] or rule.pattern.search(line) is None:
                continue
            saved = engine._RULE_LITERAL[index]
            engine._RULE_LITERAL[index] = ("zqxjv-not-on-this-line", False)
            try:
                failures, _ = check([(path, lineno, line)])
            finally:
                engine._RULE_LITERAL[index] = saved
            if not failures:
                print("FAIL a wrong literal on %s is not rejected, so this check cannot fail" % rule.id)
                return ""
            return rule.id
    print("FAIL no gated rule matches any line here, so the failure path is unproven")
    return ""


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", action="append", default=[], help="an extra text file to read")
    args = ap.parse_args(argv)

    lines = list(repository_lines())
    for extra in args.file:
        with open(extra, encoding="utf-8", errors="replace") as fh:
            lines.extend((extra, n, line) for n, line in enumerate(fh.read().splitlines(), 1))

    failures, covered = check(lines)
    proven = self_test()
    if not covered["rules_gated"]:
        print("FAIL no rule is gated on a literal, so this check proves nothing")
        return 1
    for failure in failures[:20]:
        print("FAIL " + failure)
    if failures:
        print("FAIL %d line%s would lose a finding to the literal gate"
              % (len(failures), "" if len(failures) == 1 else "s"))
        return 1
    print("literal gate: %d of %d rules skipped on a required literal, %d matches over %d lines "
          "from %d rules all carry theirs, the gate changes no finding, and a wrong literal on "
          "%s is rejected" % (covered["rules_gated"], covered["rules_total"], covered["matches"],
                              covered["lines"], covered["rules_matched"], proven))
    return 0


if __name__ == "__main__":
    sys.exit(main())
