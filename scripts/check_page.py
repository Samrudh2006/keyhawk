#!/usr/bin/env python3
"""The page's figures must be the ones the committed run produces.

docs/index.html is hand-written and bench/results/public.json is machine-written, so
the two drift the moment either moves. This re-derives the figures the page states
and fails on any disagreement, and fails on any surviving claim the run does not
support - a removed comparison that lives on in a caption is still published.

    python3 scripts/check_page.py
"""

from __future__ import annotations

import html
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGE = os.path.join(ROOT, "docs", "index.html")
RESULTS = os.path.join(ROOT, "bench", "results", "public.json")
# The second corpus, measured 2026-12-31: six more repositories at their commits that day. Its
# numbers are figures a committed file produces, so the page may state them, and the totals across
# both corpora are derived here rather than typed on the page.
LARGER = os.path.join(ROOT, "bench", "results", "public-larger-2026-12-31.json")
# The same two corpora after the three rules were narrowed on 2026-12-31. The page states both the
# state before the change and the state after it, so both sets of figures are figures a committed
# file produces, and neither is typed.
# The four-tool comparison over the same sixteen repositories. Its numbers are figures a committed
# file produces, so a sentence stating them is checkable like any other.
COMPARISON = os.path.join(ROOT, "bench", "results", "comparison-2026-12-31.json")
NARROWED = [os.path.join(ROOT, "bench", "results", "public-2026-12-31-narrowed.json"),
            os.path.join(ROOT, "bench", "results", "public-larger-2026-12-31-narrowed.json")]
LARGER_LIST = os.path.join(ROOT, "bench", "corpus-larger-2026-12-31.json")
COVERAGE = os.path.join(ROOT, "bench", "results", "coverage-2026-12-27.json")
COVERAGE_PUBLIC = os.path.join(ROOT, "bench", "results", "coverage-public-2026-12-28.json")
REMOVAL = os.path.join(ROOT, "bench", "results", "removal-2026-12-27.json")
FACTS = os.path.join(ROOT, "bench", "results", "repo-facts.json")

# Claims the recorded run does not support, in every form they took on this page.
FORBIDDEN = ["8 of 8", "4 of 11", "15 of 16", "1,500-file", "eight findings on 1,500",
             "9 unlabelled", "nine are unlabelled", "8 known real", "8 of 17",
             # The console block is a capture from a tree that is not committed, so the
             # page must not call it a run a reader could repeat.
             "real run",
             # The absolute network claim, in the forms it took before verify.py was
             # noticed: true of the scanning path, false of the package.
             "no config file and no network call", "no network calls at all", "never calls out",
             "there is no network code in it"]
# A tool name may appear only where the page describes that tool, never beside a
# number attributed to it.
TOOLS = ["gitleaks", "trufflehog", "detect-secrets", "noseyparker"]
MEASURED_MARKERS = [" of 11", " of 16", "precision"]

# Numbers on the page that no committed file produces because they are not
# measurements of the run. Each one says what it is.
ALLOWED = {
    "01": "section number", "02": "section number", "03": "section number",
    "04": "section number", "05": "section number",
    "1.0": "the tool's own version, 1.0.0",
    "3.8": "the Python version the page says it needs",
    "0.7": "the --min-confidence value in the example command",
    "2026": "the dates in the changelog and the measurement record",
    "26": "the day in the comparison file's name, bench/results/comparison-2026-12-26.json",
    "24": "the day of the measurement date",
    "25": "the day of the changelog entry",
    "21": "part of a commit timestamp",
    "13": "part of a commit timestamp",
    "59": "part of a sample timestamp",
    "02": "part of a sample timestamp",
    "12": "the month in the dates on the page",
    "52": "part of a commit timestamp",
    "27": "the day in the coverage run's file name, bench/results/coverage-2026-12-27.json",
    "28": "the day in the measurement date the page stamps, 2026-12-28",
    "256": "part of SHA-256, the hash the prove command matches values by",
    "1440": "the timeout a scan is documented with, in seconds; a configured limit, not a "
            "measurement of a run",
    "640": "the display width of the README screenshot, and part of its file name",
}

TOKEN = re.compile(r"(?<![\w.])[-+]?\d[\d,]*(?:\.\d+)?%?(?![\w])")

