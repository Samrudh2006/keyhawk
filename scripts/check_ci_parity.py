#!/usr/bin/env python3
"""Fail when CI does not run the guards this repository defines.

Two failures, one on each side of the same gap.

The first is the one that was found on 2026-12-30 and is why this file was rewritten. The push
workflow named seven checks by hand - check_commit_identity, check_cited_sources, check_assets,
check_page, check_test_count, check_rule_counts, and check_self_scan in the test matrix - and
never ran scripts/check_all.py. Thirty-two of the thirty-nine guards this repository defines
existed only on a machine where somebody typed the runner. Every "guards pass" it reported was a
local verdict, and the green tick on a pull request covered a fifth of it.

The second direction is the original one: a workflow that runs a check nothing local runs, so a
local "all guards pass" means less than it says.

What counts as coverage now:

* `scripts/check_all.py --profile ci` in a push-triggered workflow covers every guard that
  profile runs. The profile is read from scripts/check_all.json rather than assumed, so this
  guard and the runner cannot disagree about what CI runs;
* a guard a push workflow names by its own path covers that guard (check_self_scan.py in the
  test matrix is run per OS, which the aggregate job cannot do);
* a guard the profile excludes is not coverage. It is a guard a push cannot run, and it is only
  accepted when scripts/check_all.json gives the reason and a route, and that route is a real
  workflow that really runs it. A route naming a file that does not exist, or a file that does
  not run the guard, fails here - otherwise a waiver becomes permanent the moment it is typed.

A scheduled workflow is a route, not a gate: it does not make a push cover anything.

    python3 scripts/check_ci_parity.py            # fail on anything unaccounted
    python3 scripts/check_ci_parity.py --json     # the same, as data
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import check_all  # noqa: E402  - the runner is the thing being compared

ROOT = check_all.ROOT
CONFIG = os.path.join(ROOT, "scripts", "check_all.json")
PROFILE = "ci"
GATES = ("push", "pull_request", "pull_request_target")
INVOCATION = re.compile(r"python3?\s+(scripts/([A-Za-z0-9_]+)\.py)([^\n\"']*)")
ROUTE_FILE = re.compile(r"(\.github/workflows/[A-Za-z0-9_.-]+\.ya?ml)")
EXECUTABLE = ("tests", "scripts")
MENTION = re.compile(r"([A-Za-z0-9_]+)\.py\"?\s*,?\s*([^\n]*)")
EXEC_HINT = re.compile(r"subprocess|sys\.executable|Popen|check_output|\"python|'python")
# A file that breaks an artefact on purpose proves a check can fail; it does not
# prove the committed artefact is current. It counts as a mention, not coverage.
SUSPECT = re.compile(r"can_fail|self_test|mutation|break_")


def workflows() -> dict:
    """Every workflow's text, by repository-relative path."""
    found = {}
    for path in sorted(glob.glob(os.path.join(ROOT, ".github", "workflows", "*.y*ml"))):
        with open(path, encoding="utf-8", errors="replace") as handle:
            found[os.path.relpath(path, ROOT).replace(os.sep, "/")] = handle.read()
    return found


def triggers(text: str) -> set:
    """The events a workflow listens for, read from its `on:` block.

    Read rather than assumed: a scheduled workflow is the route an excluded guard runs by, and
    counting it as a push gate would let the exclusion look like coverage.
    """
    lines = text.splitlines()
    for number, line in enumerate(lines):
        if not re.match(r"^on:\s*", line):
            continue
        inline = line.split(":", 1)[1].strip()
        if inline.startswith("["):
            return {t.strip().strip("'\"") for t in inline.strip("[]").split(",") if t.strip()}
        found = set()
        for following in lines[number + 1:]:
            if not following.strip() or following.lstrip().startswith("#"):
                continue
            if not following.startswith((" ", "\t")):
                break
            match = re.match(r"^\s+([A-Za-z_]+):", following)
            if match:
                found.add(match.group(1))
        return found
    return set()


def invocations(text: str) -> list:
    """(script name, the rest of the line) for every scripts/*.py a workflow runs."""
    found = []
    for line in text.splitlines():
        for match in INVOCATION.finditer(line):
            found.append((match.group(2), match.group(3)))
    return found


def profile_run(profile: str = PROFILE) -> tuple:
    """The guards the named profile runs, and the exclusions it declares, as check_all reads them."""
    selected, exclusions = check_all.resolve_profile(profile, check_all.guards())
    return {os.path.basename(path)[:-3] for path, _ in selected}, exclusions


def local_checks() -> set:
    """Guards the runner enumerates, whether or not a profile runs them."""
    return {os.path.basename(path)[:-3] for path, _ in check_all.guards()}


def mentions() -> dict:
    """Which scripts the tests and guards run, with which flag, and where."""
    seen: dict = {}
    for folder in EXECUTABLE:
        base = os.path.join(ROOT, folder)
        if not os.path.isdir(base):
            continue
        for dirpath, _dirs, names in os.walk(base):
            for name in names:
                if not name.endswith(".py") or name.startswith("check_all"):
                    continue
                path = os.path.join(dirpath, name)
                rel = os.path.relpath(path, ROOT)
                try:
                    with open(path, encoding="utf-8", errors="replace") as handle:
                        lines = handle.read().splitlines()
                except OSError:
                    continue
                for number, line in enumerate(lines, 1):
                    for match in MENTION.finditer(line):
                        script, rest = match.group(1), match.group(2)
                        if rel == os.path.join("scripts", script + ".py"):
                            continue      # a script is not evidence for itself
                        flags = re.findall(r"--check[A-Za-z-]*", rest)
                        if not flags:
                            continue
                        seen.setdefault(script, []).append({
                            "where": "%s:%d" % (rel, number),
                            "flags": sorted(set(flags)),
                            "executes": bool(EXEC_HINT.search(line)),
                            "suspect": bool(SUSPECT.search(rel)),
                        })
    return seen


