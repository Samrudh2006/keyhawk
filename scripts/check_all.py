#!/usr/bin/env python3
"""One command that runs every guard this repository actually has.

Enumerated, not listed: any scripts/check_*.py is run, any scripts/render_*.py
that knows a --check mode is run in it, and the test suite is run. A guard added
tomorrow is picked up without touching this file.

    python3 scripts/check_all.py            # run everything, exit non-zero on drift
    python3 scripts/check_all.py --profile ci   # everything a push can run, exclusions named
    python3 scripts/check_all.py --self-test  # prove each guard fails on a broken number

The self-test matters more than the run: a guard that cannot fail is a script
that prints OK. It copies the page, breaks a number in the copy, and requires the
guard to reject it.
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import atomic_io  # noqa: E402  - a self-test that breaks a tracked page must not leave it broken

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG = os.path.join(ROOT, "scripts", "check_all.json")
GUARD_DIRS = [d for d in ("scripts", "bench") if os.path.isdir(os.path.join(ROOT, d))]

# The ways a guard that cannot run in a build still runs. An exclusion names one of these and the
# place it runs, so a reader can go and look at the thing that would catch the fault.
ROUTE_KINDS = ("nightly", "post-deploy", "fetched-dependency")


class ProfileError(Exception):
    """A profile that cannot be read: it would hide a guard rather than exclude it openly."""


def _python_files(pattern: str) -> list:
    found = []
    for folder in GUARD_DIRS:
        found += glob.glob(os.path.join(ROOT, folder, pattern))
    return sorted(found)


def _run(path: str, *extra: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, path] + list(extra), cwd=ROOT,
                          capture_output=True, text=True)


def _supports(path: str, flag: str) -> bool:
    try:
        with open(path, encoding="utf-8") as fh:
            return flag in fh.read()
    except OSError:
        return False


def _needs_arguments() -> dict:
    """Guards that cannot be run blind, named with the reason they cannot.

    This used to be decided by reading argparse's error text out of a guard's stderr - a skip
    whose trigger was a message string. A guard that failed for any other reason containing that
    phrase was skipped, and a guard whose message changed started failing, and nothing said which
    of the two had happened. A table entry is the same decision, made where a reader can see it.
    """
    try:
        with open(CONFIG, encoding="utf-8") as fh:
            return {str(k): str(v) for k, v in (json.load(fh).get("needs_arguments") or {}).items()}
    except (OSError, ValueError):
        return {}


def _not_run() -> dict:
    """Guards that have nothing to examine here, named with the reason they do not run.

    A guard that watches nothing and exits 0 is the failure mode this file exists to prevent,
    so a guard in that position is declared rather than run: the sweep prints it with its
    reason, and it does not count as a guard that ran.
    """
    try:
        with open(CONFIG, encoding="utf-8") as fh:
            return {str(k): str(v) for k, v in (json.load(fh).get("not_run") or {}).items()}
    except (OSError, ValueError):
        return {}


def guards() -> list:
    """Every check script, plus every renderer that can verify without writing."""
    found = [(p, []) for p in _python_files("check_*.py") if not p.endswith("check_all.py")]
    # Every builder that can verify without writing, so a builder added tomorrow is run locally
    # the day it is added rather than the day someone remembers to name it here.
    for pattern in ("render_*.py", "build_*.py"):
        for path in _python_files(pattern):
            if _supports(path, "--check"):
                found.append((path, ["--check"]))
    declared = _not_run()
    return [(path, extra) for path, extra in found
            if os.path.relpath(path, ROOT).replace(os.sep, "/") not in declared]


def _floor() -> int:
    """The number of broken figures the self-test must reject in this repository.

    Written down rather than assumed: a guard that narrows quietly would otherwise
    keep printing a ratio nobody reads. Widening a guard is rewarded, narrowing it
    turns the self-test red.
    """
    try:
        with open(CONFIG, encoding="utf-8") as fh:
            return int(json.load(fh).get("self_test_floor", 1))
    except (OSError, ValueError):
        return 1


def _guard_floor() -> int:
    """The number of guards this repository is expected to run.

    Enumerating guards by glob stops one being dropped from a list; the floor stops
    one being dropped from the repository. Lowering it is a red build.
    """
    try:
        with open(CONFIG, encoding="utf-8") as fh:
            return int(json.load(fh).get("guard_floor", 1))
    except (OSError, ValueError):
        return 1


def profiles() -> dict:
    """Named subsets of the sweep, each with the guards it cannot run and why."""
    try:
        with open(CONFIG, encoding="utf-8") as fh:
            return {str(k): (v or {}) for k, v in (json.load(fh).get("profiles") or {}).items()}
    except (OSError, ValueError):
        return {}


def resolve_profile(name: str, available: list) -> tuple:
    """(the guards to run, the exclusions) for a named profile, with every exclusion checked.

    An exclusion is only honest when it names a guard that exists, says why that guard cannot run
    in this profile's environment, and names the route it runs by instead. Each of the three is
    checked here, and a profile that fails any of them is a red build: an exclusion naming a
    guard that is not there, or carrying no reason, is a guard that stopped running without
    anyone being told.
    """
    known = profiles()
    if name not in known:
        raise ProfileError("no profile named %r; this repository declares %s"
                           % (name, ", ".join(sorted(known)) or "none"))
    spec = known[name] or {}
    paths = {os.path.relpath(path, ROOT).replace(os.sep, "/"): (path, extra)
             for path, extra in available}
    exclusions = {}
    for raw, entry in sorted((spec.get("exclude") or {}).items()):
        key = str(raw).replace(os.sep, "/").lstrip("./")
        if key not in paths:
            raise ProfileError(
                "profile %r excludes %s, which is not a guard this repository has: an exclusion "
                "naming nothing is a guard that stopped running quietly" % (name, key))
        entry = entry if isinstance(entry, dict) else {}
        reason = str(entry.get("reason") or "").strip()
        route = str(entry.get("route") or "").strip()
        if len(reason) < 20:
            raise ProfileError("profile %r excludes %s with no reason a reader could weigh (%r)"
                               % (name, key, reason))
        kind = route.split()[0].lower() if route else ""
        if kind not in ROUTE_KINDS:
            raise ProfileError(
                "profile %r excludes %s with route %r, which names none of %s"
                % (name, key, route, ", ".join(ROUTE_KINDS)))
        exclusions[key] = {"reason": reason, "route": route}
    return [pair for rel, pair in sorted(paths.items()) if rel not in exclusions], exclusions


def _profile_floor(name: str, exclusions: dict) -> int:
    """The number of guards a profile must still run.

    Defaults to the repository floor minus the exclusions it declares, so excluding a guard
    lowers the count by exactly the one guard that was named, and deleting a second one still
    fails. A profile may state its own floor instead.
    """
    implied = max(1, _guard_floor() - len(exclusions))
    try:
        stated = (profiles().get(name) or {}).get("floor")
        if stated is not None:
            # A stated floor may only raise the bar. Taking it as given let a profile lower its
            # own floor by one and drop a guard in the same commit: the exclusion lowered the
            # arithmetic and the edit lowered the number, so the two cancelled and the build
            # stayed green. The arithmetic is the floor; the stated number is a promise to run
            # at least that many, and a promise below the arithmetic is not a promise.
            return max(int(stated), implied)
    except (OSError, ValueError):
        pass
    return implied


def _tree_state() -> str:
    try:
        return subprocess.run(["git", "status", "--porcelain"], cwd=ROOT,
                              capture_output=True, text=True).stdout
    except OSError:
        return ""


def run_suite(verbose: bool = True) -> int:
    tests = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-q"],
                           cwd=ROOT, capture_output=True, text=True)
    if tests.returncode != 0:
        print("FAIL the test suite", file=sys.stderr)
        for line in (tests.stderr or tests.stdout).strip().splitlines()[-8:]:
            print("     " + line, file=sys.stderr)
        return 1
    if verbose:
        ran = re.search(r"Ran (\d+) test", tests.stderr or "")
        print("ok   the test suite  %s tests (unittest, the runner ci.yml uses)"
              % (ran.group(1) if ran else ""))
    return 0


def run_all(verbose: bool = True, suite: bool = True, profile: str = "") -> int:
    failures = 0
    # Aggregates inherit the codes they aggregate: 1 when something failed, 3 when nothing failed
    # but something could not be decided, 0 only when every check decided and agreed. Flattening
    # 3 into 1 makes a gate red for a known reason on every push, and a gate that is red for a
    # known reason teaches people to ignore red (fleet standard, 2026-12-31).
    undecided = []
    before = _tree_state()
    selected = guards()
    exclusions: dict = {}
    if profile:
        selected, exclusions = resolve_profile(profile, selected)
    for path, extra in selected:
        result = _run(path, *extra)
        name = os.path.relpath(path, ROOT)
        rel = name.replace(os.sep, "/")
        if rel in _needs_arguments() and result.returncode != 0:
            # Declared as unable to run blind: a skip with its reason, not a pass and not a
            # failure. A guard that returns non-zero for any other reason still fails.
            print("skip %s  %s" % (name, _needs_arguments()[rel]))
            continue
        # A guard that examined nothing, or one that says in its own line that it is only
        # advising, is neither a pass nor a failure: it is a skip, and it says why.
        text = (result.stdout or "") + (result.stderr or "")
        nothing = ("EXAMINED NOTHING", "ADVISORY ", "no files named as intended")
        if result.returncode == 0 and any(marker in text for marker in nothing):
            reason = next((line.strip() for line in text.splitlines()
                           if any(marker in line for marker in nothing)), "")
            print("skip %s  %s" % (name, reason))
            continue
        if result.returncode == 3:
            # Could not ask the question. Not a failure, and named so a reader sees the reason.
            tail = (result.stdout + result.stderr).strip().splitlines()
            undecided.append((name, tail[-1] if tail else "exit 3"))
            print("cannot decide %s  %s" % (name, tail[-1] if tail else "exit 3"))
            continue
        if result.returncode != 0:
            failures += 1
            print("FAIL %s" % name, file=sys.stderr)
            for line in (result.stdout + result.stderr).strip().splitlines()[-6:]:
                print("     " + line, file=sys.stderr)
        elif verbose:
            tail = (result.stdout or result.stderr).strip().splitlines()
            print("ok   %s%s" % (name, ("  " + tail[-1]) if tail else ""))
    if suite:
        failures += run_suite(verbose)
    for name, reason in sorted(_not_run().items()):
        print("skip %s  %s" % (name, reason))
    known = {os.path.relpath(path, ROOT).replace(os.sep, "/") for path, _ in guards()}
    for rel, why in sorted(_needs_arguments().items()):
        if rel not in known:
            failures += 1
            print("FAIL needs_arguments names %s, which is not a guard this repository has"
                  % rel, file=sys.stderr)
        elif len(why.strip()) < 20:
            failures += 1
            print("FAIL needs_arguments names %s without a reason a reader could weigh" % rel,
                  file=sys.stderr)
    for name, entry in sorted(exclusions.items()):
        print("skip %s  excluded by profile %s: %s  (route: %s)"
              % (name, profile, entry["reason"], entry["route"]))
    after = _tree_state()
    if after != before:
        changed = sorted({line[3:] for line in after.splitlines()} -
                         {line[3:] for line in before.splitlines()})
        print("\nnote: running the guards rewrote %d file(s): %s"
              % (len(changed), ", ".join(changed[:5])), file=sys.stderr)
    floor = _profile_floor(profile, exclusions) if profile else _guard_floor()
    ran = len(selected)
    tail = "%d guards ran, %d excluded by profile %s, floor %d" % (
        ran, len(exclusions), profile, floor) if profile else "%d guards ran, floor %d" % (ran, floor)
    if ran < floor:
        failures += 1
        print("\nFAIL only %d guards ran and the floor is %d, so a guard was removed from the "
              "repository rather than from a list" % (ran, floor), file=sys.stderr)
    if failures:
        print("\n%d failed, %d could not be decided  %s" % (failures, len(undecided), tail),
              file=sys.stderr)
        for name, why in undecided:
            print("  cannot decide %s  %s" % (name, why), file=sys.stderr)
        return 1
    if undecided:
        print("\n0 failed, %d could not be decided  %s" % (len(undecided), tail))
        for name, why in undecided:
            print("  cannot decide %s  %s" % (name, why))
        return 3
    print("\nall guards pass  %s" % tail)
    return 0


def _visible_numbers(page: str, limit: int = 8) -> list:
    text = re.sub(r"<script\b.*?</script>", " ", page, flags=re.S | re.I)
    text = re.sub(r"<style\b.*?</style>", " ", text, flags=re.S | re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    seen, out = set(), []
    for match in re.finditer(r"(?<![\w.])(\d{1,4})(?![\w])", text):
        figure = match.group(1)
        if figure in seen:
            continue
        seen.add(figure)
        out.append(figure)
        if len(out) >= limit:
            break
    return out


def _break(page: str, figure: str) -> str:
    """Append a digit to the first place that figure is written in the markup."""
    at = page.find(">" + figure)
    insert = at + 1 + len(figure) if at != -1 else page.find(figure) + len(figure)
    return page[:insert] + "9" + page[insert:]


def self_test() -> int:
    """Prove the guards can fail: break a number, and require at least one to reject it.

    Two routes. A guard that takes --page is pointed at a broken copy. A repository
    whose guard reads the page at its own path is tested by breaking the real page
    for the length of one run and putting it back in a finally block.
    """
    page = os.path.join(ROOT, "docs", "index.html")
    if not os.path.exists(page):
        page = os.path.join(ROOT, "index.html")
    if not os.path.exists(page):
        print("no page to break", file=sys.stderr)
        return 1
    with open(page, encoding="utf-8") as fh:
        original = fh.read()
    figures = _visible_numbers(original)
    if not figures:
        print("no number in the visible text to break", file=sys.stderr)
        return 1

    page_guards = [p for p, _ in guards() if _supports(p, "--page")]
    if page_guards:
        caught = 0
        for figure in figures:
            broken_path = os.path.join(tempfile.mkdtemp(), "index.html")
            # A temporary directory, so a plain write is right here: nothing but this run reads it.
            with open(broken_path, "w", encoding="utf-8") as fh:
                fh.write(_break(original, figure))
            rejected = any(_run(p, "--page", broken_path).returncode != 0 for p in page_guards)
            shutil.rmtree(os.path.dirname(broken_path), ignore_errors=True)
            if rejected:
                caught += 1
        # The floor is the number of figures this self-test breaks, so a page that gains a
        # figure no guard reads is a red build. The stated number may only raise the bar: a
        # typed floor of 5 against 8 figures let three guards narrow in silence.
        floor = max(_floor(), len(figures))
        print("%s %d of %d broken numbers rejected by a page guard (floor %d)"
              % ("ok  " if caught >= floor else "FAIL", caught, len(figures), floor))
        return 0 if caught >= floor else 1

    # No --page route: break the real page once, run every guard, restore it.
    caught = 0
    # The page this breaks is a tracked one, and a kill between the truncate and the fill leaves
    # the repository with a broken page that the next run reads as truth. Atomic, both ways.
    try:
        for figure in figures:
            atomic_io.write_text(page, _break(original, figure))
            if any(_run(p, *extra).returncode != 0 for p, extra in guards()):
                caught += 1
    finally:
        atomic_io.write_text(page, original)
    if caught:
        floor = max(_floor(), len(figures))
        print("%s %d of %d broken numbers rejected (page restored, floor %d)"
              % ("ok  " if caught >= floor else "FAIL", caught, len(figures), floor))
        return 0 if caught >= floor else 1

    # Some pages are rendered from a committed results file, so the page carries no
    # literal figure to break. Break the number in the file that owns it instead.
    candidates = []
    for pattern in ("bench/results.json", "results/measurement.json", "results/*.json",
                    "eval/results/*.json", "bench/results/summary.json", "runs/*.json",
                    "bench/data/*.json", "eval/*.json"):
        candidates += sorted(glob.glob(os.path.join(ROOT, pattern)))
    for path in candidates[:4]:
        with open(path, encoding="utf-8") as fh:
            data = fh.read()
        # Scramble every digit at once. A guard that ties the page to this file must
        # fail; if it does not, the file is not what the guard reads.
        broken = re.sub(r"\d", "9", data)
        try:
            atomic_io.write_text(path, broken)
            if any(_run(p, *extra).returncode != 0 for p, extra in guards()):
                print("ok   a guard rejected a scrambled figure file %s (restored)"
                      % os.path.relpath(path, ROOT))
                return 0
        finally:
            atomic_io.write_text(path, data)
    print("FAIL nothing failed when a number was broken: no guard can fail here",
          file=sys.stderr)
    return 1


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--self-test", action="store_true",
                        help="prove every page guard fails when a number is broken")
    parser.add_argument("--quiet", action="store_true")
    parser.add_argument("--guards", action="store_true",
                        help="run the guards only, and say that the suite is the other half")
    parser.add_argument("--suite", action="store_true",
                        help="run the test suite only, and say that the guards are the other half")
    parser.add_argument("--list", action="store_true", help="print every guard the sweep runs")
    parser.add_argument("--profile", metavar="NAME",
                        help="run the named profile from check_all.json: the guards it keeps, "
                             "with each exclusion printed by name and its route")
    args = parser.parse_args(argv)
    if args.self_test:
        return self_test()
    if args.list:
        selected, exclusions = guards(), {}
        if args.profile:
            try:
                selected, exclusions = resolve_profile(args.profile, selected)
            except ProfileError as error:
                print("FAIL %s" % error, file=sys.stderr)
                return 1
        for path, extra in selected:
            print(os.path.relpath(path, ROOT) + (" " + " ".join(extra) if extra else ""))
        for name, entry in sorted(exclusions.items()):
            print("excluded %s  %s  (route: %s)" % (name, entry["reason"], entry["route"]))
        print("%d guard(s) run under %s, %d excluded, floor %d, and the test suite"
              % (len(selected), args.profile or "the full sweep", len(exclusions),
                 _profile_floor(args.profile, exclusions) if args.profile else _guard_floor()))
        return 0
    if args.suite:
        code = run_suite(not args.quiet)
        print("half 2 of 2: the guards are the other half, python3 scripts/check_all.py --guards")
        return code
    if args.guards:
        code = run_all(verbose=not args.quiet, suite=False, profile=args.profile or "")
        print("half 1 of 2: the test suite is the other half, python3 scripts/check_all.py --suite")
        return code
    return run_all(verbose=not args.quiet, profile=args.profile or "")


if __name__ == "__main__":
    sys.exit(main())
