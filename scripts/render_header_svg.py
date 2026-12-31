#!/usr/bin/env python3
"""The hero image is a figure too, so it is generated from the run and checked against it.

docs/img/keyhawk-header.svg is the first thing a visitor to the repository sees, and it
carried "OF 16 FINDINGS / 12,509 FILES SCANNED / SIX PUBLIC REPOS / 1 FALSE POSITIVE"
long after the corpus grew to eighteen findings on 12,590 files across ten repositories
and its last false positive left the run. Nothing read the file, so nothing failed: the
README's alt text had been updated to 12,590 while the picture beside it had not.

So the image is written by this script from bench/results/public.json and
bench/labels.json, its alt sentence is written by the same script, and --check fails when
the committed image or the README's alt text disagrees with the run.

    python3 scripts/render_header_svg.py            # write the image
    python3 scripts/render_header_svg.py --check    # fail if it is not the run's figures
    python3 scripts/render_header_svg.py --check --svg /tmp/old.svg   # prove it fails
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
RESULTS = os.path.join(ROOT, "bench", "results", "public.json")
SVG = os.path.join(ROOT, "docs", "img", "keyhawk-header.svg")
README = os.path.join(ROOT, "README.md")

WORDS = ("zero one two three four five six seven eight nine ten eleven twelve thirteen "
         "fourteen fifteen sixteen seventeen eighteen nineteen twenty").split()

TEMPLATE = """<svg xmlns="http://www.w3.org/2000/svg" width="940" height="240" viewBox="0 0 940 240">
  <rect width="940" height="240" fill="#F2F5F5"/>
  <rect x="0" y="0" width="940" height="3" fill="#0E7C86"/>
  <text x="40" y="58" fill="#0E2A2F" font-size="34" font-weight="700" letter-spacing="-1" font-family="'Archivo',system-ui,-apple-system,'Segoe UI',sans-serif">keyhawk</text>
  <text x="40" y="82" fill="#5D7478" font-size="13.5" font-family="'Archivo',system-ui,-apple-system,'Segoe UI',sans-serif">Secret scanning that publishes its own error rate, and never sends a found secret anywhere.</text>
  <g font-family="'JetBrains Mono',ui-monospace,Menlo,monospace">
        <rect x="40" y="100" width="276" height="104" fill="#FBFCFC" stroke="#BFCBCD"/>
    <text x="60" y="152" fill="#0E2A2F" font-size="38" font-weight="700">{real}</text>
    <text x="60" y="176" fill="#5D7478" font-size="11.5" letter-spacing="0.8">REAL SECRETS FOUND</text>
    <text x="60" y="192" fill="#5D7478" font-size="11.5" letter-spacing="0.8">OF {findings} FINDINGS</text>
    <animate attributeName="opacity" from="0" to="1" dur="0.45s" begin="0.15s" fill="freeze"/>
    <rect x="332" y="100" width="276" height="104" fill="#FBFCFC" stroke="#BFCBCD"/>
    <text x="352" y="152" fill="#0E2A2F" font-size="38" font-weight="700">{files}</text>
    <text x="352" y="176" fill="#5D7478" font-size="11.5" letter-spacing="0.8">FILES SCANNED</text>
    <text x="352" y="192" fill="#5D7478" font-size="11.5" letter-spacing="0.8">{repos_word} PUBLIC REPOS</text>
    <animate attributeName="opacity" from="0" to="1" dur="0.45s" begin="0.5s" fill="freeze"/>
    <rect x="624" y="100" width="276" height="104" fill="#FBFCFC" stroke="#BFCBCD"/>
    <text x="644" y="152" fill="#0E7C86" font-size="38" font-weight="700">{not_a_secret}</text>
    <text x="644" y="176" fill="#5D7478" font-size="11.5" letter-spacing="0.8">NOT A SECRET</text>
    <text x="644" y="192" fill="#5D7478" font-size="11.5" letter-spacing="0.8">ACROSS {findings} FINDINGS</text>
    <animate attributeName="opacity" from="0" to="1" dur="0.45s" begin="0.85s" fill="freeze"/>
  </g>
  <text x="40" y="228" fill="#5D7478" font-size="11.5" font-family="'JetBrains Mono',ui-monospace,Menlo,monospace">every figure comes from a committed result file in this repository \u00b7 samrudh2006.github.io/keyhawk/</text>