def exceptions() -> dict:
    try:
        with open(CONFIG, encoding="utf-8") as handle:
            return json.load(handle).get("ci_parity_exceptions") or {}
    except (OSError, ValueError):
        return {}


def route_problems(name: str, route: str, texts: dict) -> list:
    """What is wrong with the route an exclusion names, if anything."""
    if route.split()[0].lower() == "fetched-dependency":
        return []      # installed by the job that needs it, not a workflow of this repository
    named = ROUTE_FILE.findall(route)
    if not named:
        return ["%s is excluded with route %r, which names no workflow to look at" % (name, route)]
    problems = []
    for rel in named:
        if rel not in texts:
            problems.append("%s is excluded with route %r, and %s does not exist" % (name, route, rel))
        elif not any(script == name for script, _ in invocations(texts[rel])):
            problems.append("%s is excluded with route %r, and %s never runs it"
                            % (name, route, rel))
    return problems


def classify(texts: dict) -> dict:
    gates = {path: text for path, text in texts.items() if triggers(text) & set(GATES)}
    local = local_checks()
    try:
        run_by_profile, exclusions = profile_run()
    except check_all.ProfileError as error:
        return {"error": str(error)}
    excluded = {os.path.basename(path)[:-3] for path in exclusions}
    named = set()
    runner = ""
    for path, text in gates.items():
        for name, rest in invocations(text):
            if name == "check_all":
                if "--profile" in rest and PROFILE in rest:
                    runner = runner or path
            else:
                named.add(name)

    route_issues = []
    for path, entry in sorted(exclusions.items()):
        route_issues += route_problems(os.path.basename(path)[:-3], entry["route"], texts)

    declared = exceptions()
    seen = mentions()
    # The original direction: a check a workflow runs that the runner does not enumerate.
    unaccounted = sorted(name for name in named - local - set(declared)
                         if not any(u["executes"] and not u["suspect"]
                                    and "--check" in u["flags"] for u in seen.get(name, [])))
    return {
        "guards_defined": len(local),
        "ci_invokes": len((run_by_profile | named) & local),
        "run_by_the_profile": len(run_by_profile),
        "named_by_a_step": sorted(named & local - run_by_profile),
        "excluded": {os.path.basename(p)[:-3]: e for p, e in sorted(exclusions.items())},
        "runner_invoked_in": runner,
        "uncovered": sorted(local - run_by_profile - named - excluded),
        "exclusions_naming_nothing": sorted(excluded - local),
        "route_problems": route_issues,
        "unaccounted": unaccounted,
        "stale_declarations": sorted(name for name in declared if name in local),
        "declarations_without_a_reason": sorted(name for name, why in declared.items()
                                                if len(str(why).strip()) < 20),
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    report = classify(workflows())
    if "error" in report:
        print("FAIL the %s profile cannot be read: %s" % (PROFILE, report["error"]), file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(report, indent=1))
        return 0

    print("CI invokes %d of %d guards: %d through scripts/check_all.py --profile %s in %s, "
          "%d named by a step of their own, %d excluded with a route"
          % (report["ci_invokes"], report["guards_defined"], report["run_by_the_profile"],
             PROFILE, report["runner_invoked_in"] or "no workflow",
             len(report["named_by_a_step"]), len(report["excluded"])))
    for name in report["named_by_a_step"]:
        print("ok-by-step %s  a push workflow runs it by its own path" % name)
    for name, entry in report["excluded"].items():
        print("excluded %s  %s (route: %s)" % (name, entry["reason"], entry["route"]))

    failures = False
    if not report["runner_invoked_in"]:
        failures = True
        print("FAIL no push-triggered workflow runs scripts/check_all.py --profile %s, so the "
              "green tick on a pull request covers whatever a hand-written list covers"
              % PROFILE, file=sys.stderr)
    for name in report["uncovered"]:
        failures = True
        print("UNCOVERED %s  the runner defines it and no push runs it: add it to the %s profile, "
              "or exclude it there with a reason and a route" % (name, PROFILE), file=sys.stderr)
    for name in report["exclusions_naming_nothing"]:
        failures = True
        print("EXCLUSION %s  is excluded from the %s profile and is not a guard this repository "
              "has" % (name, PROFILE), file=sys.stderr)
    for problem in report["route_problems"]:
        failures = True
        print("ROUTE %s" % problem, file=sys.stderr)
    for name in report["unaccounted"]:
        failures = True
        print("UNACCOUNTED %s  a workflow runs it, scripts/check_all.py does not enumerate it, and "
              "nothing declares it" % name, file=sys.stderr)
    for name in report["stale_declarations"]:
        failures = True
        print("STALE %s  is declared in ci_parity_exceptions and the runner enumerates it now"
              % name, file=sys.stderr)
    for name in report["declarations_without_a_reason"]:
        failures = True
        print("THIN %s  is declared without a reason; a declaration that does not say what is "
              "missing is the same as none" % name, file=sys.stderr)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
