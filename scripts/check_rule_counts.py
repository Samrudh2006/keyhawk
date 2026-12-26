#!/usr/bin/env python3
"""Fail when the README's rule counts stop matching keyhawk.rules.

The README states 76 content rules and 10 file rules in three places. Those are
counts of code, so they are counted from code here, never trusted as prose.
"""
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from keyhawk.rules import RULES, FILE_RULES  # noqa: E402

root = pathlib.Path(__file__).resolve().parent.parent
readme = (root / "README.md").read_text(encoding="utf-8")
content, files = len(RULES), len(FILE_RULES)
bad = []
if not re.search(rf"\b{content} content rules\b", readme):
    bad.append(f"README does not state {content} content rules")
if not re.search(rf"\b{files} file rules\b", readme):
    bad.append(f"README does not state {files} file rules")
if bad:
    print("\n".join(bad))
    print("counted from keyhawk.rules: RULES=%d FILE_RULES=%d" % (content, files))
    raise SystemExit(1)
print(f"README says {content} content rules and {files} file rules; the code has {content} and {files}")
