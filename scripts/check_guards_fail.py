#!/usr/bin/env python3
"""Prove each guard's failure branch has been taken: plant the fault in a copy, watch it reject.

A guard that runs, passes, and has never printed FAIL has never executed the code that exits
non-zero. The suite reaches it; nobody has shown it can fail. That is the same defect as a guard
that examines nothing, one level down: the pass line looks identical either way.

For each case below: copy the repository to a temporary directory, apply one mutation to the copy,
prove the mutation changed the bytes, run the guard there and require a non-zero exit, then run the
same guard on a pristine copy and require zero. A guard is in exactly one of three states:

  proved    a case below has been seen failing on a planted fault and passing without it;
  declared  no case yet, named here with the reason - network, a history rewrite, a fixture this
            harness does not build - so the gap is on the record rather than invisible;
  neither   a guard added without either, which fails this run. That is the ratchet: a new guard
            cannot land without a case or a declared reason.

    python3 scripts/check_guards_fail.py
    python3 scripts/check_guards_fail.py --only scripts/check_page.py   # one case, while writing it

The mutation never touches this repository: every case works on a copy, and a copy that is not
mutated is run first so a guard that fails on a clean tree cannot be mistaken for a proved case.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Guards with no case yet, and why. Grouped by the thing that makes a case hard, because the
# reason has to be specific enough that the next lane can tell whether it still applies.
REASONS = {
    "network": "it reads a remote or a served page, so the failure depends on the network rather "
               "than on a file this harness can plant",
    "history": "proving it fails means rewriting git history in the copy (an author, a commit "
               "identity), which this harness does not do yet",
    "generator": "its subject is a generated artefact and the case lives in check_meta.py, which "
                 "mutates that artefact and requires this check to reject it",
    "fixture": "it needs a fabricated input this harness does not build yet - a planted console, "
               "a crafted pcap, a rewritten engine - and the case is owed rather than done",
    "self": "it is this harness, and a case for it would be a case for the harness proving the "
            "harness can fail",
}
DECLARED = {
    "scripts/check_page.py": "generator",
    "scripts/check_page_stamp.py": "generator",
    "scripts/check_docs_numbers.py": "generator",
    "scripts/check_live.py": "network",
    "scripts/check_readme_render.py": "network",
    "scripts/check_commit_identity.py": "history",
    "scripts/check_staged.py": "history",
    "scripts/check_remote_ahead.py": "history",
    "scripts/check_meta.py": "self",
    "scripts/check_guards_fail.py": "self",
    "scripts/check_console.py": "fixture",
    "scripts/check_palette.py": "fixture",
    "scripts/check_no_agent_attribution.py": "fixture",
    "scripts/check_contrast.py": "fixture",
    "scripts/check_layout_display.py": "fixture",
    "scripts/check_line_cache.py": "fixture",
    "scripts/check_literal_gate.py": "fixture",
    "scripts/check_package_claims.py": "fixture",
    "scripts/check_row_contents.py": "fixture",
    "scripts/check_self_scan.py": "fixture",
    "scripts/check_exit_codes.py": "fixture",
    "scripts/check_mechanisms.py": "fixture",
    "scripts/check_page_claims.py": "fixture",
    "scripts/check_cited_sources.py": "fixture",
    "scripts/check_labels_match_findings.py": "fixture",
    "scripts/check_perf_result.py": "fixture",
    "scripts/check_svg_claims.py": "fixture",
    "scripts/check_test_runner.py": "fixture",
    "scripts/check_ci_parity.py": "fixture",
    "scripts/render_comparison_table.py": "generator",
    "scripts/render_figures.py": "generator",
    "scripts/render_findings_table.py": "generator",
    "scripts/render_header_svg.py": "generator",
    "scripts/render_readme_figures.py": "generator",
    "scripts/render_rule_table.py": "generator",
    "scripts/build_stamp.py": "generator",
}


def replace(root: str, rel: str, old: str, new: str) -> bool:
    path = os.path.join(root, rel)
    with open(path, encoding="utf-8") as handle:
        text = handle.read()
    if old not in text:
        raise SystemExit("the case for %s cannot be planted: %r is not in it" % (rel, old))
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text.replace(old, new, 1))
    return True


def truncate(root: str, rel: str, keep: int = 10) -> bool:
    path = os.path.join(root, rel)
    with open(path, encoding="utf-8") as handle:
        text = handle.read()
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text[:keep])
    return True


def append(root: str, rel: str, extra: str) -> bool:
    path = os.path.join(root, rel)
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(extra)
    return True


def git(root: str, *args: str) -> None:
    subprocess.run(["git", "-C", root, "-c", "user.name=case", "-c", "user.email=case@e.invalid"]
                   + list(args), check=True, capture_output=True, text=True)


def delete_a_test_file(root: str) -> bool:
    """Remove one test module and commit it, so the suite shrinks with nothing saying why.

    The guard's subject is a change in the suite's size between HEAD~1 and HEAD, so the fault has
    to be a real commit: a deleted file left uncommitted would show the guard a tree it is right
    to call clean.
    """
    path = os.path.join(root, "tests", "test_canary_guard.py")
    if not os.path.exists(path):
        return False
    os.unlink(path)
    git(root, "add", "-A")
    git(root, "commit", "-qm", "case: a test file deleted with nothing said about it")
    return True


def index_stale(root: str) -> bool:
    """Stage the empty blob for a file that has content: the fault this guard exists for.

    The index holds a blob that is not the bytes on disk, so what a commit would carry is not what
    the worktree shows. Planted with hash-object and update-index, not `git add`: git add consults
    the stat cache per path and skips the file it believes is unchanged.
    """
    rel = "README.md"
    empty = subprocess.run(["git", "-C", root, "hash-object", "-t", "blob", "--stdin"],
                           input=b"", capture_output=True, check=False)
    sha = empty.stdout.decode().strip()
    if not sha:
        return False
    subprocess.run(["git", "-C", root, "update-index", "--cacheinfo",
                    "100644,%s,%s" % (sha, rel)], capture_output=True, check=False)
    return True


def plant_unverified_return_zero(root: str) -> bool:
    """Put a `return 0` under the first branch that prints an unverified line.

    The guard's whole claim is that no branch reports success for not running, so the fault to
    plant is exactly that: one honest line, then a zero exit. Taken from the file rather than
    written by hand so the case cannot drift from the wording the guard matches.
    """
    path = os.path.join(root, "scripts", "check_live.py")
    with open(path, encoding="utf-8") as handle:
        lines = handle.read().split("\n")
    for index, line in enumerate(lines):
        if "print(" in line and ("unverified:" in line or "could not" in line):
            indent = line[:len(line) - len(line.lstrip())]
            lines.insert(index + 1, indent + "return 0")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("\n".join(lines))
            return True
    return False


def plant_build_file(root: str) -> bool:
    os.makedirs(os.path.join(root, "build", "lib"), exist_ok=True)
    with open(os.path.join(root, "build", "lib", "probe.py"), "w", encoding="utf-8") as handle:
        handle.write("# build output that somebody committed\n")
    git(root, "add", "-f", "build/lib/probe.py")
    return True


def commit_around_a_staged_file(root: str) -> bool:
    # Stage a README edit, then commit something else: the index keeps a change HEAD does not.
    append(root, "README.md", "\n<!-- case -->\n")
    git(root, "add", "README.md")
    append(root, "CHANGELOG.md", "\n<!-- case -->\n")
    git(root, "add", "CHANGELOG.md")
    git(root, "commit", "-q", "-o", "CHANGELOG.md", "-m", "case: changelog only")
    return True



def bump_number(root: str, rel: str, pattern: str) -> bool:
    """Change the first number a pattern captures, by one. Derived, so the case cannot go stale."""
    import re
    path = os.path.join(root, rel)
    with open(path, encoding="utf-8") as handle:
        text = handle.read()
    matches = list(re.finditer(pattern, text))
    if not matches:
        raise SystemExit("the case for %s cannot be planted: %r matches nothing in it" % (rel, pattern))
    # Every occurrence: the guard may read the last one, and a case that changes only the first is
    # a case that passes for the wrong reason - which is what this harness exists to catch.
    changed = text
    for match in reversed(matches):
        value = match.group(1)
        changed = (changed[:match.start(1)] + str(int(value.replace(",", "")) + 1)
                   + changed[match.end(1):])
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(changed)
    return True


def decrement(root: str, rel: str, pattern: str) -> bool:
    """Lower the first number a pattern captures, by one: the direction that stayed green."""
    import re
    path = os.path.join(root, rel)
    with open(path, encoding="utf-8") as handle:
        text = handle.read()
    matches = list(re.finditer(pattern, text))
    if not matches:
        raise SystemExit("the case for %s cannot be planted: %r matches nothing" % (rel, pattern))
    changed = text
    for match in reversed(matches):
        value = int(match.group(1).replace(",", ""))
        changed = changed[:match.start(1)] + str(value - 1) + changed[match.end(1):]
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(changed)
    return True


def source_numbers(root: str, path: str, pointer: str) -> set:
    """What the guard compares a row against, read from the copy with the guard's own resolver."""
    sys.path.insert(0, os.path.join(root, "scripts"))
    import check_readme_row_numbers  # noqa: E402  - the resolver is the thing being relied on
    return check_readme_row_numbers.source_numbers(root, "", path, pointer, {}) or set()


