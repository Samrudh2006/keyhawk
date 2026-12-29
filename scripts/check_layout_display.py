#!/usr/bin/env python3
"""Fail when a class given a grid or flex layout is reset to block outside a media query.

Two live faults of this shape were found in two of the user's repositories on the same evening,
and neither measure the session had been running could see either of them:

  loghawk    .grid3 and .grid2 were given display:block outside any media query, so at 1440 the
             three interoperability cells and the two install cards stacked in one column. The
             desktop page had no side-by-side layout at all, and every column measure returned
             zero for the correct reason: there were no columns to measure.
  ioctrace   .shead declared grid-template-columns:200px 1fr with a 36px gap, and a later rule
             reset display to block. Every one of seven section headers stacked, and the page
             still looked plausible. Removing one declaration restored the rail and shortened
             the page by 156px.

A computed-style check on the built page sees only the states it entered. A rule that collapses
a layout on hover, inside an open menu, or in a print sheet sits in the stylesheet for months and
then breaks the page the day someone adds it. The stylesheet source is the only place that fault
is visible before it ships, which is why this check reads the CSS and not the DOM.

The rule, exactly:

  a class that is given a layout (display:grid|flex, or grid-template-*, or flex-direction)
  and is also given display:block|inline|inline-block|table|flow-root|list-item
  outside every at-rule block is a conflict.

Two outcomes are accepted and neither is reported: the reset sits inside a media query (or any
other at-rule block, such as @media print), or the class is never given a layout at all. Anything
else is a conflict, and the report names both declarations by file and line so a reader can see
the pair rather than hunt for it.

Every run also plants two faults in a temporary stylesheet and requires them to be rejected, one
loghawk-shaped (a whole grid collapsed) and one ioctrace-shaped (a two-column rail collapsed to a
stack), plus one deliberate override inside a media query that must be left alone. A canary that
has never been seen to fail is a number, not a guard.

    python3 scripts/check_layout_display.py                 # this repository
    python3 scripts/check_layout_display.py --repo ../loghawk
    python3 scripts/check_layout_display.py --repos-dir ..  # every repository beside this one
"""

from __future__ import annotations

import argparse
import bisect
import glob
import os
import re
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

CONDITIONAL = ("@media", "@supports", "@container")
LAYOUT_DISPLAY = {"grid", "inline-grid", "flex", "inline-flex"}
LAYOUT_PROPS = {"grid-template-columns", "grid-template-rows", "grid-template",
                "grid-auto-flow", "grid-auto-columns", "grid-auto-rows",
                "flex-direction", "flex-wrap", "flex-flow"}
RESET_DISPLAY = {"block", "inline", "inline-block", "table", "flow-root", "list-item",
                 "table-row", "table-cell"}
CLASS = re.compile(r"\.(-?[_a-zA-Z][\w-]*)")


def selector_parts(selector: str) -> list:
    """(ancestor chain, subject compound) for each comma-separated part of a selector."""
    parts = []
    for part in selector.split(","):
        tokens = [t for t in re.split(r"[\s>+~]+", part.strip()) if t]
        if not tokens:
            continue
        parts.append((tuple(tokens[:-1]), tokens[-1]))
    return parts


def compatible(one: tuple, other: tuple) -> bool:
    """Could these two selector parts style the same element?

    A guard that matches on class name alone pairs `.dl.on{display:block}` with
    `.verdict.on{display:flex}` because both subjects carry the class `on`, and reports a fault
    that does not exist. Two parts can style one element only when their subject compounds name
    the same classes, and their ancestor chains agree: one chain must be a suffix of the other,
    because an element matched by `.hero .grid3` is also matched by `.grid3`.
    """
    chain_a, subject_a = one
    chain_b, subject_b = other
    if not (set(CLASS.findall(subject_a)) == set(CLASS.findall(subject_b))):
        return False
    short, long = (chain_a, chain_b) if len(chain_a) <= len(chain_b) else (chain_b, chain_a)
    return tuple(long[len(long) - len(short):]) == short if short else True


