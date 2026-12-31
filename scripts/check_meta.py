#!/usr/bin/env python3
"""Prove the guards can fail, on the artefacts they guard.

Every generated file in this repository has a check that is supposed to notice
when it drifts. A check that cannot fail is a script that prints OK, and the
only way to know which kind you have is to break the artefact and watch.

For each artefact below: change one number in a scratch copy of the repository,
run the owning check there, and require a non-zero exit.

The copy is the point. An earlier version mutated the real artefact and restored
it in a finally, which covers a normal exit and an exception and not a kill - and a
kill inside that window leaves a broken artefact on disk for the next run to read
as truth. Measured on 2026-12-31 in two repositories: killed at twelve seconds, the
page read "88 content rules" where HEAD says 87. A harness that cannot touch the
working tree has no window to survive.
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


def scratch_copy(root: str, target: str) -> None:
    """A copy of the tree that shares bytes with the original where the filesystem allows.

    Hard links make the copy cheap and still safe: atomic_io.write_text replaces the path with a
    new file rather than writing through the link, so the original is untouched. Where the
    filesystem refuses a link, the file is copied instead.
    """
    try:
        shutil.copytree(root, target, copy_function=os.link,
                        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    except OSError:
        shutil.rmtree(target, ignore_errors=True)
        shutil.copytree(root, target, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))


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
                atomic_io.write_text(path, broken)
                result = subprocess.run([sys.executable] + check, cwd=copy,
                                        capture_output=True, text=True)
                atomic_io.write_text(path, original)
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