def sentinel_absent(numbers: set, value: str = "9999") -> bool:
    """Prove the guard's own source does not carry the sentinel before a case plants it.

    A mutation to a value the source can legitimately hold proves nothing: the guard is right to
    accept it, and the case passes whether or not the guard works. The check is against what this
    row resolves to, not against every file in the tree - a CSS length of 9999 is irrelevant to a
    count in a results file - and the answer is printed so the next reader does not have to trust
    it.
    """
    if value in numbers:
        raise SystemExit("the row's source carries %s (%s), so planting it proves nothing; pick "
                         "another value and check it the same way" % (value, sorted(numbers)))
    print("sentinel %s carried by this row's source (%s)? no"
          % (value, ", ".join(sorted(numbers)) or "nothing"))
    return True


def set_value(root: str, rel: str, pattern: str, value: str = "9999",
              source: tuple = ()) -> bool:
    """Replace the first number a pattern captures with a sentinel the row's source cannot carry.

    A mutation to a value the source holds proves nothing: the guard is right to accept it, and
    the case passes whether or not the guard works. The check is against what this row resolves
    to, through the guard's own resolver - not against every file in the tree, where a CSS length
    of 9999 would refuse a sentinel that is absent from the comparison the guard actually makes.
    """
    import re
    path = os.path.join(root, rel)
    with open(path, encoding="utf-8") as handle:
        text = handle.read()
    match = re.search(pattern, text)
    if not match:
        raise SystemExit("the case for %s cannot be planted: %r matches nothing" % (rel, pattern))
    if source:
        sentinel_absent(source_numbers(root, source[0], source[1]), value)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text[:match.start(1)] + value + text[match.end(1):])
    return True


