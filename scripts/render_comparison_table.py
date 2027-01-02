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

SIXTEEN = os.path.join(ROOT, "bench", "results", "comparison-2026-12-31.json")

BEGIN = "<!-- comparison-table:begin -->"
END = "<!-- comparison-table:end -->"
PAGE = os.path.join(ROOT, "docs", "index.html")
NOTE_BEGIN = "<!-- detect-secrets-note:begin -->"
NOTE_END = "<!-- detect-secrets-note:end -->"

PAGE16_BEGIN = "<!-- comparison-sixteen:page:begin -->"
PAGE16_END = "<!-- comparison-sixteen:page:end -->"

BEGIN16 = "<!-- comparison-sixteen:begin -->"
END16 = "<!-- comparison-sixteen:end -->"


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


def measure_sixteen(run: dict) -> dict:
    """The figures the sixteen-repository section states, read from its own result file."""
    totals = run["totals"]
    keyhawk = run["keyhawk"]
    detect = run["detect_secrets"]
    # The files that carry a real credential are counted once, from keyhawk's narrowed runs,
    # and every other tool's count of them is the comparison file's own statement.
    files_real = max(totals["gitleaks"]["known_real"], totals["trufflehog"]["known_real"],
                     detect.get("known_real_files") or 0)
    rows = [
        {"tool": "keyhawk", "findings": keyhawk["findings"], "files": files_real,
         "real": keyhawk["known_real"], "not_a_secret": keyhawk["findings"] - keyhawk["known_real"]},
        {"tool": "gitleaks", "findings": totals["gitleaks"]["findings"], "files": files_real,
         "real": totals["gitleaks"]["known_real"],
         "not_a_secret": totals["gitleaks"]["not_a_secret"]},
        {"tool": "trufflehog", "findings": totals["trufflehog"]["findings"], "files": files_real,
         "real": totals["trufflehog"]["known_real"],
         "not_a_secret": totals["trufflehog"]["not_a_secret"]},
        {"tool": "detect-secrets", "findings": detect["findings"],
         "files": detect.get("known_real_files"), "real": None, "not_a_secret": None},
    ]
    for row in rows:
        if row["real"] is not None and row["real"] + row["not_a_secret"] != row["findings"]:
            raise SystemExit("%s: %d judged real plus %d not a secret is not its %d findings"
                             % (row["tool"], row["real"], row["not_a_secret"], row["findings"]))
    return {"rows": rows, "files_real": files_real,
            "judged": totals["gitleaks"]["findings"] + totals["trufflehog"]["findings"]}


def section_sixteen(measured: dict, run: dict) -> str:
    lines = [BEGIN16, "## The comparison on sixteen repositories, 2026-12-31", ""]
    lines.append("The corpus is %s. Each tool scanned the identical tree once per repository in its "
                 "default configuration; the command for each is in the result file, beside the "
                 "version it was run at." % run["corpus"])
    lines.append("")
    lines.append("| Tool | Findings | Files carrying a real credential | Findings judged real "
                 "| Findings judged not a secret |")
    lines.append("| --- | ---: | ---: | ---: | ---: |")
    for row in measured["rows"]:
        real = "not measured" if row["real"] is None else str(row["real"])
        noise = "not measured" if row["not_a_secret"] is None else str(row["not_a_secret"])
        files = "not measured" if row["files"] in (None, 0) else str(row["files"])
        lines.append("| %s | %s | %s | %s | %s |"
                     % (row["tool"], f"{row['findings']:,}", files, real, noise))
    lines.append("")
    lines.append("Findings are judged by rule and path, and the file records the groups: %d for "
                 "gitleaks and %d for trufflehog, with one finding from every one of the %d groups "
                 "opened and read against %s findings, and the %d private keys opened "
                 "individually." % (run["judgements"]["groups"]["gitleaks"],
                                    run["judgements"]["groups"]["trufflehog"],
                                    run["judgements"]["sampled_reads"],
                                    f"{measured['judged']:,}", measured["files_real"]))
    lines.append("")
    lines.append(run["note"])
    lines.append("")
    lines.append("What each tool caught that the others did not: %s"
                 % run["what_each_caught_that_others_missed"]["known_real"])
    lines.append("")
    lines.append(run["method_limit"])
    lines.append("")
    lines.append("Not measured here, and each one says why:")
    lines.append("")
    for item in run["not_measured"]:
        lines.append("- %s" % item)
    lines.append("")
    lines.append("detect-secrets' recall row comes from %s. A cell that says not measured is not a "
                 "zero." % run["detect_secrets"]["known_real_source"])
    lines.append(END16)
    return "\n".join(lines)


