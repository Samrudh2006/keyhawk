#!/usr/bin/env python3
"""Fail when a header row holds block content, which is how a paragraph ended up in a flex row.

The hero's terminal panel measured 450px of content inside a 326px box at 390, and the page
scrolled sideways: documentElement.scrollWidth 474 against a 375 client width. The cause was a
missing </div>. `<div class="bar">` held its two spans and was never closed, so the caveat
paragraph and the output block after it became flex items of a
`display:flex; justify-content:space-between` row; the paragraph was laid out beside the spans at
x181 with a 293px width and its right edge landed at 474.

No measurement in this repository could have seen that. The document's tags balanced - a stray
</div> on the far side of the caveat closed the row again - so a nesting count passes, the contrast
check reads colours, the number guards read numbers, and the layout guard reads display and
grid-template declarations. The fault is structural and only a structural check finds it: a row
that is a flex row of labels must not contain a paragraph, a pre, a table, a list or a heading.

    python3 scripts/check_row_contents.py             # this repository's pages
    python3 scripts/check_row_contents.py --page docs/index.html

The canary plants exactly that fault in a temporary copy of the page and requires it to be
rejected, and plants a legal row of spans and requires it to be left alone.
"""

from __future__ import annotations

import argparse
import os
import re
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGES = os.path.join(ROOT, "docs", "*.html")

TAG = re.compile(r"<(/?)([a-zA-Z][\w-]*)([^>]*?)(/?)>", re.S)
CLASS = re.compile(r"class\s*=\s*\"([^\"]*)\"")
BLOCK = {"p", "pre", "table", "ul", "ol", "li", "h1", "h2", "h3", "h4", "h5", "h6",
         "div", "blockquote", "figure", "article", "section", "form", "dl"}
ROWS = {"bar", "sys-facts", "sys-strip", "sys-install-bar"}


def rows_holding_blocks(text: str) -> list:
    """(line, row class, offending tag) for every block element inside a row element."""
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    stack = []
    found = []
    for match in TAG.finditer(text):
        closing, tag, attrs, selfclose = match.group(1), match.group(2).lower(), match.group(3), match.group(4)
        if closing:
            if stack:
                stack.pop()
            continue
        classes = set()
        found_class = CLASS.search(attrs or "")
        if found_class:
            classes = set(found_class.group(1).split())
        if tag in BLOCK:
            for open_tag, open_classes in stack:
                if open_classes & ROWS:
                    line = text.count("\n", 0, match.start()) + 1
                    found.append((line, " ".join(sorted(open_classes & ROWS)), tag))
                    break
        if not selfclose and tag not in ("img", "br", "hr", "meta", "link", "input", "source"):
            stack.append((tag, classes))
    return found


CANARY = """
<div class="term"><div class="bar"><span>a run you can repeat</span><span>3 files</span></div>
<p class="caveat">this paragraph is a sibling of the row, and legal</p></div>
<div class="term"><div class="bar"><span>a run you can repeat</span>
<p class="caveat">this paragraph is inside the row, which is the fault</p>
</div></div>
"""


def canary() -> tuple:
    with tempfile.NamedTemporaryFile("w", suffix=".html", delete=False, encoding="utf-8") as fh:
        fh.write(CANARY)
        path = fh.name
    try:
        with open(path, encoding="utf-8") as fh:
            found = rows_holding_blocks(fh.read())
    finally:
        os.unlink(path)
    return found


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--page", action="append", default=[])
    args = parser.parse_args()

    caught = canary()
    if len(caught) != 1 or caught[0][2] != "p":
        print("FAIL the canary did not behave: it planted one paragraph inside a row and one beside "
              "it, and the check reported %r" % (caught,), file=sys.stderr)
        return 1

    pages = args.page or sorted(
        os.path.join("docs", name) for name in os.listdir(os.path.join(ROOT, "docs"))
        if name.endswith(".html"))
    problems, scanned = [], 0
    for rel in pages:
        path = os.path.join(ROOT, rel)
        try:
            with open(path, encoding="utf-8") as fh:
                text = fh.read()
        except OSError:
            continue
        scanned += 1
        for line, row, tag in rows_holding_blocks(text):
            problems.append("%s:%d: .%s holds a <%s>, so the block is a flex item of the row"
                            % (rel, line, row, tag))
    for problem in problems:
        print("FAIL " + problem)
    if problems:
        print("%d block element(s) inside a row that should hold labels" % len(problems),
              file=sys.stderr)
        return 1
    print("%d page(s) read, 0 row holding block content (canary: 1 planted fault rejected, "
          "1 legal sibling left alone)" % scanned)
    return 0


if __name__ == "__main__":
    sys.exit(main())