def figure_in_the_first_cell(root: str, rel: str = "README.md") -> bool:
    """Move a row's figure into its first cell and break it there.

    The parser used to skip the first cell as "the label", so a row that states its figure there
    was never compared. This case puts the figure where such a row puts it, so a parser that stops
    reading the first cell again fails here rather than passing.
    """
    import re
    path = os.path.join(root, rel)
    with open(path, encoding="utf-8") as handle:
        text = handle.read()
    pattern = re.compile(r"\| (Findings on the ten-repository corpus) \| (\d+) \|")
    match = pattern.search(text)
    if not match:
        raise SystemExit("no row to move a figure out of")
    changed = text[:match.start()] + "| 9999 %s | 9999 |" % match.group(1) + text[match.end():]
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(changed)
    git(root, "commit", "-qam", "case: figure in the first cell")
    return True


def plant_a_crlf(root: str) -> bool:
    """Commit a text file that carries a CRLF: the state the checkout-bytes guard exists for."""
    path = os.path.join(root, "docs", "crlf-probe.md")
    with open(path, "wb") as handle:
        handle.write(b"a line\r\n")
    git(root, "add", "docs/crlf-probe.md")
    return True


def digest(root: str) -> str:
    """A hash of every file in the tree: the proof that a mutation changed something, anywhere."""
    running = hashlib.sha256()
    # The index is state a mutation can change on its own: an index_stale fault leaves every file
    # on disk byte-identical and changes only .git/index, so a digest that skips .git would call
    # that mutation "no change" and refuse the case.
    index = os.path.join(root, ".git", "index")
    if os.path.exists(index):
        with open(index, "rb") as handle:
            running.update(hashlib.sha256(handle.read()).digest())
    for folder, dirs, names in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in (".git", "__pycache__"))
        for name in sorted(names):
            path = os.path.join(folder, name)
            running.update(os.path.relpath(path, root).encode())
            try:
                with open(path, "rb") as handle:
                    running.update(hashlib.sha256(handle.read()).digest())
            except OSError:
                running.update(b"unreadable")
    return running.hexdigest()