def page_sixteen(measured: dict, run: dict) -> str:
    """The same figures as the section, as the page's own table.

    One source, two targets: the page and bench/RESULTS.md are rendered from the same measure of
    the same file, so a figure cannot live in one and not the other. A claim row that quotes a run
    a reader cannot see is the shape that produced tonight's wrong row.
    """
    lines = [PAGE16_BEGIN,
             '  <h3 class="sys-h3" style="margin-top:var(--sp-5)">The same four tools on sixteen '
             'repositories</h3>',
             '  <div class="invscroll" style="overflow-x:auto"><table class="bench inv"><thead><tr>'
             '<th>tool</th><th>findings</th><th>files with a real credential</th>'
             '<th>judged real</th><th>judged not a secret</th></tr></thead><tbody>']
    for row in measured["rows"]:
        real = "not measured" if row["real"] is None else str(row["real"])
        noise = "not measured" if row["not_a_secret"] is None else str(row["not_a_secret"])
        files = "not measured" if row["files"] in (None, 0) else str(row["files"])
        lines.append('  <tr><td class="fp">%s</td><td class="ln">%s</td><td class="ln">%s</td>'
                     '<td class="ln">%s</td><td class="ln">%s</td></tr>'
                     % (row["tool"], f"{row['findings']:,}", files, real, noise))
    lines.append("  </tbody></table></div>")
    lines.append('  <p class="note" style="max-width:72ch">The corpus is %s. Each tool scanned the identical tree '
                 'once per repository in its default configuration; keyhawk is the version after '
                 'the three narrowings. Findings are judged by rule and path - %d groups for '
                 'gitleaks and %d for trufflehog - and one finding from every one of the %d groups '
                 'was opened and read against %s findings. The %d private keys were opened '
                 'individually.</p>'
                 % (run["corpus"], run["judgements"]["groups"]["gitleaks"],
                    run["judgements"]["groups"]["trufflehog"], run["judgements"]["sampled_reads"],
                    f"{measured['judged']:,}", measured["files_real"]))
    lines.append('  <p class="note" style="max-width:72ch"><b>What the sample cannot show.</b> %s</p>'
                 % run["method_limit"])
    lines.append('  <p class="note" style="max-width:72ch"><b>Not measured, and why.</b> %s '
                 'A cell that says not measured is not a zero: detect-secrets\' recall row was '
                 'measured separately, by re-running it on the three trees that hold the seven '
                 'files and reading which files carry hits.</p>'
                 % " ".join(item[0].upper() + item[1:].rstrip(".") + "." for item in run["not_measured"]))
    lines.append("  " + PAGE16_END)
    return "\n".join(lines)