# A number written as a word is the same claim as one written in digits, and the
# digit pass above cannot see it. These are the nouns a measurement is stated with;
# a number word in front of one has to be produced by a committed file exactly as
# its digits would be.
_ONES = {w: i for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen "
    "fourteen fifteen sixteen seventeen eighteen nineteen".split())}
_TENS = {w: 10 * (i + 2) for i, w in enumerate(
    "twenty thirty forty fifty sixty seventy eighty ninety".split())}


def word_numbers() -> dict:
    words = dict(_ONES)
    words.update(_TENS)
    for tens, base in _TENS.items():
        for one, value in _ONES.items():
            if 0 < value < 10:
                words["%s-%s" % (tens, one)] = base + value
    return words


def word_of(n: int) -> str:
    """The word for a small number, so a claim written in words can be pinned as itself."""
    return next((w for w, v in word_numbers().items() if v == n and "-" not in w), str(n))


NUMBER_WORD_RE = re.compile(
    r"\b(" + "|".join(sorted(word_numbers(), key=len, reverse=True)) + r")\b"
    r"(?:\s+(?:findings?|files?|rules?|repositories|judgements|removal methods|scenarios)\b"
    r"|\s+(?:are|is)\s+(?:not secrets|a false positive|real)\b"
    r"|\s+(?:real|not secrets)\b)", re.I)


def contradicted_claims(counts: dict) -> list:
    """The breakdown stated with the wrong number: the forbidden list, derived.

    The hand-written list carried "0 false positives" from a run that had one, so the page
    could not say what the current run says, and it said nothing about "one is a false
    positive" once that stopped being true. Derived instead: for every count the run
    produces, every other small number in front of the same noun is a claim it contradicts.
    A number preceded by "the" is left alone, so "none of the eighteen is a false positive"
    stays a statement about the run rather than a miscount of it.
    """
    tails = {
        "known-real": ["are real"],
        "not-a-secret": ["are not secrets", "that are not secrets", "not secrets"],
        "false-positive": ["is a false positive", "false positives", "false positive"],
    }
    out = []
    for key, forms in tails.items():
        for n in range(0, 21):
            if n == counts.get(key, 0):
                continue
            for word in sorted({str(n), word_of(n), word_of(n).capitalize()}):
                for tail in forms:
                    out.append((re.compile(r"(?<!the )\b" + re.escape(word) + r" " + re.escape(tail) + r"\b"),
                                "%s %s" % (word, tail)))
    return out


def visible_text(page: str) -> str:
    """The page's text, without markup, scripts, styles or the console sample.

    The console block is a captured terminal, not a claim about the run: its scores
    and character counts come from a sample tree that is not committed, so it is
    excluded here and named as unguarded rather than quietly accepted.
    """
    page = re.sub(r"<script\b.*?</script>", " ", page, flags=re.S | re.I)
    page = re.sub(r"<style\b.*?</style>", " ", page, flags=re.S | re.I)
    page = re.sub(r'<div class="term\b.*?</pre>', " ", page, flags=re.S | re.I)
    page = re.sub(r'<article class="find\b.*?</article>', " ", page, flags=re.S | re.I)
    page = re.sub(r"<[^>]+>", " ", page)
    return re.sub(r"\s+", " ", html.unescape(page))


def numbers_in(obj, out: list) -> list:
    if isinstance(obj, dict):
        for value in obj.values():
            numbers_in(value, out)
    elif isinstance(obj, list):
        for value in obj:
            numbers_in(value, out)
    elif isinstance(obj, str):
        for found in TOKEN.finditer(obj):
            out.append(found.group(0))
    elif isinstance(obj, (int, float)) and not isinstance(obj, bool):
        out.append(obj)
    return out


def rendered(value) -> set[str]:
    forms = set()
    if isinstance(value, float):
        for places in (1, 2, 3, 4):
            forms.add(f"{value:.{places}f}")
            forms.add(f"{100 * value:.{places}f}")
        if abs(value - int(value)) < 1e-9:
            forms.add(str(int(value)))
    elif isinstance(value, str):
        forms.add(value)
    else:
        forms.add(str(value))
        forms.add(f"{value:,}")
    return forms


_CLI_HELP = None


