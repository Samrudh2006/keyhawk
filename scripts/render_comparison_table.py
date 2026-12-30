#!/usr/bin/env python3
"""The comparison section's figures are generated from its committed result file.

`bench/results/comparison-2026-12-28.json` is a committed measurement: six repositories at
their commits, the files in each, and every hit each tool recorded as `path:line`. The
section that reports it was hand-written and exempt from the figure sweep, because the
sweep starts exempting at that heading to protect the 2026-12-24 run that has no result
file at all. So the section drifted where nothing was looking: it said 11,428 files across
six repositories where the file sums to 11,602, 1,060 files on the four where every tool
finished where the file sums to 1,161, and 7,079 files for django where the file says
7,115. Every one of those is a figure the committed result contradicts.

So the counts and the table are written by this script from that file and from
`bench/labels.json`, and --check fails when the section disagrees with them.

    python3 scripts/render_comparison_table.py            # write the section into RESULTS.md
    python3 scripts/render_comparison_table.py --check    # fail if it is not the result file
    python3 scripts/render_comparison_table.py --check --doc /tmp/old-RESULTS.md
"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import atomic_io  # noqa: E402  - the writer that cannot leave a partial file

import argparse
import importlib.util
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOC = os.path.join(ROOT, "bench", "RESULTS.md")
RESULTS = os.path.join(ROOT, "bench", "results", "comparison-2026-12-28.json")
LABELS = os.path.join(ROOT, "bench", "labels.json")
RUNNER = os.path.join(ROOT, "bench", "run_public.py")

BEGIN = "<!-- comparison-table:begin -->"
END = "<!-- comparison-table:end -->"


def label_key(repo: str, path: str) -> str:
    """The join bench/run_public.py uses, imported rather than re-typed."""
    spec = importlib.util.spec_from_file_location("run_public", RUNNER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.label_key(repo, path)


def measure(run: dict, labels: dict) -> dict:
    tools = run["run"]["tools"]
    every = sum(repo["files"] for repo in run["repos"])
    finished = [repo for repo in run["repos"] if all(tool in repo["hits"] for tool in tools)]
    missing = [(repo["repo"], repo["files"], tool,
                (repo.get("missing") or {}).get(tool, "no reason recorded"))
               for repo in run["repos"] for tool in tools if tool not in repo["hits"]]

    # A file is known-real when a hand judgement in bench/labels.json says so. The set of
    # them is read from keyhawk's own hits, which is what the labels were drawn from.
    known_real = set()
    for repo in finished:
        for path in {hit.split(":")[0] for hit in repo["hits"]["keyhawk"]}:
            if labels.get(label_key(repo["repo"], path), {}).get("label") == "known-real":
                known_real.add((repo["repo"], path))

    rows = []
    for tool in tools:
        found, files, real, noise = 0, set(), set(), set()
        for repo in finished:
            for hit in repo["hits"][tool]:
                path = hit.split(":")[0]
                found += 1
                files.add((repo["repo"], path))
                label = labels.get(label_key(repo["repo"], path), {}).get("label")
                if label == "known-real":
                    real.add((repo["repo"], path))
                elif label == "not-a-secret":
                    noise.add((repo["repo"], path))
        rows.append({"tool": tool, "findings": found, "files": len(files),
                     "real": len(real), "of": len(known_real), "noise": len(noise)})
    return {"files_all": every, "files_finished": sum(repo["files"] for repo in finished),
            "repos_finished": len(finished), "repos_all": len(run["repos"]),
            "missing": missing, "rows": rows, "known_real": len(known_real)}


def section(measured: dict, run: dict) -> str:
    lines = [BEGIN]
    words = {2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight",
             9: "nine", 10: "ten"}
    if measured["repos_finished"] == measured["repos_all"]:
        lines.append("%s files across the %s repositories at that run's commits, and every tool "
                     "finished on all %s:" % (f"{measured['files_all']:,}",
                                               words[measured["repos_all"]],
                                               words[measured["repos_all"]]))
    else:
        lines.append("%s files across the %s repositories at that run's commits. On the %s where "
                     "every tool finished (%s files):"
                     % (f"{measured['files_all']:,}", words[measured["repos_all"]],
                        words[measured["repos_finished"]], f"{measured['files_finished']:,}"))
    lines.append("")
    lines.append("| Tool | Findings | Files | Known-real found | Recall | Noise files |")
    lines.append("| --- | ---: | ---: | ---: | ---: | ---: |")
    for row in measured["rows"]:
        lines.append("| %s | %d | %d | %d | %d/%d | %d |"
                     % (row["tool"], row["findings"], row["files"], row["real"],
                        row["real"], row["of"], row["noise"]))
    lines.append("")
    if measured["missing"]:
        cells = ["%s on %s (%s files), recorded as %s" % (tool, repo, f"{files:,}", reason)
                 for repo, files, tool, reason in measured["missing"]]
        lines.append("A cell a tool did not produce, with the reason the file records: %s. A "
                     "missing cell is not a zero, and the file never writes one as one."
                     % "; ".join(cells))
    split = ["%s on %s" % (tool, entry["repo"]) for entry in run["repos"]
             for tool in (entry.get("split") or {})]
    if split:
        lines.append("Scanned in parts rather than one pass, the union recorded: %s. A tree whose "
                     "single pass does not finish inside the per-tool timeout is split at its "
                     "directories, and every tool here reads each file on its own, so the union is "
                     "the same set of findings a finished pass would have produced."
                     % ", ".join(split))
    lines.append(END)
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="fail if the document is not the run")
    parser.add_argument("--doc", default=DOC, help="document to write or check")
    args = parser.parse_args()

    with open(RESULTS, encoding="utf-8") as fh:
        run = json.load(fh)
    with open(LABELS, encoding="utf-8") as fh:
        labels = json.load(fh)["labels"]
    wanted = section(measure(run, labels), run)

    with open(args.doc, encoding="utf-8") as fh:
        text = fh.read()
    start, end = text.find(BEGIN), text.find(END)
    if start < 0 or end < 0:
        print("FAIL the comparison section has no %s/%s markers, so nothing can be generated "
              "into it" % (BEGIN, END))
        return 1
    current = text[start:end + len(END)]

    if args.check:
        if current != wanted:
            print("FAIL the comparison section does not match %s"
                  % os.path.relpath(RESULTS, ROOT))
            old = [line for line in current.splitlines() if line not in wanted.splitlines()]
            for line in old[:6]:
                print("  document: " + line)
            return 1
        print("the comparison section is generated from %s: %d repositories, %s files, "
              "%d tools" % (os.path.relpath(RESULTS, ROOT), measure(run, labels)["repos_all"],
                            f"{measure(run, labels)['files_all']:,}", len(measure(run, labels)["rows"])))
        return 0

    if current != wanted:
        text = text[:start] + wanted + text[end + len(END):]
        atomic_io.write_text(args.doc, text)
        print("wrote the comparison section from %s" % os.path.relpath(RESULTS, ROOT))
    else:
        print("the comparison section already matches %s" % os.path.relpath(RESULTS, ROOT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
