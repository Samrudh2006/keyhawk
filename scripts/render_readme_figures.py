#!/usr/bin/env python3
"""Write the README's figure table so every number in it names the file that produces it.

A number in a README is a claim with a footnote, and the footnote used to be prose a reader had
to take on trust. This writes the table from results/figures.json - the same declarations
scripts/render_figures.py checks against the committed result files - so each row carries the
file and the dotted key it came from. A reader can open that file at HEAD and see the number;
scripts/check_readme_row_numbers.py can do the same thing mechanically.

    python3 scripts/render_readme_figures.py            # write the section into README.md
    python3 scripts/render_readme_figures.py --check    # fail when the table is not the file
"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import atomic_io  # noqa: E402  - the writer that cannot leave a partial file

import argparse
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
README = os.path.join(ROOT, "README.md")
FIGURES = os.path.join(ROOT, "results", "figures.json")

BEGIN = "<!-- readme-figures:begin -->"
END = "<!-- readme-figures:end -->"

# The rows a reader most needs to be able to check, in the order they are quoted. A figure that
# is in figures.json but not here is still published there; this table is the README's short list.
SHOWN = [
    "Findings on the ten-repository corpus",
    "Files scanned",
    "Findings judged real",
    "Findings that are not secrets",
    "Precision on this corpus",
    "Secret-known corpus hits",
    "Secret-known corpus entries",
    "Throughput",
    "His own repositories measured",
    "Findings on his own repositories",
    "Findings on his own repositories, files",
]


def table() -> str:
    data = json.load(open(FIGURES, encoding="utf-8"))
    figures = {entry["name"]: entry for entry in data["figures"]}
    lines = [BEGIN,
             "| Figure | Value | Read from |",
             "| --- | ---: | --- |"]
    for name in SHOWN:
        entry = figures.get(name)
        if entry is None:
            raise SystemExit("figure %r is not in results/figures.json" % name)
        pointer = ", ".join("`%s`" % key for key in entry["keys"])
        lines.append("| %s | %s | `%s` -> %s |" % (name, entry["value"], entry["file"], pointer))
    lines.append(END)
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="fail instead of writing")
    ap.add_argument("--doc", default=README, help="the markdown file to check (a test uses a copy)")
    args = ap.parse_args(argv)

    with open(args.doc, encoding="utf-8") as fh:
        text = fh.read()
    want = table()
    if BEGIN in text and END in text:
        head, rest = text.split(BEGIN, 1)
        _, tail = rest.split(END, 1)
        have = BEGIN + rest.split(END, 1)[0] + END
    else:
        raise SystemExit("%s has no %s section" % (args.doc, BEGIN))
    if args.check:
        if have.strip() != want.strip():
            print("FAIL the README figure table is not results/figures.json:\n%s" % want)
            return 1
        rows = sum(1 for line in want.splitlines() if line.startswith("| ") and "---" not in line) - 1
        print("README figure table: %d rows, each naming its file and key" % rows)
        return 0
    if have.strip() != want.strip():
        atomic_io.write_text(args.doc, head + want + tail)
        print("wrote the figure table into %s" % os.path.relpath(args.doc, ROOT))
    else:
        print("the figure table is already the file")
    return 0


if __name__ == "__main__":
    sys.exit(main())