def subject_classes(selector: str) -> set:
    """Classes that are the subject of a selector, not context for a descendant.

    `.rail2 b{display:block}` sets a property on <b>, not on .rail2, and `.shotband > img` sets it
    on <img>. Reading every class in a selector reports those as resets of the grid they sit in,
    which is how a guard turns into noise: eleven such pairs in this repository and not one of
    them a fault. The subject is the last compound selector of each comma-separated part.
    """
    found = set()
    for part in selector.split(","):
        compound = re.split(r"[\s>+~]+", part.strip())
        compound = [c for c in compound if c]
        if not compound:
            continue
        found.update(CLASS.findall(compound[-1]))
    return found
STYLE_BLOCK = re.compile(r"<style\b[^>]*>(.*?)</style>", re.S | re.I)


def _blank(match: re.Match) -> str:
    return re.sub(r"[^\n]", " ", match.group(0))


def strip_comments(text: str) -> str:
    return re.sub(r"/\*.*?\*/", _blank, text, flags=re.S)


def parse_css(text: str, path: str) -> list:
    """Return (selector, line, conditional, [(prop, value, line), ...]) for every rule."""
    text = strip_comments(text)
    newlines = [i for i, ch in enumerate(text) if ch == "\n"]

    def line_at(pos: int) -> int:
        return bisect.bisect_left(newlines, pos) + 1

    rules = []
    stack = []          # (prelude, conditional) for each open at-rule block
    start = 0           # start of the current prelude
    i, n = 0, len(text)
    while i < n:
        ch = text[i]
        if ch == "{":
            prelude = text[start:i]
            if prelude.strip().startswith("@"):
                cond = bool(stack and stack[-1][1]) or prelude.strip().startswith(CONDITIONAL)
                stack.append((prelude.strip(), cond))
                start = i + 1
                i += 1
                continue
            depth, j = 1, i + 1
            while j < n and depth:
                if text[j] == "{":
                    depth += 1
                elif text[j] == "}":
                    depth -= 1
                j += 1
            body = text[i + 1:j - 1]
            selector = prelude.strip()
            if selector and "{" not in body:
                lead = len(prelude) - len(prelude.lstrip())
                decls = []
                pos = 0
                for part in body.split(";"):
                    seg = i + 1 + pos
                    pos += len(part) + 1
                    if ":" not in part:
                        continue
                    prop, value = part.split(":", 1)
                    prop = prop.strip().lower()
                    value = re.sub(r"\s+", " ", value.strip().lower())
                    if not prop or not value or prop.startswith("--"):
                        continue
                    offset = len(part) - len(part.lstrip())
                    decls.append((prop, value, line_at(seg + offset)))
                rules.append((selector, line_at(start + lead), bool(stack and stack[-1][1]), decls))
            i = j
            start = i
            continue
        if ch == "}":
            if stack:
                stack.pop()
            start = i + 1
        elif ch == ";":
            start = i + 1
        i += 1
    return rules


def scan(stylesheet: str, path: str) -> tuple:
    """Return (rules, layout decls, reset decls) for one stylesheet."""
    rules = parse_css(stylesheet, path)
    layout, reset = {}, {}
    for selector, line, conditional, decls in rules:
        parts = selector_parts(selector)
        classes = subject_classes(selector)
        if not classes:
            continue
        for prop, value, dline in decls:
            base = value.split("!")[0].strip()
            for cls in classes:
                for part in parts:
                    if cls not in CLASS.findall(part[1]):
                        continue
                    entry = (path, dline, selector, part)
                    if prop == "display" and base in LAYOUT_DISPLAY:
                        layout.setdefault(cls, []).append(entry + ("display:" + base,))
                    elif prop in LAYOUT_PROPS:
                        layout.setdefault(cls, []).append(entry + (prop,))
                    elif prop == "display" and base in RESET_DISPLAY and not conditional:
                        reset.setdefault(cls, []).append(entry + ("display:" + base,))
    return rules, layout, reset


def sheets_of(repo: str) -> list:
    """Every stylesheet in the repository: CSS files and inline <style> blocks in pages."""
    found = []
    for pattern in ("docs/**/*.css", "docs/*.html", "site/**/*.css", "site/*.html", "*.css"):
        for path in sorted(glob.glob(os.path.join(repo, pattern), recursive=True)):
            try:
                with open(path, encoding="utf-8") as fh:
                    text = fh.read()
            except OSError:
                continue
            rel = os.path.relpath(path, repo)
            if path.endswith(".css"):
                found.append((rel, text))
            else:
                for match in STYLE_BLOCK.finditer(text):
                    offset = text[:match.start(1)].count("\n")
                    body = "\n" * offset + match.group(1)
                    found.append((rel, body))
    return found


