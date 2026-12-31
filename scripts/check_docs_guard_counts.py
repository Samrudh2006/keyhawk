#!/usr/bin/env python3
"""The documents state how many guards there are; nothing checked those numbers.

README and docs/GUARDS.md both say how many guards the sweep runs and how many a push runs, and
until now those figures were typed by hand. They were already wrong once today: the workflow
named seven checks while the runner defined thirty-nine, and the docs said nothing that would
have caught it. A figure in a document is a claim about a file, and this repository's rule is
that a claim comes from the file that owns it.

So the counts are read from `scripts/check_all.py`'s own enumeration - the guard list, the floor,
and each profile's run count and floor - and every number a document puts in front of the word
"guards" has to be one of them. Nothing is hardcoded here: adding a guard moves the expected
numbers with it, and the documents have to move too or this fails.

A number this guard cannot read is a failure as well, not a pass. "over thirty guards" and "about
forty guards" are claims that rot in silence, and a document that states one is stating a figure
nobody can check.

    python3 scripts/check_docs_guard_counts.py
    python3 scripts/check_docs_guard_counts.py --docs README.md   # one document
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import check_all  # noqa: E402  - the enumeration is the thing being stated

ROOT = check_all.ROOT
DOCS = ("README.md", os.path.join("docs", "GUARDS.md"), os.path.join("docs", "index.html"))

ONES = {w: n for n, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
    "fifteen sixteen seventeen eighteen nineteen".split())}
TENS = {w: 10 * n for n, w in enumerate(
    "zero ten twenty thirty forty fifty sixty seventy eighty ninety".split())}
BOUNDS = ("over", "under", "about", "around", "nearly", "almost", "more", "fewer", "less",
          "least", "most", "than", "roughly", "approximately", "some")
NUMERAL = re.compile(r"^\d[\d,]*$")
PAIR = re.compile(r"(\w[\w,-]*)\s+of\s+(?:the\s+)?(\w[\w,-]*)\s+guards?\b")
SINGLE = re.compile(r"([A-Za-z0-9][\w,-]*)\s+guards\b")


def number(token: str):
    """The integer a document wrote, or None when the token is not a number at all."""
    token = token.strip().strip("`*_,.").lower()
    if not token:
        return None
    if NUMERAL.match(token):
        return int(token.replace(",", ""))
    if "-" in token:
        head, _, tail = token.partition("-")
        if head in TENS and tail in ONES and ONES[tail] < 10:
            return TENS[head] + ONES[tail]
        return None
    if token in TENS:
        return TENS[token]
    if token in ONES:
        return ONES[token]
    return None


def expected() -> dict:
    """Every guard count a document may legitimately state, read from the runner itself."""
    guards = check_all.guards()
    total = len(guards)
    allowed = {"the number of guards the sweep runs": {total},
               "the sweep's floor": {check_all._guard_floor()}}
    # Not the total: a profile runs a subset, and "46 of the 46 guards run on a push" is the claim
    # this set exists to reject - the total is already allowed as the right-hand number.
    run_counts, floors = set(), {check_all._guard_floor()}
    for name in sorted(check_all.profiles()):
        selected, exclusions = check_all.resolve_profile(name, guards)
        run_counts.add(len(selected))
        floors.add(check_all._profile_floor(name, exclusions))
        allowed["the guards profile %r runs" % name] = {len(selected)}
        allowed["the floor of profile %r" % name] = {check_all._profile_floor(name, exclusions)}
    allowed["the guards a full sweep runs"] = run_counts
    allowed["a floor a document may quote"] = floors
    return allowed


def config_problems() -> list:
    """The runner's own configuration, against the runner's own enumeration.

    check_all.json states a floor and two tables of named guards, and its note claims "raising
    either is welcome, lowering either is a red build". Nothing checked that: measured
    2026-12-31, guard_floor 47 -> 40 left every guard green, because a floor below the number of
    guards only means fewer must run, and needs_arguments naming a file that does not exist was
    never read at all. A claim in a note is a claim, and this repository's rule is that a claim
    comes from the file that owns it.
    """
    problems = []
    guards = {os.path.relpath(path, ROOT).replace(os.sep, "/") for path, _ in check_all.guards()}
    floor = check_all._guard_floor()
    if floor != len(guards):
        problems.append("scripts/check_all.json states guard_floor %d and the runner enumerates "
                        "%d guard(s); a floor below the enumeration lets a guard be deleted "
                        "without a red build" % (floor, len(guards)))
    with open(check_all.CONFIG, encoding="utf-8") as handle:
        config = json.load(handle)
    for table in ("needs_arguments", "ci_parity_exceptions"):
        for rel in sorted(config.get(table) or {}):
            if rel not in guards:
                problems.append("scripts/check_all.json names %r in %s and no such guard is in the "
                                "runner's enumeration, so the entry protects nothing"
                                % (rel, table))
    return problems


def problems_in(text: str, where: str, counts: dict) -> list:
    total = max(counts["the number of guards the sweep runs"])
    runs = counts["the guards a full sweep runs"]
    flat = set().union(*counts.values())
    found = []
    for number, line in enumerate(text.splitlines(), 1):
        for match in PAIR.finditer(line):
            left, right = number_of(match.group(1)), number_of(match.group(2))
            if left is None or right is None:
                found.append("%s:%d states %r in front of \"guards\" and this guard cannot read it"
                             % (where, number, match.group(0)))
                continue
            if right != total:
                found.append("%s:%d says %d guards in total; the runner enumerates %d"
                             % (where, number, right, total))
            if left not in runs:
                found.append("%s:%d says %d of %d guards run; no profile runs %d of the %d"
                             % (where, number, left, right, left, total))
        for match in SINGLE.finditer(line):
            if PAIR.search(line) and match.group(0) in PAIR.search(line).group(0):
                continue
            token = match.group(1)
            value = number_of(token)
            if value is None:
                # "fewer guards ran than the floor" is a comparison, not a count; only a bound
                # in front of a number is a figure this guard cannot check, and that is caught
                # below, where the number has to parse before the bound means anything.
                continue
            before = line[:match.start()].split()
            if any(word.strip("`*_,.").lower() in BOUNDS for word in before[-2:]):
                found.append("%s:%d states a bound in front of \"guards\" (%r), which this guard "
                             "cannot check" % (where, number, match.group(0)))
                continue
            if value not in flat:
                found.append("%s:%d states %d guards; the runner enumerates %d and no profile or "
                             "floor is %d" % (where, number, value, total, value))
    return found


def number_of(token: str):
    return number(token)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--docs", nargs="*", help="documents to read, relative to the repository")
    args = parser.parse_args(argv)

    counts = expected()
    documents = args.docs or list(DOCS)
    failures, read = config_problems(), 0
    for rel in documents:
        path = os.path.join(ROOT, rel)
        if not os.path.exists(path):
            failures.append("%s does not exist, so the figures it used to state are unchecked" % rel)
            continue
        with open(path, encoding="utf-8") as handle:
            text = handle.read()
        read += 1
        failures += problems_in(text, rel, counts)

    if not read:
        print("EXAMINED NOTHING: no document was read, so a clean result here would mean nothing",
              file=sys.stderr)
        return 1
    if failures:
        for failure in failures:
            print("STALE %s" % failure, file=sys.stderr)
        print("FAIL %d guard count(s) in the documents do not come from scripts/check_all.py"
              % len(failures), file=sys.stderr)
        return 1
    total = max(counts["the number of guards the sweep runs"])
    print("guard counts: %d document(s) read, every stated count is the runner's own "
          "(%d guards enumerated, floors and profile counts included)" % (read, total))
    return 0


if __name__ == "__main__":
    sys.exit(main())
