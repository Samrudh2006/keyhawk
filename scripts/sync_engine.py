#!/usr/bin/env python3
"""Copy the package next to the console, so the page and the code cannot drift.

The console used to fetch keyhawk/*.py from raw.githubusercontent.com at run time.
That made the page depend on a second origin and on a CDN cache: a push could take
minutes to reach the page, and a visitor could run an engine that was not the one
the page was built against. The copies live in docs/engine/ instead, and
scripts/check_console.py fails if any of them differs from keyhawk/*.py.

    python3 scripts/sync_engine.py
"""

from __future__ import annotations

import glob
import os
import shutil

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOURCE = os.path.join(ROOT, "keyhawk")
DEST = os.path.join(ROOT, "docs", "engine")


def main() -> int:
    os.makedirs(DEST, exist_ok=True)
    copied = 0
    for path in sorted(glob.glob(os.path.join(SOURCE, "*.py"))):
        target = os.path.join(DEST, os.path.basename(path))
        if not os.path.exists(target) or open(path, "rb").read() != open(target, "rb").read():
            shutil.copyfile(path, target)
            copied += 1
    for stale in glob.glob(os.path.join(DEST, "*.py")):
        if not os.path.exists(os.path.join(SOURCE, os.path.basename(stale))):
            os.unlink(stale)
            copied += 1
    print("docs/engine is in step with keyhawk (%d file(s) updated)" % copied)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
