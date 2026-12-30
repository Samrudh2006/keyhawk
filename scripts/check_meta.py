#!/usr/bin/env python3
"""Prove the guards can fail, on the artefacts they guard.

Every generated file in this repository has a check that is supposed to notice
when it drifts. A check that cannot fail is a script that prints OK, and the
only way to know which kind you have is to break the artefact and watch.

For each artefact below: copy it, change one number, run the owning check,
require a non-zero exit, put the file back. The restore happens in a finally, so
an interrupted run leaves the repository as it was.
"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import atomic_io  # noqa: E402  - the writer that cannot leave a partial file

import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# The file currently carrying a mutation, and the copy that puts it back. A `finally` restores on
# a normal exit and on an exception, but not when the process is killed - and a killed run leaves
# the artefact holding a broken number, which is what makes a gate that writes during a check
# untrustworthy: the next run reads a tree the last one corrupted. Measured 2026-12-31: a
# check_meta.py killed at a 12-second timeout left docs/index.html saying 88 content rules where
# HEAD says 87.
_ACTIVE = {"path": None, "backup": None}


def _restore_now(signum=None, frame=None):
    """Put the artefact back, then leave with 3: interrupted is "cannot decide", not a failure."""
    path, backup = _ACTIVE["path"], _ACTIVE["backup"]
    if path and backup and os.path.exists(backup):
        shutil.copy2(backup, path)
        os.unlink(backup)
        _ACTIVE["path"] = _ACTIVE["backup"] = None
        print("restored %s after signal %s" % (path, signum), file=sys.stderr)
    raise SystemExit(3)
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
    # A mutation must not start from a file nobody committed: the restore would put back a state
    # HEAD does not have, and the difference would be invisible afterwards.
    dirty = subprocess.run(["git", "-C", ROOT, "status", "--porcelain", "--"]
                           + [rel for rel, _ in ARTEFACTS],
                           capture_output=True, text=True).stdout.strip()
    if dirty:
        print("REFUSED: these artefacts already differ from HEAD, so a mutation here would restore "
              "them to a state nobody committed:\n%s" % dirty, file=sys.stderr)
        return 3
    signal.signal(signal.SIGTERM, _restore_now)
    signal.signal(signal.SIGINT, _restore_now)
    failures = []
    checked = 0
    for rel, check in ARTEFACTS:
        path = os.path.join(ROOT, rel)
        with open(path, encoding="utf-8") as fh:
            original = fh.read()
        backup = tempfile.NamedTemporaryFile(delete=False)
        backup.close()
        shutil.copy2(path, backup.name)
        _ACTIVE["path"], _ACTIVE["backup"] = path, backup.name
        caught = None
        tried = 0
        try:
            for broken, what in mutations(original):
                tried += 1
                # Atomic: this writes a tracked artefact and restores it in a finally. A kill
                # inside a truncate-and-fill leaves a prefix of the broken copy on disk, which is
                # the very artefact the next run reads.
                atomic_io.write_text(path, broken)
                result = subprocess.run([sys.executable] + check, cwd=ROOT, capture_output=True, text=True)
                if result.returncode != 0:
                    caught = what
                    break
        finally:
            shutil.copy2(backup.name, path)
            os.unlink(backup.name)
            _ACTIVE["path"] = _ACTIVE["backup"] = None
        checked += 1
        if caught is None:
            failures.append("%s: %s rejected none of %d broken numbers, so its check cannot fail on this "
                            "artefact" % (check[0], rel, tried))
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
