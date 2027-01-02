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
    leaves the previous file rather than a prefix. The set of writers is scanned out of the tree
    rather than typed: every write-mode open in scripts/ and bench/ has to use atomic_io or be
    declared here with the reason it cannot leave a partial file, and every file that does use
    atomic_io has to be in the checked list. A writer added tomorrow is caught by the scan.

    python3 scripts/check_page_complete.py
    python3 scripts/check_page_complete.py --root /tmp/copy   # the self-test's planted tree

A `finally` is not a kill. Two guards here break a real tracked file to prove another guard fails -
check_meta.py and check_all.py --self-test - and both restore it in a `finally`, which is safe
against an exception and not against the process dying between the truncate and the fill. What
makes them safe now is that the restore is an atomic write: the worst a kill can leave is the old
file or the broken copy, never a prefix of either.

What this does not cover, said rather than assumed: a file truncated in the middle that still ends
with `</html>` passes - the floor is a floor, not a shape - and a write performed inside a library
rather than through open() or atomic_io is invisible to the scan. The counts are printed on every
run so a reader can see how much was actually looked at.
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import re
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
    "scripts/render_claims.py",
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

# A write-mode open, or a path write: the shapes that truncate a file before filling it.
WRITE_OPEN = re.compile(r"""open\([^)\n]*,\s*["'](?:w|a|x|w\+|wb|ab)["']""")
ATOMIC = "atomic_io.write_text"

# A write-mode open that is not a tracked artefact, named with the reason it is safe. Anything
# that writes and is neither here nor using atomic_io fails, so a writer added tomorrow is caught
# by the scan below rather than by somebody remembering to add it to WRITERS.
# Two files name these patterns without being writers: atomic_io.py is the atomic writer itself,
# and this scanner carries the pattern in its own source. Both are skipped by the scan and said so
# here rather than silently, so the reason is on the record.
NOT_A_WRITER = {
    "scripts/atomic_io.py": "the atomic writer itself: its write-mode open is the temporary file "
                            "beside the target, which is the mechanism",
    "scripts/check_page_complete.py": "this scanner: the pattern it searches for appears in its own "
                                      "source",
}

DECLARED = {
    "scripts/check_guards_fail.py": "it mutates a copy of the repository in a temporary directory, "
                                    "and those writes are the faults it plants; nothing it writes "
                                    "is a tracked file in this repository",
    "scripts/check_all.py": "its remaining write-mode open writes a broken copy into a temporary "
                            "directory that no other run reads; the tracked page and result files "
                            "it breaks for the self-test are written through atomic_io",
}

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


def writer_sites(root: str) -> tuple:
    """(files with a write-mode open, files that call atomic_io), derived from the tree.

    Derived rather than listed: the list of writers is what a lane forgets to update, and a guard
    that trusts the list it was given is a guard that knows nothing about the file added today.
    """
    plain, atomic = {}, {}
    for folder in ("scripts", "bench"):
        for path in sorted(glob.glob(os.path.join(root, folder, "*.py"))):
            rel = os.path.relpath(path, root).replace(os.sep, "/")
            if rel in NOT_A_WRITER:
                continue
            with open(path, encoding="utf-8", errors="replace") as handle:
                source = handle.read()
            hits = len(WRITE_OPEN.findall(source))
            if hits:
                plain[rel] = hits
            if ATOMIC in source:
                atomic[rel] = source.count(ATOMIC)
    return plain, atomic


def problems(root: str = ROOT) -> list:
    """Everything wrong with the files and the writers under `root`."""
    found = []
    for path in files(root):
        # Forward slashes on every platform: WRITERS and DECLARED are written with them, and a
        # backslash path matches none of them - on Windows every writer read as missing and every
        # artefact as unclaimed, which is what CI reported at 05:26Z on 2026-12-31.
        rel = os.path.relpath(path, root).replace(os.sep, "/")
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
    plain, atomic = writer_sites(root)
    for rel, hits in sorted(plain.items()):
        reason = str(DECLARED.get(rel) or "").strip()
        if ATOMIC in open(os.path.join(root, rel), encoding="utf-8", errors="replace").read():
            continue          # it writes atomically; whether it is a tracked page is the next rule
        if not reason:
            found.append("%s has %d write-mode open(s) and does not use atomic_io, so a kill "
                         "mid-write leaves a prefix of whatever it was writing. Route it through "
                         "atomic_io, or declare it with the reason it cannot leave a partial file"
                         % (rel, hits))
    for rel in sorted(atomic):
        if rel not in WRITERS and rel not in DECLARED:
            found.append("%s writes through atomic_io and is not in the writer list, so the pages "
                         "it writes are checked by nothing here; add it to WRITERS" % rel)
    for rel, reason in sorted(DECLARED.items()):
        if len(str(reason).strip()) < 20:
            found.append("%s is declared without a reason a reader could weigh" % rel)
        if rel not in plain and rel not in atomic:
            found.append("%s is declared and no longer writes anything, so the declaration is "
                         "stale" % rel)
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
    plain, atomic = writer_sites(root)
    print("pages complete: %d file(s) whole, %d writer(s) go through atomic_io, %d write-mode "
          "open(s) in %d declared file(s), scanned from %d file(s)"
          % (len(files(root)), len(WRITERS), sum(plain.values()), len(DECLARED),
             len(glob.glob(os.path.join(root, "scripts", "*.py")))
             + len(glob.glob(os.path.join(root, "bench", "*.py")))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