def conflicts_for(repo: str) -> tuple:
    rule_count = 0
    layout_all, reset_all = {}, {}
    for rel, text in sheets_of(repo):
        rules, layout, reset = scan(text, rel)
        rule_count += len(rules)
        for cls, decls in layout.items():
            layout_all.setdefault(cls, []).extend(decls)
        for cls, decls in reset.items():
            reset_all.setdefault(cls, []).extend(decls)
    conflicts = []
    for cls in sorted(set(layout_all) & set(reset_all)):
        for decl in layout_all[cls]:
            for rdecl in reset_all[cls]:
                if compatible(decl[3], rdecl[3]):
                    conflicts.append((cls, (decl[0], decl[1], decl[2], decl[4]),
                                      (rdecl[0], rdecl[1], rdecl[2], rdecl[4])))
                    break
            else:
                continue
            break
    return rule_count, layout_all, conflicts


CANARY = """
/* loghawk: a whole grid collapsed outside any media query */
.grid3{ display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:24px }
.grid3{ display:block }

/* ioctrace: a two-column header rail collapsed to a stack, page still looked plausible */
.shead{ display:grid; grid-template-columns:200px 1fr; gap:36px; align-items:baseline }
.shead .label{ font-family:mono }
.shead{ display:block }

/* legal: a deliberate override, inside a media query, must not be reported */
.rail{ display:grid; grid-template-columns:repeat(2,1fr) }
@media (max-width:900px){ .rail{ display:block } }
@media print{ .track{ display:block } }
.track{ display:flex; gap:16px }
"""


def canary() -> tuple:
    with tempfile.NamedTemporaryFile("w", suffix=".css", delete=False, encoding="utf-8") as fh:
        fh.write(CANARY)
        path = fh.name
    try:
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
    finally:
        os.unlink(path)
    rules, layout, reset = scan(text, "canary.css")
    caught = sorted(set(layout) & set(reset))
    expected = {"grid3", "shead"}
    legal = {"rail", "track"}
    return caught, expected, legal


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--repo", default=ROOT, help="repository to read (default: this one)")
    parser.add_argument("--repos-dir", default=None,
                        help="check every repository in this directory that has stylesheets")
    args = parser.parse_args()

    repos = [args.repo]
    if args.repos_dir:
        repos = sorted(p for p in glob.glob(os.path.join(args.repos_dir, "*"))
                       if os.path.isdir(os.path.join(p, "docs")))
    if not repos:
        print("EXAMINED NOTHING no repository with a docs directory was found")
        return 0

    caught, expected, legal = canary()
    missing = expected - set(caught)
    false_positive = legal & set(caught)
    if missing or false_positive:
        print("FAIL the canary did not behave: planted faults %s, reported %s, "
              "legal override wrongly reported %s" % (sorted(expected), caught, sorted(false_positive)),
              file=sys.stderr)
        return 1

    failures = 0
    for repo in repos:
        name = os.path.basename(os.path.abspath(repo))
        rules, layout, conflicts = conflicts_for(repo)
        if conflicts:
            failures += len(conflicts)
            print("FAIL %s: %d conflict(s) between a layout display and a block reset"
                  % (name, len(conflicts)), file=sys.stderr)
            for cls, (path, line, selector, decl), (rpath, rline, rsel, rdecl) in conflicts:
                print("     .%s  layout at %s:%d (%s, %s)  reset at %s:%d (%s, %s)"
                      % (cls, path, line, selector, decl, rpath, rline, rsel, rdecl),
                      file=sys.stderr)
        else:
            print("%s\t%d rule(s), %d class(es) with a layout display, 0 conflict(s)"
                  % (name, rules, len(layout)))
    if failures:
        print("\n%d conflict(s): a class given a grid or flex layout is reset to block outside "
              "every media query" % failures, file=sys.stderr)
        return 1
    print("canary: %d planted fault(s) rejected, %d legal override(s) inside a media query left "
          "alone" % (len(expected), len(legal)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
