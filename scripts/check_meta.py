#!/usr/bin/env python3
"""Prove the guards can fail, on the artefacts they guard.

Every generated file in this repository has a check that is supposed to notice
when it drifts. A check that cannot fail is a script that prints OK, and the
only way to know which kind you have is to break the artefact and watch.

For each artefact below: change one number in a scratch copy of the repository,
run the owning check there, and require a non-zero exit.

The copy is the point. An earlier version mutated the real artefact and restored
it in a finally, which covers a normal exit and an exception and not a kill - and
a kill inside that window leaves a broken artefact on disk for the next run to
read as truth. Measured on 2026-12-31 in two repositories: killed at twelve
seconds, the page read "88 content rules" where HEAD says 87. A harness that
cannot touch the working tree has no window to survive, no restore path to get
right, and no write-mode open for check_page_complete to flag.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import atomic_io  # noqa: E402  - the writer that cannot leave a partial file

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

NUMBER = re.compile(r"(?<![\w.])(\d+)(?![\w])")

# artefact, the check that owns it
ARTEFACTS = [
    ("docs/index.html", ["scripts/check_page.py"]),
    ("README.md", ["scripts/check_docs_numbers.py"]),
    ("bench/RESULTS.md", ["scripts/check_docs_numbers.py"]),
    ("docs/engine/engine.py", ["scripts/check_console.py"]),
    ("bench/results/public.json", ["scripts/check_page.py"]),
    ("bench/results/removal-2026-12-27.json", ["scripts/check_page.py"]),
    ("docs/console.html", ["scripts/check_console.py"]),
    ("bench/results/repo-facts.json", ["scripts/check_page.py"]),
]


def mutations(text: str, limit: int = 60):
    """Yield (broken text, what changed) for the first numbers in the file.

    One number is not enough: a page carries years, versions and section numbers
    that no guard is meant to check, and a meta-guard that stops at the first
    those would report a hole that is not one. What matters is that the check
    rejects at least one real break.
    """
    # Numbers inside a style or script block are not claims the page makes, and the
    # page guard strips those blocks before it reads anything.
    stripped = re.sub(r"<(style|script)\b.*?</\1>", lambda m: " " * len(m.group(0)), text, flags=re.S | re.I)
    seen = 0
    for match in NUMBER.finditer(stripped):
        digits = match.group(1)
        changed = digits[:-1] + str((int(digits[-1]) + 1) % 10)
        if changed == digits:
            continue
        seen += 1
        if seen > limit:
            return
        yield text[:match.start(1)] + changed + text[match.end(1):], "%s -> %s" % (digits, changed)


def main() -> int:
    failures = []
    checked = 0
    with tempfile.TemporaryDirectory() as tmp:
        # One copy of the tree, made once: every mutation and every check runs inside it, so this
        # repository is never written to.
        copy = os.path.join(tmp, "repo")
        shutil.copytree(ROOT, copy, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        for rel, check in ARTEFACTS:
            path = os.path.join(copy, rel)
            with open(path, encoding="utf-8") as fh:
                original = fh.read()
            caught = None
            tried = 0
            for broken, what in mutations(original):
                tried += 1
                atomic_io.write_text(path, broken)
                result = subprocess.run([sys.executable] + check, cwd=copy,
                                        capture_output=True, text=True)
                atomic_io.write_text(path, original)
                if result.returncode != 0:
                    caught = what
                    break
            checked += 1
            if caught is None:
                failures.append("%s: %s rejected none of %d broken numbers, so its check cannot "
                                "fail on this artefact" % (check[0], rel, tried))
            else:
                print("ok   %-42s %-28s caught %s" % (rel, check[0], caught))
    for failure in failures:
        print("FAIL " + failure)
    if failures:
        print("%d of %d artefact checks cannot fail" % (len(failures), checked))
        return 1
    print("every generator check rejects a broken artefact: %d of %d checked" % (checked, len(ARTEFACTS)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
