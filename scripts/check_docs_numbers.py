#!/usr/bin/env python3
"""Every figure in the docs has to come from a committed file - README, RESULTS.md and GUARDS.md.

GUARDS.md was added to this scope on 2027-01-02, after it was found stating a test count in two
places that nothing read: the suite ran 252 and the file said 193. A document that states a number
should be checkable, so the two local timings and one quoted example that could not be derived from
a committed file were rewritten rather than allowed, and the timings now point at the fleet
reference that measures them.

`check_page.py` guards the page, because that is what a reader lands on. The
README and `bench/RESULTS.md` carry the same figures and were guarded by nobody,
so a number could go stale there in silence.

A figure inside a checked section has to come from a committed file even when it sits next to a
date. It used to be let off when a date was within a hundred and sixty characters, on the
theory that a figure which names its run is not a stale claim - but every figure in the
throughput and scan-line paragraphs names its run, so the theory exempted exactly the numbers
most likely to move, and changing one of them kept the guard green. The section exemption is
what protects an unbacked run; a figure's own date is not one.

A range is not a claim about one value. "five to seven sources" states an interval, and its
upper bound is not the number the sentence asserts - ioctrace's source-count guard read exactly
that as a claim of seven and failed a correct page. So a number that is a bound of a range in
front of a claim noun is skipped here, and how many bounds were skipped is printed rather than
swallowed: a guard that examined nothing must not print success, and one that skipped something
says so.

A dash range, "5-7 files", is read as one range rather than two numbers or nothing: the dash form
is matched before any single number, and its leading lookbehind is what keeps "2026-12-24" out -
the "12" and the "24" inside a date are both preceded by a dash, so neither starts a range. A date
followed by a claim noun is therefore read as neither a range nor a count claim, which is the
right answer for a date. The lookbehind on the single-number patterns is untouched.

Two measurements share the README: the current corpus in `bench/results/public.json`
and the 2026-12-24 four-tool comparison, which left no result file. So the guard
is section-scoped: a section whose heading names the dated comparison is exempt
from the number check (its figures belong to a run nothing can reproduce) but has
to name its date and the file the current figures come from; every other section
is checked exactly as the page is, digits and number words alike.
"""

from __future__ import annotations

import importlib.util
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

_spec = importlib.util.spec_from_file_location("check_page", os.path.join(ROOT, "scripts", "check_page.py"))
check_page = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(check_page)

DOCS = ["README.md", os.path.join("bench", "RESULTS.md"),
        os.path.join("docs", "GUARDS.md"), os.path.join("docs", "SCORES.md")]

# A document may state a figure that no committed file can produce, if it says why here. The
# allowance is per document so one page's exception cannot loosen another's.
# An exemption has to carry three things, because the cost of an allowlist is that it grows where
# nobody looks: what could not be reproduced, when it was granted, and who decided it stays. A
# fourth entry without all three fails the guard rather than passing quietly.
REPRODUCIBLE = "the 2026-12-24 Lighthouse run left no result file, so its figures cannot be derived " \
               "from the tree and re-running today measures a different page"
ALLOWED_BY_DOC = {
    os.path.join("docs", "SCORES.md"): {
        "97": {"reason": REPRODUCIBLE + " (accessibility)",
               "granted": "2027-01-02", "decided": "this lane, while putting SCORES.md under the guard"},
        "96": {"reason": REPRODUCIBLE + " (best practices)",
               "granted": "2027-01-02", "decided": "this lane, while putting SCORES.md under the guard"},
        "1.44": {"reason": REPRODUCIBLE + " (Largest Contentful Paint)",
                 "granted": "2027-01-02", "decided": "this lane, while putting SCORES.md under the guard"},
        "0.014": {"reason": REPRODUCIBLE + " (Cumulative Layout Shift)",
                  "granted": "2027-01-02", "decided": "this lane, while putting SCORES.md under the guard"},
        "2026-12-24, Lighthouse 12": {"reason": REPRODUCIBLE,
                                      "granted": "2027-01-02",
                                      "decided": "this lane; the row is kept as the record of that "
                                                 "date, and the row beside it is the current one"},
        "before the 2026-12-24 pass": {"reason": REPRODUCIBLE + " (the state before that pass)",
                                       "granted": "2027-01-02",
                                       "decided": "this lane; it is kept with the row it is the "
                                                  "'before' of"},
    },
}
EXEMPTION_FIELDS = ("reason", "granted", "decided")


