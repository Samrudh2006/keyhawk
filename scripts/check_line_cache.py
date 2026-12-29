#!/usr/bin/env python3
"""The line cache changes how long a scan takes and never what it says.

A line that reported nothing is remembered against the line, its path class and the flags
that can change a verdict, so a repeat costs a dict lookup instead of the rule loop. That
is only honest if the answer is the same either way: a cache keyed on too little does not
fail loudly, it reports one file's verdict for another file's line, and a scan that finds
less looks exactly like a scan that had less to find.

So every file in this repository is scanned twice - once through the cache, once with the
cache taken out - and the findings, their confidences and their notes, and the count of
published examples set aside, all have to match. The cache is also required to have
remembered something, because two identical runs of a cache that stores nothing would pass
this and prove nothing.

    python3 scripts/check_line_cache.py
"""

from __future__ import annotations

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from keyhawk import engine  # noqa: E402

TEXT_SUFFIXES = (".py", ".md", ".json", ".yml", ".yaml", ".txt", ".env", ".cfg", ".toml",
                 ".js", ".ts", ".html", ".css", ".sh", ".ini", ".xml", ".csv")
MAX_BYTES = 400_000


class _Cold(dict):
    """A cache that never holds anything, so the same scan runs without it."""

    def __contains__(self, key):
        return False

    def __setitem__(self, key, value):
        return None


def files():
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames if d not in engine.SKIP_DIRS]
        for name in sorted(filenames):
            full = os.path.join(dirpath, name)
            if not (name.endswith(TEXT_SUFFIXES) or name.startswith(".env")):
                continue
            try:
                if os.path.getsize(full) > MAX_BYTES:
                    continue
                with open(full, encoding="utf-8", errors="replace") as fh:
                    yield os.path.relpath(full, ROOT).replace(os.sep, "/"), fh.read()
            except OSError:
                continue


def shape(findings):
    return [(f.rule_id, f.line, f.column, round(f.confidence, 6), f.note) for f in findings]


def main() -> int:
    failures = []
    checked = 0
    warm_hits = 0
    for path, text in files():
        checked += 1
        engine._LINE_CACHE.clear()
        ledger_warm = {}
        warm = engine.scan_text(text, path, suppressed=ledger_warm)
        saved = engine._LINE_CACHE
        engine._LINE_CACHE = _Cold()
        try:
            ledger_cold = {}
            cold = engine.scan_text(text, path, suppressed=ledger_cold)
        finally:
            engine._LINE_CACHE = saved
        warm_hits += len(saved)
        if shape(warm) != shape(cold):
            failures.append("%s reports %d findings through the cache and %d without it"
                            % (path, len(warm), len(cold)))
        if ledger_warm != ledger_cold:
            failures.append("%s sets aside %d published examples through the cache and %d without it"
                            % (path, len(ledger_warm), len(ledger_cold)))
    if not warm_hits:
        failures.append("the cache remembered nothing at all, so two matching runs prove nothing")
    for failure in failures[:20]:
        print("FAIL " + failure)
    if failures:
        print("FAIL %d difference%s between the cache and no cache"
              % (len(failures), "" if len(failures) == 1 else "s"))
        return 1
    print("line cache: %d files scanned twice, findings and set-aside examples identical, and "
          "%d lines remembered" % (checked, warm_hits))
    return 0


if __name__ == "__main__":
    sys.exit(main())
