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

import contextlib
import importlib.util
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile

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


_OWNERS = {}


def _owner(script: str):
    """The owning check's main(), loaded once and called in this process.

    This loop ran the owner as a subprocess for every mutation it tried - 78 runs in one sweep -
    and 78 interpreter starts were 42 of the 125 seconds the whole guard sweep took, most of it
    paid before a guard read its first file. The owner is a Python module in this repository with
    a main() that returns its exit code, so it can be loaded once and called directly. A module
    that fails to load or has no main() falls back to the subprocess, so the check still runs
    either way; only the wall clock changes.
    """
    if script in _OWNERS:
        return _OWNERS[script]
    path = os.path.join(ROOT, script)
    try:
        spec = importlib.util.spec_from_file_location("meta_owner_%d" % len(_OWNERS), path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        function = getattr(module, "main", None)
        _OWNERS[script] = function
        return function
    except Exception:
        _OWNERS[script] = None
        return None


def _run_owner(script: str) -> int:
    function = _owner(script)
    if function is None:
        return subprocess.run([sys.executable, os.path.join(ROOT, script)], cwd=ROOT,
                              capture_output=True, text=True).returncode
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = function()
        return 0 if code is None else int(code)
    except SystemExit as stop:
        return int(stop.code or 0)


def main() -> int:
    failures = []
    checked = 0
    for rel, check in ARTEFACTS:
        path = os.path.join(ROOT, rel)
        with open(path, encoding="utf-8") as fh:
            original = fh.read()
        backup = tempfile.NamedTemporaryFile(delete=False)
        backup.close()
        shutil.copy2(path, backup.name)
        caught = None
        tried = 0
        try:
            for broken, what in mutations(original):
                tried += 1
                with open(path, "w", encoding="utf-8") as fh:
                    fh.write(broken)
                if _run_owner(check[0]) != 0:
                    caught = what
                    break
        finally:
            shutil.copy2(backup.name, path)
            os.unlink(backup.name)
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