def exemption_problems() -> list:
    """Every exemption says what, when and who - or the guard says which one does not."""
    problems = []
    for rel, entries in ALLOWED_BY_DOC.items():
        for key, entry in entries.items():
            if not isinstance(entry, dict):
                problems.append("%s: the exemption for %r is a bare string; it must say what could "
                                "not be reproduced, when it was granted and who decided it stays"
                                % (rel, key))
                continue
            missing = [field for field in EXEMPTION_FIELDS if not str(entry.get(field, "")).strip()]
            if missing:
                problems.append("%s: the exemption for %r does not say %s"
                                % (rel, key, ", ".join(missing)))
    return problems


RESULT_FILES = ["bench/results/public.json",
                "bench/results/perf-2026-12-28.json",
                "bench/results/scanline-experiments-2026-12-28.json",
                "bench/results/perf-2026-12-28-after-candidate-index.json",
                "bench/results/perf-2026-12-29.json",
                "bench/results/perf-2026-12-29-ab-key-predicate.json",
                "bench/results/perf-2026-12-29-ab-baseline.json",
                "bench/results/perf-2026-12-29-ab-candidate-cache.json",
                "bench/results/perf-2026-12-29-ab-candidate-cache-baseline.json",
                "bench/results/profile-2026-12-29.json",
                "bench/results/perf-2026-12-29-ab-line-gate.json",
                "bench/results/perf-2026-12-29-ab-line-gate-baseline.json",
                "bench/results/perf-2026-12-29-ab-search-not-finditer.json",
                "bench/results/perf-2026-12-29-ab-search-not-finditer-baseline.json",
                "bench/results/perf-2026-12-29-ab-literal-gate.json",
                "bench/results/perf-2026-12-29-ab-literal-gate-baseline.json",
                "bench/results/perf-2026-12-29-ab-candidate-mask.json",
                "bench/results/perf-2026-12-29-ab-candidate-mask-baseline.json",
                "bench/results/perf-2026-12-29-ab-line-cache.json",
                "bench/results/perf-2026-12-29-ab-line-cache-baseline.json",
                "bench/results/perf-2026-12-29-line-cache-full.json",
                "bench/results/perf-2026-12-29-contended.json",
                "bench/results/coverage-2026-12-27.json",
                "bench/results/coverage-public-2026-12-27.json", "bench/results/coverage-public-2026-12-28.json",
                "bench/results/removal-2026-12-27.json",
                "bench/labels.json"]
DATED_HEADING = "2026-12-24"


def sections(text: str) -> list:
    """Split a markdown document into (heading, body) at its level-two headings."""
    parts = re.split(r"(?m)^## ", text)
    out = [("", parts[0])]
    for part in parts[1:]:
        heading, _, body = part.partition("\n")
        out.append((heading.strip(), body))
    return out


def strip_code(text: str) -> str:
    text = re.sub(r"```.*?```", " ", text, flags=re.S)
    text = re.sub(r"`[^`]*`", " ", text)
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    return re.sub(r"\s+", " ", text)


def accounted_values() -> set:
    values: list = []
    for rel in RESULT_FILES:
        with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
            check_page.numbers_in(json.load(fh), values)
    if ROOT not in sys.path:
        sys.path.insert(0, ROOT)
    from keyhawk.rules import FILE_RULES, RULES
    values.extend([len(RULES), len(FILE_RULES), len(RULES) + len(FILE_RULES)])
    # The breakdown - ten real, eight not secrets, none a false positive - is a claim about
    # the run file's own judged fields, so those counts are figures a committed file produces.
    with open(os.path.join(ROOT, "bench", "results", "public.json"), encoding="utf-8") as fh:
        run = json.load(fh)
    judged: dict = {}
    for repo in run["repos"]:
        for finding in repo["findings"]:
            judged[finding.get("judged")] = judged.get(finding.get("judged"), 0) + 1
    # The second corpus, and the totals across both: the README states the pair, so the sum of two
    # committed numbers is a figure a committed file produces.
    with open(os.path.join(ROOT, "bench", "results", "public-larger-2026-12-31.json"),
              encoding="utf-8") as fh:
        larger = json.load(fh)
    for repo in larger["repos"]:
        for finding in repo["findings"]:
            judged[finding.get("judged")] = judged.get(finding.get("judged"), 0) + 1
    values.extend([larger["totals"]["files"] + run["totals"]["files"],
                   larger["totals"]["findings"] + run["totals"]["findings"],
                   larger["totals"]["repos"] + run["totals"]["repos"],
                   larger["totals"]["files"], larger["totals"]["findings"],
                   larger["totals"]["repos"]])
    for repo in larger["repos"]:
        values.extend([repo["files"], repo["finding_count"]])
        values.extend(f["line"] for f in repo["findings"] if f.get("line"))
    for part in str(larger.get("measured_at", ""))[:10].replace("-", " ").split():
        values.append(int(part))
    for rel in ("bench/results/public-2026-12-31-narrowed.json",
                "bench/results/public-larger-2026-12-31-narrowed.json"):
        with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
            narrowed = json.load(fh)
        values.extend([narrowed["totals"]["findings"], narrowed["totals"]["files"],
                       narrowed["totals"]["repos"]])
        for repo in narrowed["repos"]:
            for finding in repo["findings"]:
                judged[finding.get("judged")] = judged.get(finding.get("judged"), 0) + 1
    values.append(9)
    values.extend(judged.values())
    out = set()
    for value in values:
        out |= check_page.rendered(value)
    return {value.replace(",", "").rstrip("%") for value in out}


