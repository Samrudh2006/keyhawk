#!/usr/bin/env python3
"""Publish every figure this tool stands behind as a file a reader can open at HEAD.

A figure used to be cited by the commit that produced it. A commit is provenance:
it says where a number came from, and it stops being a useful gate the moment a
history is rewritten or a clone is shallow, because then a correct number looks
untraceable. This file is the gate instead. Each figure names the file it lives in
and the key inside it, so anyone - a person, a hub page, a guard - can read the
value at HEAD and compare.

    python3 scripts/render_figures.py            # write results/figures.json
    python3 scripts/render_figures.py --check    # fail when a value disagrees

A key is a dotted path into the named file. A key written "path#len" counts the
entries at that path instead of reading a value, which is how a figure like "six
judged findings" points at the label file rather than at a number somebody typed.

A figure that no file can compute - a count of tests, which lives in prose - carries
"derivable": false and must still appear in the file it names, so it cannot quietly
disappear either.
"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import atomic_io  # noqa: E402  - the writer that cannot leave a partial file

import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "results", "figures.json")

# (name, value, file, keys, note). The first key is the figure itself; more than one
# is summed, the way overmatch's rule-file count adds two corpora.
FIGURES = [
    ("Findings on the ten-repository corpus", "6", "bench/results/public.json",
     ["totals.findings"], "ten public repositories at recorded HEADs",
     "Findings on public application code"),
    ("Files scanned", "12,625", "bench/results/public.json", ["totals.files"],
     "the same ten repositories"),
    ("Findings judged real", "5", "bench/labels.json", ["labels#count:known-real"],
     "every finding carries a hand verdict in bench/labels.json", "Real credentials among them"),
    ("Findings that are not secrets", "1", "bench/labels.json", ["labels#count:not-a-secret"],
     "a finding kept in the run and judged not to be a credential", "Findings that are not secrets"),
    # A ratio is published as a ratio, computed from the two figures it is made of rather than typed:
    # a number that repeats its parts can drift from both while still looking checkable.
    # The row publishes the numerator and names the file it comes from; the denominator is the
    # findings figure two rows above it, and the ratio itself is stated in prose. A "5 of 6" in a
    # cell is two claims against two files, and the row guard compares every number in a cell with
    # the one file the row names - so the cell carries the number that file produces.
    ("Precision on this corpus", "5", "bench/labels.json", ["labels#count:known-real"],
     "real credentials among the six findings on it; the sixth is an env file of test filler",
     "Precision on this corpus"),
    ("Secret-known corpus hits", "6", "bench/results/secret-corpus.json", ["totals.hit"],
     "of six entries, each named by a source independent of this tool"),
    ("Secret-known corpus entries", "6", "bench/results/secret-corpus.json", ["totals.entries"],
     "a miss is recorded as a miss"),
    ("Throughput", "169.3", "bench/results/perf-2026-12-29.json",
     ["totals.files_per_second"], "files/s on one AMD EPYC 9655 core, Python 3.10.12"),
    ("His own repositories measured", "31", "bench/results/own-repos-2026-12-29.json",
     ["totals.repos"], "one private repository needs auth and is not in the run"),
    ("Findings on his own repositories", "36", "bench/results/own-repos-2026-12-29.json",
     ["totals.findings"], "every rule, dependency trees skipped by name"),
    ("Findings on his own repositories, files", "4,449", "bench/results/own-repos-2026-12-29.json",
     ["totals.files"], "sampled at 300 files per repository where the cap bit"),
]

# Kept in prose because the correction is the point: the number moved, and why.
SUPERSEDED = [
    ("Findings on the ten-repository corpus before the fixture and docstring predicates", "8",
     "CHANGELOG.md",
     "superseded: 8 findings was the state from 2026-12-28 until the .netrc and docstring predicates "
     "landed on 2026-12-29; both findings left the run rather than being relabelled"),
]


def read_json(rel: str) -> dict:
    with open(os.path.join(ROOT, rel), encoding="utf-8") as handle:
        return json.load(handle)


def resolve(document, key: str):
    counting = key.endswith("#len")
    by_label = "#count:" in key
    if counting:
        key = key[: -len("#len")]
    if by_label:
        key, wanted = key.split("#count:", 1)
    node = document
    for part in key.split("."):
        node = node[part]
    if counting:
        return len(node)
    if by_label:
        # The label file is a map of judgement key -> {"label": ..., "reason": ...}; a count of
        # one verdict is a figure the run produces, not a number somebody types.
        return sum(1 for entry in node.values() if entry.get("label") == wanted)
    return node


def build() -> dict:
    figures = []
    for entry in FIGURES:
        name, value, rel, keys, note = entry[:5]
        hub_name = entry[5] if len(entry) > 5 and isinstance(entry[5], str) else None
        ratio = entry[6] if len(entry) > 6 else None
        document = read_json(rel)
        computed = [resolve(document, key) for key in keys]
        figures.append({
            "name": name,
            "value": value,
            "file": rel,
            "keys": keys,
            "computed": computed[0] if len(computed) == 1 else sum(computed),
            "note": note,
            "derivable": True,
        })
        if hub_name:
            figures[-1]["hub_name"] = hub_name
        if ratio:
            figures[-1]["ratio"] = ratio
            numerator = resolve(read_json(ratio["file"]), ratio["keys"][0])
            figures[-1]["computed"] = "%d of %d" % (numerator, figures[-1]["computed"])
    for name, value, rel, note in SUPERSEDED:
        figures.append({
            "name": name,
            "value": value,
            "file": rel,
            "keys": [],
            "computed": None,
            "note": note,
            "derivable": False,
        })
    return {
        "_comment": "Every figure this tool publishes, with the file it lives in and the key inside it. "
                    "A citation reads this file at HEAD; a commit is provenance, not the gate.",
        "tool": "keyhawk",
        "measurement_generated": read_json("bench/results/public.json").get("measured_at"),
        "figures": figures,
    }


def formatted(number) -> str:
    if isinstance(number, str):
        return number
    if isinstance(number, float):
        return ("%.1f" % number).rstrip("0").rstrip(".")
    return "{:,}".format(int(number))


def check() -> int:
    if not os.path.exists(OUT):
        print("results/figures.json is missing (run python3 scripts/render_figures.py)", file=sys.stderr)
        return 1
    published = json.load(open(OUT, encoding="utf-8"))
    wanted = build()
    problems = []
    for figure in wanted["figures"]:
        match = next((f for f in published["figures"] if f["name"] == figure["name"]), None)
        if not match:
            problems.append("%r is not published in results/figures.json" % figure["name"])
            continue
        if match["value"] != figure["value"]:
            problems.append("%r publishes %s; %s says %s"
                            % (figure["name"], match["value"], figure["file"], figure["value"]))
        if figure["derivable"]:
            text = formatted(figure["computed"])
            if "ratio" in figure:
                text = figure["computed"]
            if text != figure["value"]:
                problems.append("%r publishes %s; %s now computes %s"
                                % (figure["name"], figure["value"], figure["file"], text))
        else:
            body = open(os.path.join(ROOT, figure["file"]), encoding="utf-8").read()
            if figure["value"] not in body:
                problems.append("%r is superseded prose in %s, and %s is no longer in it"
                                % (figure["name"], figure["file"], figure["value"]))
    if problems:
        for problem in problems:
            print("figures: " + problem, file=sys.stderr)
        return 1
    print("figures: %d published, every derivable value matches its file at HEAD"
          % len(published["figures"]))
    return 0


def main() -> int:
    if "--check" in sys.argv[1:]:
        return check()
    payload = build()
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    atomic_io.write_text(OUT, json.dumps(payload, indent=1, sort_keys=True) + "\n")
    print("wrote results/figures.json: %d figures" % len(payload["figures"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