def detect_secrets_note(run: dict) -> str:
    """The page's sentence about whether detect-secrets finished, generated from its own run.

    This sentence said the tool could not finish the django tree in one pass and that its cell was
    a union of parts. At a 60-second cap that was true; at 300 seconds it finished every tree. A
    hand-written sentence cannot know that, so this one is built from the record: the status, the
    cap, the slowest trees and the finding count.
    """
    detect = run["detect_secrets"]
    timings = detect.get("timings_seconds") or {}
    slowest = sorted(timings.items(), key=lambda kv: kv[1], reverse=True)[:3]
    link = ('<a href="https://github.com/Yelp/detect-secrets">detect-secrets</a>')
    if detect["status"] == "complete":
        when = ", ".join("%s in %d seconds" % (repo.split("/")[-1], seconds)
                         for repo, seconds in slowest)
        text = ("<b>%s finished every tree once the cap was raised.</b> Given %d seconds rather than "
                "%d it finished all %d trees - %s - and its %s findings are one pass per tree."
                % (link, detect["cap_seconds"], detect["previous_cap_seconds"],
                   detect.get("trees") or len(detect["per_repo"]), when,
                   f"{detect['findings']:,}"))
        if detect.get("previous_cap_seconds"):
            text += (" This list used to say it could not finish the django tree in one pass and "
                     "that its cell was a union of scans of the tree's parts, which was true of the "
                     "%d-second cap." % detect["previous_cap_seconds"])
        return text
    return ("<b>%s did not finish every tree.</b> The result file records which trees it did not "
            "finish and why, and a cell it did not produce is recorded as missing rather than as a "
            "zero." % link)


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

    with open(SIXTEEN, encoding="utf-8") as fh:
        run16 = json.load(fh)
    wanted_note = NOTE_BEGIN + detect_secrets_note(run16) + NOTE_END
    measured16 = measure_sixteen(run16)
    wanted16 = section_sixteen(measured16, run16)
    wanted_page = page_sixteen(measured16, run16)
    with open(PAGE, encoding="utf-8") as fh:
        page = fh.read()
    pstart, pend = page.find(PAGE16_BEGIN), page.find(PAGE16_END)
    if pstart < 0 or pend < 0:
        print("FAIL the page has no %s/%s markers" % (PAGE16_BEGIN, PAGE16_END))
        return 1
    current_page = page[pstart:pend + len(PAGE16_END)]
    nstart, nend = page.find(NOTE_BEGIN), page.find(NOTE_END)
    if nstart < 0 or nend < 0:
        print("FAIL the page has no %s/%s markers" % (NOTE_BEGIN, NOTE_END))
        return 1
    current_note = page[nstart:nend + len(NOTE_END)]

    with open(args.doc, encoding="utf-8") as fh:
        text = fh.read()
    start, end = text.find(BEGIN), text.find(END)
    if start < 0 or end < 0:
        print("FAIL the comparison section has no %s/%s markers, so nothing can be generated "
              "into it" % (BEGIN, END))
        return 1
    current = text[start:end + len(END)]
    start16, end16 = text.find(BEGIN16), text.find(END16)
    if start16 < 0 or end16 < 0:
        print("FAIL the sixteen-repository section has no %s/%s markers" % (BEGIN16, END16))
        return 1
    current16 = text[start16:end16 + len(END16)]

    if args.check:
        if current_note != wanted_note:
            print("FAIL the page's detect-secrets completion sentence is not the result file's "
                  "status")
            print("  page:   " + current_note[:200])
            print("  record: " + wanted_note[:200])
            return 1
        if current_page != wanted_page:
            print("FAIL the page's sixteen-repository table is not the result file")
            for line in [l for l in current_page.splitlines() if l not in wanted_page.splitlines()][:4]:
                print("  page: " + line[:200])
            return 1
        if current16 != wanted16:
            print("FAIL the sixteen-repository section does not match %s"
                  % os.path.relpath(SIXTEEN, ROOT))
            for line in [l for l in current16.splitlines() if l not in wanted16.splitlines()][:6]:
                print("  document: " + line[:200])
            return 1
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

    changed = False
    if current_note != wanted_note:
        atomic_io.write_text(PAGE, page[:nstart] + wanted_note + page[nend + len(NOTE_END):])
        print("wrote the page's detect-secrets sentence from %s"
              % os.path.relpath(SIXTEEN, ROOT))
        page = open(PAGE, encoding="utf-8").read()
        pstart, pend = page.find(PAGE16_BEGIN), page.find(PAGE16_END)
        current_page = page[pstart:pend + len(PAGE16_END)]
    if current_page != wanted_page:
        atomic_io.write_text(PAGE, page[:pstart] + wanted_page + page[pend + len(PAGE16_END):])
        print("wrote the page's sixteen-repository table from %s"
              % os.path.relpath(SIXTEEN, ROOT))
    if current16 != wanted16:
        text = text[:start16] + wanted16 + text[end16 + len(END16):]
        start, end = text.find(BEGIN), text.find(END)
        changed = True
    if text[start:end + len(END)] != wanted:
        text = text[:start] + wanted + text[end + len(END):]
        changed = True
    if changed:
        atomic_io.write_text(args.doc, text)
        print("wrote the comparison sections from %s and %s"
              % (os.path.relpath(RESULTS, ROOT), os.path.relpath(SIXTEEN, ROOT)))
    else:
        print("the comparison sections already match %s and %s"
              % (os.path.relpath(RESULTS, ROOT), os.path.relpath(SIXTEEN, ROOT)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
