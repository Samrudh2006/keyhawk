#!/usr/bin/env python3
"""Every generated page and result file on disk is whole, not a prefix of one.

On 2026-12-30 a sibling repository's gate run was killed while a page was being written, and the
page came back at 0 bytes. Nothing noticed: the next run failed on a figure, which read as a wrong
figure, and the figure was right - the page stating it was empty. The dangerous state is not the
empty file, it is the 60%-written page: it still draws its header, so it looks like a page, and it
has lost its footer and its console script.

Two halves, because either alone is a half-measure:

  - the files: every page ends with `</html>` and is above a size floor; README.md ends with a
    newline and is above its floor; every result file the page reads parses as JSON and is above
    its floor. A truncated JSON is a page that renders with no data.
  - the writers: every script that writes one of those files goes through scripts/atomic_io.py,
    which writes a temporary file beside the target and moves it on with os.replace, so a kill
    leaves the previous file rather than a prefix.

    python3 scripts/check_page_complete.py
    python3 scripts/check_page_complete.py --root /tmp/copy   # the self-test's planted tree

What this does not cover, said rather than assumed: a file truncated in the middle that still ends
with `</html>` passes - the floor is a floor, not a shape - and the writer list is written out by
hand, so a new writer nobody adds is not checked. The list is printed on every run for that reason.
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# A page below this is a truncated write rather than a small page: the smallest file here that is
# meant to be a page is the favicon's SVG, and it is well clear of it.
MIN_BYTES = 512
# A stamp file is small on purpose (docs/build.json is a few hashes), so JSON gets its own floor:
# it is the parse that catches a truncation there, and the floor only rules out the empty case.
MIN_JSON_BYTES = 16

# Every script the gate runs that writes a tracked page or a result file the page reads. Each one
# has to go through atomic_io.write_text; open(path, "w") truncates first and fills after.
WRITERS = [
    "scripts/build_stamp.py",
    "scripts/check_meta.py",
    "scripts/check_test_count.py",
    "scripts/render_comparison_table.py",
    "scripts/render_figures.py",
    "scripts/render_findings_table.py",
    "scripts/render_header_svg.py",
    "scripts/render_readme_figures.py",
    "scripts/render_rule_table.py",
    "bench/run_comparison.py",
    "bench/run_coverage.py",
    "bench/run_own_repos.py",
    "bench/run_perf.py",
    "bench/run_public.py",
    "bench/run_removal.py",
    "bench/run_secret_corpus.py",
]

# The result files the page and the README read their figures from, plus the build stamp.
JSON_FILES = [
    "docs/build.json",
    "results/figures.json",
    "bench/results/public.json",
    "bench/results/perf-2026-12-29.json",
    "bench/labels.json",
]


def files(root: str) -> list:
    found = sorted(glob.glob(os.path.join(root, "docs", "**", "*.html"), recursive=True))
    for name in ["README.md"] + JSON_FILES:
        path = os.path.join(root, name)
        if os.path.exists(path):
            found.append(path)
    return found


def problems(root: str = ROOT) -> list:
    """Everything wrong with the files and the writers under `root`."""
    found = []
    for path in files(root):
        rel = os.path.relpath(path, root)
        size = os.path.getsize(path)
        floor = MIN_JSON_BYTES if path.endswith(".json") else MIN_BYTES
        if size < floor:
            found.append("%s is %d bytes: that is a truncated write, not a file. Regenerate it."
                         % (rel, size))
            continue
        if path.endswith(".html"):
            with open(path, encoding="utf-8", errors="replace") as handle:
                tail = handle.read()[-400:].rstrip()
            if not tail.endswith("</html>"):
                found.append("%s does not end with </html>: it was written as a prefix. "
                             "Regenerate it rather than editing it." % rel)
        elif path.endswith(".json"):
            try:
                with open(path, encoding="utf-8") as handle:
                    data = json.load(handle)
            except ValueError as exc:
                found.append("%s does not parse, so every page that reads it renders with no "
                             "data: %s" % (rel, exc))
                continue
            if not data:
                found.append("%s parses to an empty document" % rel)
        else:
            with open(path, "rb") as handle:
                if not handle.read().endswith(b"\n"):
                    found.append("%s does not end with a newline: the tail of it is missing" % rel)
    for name in WRITERS:
        path = os.path.join(root, name)
        if not os.path.exists(path):
            found.append("%s is named as a writer and is not there" % name)
            continue
        with open(path, encoding="utf-8", errors="replace") as handle:
            source = handle.read()
        if "atomic_io.write_text" not in source:
            found.append("%s writes a tracked file without atomic_io.write_text, so a kill "
                         "mid-write leaves a prefix of it" % name)
    return found


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", default=ROOT)
    args = parser.parse_args(argv)
    root = os.path.abspath(args.root)

    found = problems(root)
    if found:
        for line in found:
            print("FAIL %s" % line, file=sys.stderr)
        print("FAIL %d problem(s) across %d file(s) and %d writer(s)"
              % (len(found), len(files(root)), len(WRITERS)), file=sys.stderr)
        return 1
    print("pages complete: %d file(s) whole, %d writer(s) go through atomic_io"
          % (len(files(root)), len(WRITERS)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
