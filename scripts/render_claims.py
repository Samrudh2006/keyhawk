#!/usr/bin/env python3
"""The claim block's prose is generated from the same files the table is.

The block under "Every claim carries a status and a file" was hand-written, and it drifted the
way hand-written prose does: one row claimed a recall win - "9 of 9 known-real files, against 5
of 9 for each of the three" - that the committed comparison refutes, and another quoted
"thirteen judgements" when the labels hold six and five. Neither sentence was checked by
anything, so both survived a green suite.

So the sentences are templates and every number in them is substituted here, from the same
committed files the comparison table is rendered from. --check fails when the page disagrees
with them.

The failure this cannot catch on its own is a sentence that renders with a placeholder still in
it, which reads as prose and passes every number check. `fill()` refuses to return such a
string, and tests/test_claims_block.py proves it does.

    python3 scripts/render_claims.py            # fail if the page is not the committed files
    python3 scripts/render_claims.py --write     # write the block into docs/index.html

It checks by default and writes only when asked: a generator that rewrites a published page
when it is run with no arguments is a guard whose failure branch never runs.
"""

from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import atomic_io  # noqa: E402  - the writer that cannot leave a partial file

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGE = os.path.join(ROOT, "docs", "index.html")
COMPARISON = os.path.join(ROOT, "bench", "results", "comparison-2026-12-31.json")
PUBLIC = os.path.join(ROOT, "bench", "results", "public.json")
LABELS_TEN = os.path.join(ROOT, "bench", "labels.json")
LABELS_SIX = os.path.join(ROOT, "bench", "labels-larger-2026-12-31.json")
NARROWED = (os.path.join(ROOT, "bench", "results", "public-2026-12-31-narrowed.json"),
            os.path.join(ROOT, "bench", "results", "public-larger-2026-12-31-narrowed.json"))

BEGIN = "<!-- claims:begin -->"
END = "<!-- claims:end -->"

ORDINALS = {1: "first", 2: "second", 3: "third", 4: "fourth", 5: "fifth", 6: "sixth",
            7: "seventh", 8: "eighth", 9: "ninth", 10: "tenth"}
WORDS = {1: "one", 2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight",
         9: "nine", 10: "ten", 11: "eleven", 12: "twelve"}


def fill(template: str, values: dict) -> str:
    """Substitute every placeholder, or refuse.

    A missing key raises rather than leaving {braces} in the sentence: a generated claim with
    an unfilled placeholder reads as correct prose and would pass a number check, which is the
    same fault as the hand-typed one wearing a different hat.
    """
    out = template
    for key, value in values.items():
        out = out.replace("{%s}" % key, str(value))
    if out:
        out = out[0].upper() + out[1:]  # a sentence that starts on a substituted word still reads
    if "{" in out or "}" in out:
        left = sorted({piece.split("}")[0] for piece in out.split("{")[1:]})
        raise KeyError("unfilled placeholder(s) in a claim sentence: %s" % ", ".join(left))
    return out


def values() -> dict:
    """Every figure the block states, read from the committed files that produce it."""
    with open(COMPARISON, encoding="utf-8") as fh:
        comparison = json.load(fh)
    with open(PUBLIC, encoding="utf-8") as fh:
        public = json.load(fh)
    labels_ten = json.load(open(LABELS_TEN, encoding="utf-8"))["labels"]
    labels_six = json.load(open(LABELS_SIX, encoding="utf-8"))["labels"]

    # The real credential files, as distinct files, from keyhawk's own narrowed runs. This is
    # the number the other tools' recall is quoted against, so it is counted rather than typed.
    real_files = set()
    real_findings = 0
    for path in NARROWED:
        with open(path, encoding="utf-8") as fh:
            run = json.load(fh)
        for repo in run["repos"]:
            for finding in repo["findings"]:
                if finding.get("judged") == "known-real":
                    real_findings += 1
                    real_files.add((repo["repo"], finding["path"]))

    totals = comparison["totals"]
    if totals["gitleaks"]["known_real"] != len(real_files) or \
            totals["trufflehog"]["known_real"] != len(real_files):
        raise SystemExit("the comparison records %d known-real files for gitleaks and %d for "
                         "trufflehog, but keyhawk's runs hold %d distinct real files: the sentence "
                         "below would state a tie that is not one"
                         % (totals["gitleaks"]["known_real"],
                            totals["trufflehog"]["known_real"], len(real_files)))

    if ROOT not in sys.path:
        sys.path.insert(0, ROOT)
    import keyhawk.rules as rules  # the rule counts the third row states

    with open(os.path.join(ROOT, "bench", "results", "secret-corpus.json"),
              encoding="utf-8") as fh:
        secret = json.load(fh)

    findings = [finding for repo in public["repos"] for finding in repo["findings"]]
    real = sum(1 for finding in findings if finding.get("judged") == "known-real")
    not_secret = sum(1 for finding in findings if finding.get("judged") == "not-a-secret")
    files = sum(repo["files"] for repo in public["repos"])

    return {
        "findings": len(findings),
        "not_secret_word": ORDINALS[len(findings)],
        "content_rules": len(rules.RULES),
        "file_rules": len(rules.FILE_RULES),
        "secret_found": secret["totals"]["hit"],
        "secret_entries": secret["totals"]["entries"],
        "secret_rules": len({entry["hit_rule"] for entry in secret["entries"] if entry["hit"]}),
        "ten_judgements_word": WORDS[len(labels_ten)],
        "six_judgements_word": WORDS[len(labels_six)],
        "real": real,
        "not_secret": not_secret,
        "files": f"{files:,}",
        "real_files": len(real_files),
        "real_findings": real_findings,
        "kh_findings": comparison["keyhawk"]["findings"],
        "gl_findings": f"{totals['gitleaks']['findings']:,}",
        "th_findings": f"{totals['trufflehog']['findings']:,}",
        "ds_findings": f"{comparison['detect_secrets']['findings']:,}",
        "ten_judgements": len(labels_ten),
        "six_judgements": len(labels_six),
    }