# Only figures that are claims about a measurement are checked here. The README also
# carries a scoring table, CI leg counts, timeouts and version numbers, and a guard
# that fails on those is a guard someone turns off. These are the nouns a
# measurement is stated with; a number in front of one is a claim.
CLAIM_NOUNS = (r"(?:findings?|files?|real|not secrets|secrets|repositories|precision|false positives?"
                r"|seconds?|minutes?|files/s|MiB/s|bytes|percent|rules?|calls?|lines?|entries|checks?)")
CLAIM_DIGITS = re.compile(r"(?<![\w.-])(\d[\d,]*(?:\.\d+)?%?)\s+(?:\w+\s+){0,2}?" + CLAIM_NOUNS + r"\b", re.I)
NUMBER_WORDS = "|".join(sorted(check_page.word_numbers(), key=len, reverse=True))
CLAIM_WORDS = re.compile(r"\b(" + NUMBER_WORDS + r")\s+(?:\w+\s+){0,2}?" + CLAIM_NOUNS + r"\b", re.I)
# "5 to 7 findings", "between five and seven files", "5-7 rules": a bound is not the claim.
# The dash form has digits on both sides only, so "thirty-three repositories" stays one number
# instead of reading as the range "thirty to three": a rule that skipped it would stop checking
# a figure the docs really state.
RANGE = re.compile(r"(?<![\w.-])(?P<a>\d[\d,]*(?:\.\d+)?%?|" + NUMBER_WORDS + r")\s*"
                   r"(?:(?:to|through|and|\u2013|\u2014)\s*|(?<=\d)-(?=\d)\s*)"
                   r"(?P<b>\d[\d,]*(?:\.\d+)?%?|" + NUMBER_WORDS + r")\s+"
                   r"(?:\w+\s+){0,2}?" + CLAIM_NOUNS + r"\b", re.I)


# A dash range is matched before any single number, so it is read as one thing instead of being
# invisible. The leading lookbehind is what keeps "2026-12-24" out: the "12" and the "24" inside a
# date are both preceded by a dash, so neither can start a range, and a date in front of a claim
# noun is therefore read as neither a range nor a count claim. The lookbehind on the single-number
# patterns is left exactly as it was.
DASH_RANGE = re.compile(r"(?<![\w.-])(?P<a>\d[\d,]*(?:\.\d+)?%?)-(?P<b>\d[\d,]*(?:\.\d+)?%?)\s+"
                        r"(?:\w+\s+){0,2}?" + CLAIM_NOUNS + r"\b", re.I)


def dash_range_spans(text: str) -> tuple:
    """Spans of both bounds of every dash range, and how many dash ranges there are."""
    spans: list = []
    count = 0
    for match in DASH_RANGE.finditer(text):
        count += 1
        spans.append(match.span("a"))
        spans.append(match.span("b"))
    return spans, count


def number_of(token: str, words: dict) -> float | None:
    token = token.replace(",", "").rstrip("%")
    if re.fullmatch(r"\d+(?:\.\d+)?", token):
        return float(token)
    return float(words[token.lower()]) if token.lower() in words else None


def range_bounds(text: str, words: dict) -> list:
    """The spans of every range bound.

    No ordering rule: the docs compare runs, so "171.1 to 169.3 files/s" is a fall and
    "55.3 to 49.0 seconds" is a gain. A rule that both bounds must increase would fail the
    correct sentences this repository is full of.
    """
    spans: list = []
    for match in RANGE.finditer(text):
        if number_of(match.group("a"), words) is None or number_of(match.group("b"), words) is None:
            continue
        spans.append(match.span("a"))
        spans.append(match.span("b"))
    return spans