</svg>
"""


def figures(results: str = RESULTS) -> dict:
    """The four numbers the image states, all of them read from the committed run."""
    run = json.load(open(results, encoding="utf-8"))
    judged: dict[str, int] = {}
    for repo in run["repos"]:
        for finding in repo["findings"]:
            judged[finding.get("judged")] = judged.get(finding.get("judged"), 0) + 1
    totals = run["totals"]
    if sum(judged.values()) != totals["findings"]:
        raise SystemExit("the judged findings do not add up to the run's %d findings" % totals["findings"])
    repos = totals["repos"]
    return {
        "real": judged.get("known-real", 0),
        "findings": totals["findings"],
        "files": f"{totals['files']:,}",
        "repos_word": WORDS[repos].upper() if repos < len(WORDS) else str(repos),
        # The third card used to draw the false-positive count, which is now zero while one
        # finding is a real finding that is not a credential. A picture that says "0 false
        # positive" beside a page that says one of six is not a secret is not wrong about either
        # number - it is drawing a different question. It draws what the page says.
        "not_a_secret": judged.get("not-a-secret", 0),
    }


def alt_sentence(f: dict) -> str:
    """The image's alt text, so the words beside the picture cannot drift from it either."""
    not_a_secret = f["not_a_secret"]
    if not_a_secret == 0:
        tail = "and nothing that is not a credential"
    elif not_a_secret == 1:
        tail = "and one finding that is not a credential"
    else:
        tail = "and %d findings that are not credentials" % not_a_secret
    return "keyhawk: %d real secrets found %s across %s files from %s public repositories" % (
        f["real"], tail, f["files"], f["repos_word"].lower())


def render(f: dict) -> str:
    return TEMPLATE.format(**f)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--svg", default=SVG)
    ap.add_argument("--readme", default=README)
    ap.add_argument("--results", default=RESULTS)
    args = ap.parse_args(argv)

    f = figures(args.results)
    want = render(f)
    alt = alt_sentence(f)
    failures: list[str] = []

    if args.check:
        have = open(args.svg, encoding="utf-8").read()
        if have != want:
            failures.append("%s is not the run's figures: the image states %s and the run says %s"
                            % (os.path.relpath(args.svg, ROOT), _stated(have), _stated(want)))
        readme = open(args.readme, encoding="utf-8").read()
        if alt not in readme:
            failures.append("README.md does not carry the image's own alt sentence %r" % alt)
        for failure in failures:
            print("FAIL " + failure)
        if failures:
            return 1
        print("the hero image states the run's figures (%s) and README.md repeats them" % _stated(want))
        return 0

    atomic_io.write_text(args.svg, want)
    readme = open(args.readme, encoding="utf-8").read()
    if alt not in readme:
        print("note: README.md alt text does not yet read %r" % alt)
    print("wrote %s: %s" % (os.path.relpath(args.svg, ROOT), _stated(want)))
    return 0


def _stated(svg: str) -> str:
    """What an image states, in words, so a failure says both sides instead of a diff."""
    import re
    big = re.findall(r'font-size="38" font-weight="700">([^<]*)<', svg)
    findings = re.search(r"OF (\d+) FINDINGS", svg)
    repos = re.search(r">([A-Z]+) PUBLIC REPOS<", svg)
    return "%s real of %s findings, %s files, %s public repositories, %s false positive" % (
        big[0] if big else "?", findings.group(1) if findings else "?",
        big[1] if len(big) > 1 else "?", (repos.group(1).lower() if repos else "?"),
        big[2] if len(big) > 2 else "?")


if __name__ == "__main__":
    sys.exit(main())