def cli_help() -> str:
    """`keyhawk scan --help`, asked once per process.

    The page's mechanisms strip and its list of report formats are both checked against the real
    CLI help, and this file asked for that help twice in one run - two interpreter starts to read
    one string that cannot change between them. The help is read once and held; a guard that
    checked a different copy of the help for each claim could also disagree with itself.
    """
    global _CLI_HELP
    if _CLI_HELP is None:
        import subprocess
        _CLI_HELP = subprocess.run([sys.executable, "-m", "keyhawk", "scan", "--help"],
                                   capture_output=True, text=True).stdout
    return _CLI_HELP


def _sample_run():
    """The terminal block the page must carry, produced the way the page says to."""
    import subprocess
    import tempfile

    sys.path.insert(0, ROOT)
    from keyhawk.engine import dedupe, scan_tree, sort_findings
    from keyhawk.report import summary, table

    with tempfile.TemporaryDirectory() as tmp:
        dest = os.path.join(tmp, "kwsample")
        proc = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "make_sample_tree.py"),
                               "--dest", dest], capture_output=True, text=True)
        if proc.returncode != 0:
            raise SystemExit("the sample tree could not be built: " + proc.stderr.strip())
        findings, coverage = scan_tree(dest)
        findings = sort_findings(dedupe(findings))
        files = sum(len(names) for _root, _dirs, names in os.walk(dest))
    lines = table(findings, False).split("\n") + ["", summary(findings), coverage.line()]
    by_severity: dict = {}
    for finding in findings:
        key = str(getattr(finding, "severity", "")).lower()
        by_severity[key] = by_severity.get(key, 0) + 1
    return [line.rstrip() for line in lines], files, len(findings), by_severity


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    page_path = PAGE
    if argv[:1] == ["--page"] and len(argv) > 1:
        page_path = argv[1]
    page = open(page_path, encoding="utf-8").read()
    data = json.load(open(RESULTS, encoding="utf-8"))
    failures: list[str] = []
    checks = 0

    totals = data["totals"]
    removal = json.load(open(REMOVAL, encoding="utf-8"))
    expected = sum(1 for s in removal["scenarios"] if s["matches_expectation"])
    for phrase, what in (("%d of %d removal methods" % (expected, len(removal["scenarios"])), "removal run"),
                         ("keyhawk prove", "the prove command")):
        checks += 1
        if phrase not in page:
            failures.append("page does not state %s as %r" % (what, phrase))
    # The removal file has to be consistent with itself before the page can quote it:
    # a scenario whose verdict list disagrees with its own expected verdict, or that
    # claims more gone credentials than it checked, is a broken record.
    for scenario in removal["scenarios"]:
        checks += 1
        verdicts = scenario.get("verdicts") or []
        agrees = verdicts == [scenario.get("expected")]
        if bool(scenario.get("matches_expectation")) != agrees:
            failures.append("removal scenario %r records matches_expectation=%r but its verdicts are %r "
                            "against an expected %r" % (scenario.get("scenario"),
                                                        scenario.get("matches_expectation"),
                                                        verdicts, scenario.get("expected")))
        checks += 1
        if scenario.get("gone", 0) > scenario.get("credentials_checked", 0):
            failures.append("removal scenario %r says more credentials are gone than it checked"
                            % scenario.get("scenario"))

    for scenario in removal["scenarios"]:
        checks += 1
        if scenario["scenario"] not in page:
            failures.append("page does not carry the removal scenario %r" % scenario["scenario"])
    # The recall figure is the secret-known corpus's, and it comes from its own result file.
    secret = json.load(open(os.path.join(ROOT, "bench", "results", "secret-corpus.json"),
                            encoding="utf-8"))["totals"]
    for phrase, what in ((f"finds {secret['hit']} of the {secret['entries']} entries",
                          "the secret-known corpus's recall"),
                         (f"{secret['entries']} entr", "the secret-known corpus's size")):
        checks += 1
        if phrase not in page:
            failures.append("page does not state %s as %r" % (what, phrase))
    # A page that measures recall cannot also say there is no recall number.
    secret_totals = json.load(open(os.path.join(ROOT, "bench", "results", "secret-corpus.json"),
                                   encoding="utf-8"))["totals"]
    if secret_totals.get("hit"):
        for phrase in ("no recall number", "none is published", "there is no recall"):
            checks += 1
            if phrase in page:
                failures.append("the page says %r while the secret-known corpus records %d of %d entries "
                                "found" % (phrase, secret_totals["hit"], secret_totals["entries"]))

    # Recall is per entry, so the page has to name the rule that found each one it claims.
    for entry in json.load(open(os.path.join(ROOT, "bench", "results", "secret-corpus.json"),
                                encoding="utf-8"))["entries"]:
        if not entry.get("hit"):
            continue
        checks += 1
        if not entry.get("hit_rule"):
            failures.append("the secret-corpus run does not record which rule found %s, so the page "
                            "cannot state it" % entry["repo"])
        elif entry["hit_rule"] not in page:
            failures.append("the page does not name %s, the rule that found the entry in %s"
                            % (entry["hit_rule"], entry["repo"]))
    coverage = json.load(open(COVERAGE, encoding="utf-8"))["totals"]
    public = json.load(open(COVERAGE_PUBLIC, encoding="utf-8"))["totals"]
    checks += 1
    if f"On the {word_of(len(json.load(open(COVERAGE_PUBLIC, encoding='utf-8'))['repos']))} public repositories" not in page:
        failures.append("page does not say how many public repositories the coverage run covered, in words")
    for phrase, what in ((f"{public['files']:,} files considered", "public files considered"),
                         (f"{public['read']:,} read", "public files read"),
                         (f"{public['skipped_total']:,} skipped", "public files skipped"),
                         (f"{public['bytes_read']:,} bytes", "public bytes inspected"),
                         (f"{coverage['files']:,} files considered", "his files considered"),
                         (f"{coverage['read']:,} read", "his files read"),
                         (f"{coverage['skipped_total']:,} skipped", "his files skipped"),
                         (f"{coverage['bytes_read']:,} bytes", "his bytes inspected")):
        checks += 1
        if phrase not in page:
            failures.append("page does not state the coverage run's %s as %r" % (what, phrase))
    checks += 1
    if totals["findings"] != sum(r.get("finding_count", 0) for r in data["repos"]):
        failures.append("results file disagrees with itself about the finding count")
    checks += 1
    if "keyhawk" not in data["tools"]:
        failures.append("the run did not record which scanner produced it")

    for text, why in ((f"{totals['findings']} findings", "total findings"),
                      (f"{totals['files']:,} files", "files scanned")):
        checks += 1
        if text not in page:
            failures.append(f"page is missing {text!r} ({why})")

    # The same two claims written as words. A number word is only caught by the digit
    # scan above when no committed file happens to contain that digit, and "eighteen
    # findings" passed that way once. The sentence is pinned here as the claim it is.
    for text, why in ((f"{word_of(totals['findings']).capitalize()} findings is a small sample",
                       "the limits section names the sample size in words"),
                      (f"The corpus is {word_of(totals['repos'])} public repositories at one commit each",
                       "the limits section names the corpus size in words"),
                      (f"{totals['findings']} findings, {word_of(totals['repos'])} repositories",
                       "the comparison names the run's findings and corpus size")):
        checks += 1
        if text not in page:
            failures.append(f"page does not state {text!r} ({why})")

    # The total is made of a breakdown, and the page states it: the counts it prints
    # must be the counts the run file's judged field produces.
    from collections import Counter
    counts = Counter(f.get("judged") for r in data["repos"] for f in r["findings"])
    words = {1: "One", 6: "Six", 7: "Seven", 8: "Eight", 9: "Nine", 10: "Ten", 11: "Eleven"}
    breakdown = [
        (counts["known-real"], f"{counts['known-real']} are real", "real credentials"),
        # Singular reads as a sentence too: a corpus with one non-secret is the ordinary case
        # now, and "One are not secrets" is the guard asking the page to write badly.
        (counts["not-a-secret"],
         (f"{words.get(counts['not-a-secret'], counts['not-a-secret'])} is not a secret"
          if counts["not-a-secret"] == 1 else
          f"{words.get(counts['not-a-secret'], counts['not-a-secret'])} are not secrets"),
         "findings that are not secrets"),
        # Zero is a claim too, and it is written as a sentence rather than "0 is a false positive".
        (counts["false-positive"],
         (f"{words.get(counts['false-positive'], counts['false-positive'])} is a false positive"
          if counts["false-positive"] else "No finding on this corpus is a false positive"),
         "false positives"),
    ]
    for count, phrase, what in breakdown:
        checks += 1
        if phrase not in page:
            failures.append(f"page does not state the run's {what} as {phrase!r}")
    checks += 1
    if sum(counts.values()) != totals["findings"]:
        failures.append("the judged labels do not account for every finding")

    # The page says every finding carries a verdict. An unlabelled finding makes that
    # claim false, and a label that merely says "unlabelled" would otherwise pass the
    # accounting check above.
    checks += 1
    if counts.get("unlabelled"):
        failures.append("the run has %d unlabelled finding(s) and the page says every finding carries "
                        "a verdict" % counts["unlabelled"])

    # The stamp is the run's own date, not a hand-written one: a page that says when
    # it was measured has to say what the file says, or the reader is trusting a typo.
    measured_at = data.get("measured_at", "")
    stamp = re.search(r"measured (\d{4}-\d{2}-\d{2}), UTC", page)
    checks += 1
    if not measured_at:
        failures.append("the run file does not record when it ran, so the page's stamp is unbound")
    elif not stamp:
        failures.append("the page does not say when the run was measured")
    elif stamp.group(1) != measured_at[:10]:
        failures.append("the page says it was measured %s and the run file says %s"
                        % (stamp.group(1), measured_at[:10]))

    # The repo facts block is a snapshot: it has to match the snapshot that was taken.
    facts = json.load(open(FACTS, encoding="utf-8"))
    for want, what in ((facts["fetched_at"][:16].replace("T", "T") + "Z", "fetch time"),
                       (facts["last_commit_at"][:16] + "Z", "last commit time"),
                       (facts["last_commit"], "last commit")):
        checks += 1
        if want not in page:
            failures.append("the page's repo facts do not carry the recorded %s (%s)" % (what, want))

    for text in FORBIDDEN:
        checks += 1
        if text in page:
            failures.append(f"page still carries {text!r}, which the run does not support")

    # The breakdown written with a number the run does not produce, in digits or in words.
    # Meta descriptions count: a stale one is what a search result or a chat preview shows,
    # and stripping tags to get the page's text throws exactly that away.
    seen = visible_text(page) + " " + " ".join(re.findall(r'<meta[^>]+content="([^"]*)"', page))
    for pattern, phrase in contradicted_claims(counts):
        checks += 1
        if pattern.search(seen):
            failures.append("page states %r and the run says %d known-real, %d not-a-secret and %d "
                            "false-positive, so that number is not the run's"
                            % (phrase, counts.get("known-real", 0), counts.get("not-a-secret", 0),
                               counts.get("false-positive", 0)))

    # Every mechanism the page names carries a proof, and the proof has to exist: a path to a
    # file that is not there, or a flag the command does not have, is a citation a reader cannot
    # follow.
    mechanisms = re.search(r'<section id="mechanisms".*?</section>', page, re.S)
    checks += 1
    if not mechanisms:
        failures.append("the page has no mechanisms strip")
    else:
        help_text = cli_help()
        items = re.findall(r'<li><div><h3>(.*?)</h3><p>(.*?)</p></div><div class="proof">(.*?)</div></li>',
                           mechanisms.group(0), re.S)
        checks += 1
        if len(items) < 7:
            failures.append("the mechanisms strip lists %d items; the page says seven" % len(items))
        for heading, _body, proof in items:
            name = html.unescape(re.sub(r"<[^>]+>", "", heading)).strip()
            text = html.unescape(re.sub(r"<[^>]+>", " ", proof))
            for path in re.findall(r"[\w./-]+\.(?:py|json|md)", text):
                checks += 1
                if not os.path.exists(os.path.join(ROOT, path)):
                    failures.append("the mechanism %r cites %s, which is not in the repository" % (name, path))
            for flag in re.findall(r"(--[a-z-]+)", text):
                checks += 1
                if flag not in help_text:
                    failures.append("the mechanism %r cites %s, which the scan command does not have"
                                    % (name, flag))

    # The "where it loses" card quotes the project's own position, so it has to quote the run
    # the page is about, not the retired comparison.
    compare = re.search(r'<section id="compare".*?</section>', page, re.S)
    checks += 1
    if not compare:
        failures.append("the page has no where-it-loses section")
    else:
        card = compare.group(0)
        checks += 1
        if "bench/results/public.json" not in card:
            failures.append("the where-it-loses card does not cite the committed run it quotes")
        checks += 1
        if "24 Dec 2026" in card:
            failures.append("the where-it-loses card still cites the retired 2026-12-24 comparison")

    # A tool name may sit near a number only when the page is describing that tool's
    # own behaviour, so look at a window rather than the whole line.
    for m in re.finditer("|".join(TOOLS), page):
        window = page[m.start():m.start() + 120]
        checks += 1
        if any(k in window for k in MEASURED_MARKERS):
            failures.append(f"page attributes a measurement to another tool: {window[:110]}")

    # The console's capabilities are stated on the page, and the formats are the CLI's own,
    # read from the CLI at check time rather than typed here where they could drift.
    note = re.search(r"Use now opens a console.*?</p>", page, re.S)
    checks += 1
    if not note:
        failures.append("the page no longer says what the console does")
    else:
        note_text = html.unescape(re.sub(r"<[^>]+>", " ", note.group(0)))
        help_text = cli_help()
        choices = re.search(r"--format\s*\{([a-z,\-]+)\}", help_text)
        checks += 1
        if not choices:
            failures.append("the CLI's --format choices cannot be read, so the page's list of formats "
                            "cannot be checked against them")
        else:
            shown = {"table": "table", "json": "JSON", "sarif": "SARIF", "markdown": "Markdown", "csv": "CSV"}
            for fmt in choices.group(1).split(","):
                checks += 1
                name = shown.get(fmt, fmt)
                if name not in note_text:
                    failures.append("the page's console note does not name the %s format the command has" % name)
        checks += 1
        if "copy control" not in note_text.lower():
            failures.append("the page does not say that the console can copy the report out")

    # The rule counts are the package's own: imported, never typed.
    if ROOT not in sys.path:
        sys.path.insert(0, ROOT)
    from keyhawk.rules import FILE_RULES, RULES
    checks += 1
    if f"{len(RULES)} content rules and {len(FILE_RULES)} file rules" not in page:
        failures.append("page does not state the package's %d content rules and %d file rules"
                        % (len(RULES), len(FILE_RULES)))
    checks += 1
    if f"{len(RULES) + len(FILE_RULES)} rules" not in page:
        failures.append("page does not state the package's %d rules in total"
                        % (len(RULES) + len(FILE_RULES)))

    # The terminal block used to be a capture from a tree that was not in the
    # repository, which made its figures uncheckable. It is now a run of a tree
    # scripts/make_sample_tree.py builds, so the page's own commands reproduce it.
    # Re-run them here and compare the block line by line.
    expected_lines, expected_files, expected_findings, sample_severity = _sample_run()
    block = re.search(r'<pre class="wide-only">(.*?)</pre>', page, re.S)
    checks += 1
    if not block:
        failures.append("the page has no terminal block to check")
    else:
        shown = html.unescape(re.sub(r"<[^>]+>", "", block.group(1)))
        lines = [line.rstrip() for line in shown.strip("\n").split("\n")]
        if lines and lines[0].lstrip().startswith("$"):
            lines = lines[1:]
        while lines and lines[-1].strip() and "redacted by default" in lines[-1]:
            lines.pop()
        while lines and not lines[-1].strip():
            lines.pop()
        def _same(a, b):
            # The page is a POSIX capture. A run on Windows prints src\\deploy.pem
            # where the page shows src/deploy.pem: the same path, so the same line.
            return a.replace("\\", "/") == b.replace("\\", "/")

        checks += 1
        if len(lines) != len(expected_lines) or not all(
                _same(w, g) for w, g in zip(expected_lines, lines)):
            for i, (want, got) in enumerate(zip(expected_lines, lines)):
                if not _same(want, got):
                    failures.append("terminal block line %d says %r where the run says %r"
                                    % (i + 1, got, want))
                    break
            else:
                failures.append("terminal block has %d lines where the run has %d"
                                % (len(lines), len(expected_lines)))
        # The severity chips above the findings carousel and the heading above them state the same
        # run. Both were hand-written and both drifted: the chips said "critical 4" over a tree that
        # reports three, and the heading said "Six findings" over a run of five.
        words = {str(value): word for word, value in word_numbers().items()}
        chips = re.findall(r'<button class="sys-chip"[^>]*data-f="([a-z]+)"[^>]*>([^<]*)</button>', page)
        checks += 1
        if not chips:
            failures.append("the page has no severity chips to check against the sample run")
        for key, label in chips:
            label = label.strip()
            if key == "all":
                checks += 1
                if label != "all %s" % words.get(str(expected_findings), str(expected_findings)):
                    failures.append("the chip says %r where the sample run reports %d findings"
                                    % (label, expected_findings))
                continue
            checks += 1
            want = sample_severity.get(key, 0)
            if label != "%s %d" % (key, want):
                failures.append("the %s chip says %r where the sample run reports %d" % (key, label, want))
        heading = re.search(r"<h2 class=\"sys-h2\">([A-Z][a-z]+) findings on", page)
        checks += 1
        if heading:
            first = heading.group(1).lower()
            if word_numbers().get(first) != expected_findings:
                failures.append("the heading over the findings says %r where the sample run reports %d"
                                % (heading.group(1).strip(), expected_findings))

        bar = re.search(r'<div class="bar"><span>[^<]*</span><span>(.*?)</span></div>', page, re.S)
        checks += 1
        if not bar:
            failures.append("the terminal block lost its bar, so its counts are unchecked")
        else:
            caption = html.unescape(re.sub(r"<[^>]+>", "", bar.group(1)))
            checks += 1
            if ("%d files" % expected_files) not in caption:
                failures.append("the bar says %r but the tree has %d files"
                                % (caption.strip(), expected_files))
            checks += 1
            if ("%d findings" % expected_findings) not in caption:
                failures.append("the bar does not carry the run's %d findings" % expected_findings)

    # Every number on the page must be one the committed files produce, or the rule
    # counts imported above, or named in ALLOWED with its reason. A presence check
    # lets a wrong figure sit beside a right one; this does not.
    values: list = []
    for path in (RESULTS, COVERAGE, COVERAGE_PUBLIC, REMOVAL, os.path.join(ROOT, "bench", "labels.json")):
        with open(path) as fh:
            numbers_in(json.load(fh), values)
    # The page states the four-tool comparison, and a comparison is counts over hits, which the
    # file records as paths and lines rather than as figures. They are counted here by the same
    # function that generates the section, so the page and bench/RESULTS.md cannot disagree.
    import importlib.util as _ilu
    _spec = _ilu.spec_from_file_location("render_comparison_table",
                                         os.path.join(ROOT, "scripts", "render_comparison_table.py"))
    comparison_render = _ilu.module_from_spec(_spec)
    _spec.loader.exec_module(comparison_render)
    with open(comparison_render.RESULTS, encoding="utf-8") as fh:
        comparison_run = json.load(fh)
    with open(os.path.join(ROOT, "bench", "labels.json"), encoding="utf-8") as fh:
        comparison_labels = json.load(fh)["labels"]
    counted = comparison_render.measure(comparison_run, comparison_labels)
    values.extend([counted["files_all"], counted["files_finished"], counted["repos_all"],
                   counted["repos_finished"], counted["known_real"]])
    for row in counted["rows"]:
        values.extend([row["findings"], row["files"], row["real"], row["of"], row["noise"]])
    values.extend([len(RULES), len(FILE_RULES), len(RULES) + len(FILE_RULES)])
    # The page's breakdown (ten real, eight not secrets) is a claim about the run file's own
    # judgements, so those counts are figures a committed file produces.
    with open(RESULTS) as fh:
        run = json.load(fh)
    judged = {}
    for repo in run["repos"]:
        for finding in repo["findings"]:
            judged[finding.get("judged")] = judged.get(finding.get("judged"), 0) + 1
    # Both corpora, and the totals across them: the page states the pair, so the sum of two
    # committed numbers is a figure a committed file produces.
    if os.path.exists(LARGER):
        with open(LARGER) as fh:
            larger = json.load(fh)
        for repo in larger["repos"]:
            for finding in repo["findings"]:
                judged[finding.get("judged")] = judged.get(finding.get("judged"), 0) + 1
            # Its own counts, and the lines its findings sit on, are figures the page states.
            values.extend([repo["files"], repo["finding_count"]])
            values.extend(f["line"] for f in repo["findings"] if f.get("line"))
        values.extend([larger["totals"]["files"] + run["totals"]["files"],
                       larger["totals"]["findings"] + run["totals"]["findings"],
                       larger["totals"]["repos"] + run["totals"]["repos"],
                       larger["totals"]["files"], larger["totals"]["findings"],
                       larger["totals"]["repos"]])
        # The run's date, which the page states as the day it was measured.
        for part in re.findall(r"\d+", str(larger.get("measured_at", ""))[:10]):
            values.append(int(part))
    if os.path.exists(COMPARISON):
        with open(COMPARISON) as fh:
            comparison = json.load(fh)
        values.extend([comparison["keyhawk"]["findings"], comparison["keyhawk"]["known_real"],
                       comparison["detect_secrets"]["findings"],
                       comparison["detect_secrets"].get("known_real_files") or 0,
                       comparison["judgements"]["groups"]["gitleaks"],
                       comparison["judgements"]["groups"]["trufflehog"],
                       comparison["judgements"]["sampled_reads"],
                       comparison["detect_secrets"].get("cap_seconds") or 0])
        # Every per-tree timing the page quotes, and the cap the run was given.
        values.extend(comparison["detect_secrets"].get("timings_seconds", {}).values())
        for tool in ("gitleaks", "trufflehog"):
            values.extend([comparison["totals"][tool]["findings"], comparison["totals"][tool]["known_real"],
                           comparison["totals"][tool]["not_a_secret"]])
        # The judged findings the sample was drawn from, and the figures the method limit states
        # in prose. Both are numbers the page quotes, so both come from this file.
        values.append(comparison["totals"]["gitleaks"]["findings"]
                      + comparison["totals"]["trufflehog"]["findings"])
        for part in re.findall(r"\d+", comparison.get("method_limit", "")):
            values.append(int(part))
    if all(os.path.exists(path) for path in NARROWED):
        total = 0
        for path in NARROWED:
            with open(path) as fh:
                narrowed = json.load(fh)
            values.extend([narrowed["totals"]["findings"], narrowed["totals"]["files"],
                           narrowed["totals"]["repos"]])
            total += narrowed["totals"]["findings"]
            for repo in narrowed["repos"]:
                for finding in repo["findings"]:
                    judged[finding.get("judged")] = judged.get(finding.get("judged"), 0) + 1
        values.append(total)
    values.extend(judged.values())
    # The page says how many of the rules fired on this corpus. That is a count over the run's
    # own rule ids, so it is derived here rather than left to match a number by luck.
    fired = len({f.get("rule") for repo in run["repos"] for f in repo["findings"] if f.get("rule")})
    values.extend([fired, len(RULES) - fired])
    accounted = set()
    for value in values:
        accounted |= rendered(value)
    accounted = {value.replace(",", "").rstrip("%") for value in accounted}
    allowed = {key.replace(",", "").rstrip("%") for key in ALLOWED}
    unaccounted: dict[str, int] = {}
    for match in TOKEN.finditer(visible_text(page)):
        raw = match.group(0)
        key = raw.replace(",", "").rstrip("%")
        if key in accounted or key in allowed:
            continue
        unaccounted[raw] = unaccounted.get(raw, 0) + 1
    for raw, count in sorted(unaccounted.items()):
        failures.append("page states %r (%d time%s) and no committed file produces it; "
                        "derive it or add it to ALLOWED with its reason"
                        % (raw, count, "" if count == 1 else "s"))

    # The same check for a number written as a word. The two passes are the same
    # claim: "fourteen findings" must fail when "14 findings" would.
    words = word_numbers()
    for match in NUMBER_WORD_RE.finditer(visible_text(page)):
        word = match.group(1).lower()
        value = str(words[word])
        checks += 1
        if value in accounted or value in allowed:
            continue
        failures.append("page states %r where no committed file produces %s; a number word is "
                        "the same claim as its digits" % (word, value))

    for f in failures:
        print(f"FAIL {f}")
    if failures:
        print(f"{len(failures)} of {checks} checks failed")
        return 1
    print("page numbers match the committed run, and the terminal block is a re-run of "
          "scripts/make_sample_tree.py (%d checks)" % (checks + len(accounted)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