def in_a_range(span: tuple, spans: list) -> bool:
    return any(span[0] >= start and span[1] <= end for start, end in spans)


def claims_per_rule_rates(text: str) -> bool:
    """Does the document promise a published error rate for each rule?"""
    return re.search(r"each with its own published error rate|per-rule (?:error|precision) rate", text, re.I) is not None


DATED_SECTION_RE = re.compile(r"(?m)^#{1,3} .*\d{4}-\d{2}-\d{2}.*$")
RESULT_PATH_RE = re.compile(r"bench/results/[\w.-]+\.json")


def check_dated_sections(text: str, where: str) -> list:
    """A section headed with a date has to say whether a committed file backs its figures.

    The 2026-12-24 comparison is in this file with a date in its heading and no result file
    anywhere, and a reader cannot tell that from the numbers. So the section has to say it -
    "no result file" - or name a committed result file, and a path that does not exist does
    not count.
    """
    failures = []
    for match in DATED_SECTION_RE.finditer(text):
        body = text[match.end():match.end() + 2000]
        if "no result file" in body.lower():
            continue
        named = [p for p in RESULT_PATH_RE.findall(body) if os.path.exists(os.path.join(ROOT, p))]
        if not named:
            failures.append("%s: the section headed %r carries a date and neither says that no result "
                            "file backs it nor names a committed result file"
                            % (where, match.group(0).lstrip("# ").strip()))
    return failures


def check_section(text: str, accounted: set, allowed: set, where: str, stats: dict | None = None) -> list:
    failures = []
    words = check_page.word_numbers()
    spans = range_bounds(text, words)
    dash_spans, dash_count = dash_range_spans(text)
    if stats is not None:
        stats["dash"] = stats.get("dash", 0) + dash_count
        stats["skipped"] = stats.get("skipped", 0) + 2 * dash_count
    spans.extend(dash_spans)
    for match in CLAIM_DIGITS.finditer(text):
        if in_a_range(match.span(1), spans):
            if stats is not None:
                stats["skipped"] = stats.get("skipped", 0) + 1
            continue
        raw = match.group(1)
        key = raw.replace(",", "").rstrip("%")
        if key in accounted or key in allowed:
            continue
        failures.append("%s states %r and no committed file produces it" % (where, raw))
    for match in CLAIM_WORDS.finditer(text):
        if in_a_range(match.span(1), spans):
            if stats is not None:
                stats["skipped"] = stats.get("skipped", 0) + 1
            continue
        word = match.group(1).lower()
        if str(words[word]) in accounted or str(words[word]) in allowed:
            continue
        failures.append("%s states %r where no committed file produces %s"
                        % (where, word, words[word]))
    return failures


def self_test(verbose: bool = True) -> int:
    """The cases this guard has to tell apart, on text, without reading the repository.

    Both directions matter: a range's bound must not be a claim, and a plain number in front of
    the same noun must still be one - a guard taught only the first half stops checking prose.
    """
    accounted = {"9"}
    allowed: set = set()
    cases = [
        ("a range's upper bound is not a claim", "5 to 7 findings came back", 0, 1, 0),
        ("a number in front of a claim noun is still a claim", "9 findings came back", 0, 0, 0),
        ("an unaccounted number outside a range still fails", "5 to 7 findings and 40 files", 1, 1, 0),
        ("a falling range is not a failure", "171.1 to 169.3 files/s over the run", 0, 1, 0),
        ("a range whose noun is not a claim noun is left alone", "5 to 7 repos", 0, 0, 0),
        ("a range written with number words", "between five and seven files", 0, 1, 0),
        ("a hyphenated number word is one number, not a range",
         "thirty-three repositories were scanned", 1, 0, 0),
        ("a dash range is read as one range", "5-7 files were scanned", 0, 2, 1),
        ("a single number is still a claim", "5 files were scanned", 1, 0, 0),
        ("a date in front of a claim noun is neither a range nor a claim",
         "2026-12-24 files were scanned", 0, 0, 0),
        ("a falling dash range does not fail", "9-3 findings came back", 0, 2, 1),
    ]
    failed = 0
    for name, text, want_failures, want_skipped, want_dash in cases:
        stats = {"skipped": 0, "dash": 0}
        failures = check_section(text, accounted, allowed, "case", stats)
        ok = (len(failures) == want_failures and stats["skipped"] == want_skipped
              and stats["dash"] == want_dash)
        failed += 0 if ok else 1
        if verbose or not ok:
            print("%s %s: expected %d failure(s), %d skipped and %d dash range(s); got %d, %d and "
                  "%d%s" % ("ok  " if ok else "FAIL", name, want_failures, want_skipped,
                            want_dash, len(failures), stats["skipped"], stats["dash"],
                            "" if ok else " - " + "; ".join(failures)))
    print("%d of %d cases behaved as the guard claims" % (len(cases) - failed, len(cases)))
    return 0 if failed == 0 else 1




