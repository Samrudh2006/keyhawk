#!/usr/bin/env python3
"""Every text colour on a page, measured against the background it is actually painted on.

A colour pair is not a matter of taste: WCAG states the ratio, and a page whose text falls under
it is a page somebody cannot read. The landing page shipped a terminal panel with body text at
1.49:1 - dark grey on near-black - which every other guard on this repository passed, because none
of them looked at the pair.

The palette is resolved from docs/theme.css, so a page holds no literal colour and this reads the
same names the page does. A rule that sets a colour is paired with the background of the nearest
enclosing selector that sets one: `.term pre` inherits from `.term`, which is why the panel's text
was invisible rather than the page's.

    python3 scripts/check_contrast.py
    python3 scripts/check_contrast.py --file docs/console.html   # one page

Body text needs 4.5:1 and large text (24px, or 18.66px bold) needs 3:1. A ratio that cannot be
decided - a background that is an image, a colour that is not in the palette - is reported as
undecided rather than passed, because a check that guesses is not a check.
"""

from __future__ import annotations

import argparse
import glob
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PALETTE = os.path.join(ROOT, "docs", "theme.css")
PAGES = sorted(glob.glob(os.path.join(ROOT, "docs", "*.html")))
STYLES = sorted(glob.glob(os.path.join(ROOT, "docs", "*.css")))

COLOUR = re.compile(r"#[0-9A-Fa-f]{6,8}")
DECL = re.compile(r"([^{}]+)\{([^{}]*)\}")
COLOR = re.compile(r"(?<![-\w])color\s*:\s*var\(--([\w-]+)\)")
BACKGROUND = re.compile(r"background(?:-color)?\s*:\s*var\(--([\w-]+)\)")
SIZE = re.compile(r"font-size\s*:\s*(?:var\(--fs-(\d+)\)|([\d.]+)px)")
WEIGHT = re.compile(r"font-weight\s*:\s*(\d{3})")

BODY_MIN = 4.5
LARGE_MIN = 3.0

# An element that paints a background and holds no text cannot have a contrast problem, so a rule
# whose selector ends in one of these is not measured: the picture, the bar fill and the HUD
# segment are shapes, not sentences.
SHAPES = {"img", "svg", "canvas", "video", "input", "hr", "br", "i", "iframe", "path"}


def palette() -> dict:
    text = open(PALETTE, encoding="utf-8").read()
    return dict(re.findall(r"--([\w-]+)\s*:\s*(#[0-9A-Fa-f]{6,8})", text))


def rgb(value: str):
    value = value.lstrip("#")
    channels = [int(value[i:i + 2], 16) for i in (0, 2, 4)]
    alpha = int(value[6:8], 16) / 255 if len(value) == 8 else 1.0
    return channels, alpha


def over(fg: str, bg: str) -> str:
    """A translucent colour as it is painted: composited over the ground it sits on."""
    (fr, fgc, fb), alpha = rgb(fg)
    (br, bgc, bb), _ = rgb(bg)
    return "#%02X%02X%02X" % (round(fr * alpha + br * (1 - alpha)),
                              round(fgc * alpha + bgc * (1 - alpha)),
                              round(fb * alpha + bb * (1 - alpha)))


def luminance(value: str) -> float:
    r, g, b = [c / 255 for c in rgb(value)[0]]

    def channel(c: float) -> float:
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b)


def ratio(a: str, b: str) -> float:
    la, lb = luminance(a), luminance(b)
    high, low = max(la, lb), min(la, lb)
    return round((high + 0.05) / (low + 0.05), 2)


def rules(text: str):
    """(selector, declarations) for every rule in a stylesheet or a <style> block.

    Walked once, character by character, rather than matched with the pattern
    `([^{}]+)\{([^{}]*)\}`, which took 24.7 seconds on this repository's pages. That pattern is
    quadratic on a page: at every position inside a stretch with no brace in it, the engine
    consumes the whole stretch and then backtracks to look for a `{` that is not there, so the
    HTML body between two style blocks is scanned again for every offset in it. A contrast check
    that costs more than the test suite it runs beside is one people stop running, and it was the
    reason the whole sweep could not finish inside one command on this machine.

    The order of yields is the order the rules appear, nested rules included.
    """
    stack = []
    start = 0
    for index, char in enumerate(text):
        if char == "{":
            selector = text[start:index].strip().split("\n")[-1].strip()
            stack.append(("" if selector.startswith("@") else selector, index + 1))
            start = index + 1
        elif char == "}":
            if stack:
                selector, body_start = stack.pop()
                if selector:
                    yield selector, text[body_start:index]
            start = index + 1