def break_page_number(root: str) -> bool:
    """Break the page the way check_meta does, so this case plants a fault that is known to bite."""
    sys.path.insert(0, os.path.join(ROOT, "scripts"))
    import check_meta  # noqa: E402  - its mutations are the ones already proved against check_page

    path = os.path.join(root, "docs", "index.html")
    with open(path, encoding="utf-8") as handle:
        text = handle.read()
    for broken, _what in check_meta.mutations(text):
        if broken != text:
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(broken)
            return True
    raise SystemExit("check_meta produced no mutation of the page")


def restamp_wrong(root: str) -> bool:
    """Change the build stamp the page carries, so the page names a build it is not."""
    import re
    path = os.path.join(root, "docs", "index.html")
    with open(path, encoding="utf-8") as handle:
        text = handle.read()
    match = re.search(r'<meta name="build" content="([^"]*)"', text)
    if not match:
        raise SystemExit("no build stamp in the page to change")
    changed = text[:match.start(1)] + "0" * len(match.group(1)) + text[match.end(1):]
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(changed)
    # The guard reads the committed page, so the fault has to be committed to exist for it.
    git(root, "commit", "-qam", "case: page names a build it is not")
    return True


# guard, mutation, and what the mutation is. Each mutation must change bytes on disk, which is
# checked rather than assumed: a mutation that writes the same bytes proves nothing.
CASES = [
    # The comparison has to add up to itself: a total that disagrees with its own breakdown is
    # the shape the generated section would otherwise render faithfully.
    ("scripts/check_comparison_totals.py",
     lambda r: bump_number(r, "bench/results/comparison-2026-12-31.json",
                           r"\"findings\": (161)"),
     "a tool's total findings changed and its per-repository breakdown left alone"),
    # The claim block is generated, so its fault is a sentence that the runs do not produce. The
    # case moves a number inside a generated sentence and leaves every file behind it alone: the
    # guard has to notice that the prose and the render disagree, not that a number is wrong.
    ("scripts/render_claims.py",
     lambda r: replace(r, "docs/index.html", "the same 7 real credential files",
                       "the same 8 real credential files"),
     "a claim sentence whose number the committed runs do not produce"),


    ("scripts/check_rule_counts.py",
     lambda r: bump_number(r, "README.md", r"(\d+) content rules"),
     "the README rule count changed"),
    ("scripts/check_test_count.py",
     lambda r: bump_number(r, "README.md", r"tests-(\d+)%20passing"),
     "the README test count changed"),
    # The count guard above compares the README with the suite, which is the tree agreeing with
    # itself. This one compares the suite with the previous commit, so the fault is a commit
    # that shrank the suite and said nothing.
    ("scripts/check_test_count_delta.py", delete_a_test_file,
     "a test file deleted in a commit that does not say why the suite shrank"),
    ("scripts/check_docs_guard_counts.py",
     lambda r: bump_number(r, "README.md", r"(\d+) of the \d+ guards"),
     "a guard count in the README that the runner does not produce"),
    ("scripts/check_checkout_bytes.py", plant_a_crlf,
     "a tracked text file that carries a CRLF"),
    ("scripts/check_page_complete.py", lambda r: truncate(r, "docs/index.html"),
     "the page written as a 10-byte prefix"),
    ("scripts/check_canary.py", lambda r: truncate(r, "canary/plain.py", 0),
     "the canary that must always fire emptied"),
    ("scripts/check_assets.py",
     lambda r: append(r, "docs/index.html", '<img src="docs/does-not-exist.png" alt="">\n'),
     "a page pointing at a local file that is not there"),

    # The index holding a blob that is not the bytes on disk. The guard skipped exactly this path
    # until 2027-01-02, because git reports it as changed and the guard treated a reported path as
    # visible and therefore not its business: it counted 527 files on a clean tree and 526 with the
    # fault planted, silently dropping the one it could not explain.
    ("scripts/check_worktree_matches_index.py", index_stale,
     "an index blob that is not the bytes on disk"),
    ("scripts/check_unverified_exit.py", plant_unverified_return_zero,
     "an unverified branch returning 0"),

    ("scripts/check_tracked_build_output.py", plant_build_file,
     "a build artefact committed to the index"),
    ("scripts/check_index_matches_head.py", commit_around_a_staged_file,
     "a staged file left out of the commit"),
    ("scripts/check_readme_row_numbers.py",
     lambda r: (bump_number(r, "README.md", r"\| Files scanned \| ([\d,]+) \|"),
                git(r, "commit", "-qam", "case"))[0],
     "a README row whose number its file does not carry"),
    # A one-digit figure specifically: these were exempt from the comparison until 2026-12-31,
    # and a case that only ever moves a multi-digit figure would not notice the exemption return.
    ("scripts/check_readme_row_numbers.py",
     lambda r: (set_value(r, "README.md", r"\| Findings on the ten-repository corpus \| (\d+) \|",
                          source=("bench/results/public.json", "totals.findings")),
                git(r, "commit", "-qam", "case: one-digit row figure"))[0],
     "a one-digit figure in a README row, changed to a value the source cannot carry"),
    # A row resolved through an exact #count: pointer, changed downwards: this is the shape that
    # stayed green while the pointer was unread and the figure was a single digit.
    ("scripts/check_readme_row_numbers.py",
     lambda r: (set_value(r, "README.md", r"\| Findings judged real \| (\d+) \|",
                          source=("bench/labels.json", "labels#count:known-real")),
                git(r, "commit", "-qam", "case: #count row figure"))[0],
     "a #count row's figure, changed to a value the source cannot carry"),
    ("scripts/check_readme_row_numbers.py", figure_in_the_first_cell,
     "a row whose figure sits in the first cell, broken there"),
]