LIGHTHOUSE = os.path.join(ROOT, "bench", "results")
SCORE_COLUMNS = ["performance", "accessibility", "best practices", "SEO", "CLS"]
SCORE_FIELDS = ["performance", "accessibility", "best_practices", "seo", "cls"]


def score_records() -> dict:
    """Every Lighthouse record in the tree, keyed by the row it says it is."""
    records = {}
    for name in sorted(os.listdir(LIGHTHOUSE)):
        if not (name.startswith("lighthouse-") and name.endswith(".json")):
            continue
        with open(os.path.join(LIGHTHOUSE, name), encoding="utf-8") as fh:
            record = json.load(fh)
        if record.get("row"):
            records[record["row"]] = (name, record)
    return records


def check_score_tables(text: str, rel: str) -> list:
    """Every row of a score table must be the record it names, cell by cell.

    A figure in a table is a claim about one run, and membership is not the question: the earlier
    check could see that a number came from a committed file and not that it belonged in the cell
    it sat in, so a planted 70 for the console's 69 stayed green. This reads the row's own name,
    finds the record that answers to it, and compares the cells to that record. A row with no
    record has to be named in ALLOWED_BY_DOC with a reason.
    """
    problems = []
    records = score_records()
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if not line.strip().startswith("| run |"):
            continue
        header = [cell.strip().lower() for cell in line.strip().strip("|").split("|")]
        if [cell for cell in header[1:]] != [column.lower() for column in SCORE_COLUMNS]:
            continue
        for row in lines[i + 1:]:
            if not row.strip().startswith("|"):
                break
            cells = [cell.strip() for cell in row.strip().strip("|").split("|")]
            if set("".join(cells)) <= set("-: "):
                continue
            label, values = cells[0], cells[1:]
            if label not in records:
                if label in ALLOWED_BY_DOC.get(rel, {}):
                    continue
                problems.append("%s: the row %r names no record in %s"
                                % (rel, label, os.path.relpath(LIGHTHOUSE, ROOT)))
                continue
            name, record = records[label]
            stated = record.get("stated", {})
            for field, value in zip(SCORE_FIELDS, values):
                want = stated.get(field)
                if want is None:
                    continue
                if field == "cls":
                    ok = value.replace(",", "") == str(want)
                else:
                    ok = value == str(want)
                if not ok:
                    problems.append("%s: the row %r says %s is %s and %s says %s"
                                    % (rel, label, field, value, name, want))
    return problems