def background_for(selector: str, table: dict) -> str | None:
    """The nearest enclosing selector that paints a background, by selector prefix."""
    parts = selector.split()
    while parts:
        candidate = " ".join(parts)
        if candidate in table:
            return table[candidate]
        parts.pop()
    return None


STYLE_BLOCK = re.compile(r"<style\b[^>]*>(.*?)</style>", re.S | re.I)


def css_of(path: str, text: str) -> str:
    """The CSS a page holds, and nothing else.

    Both this check and the pattern it replaced walked the whole page, so a JavaScript function
    body between two <style> blocks was read as a rule with a selector named
    `["dragenter", "dragover"].forEach(function (ev)` and its body measured for contrast. Only a
    <style> block is CSS; a .css file is all CSS.
    """
    if path.endswith(".html"):
        return "\n".join(STYLE_BLOCK.findall(text))
    return text


def check(path: str, pal: dict) -> tuple[list, int, int]:
    text = css_of(path, open(path, encoding="utf-8").read())
    style_text = "\n".join(open(p, encoding="utf-8").read() for p in STYLES)
    table = {}
    for selector, body in rules(style_text + "\n" + text):
        for name in BACKGROUND.findall(body):
            table[selector] = name
    # The page ground is what a colour with nothing over it is painted on, read from the page's
    # own body rule rather than assumed.
    page_ground = None
    for selector, body in rules(text):
        if selector.strip() == "body":
            found = BACKGROUND.findall(body)
            page_ground = found[0] if found else None
    # A rule that paints a background and sets no colour inherits the page's text colour, and
    # that pair is the one nobody wrote down: the terminal panel painted --ink over a page whose
    # text is --ink, so every child without its own colour was the same colour as the panel. The
    # page's own colour declarations cannot see that pair, so it is measured here.
    page_text = None
    for selector, body in rules(text):
        if selector.strip() == "body":
            found = COLOR.findall(body)
            page_text = found[0] if found else None
    problems, checked, undecided = [], 0, 0
    if page_text:
        for selector, body in rules(text):
            for ground in BACKGROUND.findall(body):
                if COLOR.search(body) or ground not in pal or page_text not in pal:
                    continue
                last = selector.split(",")[-1].split()[-1] if selector.split() else ""
                tag = re.match(r"[a-zA-Z][\w-]*", last)
                if tag and tag.group(0).lower() in SHAPES:
                    continue
                ground_drawn = over(pal[ground], pal["paper"])
                drawn = over(pal[page_text], ground_drawn)
                value = ratio(drawn, ground_drawn)
                checked += 1
                if value < BODY_MIN:
                    problems.append("%s: %s paints %s and sets no colour, so the page's %s is "
                                    "inherited on it = %s:1, under the %s:1 floor"
                                    % (os.path.relpath(path, ROOT), selector, ground, page_text,
                                       value, BODY_MIN))
    for selector, body in rules(text):
        for name in COLOR.findall(body):
            ground = background_for(selector, table) or page_ground
            if ground is None:
                undecided += 1
                continue
            if name not in pal or ground not in pal:
                undecided += 1
                continue
            size = SIZE.search(body)
            weight = WEIGHT.search(body)
            pixels = None
            if size:
                pixels = float(size.group(2)) if size.group(2) else None
            large = bool(pixels and (pixels >= 24 or (pixels >= 18.66 and weight)))
            # A background with alpha is itself painted on the page ground, so the pair is
            # measured against what a reader's eye receives, not against a raw declaration.
            ground_drawn = over(pal[ground], pal["paper"])
            drawn = over(pal[name], ground_drawn)
            value = ratio(drawn, ground_drawn)
            checked += 1
            floor = LARGE_MIN if large else BODY_MIN
            if value < floor:
                problems.append("%s: %s sets %s on %s = %s:1, under the %s:1 floor for %s text"
                                % (os.path.relpath(path, ROOT), selector, name, ground, value,
                                   floor, "large" if large else "body"))
    return problems, checked, undecided


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", action="append", default=[])
    args = ap.parse_args(argv)
    pal = palette()
    problems, checked, undecided = [], 0, 0
    for path in (args.file or PAGES):
        found, count, unsure = check(path, pal)
        problems.extend(found)
        checked += count
        undecided += unsure
    for problem in problems[:20]:
        print("FAIL " + problem)
    if problems:
        print("FAIL %d colour pair(s) under the floor" % len(problems))
        return 1
    if not checked:
        print("FAIL no colour pair was measured, so this check examined nothing")
        return 1
    print("contrast: %d colour pair(s) measured, every one at or above its floor, %d undecided "
          "(a pair this check cannot resolve is not a pass)" % (checked, undecided))
    return 0


if __name__ == "__main__":
    sys.exit(main())
