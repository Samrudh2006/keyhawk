#!/usr/bin/env python3
"""Every guard here checks that the tool does not say something false. This one checks that it still
says the true thing.

A suite of negative tests stays green while the detector quietly stops detecting: a regex change, a
candidate-index change, a new encoding path, and the corpora still report what they reported because
nobody re-ran them. The canary is one committed file per mechanism, holding a credential-shaped value
that must produce its finding on every pass, with the rule that caught it named beside the verdict.

The second file is the shape a regex change breaks first and silently: the value sits inside a JSON
string with an escaped quote, which is how a leaked token appears in a captured curl command.

A failure names both possible causes and claims neither: the rule stopped matching, or the file
changed. This guard cannot tell which, and a message that guesses is a message that gets ignored.

    python3 scripts/check_canary.py
    python3 scripts/check_canary.py --canary-dir /tmp/clean   # prove it fails
"""

from __future__ import annotations

import argparse
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from keyhawk.engine import scan_text  # noqa: E402

# (file, the rule that must fire, what makes this file worth keeping)
CANARIES = [
    ("canary/plain.py", "credential-named-key",
     "an assignment in plain source"),
    ("canary/escaped.json", "bearer-token",
     "a token inside a JSON string with an escaped quote"),
    ("canary/query.txt", "query-string-credential",
     "a credential carried in a URL query string"),
    ("canary/shipped.env", "env-credential-assignment",
     "an environment file that ships with its source"),
    ("canary/token.jwt", "generic-jwt",
     "a whole JWT, judged by its payload"),
]


# A negative canary: a value that must NOT report. The entropy floor is a mechanism that stops a
# finding, so the only way to demonstrate it is a value it correctly refuses.
NEGATIVE = [
    ("canary/low_entropy.txt",
     "a value with no entropy after a credential name must not report: that is the entropy floor"),
]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--canary-dir", default=os.path.join(ROOT, "canary"),
                    help="a directory of canaries, so a clean one can be proven to fail")
    args = ap.parse_args(argv)

    problems = []
    for rel, rule_id, why in CANARIES:
        path = os.path.join(args.canary_dir, os.path.basename(rel))
        if not os.path.exists(path):
            problems.append("%s is missing: %s has no canary" % (rel, why))
            continue
        with open(path, encoding="utf-8") as handle:
            text = handle.read()
        found = [f.rule_id for f in scan_text(text, path=rel)]
        if rule_id not in found:
            problems.append(
                "%s did not report %s (it reported %s): either the rule stopped matching this "
                "shape, or the file changed. This guard cannot tell which."
                % (rel, rule_id, ", ".join(sorted(set(found))) or "nothing"))

    for rel, why in NEGATIVE:
        path = os.path.join(args.canary_dir, os.path.basename(rel))
        if not os.path.exists(path):
            problems.append("%s is missing: %s has no canary" % (rel, why))
            continue
        with open(path, encoding="utf-8") as handle:
            text = handle.read()
        found = sorted({f.rule_id for f in scan_text(text, path=rel)})
        if found:
            problems.append(
                "%s reported %s and must report nothing (%s): either a rule started matching this "
                "shape, or the file changed. This guard cannot tell which."
                % (rel, ", ".join(found), why))

    if problems:
        for problem in problems:
            print("canary: " + problem, file=sys.stderr)
        return 1
    for rel, rule_id, why in CANARIES:
        print("canary: %-26s %-26s %s" % (rel, rule_id, why))
    for rel, why in NEGATIVE:
        print("canary: %-26s %-26s %s" % (rel, "must report nothing", why))
    print("canary: %d of %d mechanisms still detect their value, %d still refuse theirs"
          % (len(CANARIES), len(CANARIES), len(NEGATIVE)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