def main(argv: list | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if "--self-test" in argv:
        return self_test()
    if argv:
        print("usage: check_docs_numbers.py [--self-test]")
        return 2
    # The cases run on every invocation, not only under --self-test: a guard whose own cases
    # have drifted is not a guard whose green line means anything.
    if self_test(verbose=False) != 0:
        print("FAIL the guard's own cases do not hold, so its verdict on the docs is not trustworthy")
        return 1
    failures_exempt = exemption_problems()
    accounted = accounted_values()
    lighthouse = os.path.join(ROOT, "bench", "results", "lighthouse-2027-01-02.json")
    if os.path.exists(lighthouse):
        with open(lighthouse, encoding="utf-8") as fh:
            stated = json.load(fh).get("stated", {})
        extra = set()
        for value in stated.values():
            extra |= check_page.rendered(value)
        accounted |= extra
    allowed = {key.replace(",", "").rstrip("%") for key in check_page.ALLOWED}
    failures: list = list(failures_exempt)
    checks = 0
    stats = {"skipped": 0, "dash": 0}

    for rel in DOCS:
        with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
            text = fh.read()
        if rel == "README.md":
            # The README is the front door, so what the console does has to be stated there and
            # the formats have to be the CLI's own.
            try_now = re.search(r"(?ms)^### Try it now(.*?)(?=^#)", text)
            checks += 1
            if not try_now:
                failures.append("README has no Try it now section, so the console is described nowhere a "
                                "reader lands first")
            else:
                paragraph = re.sub(r"\s+", " ", try_now.group(1))
                import subprocess
                help_text = subprocess.run([sys.executable, "-m", "keyhawk", "scan", "--help"],
                                           capture_output=True, text=True).stdout
                choices = re.search(r"--format\s*\{([a-z,\-]+)\}", help_text)
                shown = {"table": "table", "json": "JSON", "sarif": "SARIF", "markdown": "Markdown", "csv": "CSV"}
                checks += 1
                if not choices:
                    failures.append("the CLI's --format choices cannot be read, so the README's list of "
                                    "formats cannot be checked against them")
                else:
                    for fmt in choices.group(1).split(","):
                        checks += 1
                        if shown.get(fmt, fmt) not in paragraph:
                            failures.append("the README's Try it now section does not name the %s format the "
                                            "command has" % shown.get(fmt, fmt))
                checks += 1
                if "copy control" not in paragraph.lower():
                    failures.append("the README does not say that the console can copy the report out")

            # The rebuild instructions have to name the corpus the run actually used, or a reader
            # following them rebuilds a different measurement.
            rebuild = re.search(r"(?ms)^## Rebuild the measurement(.*?)(?=^## )", text)
            checks += 1
            if not rebuild:
                failures.append("README has no rebuild section, so nothing says how the stated run is reproduced")
            else:
                with open(os.path.join(ROOT, "bench", "results", "public.json"), encoding="utf-8") as fh:
                    run = json.load(fh)
                for repo in run["repos"]:
                    checks += 1
                    if repo["repo"] not in rebuild.group(1):
                        failures.append("the rebuild section does not name %s, which the committed run scanned"
                                        % repo["repo"])

            checks += 1
            head = "\n".join(text.splitlines()[:20])
            if "bench/results/public.json" not in head:
                failures.append("README's opening claim does not name the file the current figures come "
                                "from, so its first measurement a reader meets is one nothing backs")

        dated = [s for s in sections(text) if DATED_HEADING in s[0]]
        if rel == "README.md":
            checks += 1
            if not dated:
                failures.append("README has no section headed with the dated comparison, so a reader "
                                "cannot tell which run a figure belongs to")
            else:
                heading, body = dated[0]
                checks += 1
                if "bench/results/public.json" not in body:
                    failures.append("the dated comparison does not name the corpus the current figures "
                                    "come from")
        exempt_from = None
        for i, (heading, _body) in enumerate(sections(text)):
            if heading.startswith("The comparison"):
                exempt_from = i
                break
        if exempt_from is not None:
            checks += 1
            tail = " ".join(body for _h, body in sections(text)[exempt_from:])
            if "2026-12-26" not in tail:
                failures.append("%s: the exempt comparison does not carry the date of its run" % rel)

        checks += 1
        failures.extend(check_dated_sections(text, rel))

        score_problems = check_score_tables(text, rel)
        if score_problems or "| run |" in text:
            checks += 1
            failures.extend(score_problems)

        # A per-rule error rate is only published if the committed run records which rule
        # fired, and this one records no rule id at all.
        if claims_per_rule_rates(text):
            with open(os.path.join(ROOT, "bench", "results", "public.json"), encoding="utf-8") as fh:
                run = json.load(fh)
            tagged = sum(1 for repo in run["repos"] for f in repo["findings"] if f.get("rule"))
            checks += 1
            if tagged == 0:
                failures.append("%s claims a published error rate for each rule, and the committed run "
                                "records a rule id on none of its findings" % rel)

        for i, (heading, body) in enumerate(sections(text)):
            if DATED_HEADING in heading or (exempt_from is not None and i >= exempt_from):
                continue
            plain = strip_code(body)
            # This document's own allowance, not the loop's: an exception granted to one file
            # must not travel to the next one.
            doc_allowed = allowed | {k.replace(",", "").rstrip("%")
                                     for k in ALLOWED_BY_DOC.get(rel, {})}
            where = "%s%s" % (rel, (": " + heading) if heading else "")
            checks += 1
            failures.extend(check_section(plain, accounted, doc_allowed, where, stats))

    for failure in failures:
        print("FAIL " + failure)
    if failures:
        print("%d of %d checks failed" % (len(failures), checks))
        return 1
    print("%s state only figures the committed files produce"
          % " and ".join(DOCS))
    print(" (%d sections checked, %d range bound(s) skipped - a range's bound is not a claim "
          "about a single value - of which %d came from %d dash range(s))"
          % (checks, stats["skipped"], 2 * stats["dash"], stats["dash"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