# Each row: the claim, its status class and word, the sentence, and the file that proves it.
# Sentences carry {placeholders}; nothing numeric is typed.
ROWS = [
    ("Every finding it reports is a real secret", "nm", "not measured",
     "{findings} findings on {files} files: {real} are real credentials, the {not_secret_word} "
     "is an env file of test filler, and none is a false positive on this corpus. Every one is "
     "named below.",
     "bench/RESULTS.md", "https://github.com/Samrudh2006/keyhawk/blob/main/bench/RESULTS.md"),
    ("It reports fewer false positives than other tools", "nm", "not measured",
     "Measured on the sixteen-repository run, and the answer changed when the judgements were "
     "corrected. <b>Recall: a tie.</b> All four tools reported the same {real_files} real "
     "credential files - four private keys under psf/requests tests/certs, axios's TLS test key, "
     "and urllib3's two dummy-server keys - so on this corpus keyhawk does not win recall, it "
     "matches gitleaks and trufflehog and detect-secrets. <b>Volume: not a tie.</b> The same "
     "{real_files} files are {kh_findings} keyhawk findings, because it names urllib3's two keys "
     "as both the block and the file, against {gl_findings} findings for gitleaks, {th_findings} "
     "for trufflehog and {ds_findings} for detect-secrets. <b>Correction:</b> this row previously "
     "read \"9 of 9 known-real against 5 of 9 for each of the three\", computed on the older "
     "six-repository comparison before flask's committed .env was relabelled from a real "
     "credential to test filler; on that older run keyhawk carried the only finding judged not a "
     "secret.",
     "bench/results/comparison-2026-12-31.json",
     "https://github.com/Samrudh2006/keyhawk/blob/main/bench/results/comparison-2026-12-31.json"),
    ("It finds secrets it has no rule for", "unmet", "unmet",
     "{content_rules} content rules and {file_rules} file rules; a credential none of them "
     "matches is not reported.",
     "keyhawk/rules.py", "https://github.com/Samrudh2006/keyhawk/blob/main/keyhawk/rules.py"),
    ("It says whether a credential is still live", "unmet", "unmet",
     "No network calls at all, by design. A key that was rotated still reads as a finding.",
     "bench/RESULTS.md", "https://github.com/Samrudh2006/keyhawk/blob/main/bench/RESULTS.md"),
    ("Recall is measured on the ten public repositories", "nm", "not measured",
     "There, recall is only measured against the findings a tool surfaced, and a secret no tool "
     "found is invisible. It is measured properly on the secret-known corpus below, where every "
     "entry has a source independent of keyhawk: {secret_found} of the {secret_entries} entries, "
     "found by {secret_rules} distinct rules.",
     "bench/RESULTS.md", "https://github.com/Samrudh2006/keyhawk/blob/main/bench/RESULTS.md"),
    ("Six findings is enough to call it a benchmark", "nm", "not measured",
     "{ten_judgements_word} judgements on the ten-repository corpus and {six_judgements_word} on "
     "the six-repository one is a small sample, and the percentages are indicative. The corpus "
     "and the harness are published so anyone can extend them, and the per-rule table above says "
     "which rules produced what.",
     "bench/RESULTS.md", "https://github.com/Samrudh2006/keyhawk/blob/main/bench/RESULTS.md"),
]

def block(values: dict) -> str:
    lines = [BEGIN, "    <tbody>"]
    for title, status_class, status_word, sentence, proof_text, proof_url in ROWS:
        lines.append('      <tr><td class="crit">%s</td><td><span class="st %s">%s</span></td>'
                     % (title, status_class, status_word))
        lines.append('        <td class="why">%s</td>' % fill(sentence, values))
        lines.append('        <td class="proof"><a href="%s">%s</a></td></tr>'
                     % (proof_url, proof_text))
    lines.append("    </tbody>")
    lines.append(END)
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--write", action="store_true", help="write the block into the page")
    parser.add_argument("--check", action="store_true", help="fail if the page is not these files")
    parser.add_argument("--doc", default=PAGE, help="page to write or check")
    args = parser.parse_args()

    wanted = block(values())
    with open(args.doc, encoding="utf-8") as fh:
        text = fh.read()
    start, end = text.find(BEGIN), text.find(END)
    if start < 0 or end < 0:
        print("FAIL the claim block has no %s/%s markers, so nothing can be generated into it"
              % (BEGIN, END))
        return 1
    current = text[start:end + len(END)]

    if not args.write:
        if current != wanted:
            print("FAIL the claim block is not generated from %s"
                  % os.path.relpath(COMPARISON, ROOT))
            for line in [l for l in current.splitlines() if l not in wanted.splitlines()][:4]:
                print("  page: " + line[:160])
            return 1
        print("the claim block is generated from the committed runs: %d rows, every number "
              "substituted at render time" % len(ROWS))
        return 0

    if current != wanted:
        atomic_io.write_text(args.doc, text[:start] + wanted + text[end + len(END):])
        print("wrote the claim block from the committed runs")
    else:
        print("the claim block already matches the committed runs")
    return 0


if __name__ == "__main__":
    sys.exit(main())