def copy_repository(into: str) -> str:
    target = os.path.join(into, "repo")
    shutil.copytree(ROOT, target, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    return target


def run_guard(root: str, guard: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, os.path.join(root, guard)], cwd=root,
                          capture_output=True, text=True)


def main(argv=None) -> int:
    # A guard whose instrument is missing is cannot-decide, not red: it did not look, so it
    # cannot say a fault exists. 3 is the runner's undecided outcome and it names what is absent.
    import shutil
    if shutil.which("git") is None:
        print("CANNOT DECIDE: git is not on PATH, so this guard cannot read the repository")
        return 3
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--only", help="run one guard's case")
    args = parser.parse_args(argv)

    from check_all import guards  # noqa: E402  - the enumeration is the set being proved

    sys.path.insert(0, os.path.join(ROOT, "scripts"))
    from check_all import guards  # noqa: E402

    proved, failures = [], []
    cases = [case for case in CASES if not args.only or case[0] == args.only]
    for guard, mutate, what in cases:
        with tempfile.TemporaryDirectory() as tmp:
            clean = copy_repository(tmp)
            before = run_guard(clean, guard)
            if before.returncode != 0:
                failures.append("%s fails on an unmutated copy, so its case proves nothing: %s"
                                % (guard, (before.stdout + before.stderr).strip().splitlines()[-1:]))
                continue
            target = os.path.join(tmp, "mutated")
            shutil.copytree(clean, target)
            was = digest(target)
            mutate(target)
            if digest(target) == was:
                failures.append("%s: the mutation changed no byte in the copy, so this case is not "
                                "planting what it says" % guard)
                continue
            after = run_guard(target, guard)
            if after.returncode == 0:
                failures.append("%s passed on a planted fault (%s): its failure branch has never "
                                "run" % (guard, what))
                continue
        proved.append(guard)

    defined = [os.path.relpath(path, ROOT).replace(os.sep, "/") for path, _ in guards()]
    declared = {g for g in defined if g in DECLARED}
    neither = sorted(set(defined) - set(proved) - declared)
    stale = sorted(set(proved) & declared)
    thin = sorted(g for g, key in DECLARED.items() if key not in REASONS)

    for failure in failures:
        print("FAIL %s" % failure, file=sys.stderr)
    for guard in neither:
        print("NO CASE %s: a guard with neither a proved failure case nor a declared reason, so "
              "nothing here knows it can fail" % guard, file=sys.stderr)
    for guard in stale:
        print("STALE %s: declared as having no case and it has one now" % guard, file=sys.stderr)
    for guard in thin:
        print("THIN %s: declared with a reason key that does not exist" % guard, file=sys.stderr)

    print("guards that can fail: %d proved by a planted fault, %d declared with a reason, "
          "%d with neither, of %d guard(s)"
          % (len(proved), len(declared), len(neither), len(defined)))
    return 1 if (failures or neither or stale or thin) else 0


if __name__ == "__main__":
    sys.exit(main())
