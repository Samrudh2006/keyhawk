#!/usr/bin/env python3
"""The page makes three claims about the package. Check them against the package.

  * "no dependencies"            - nothing outside the standard library is imported.
  * "Python 3.8+"                - no syntax newer than 3.8 (no match statements, no
                                   builtin generics, no | unions).
  * "no network on the scanning path" - the only module that may import a network
                                   library is verify.py, which is the canary check.

Each is one claim a reader can check, and each is checked here rather than
asserted on a page and trusted.
"""

from __future__ import annotations

import ast
import glob
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NETWORK_MODULES = {"urllib", "http", "socket", "ssl", "ftplib", "smtplib", "telnetlib", "xmlrpc"}
GENERICS = {"list", "dict", "tuple", "set", "frozenset", "type"}


def main() -> int:
    failures = []
    checks = 0
    stdlib = set(getattr(sys, "stdlib_module_names", set()))
    for path in sorted(glob.glob(os.path.join(ROOT, "keyhawk", "*.py"))):
        name = os.path.basename(path)
        source = open(path, encoding="utf-8").read()
        tree = ast.parse(source)

        for node in ast.walk(tree):
            roots = []
            if isinstance(node, ast.Import):
                roots = [a.name.split(".")[0] for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                roots = [node.module.split(".")[0]]
            for root in roots:
                checks += 1
                if stdlib and root not in stdlib and root != "keyhawk":
                    failures.append("%s imports %r, which is not in the standard library, so the "
                                    "\"no dependencies\" claim is false" % (name, root))
                checks += 1
                if root in NETWORK_MODULES and name != "verify.py":
                    failures.append("%s imports %r, so network code is not confined to the canary "
                                    "check" % (name, root))

        for node in ast.walk(tree):
            checks += 1
            if isinstance(node, ast.Match):
                failures.append("%s uses a match statement (3.10+), so the \"Python 3.8+\" claim is "
                                "false" % name)
            if isinstance(node, ast.Subscript) and isinstance(node.value, ast.Name) \
                    and node.value.id in GENERICS:
                failures.append("%s uses %s[...] at line %d (3.9+ at runtime), so the \"Python 3.8+\" "
                                "claim is false" % (name, node.value.id, node.lineno))
            if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
                failures.append("%s uses a | union at line %d (3.10+), so the \"Python 3.8+\" claim "
                                "is false" % (name, node.lineno))

    for failure in failures:
        print("FAIL " + failure)
    if failures:
        print("%d of %d claim checks failed" % (len(failures), checks))
        return 1
    print("the package supports the page's claims: standard library only, 3.8 syntax, network code "
          "confined to verify.py (%d checks)" % checks)
    return 0


if __name__ == "__main__":
    sys.exit(main())
