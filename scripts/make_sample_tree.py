#!/usr/bin/env python3
"""Build the small tree the page's terminal block is a run of.

The page used to show a capture from a tree that was not in the repository, so a
reader could not repeat it and no guard could check it. This writes that tree, and
every value is assembled from parts here for the same reason the tests do it: a
file in the repository that carried a credential-shaped literal would be found by
this tool's own scan, by GitHub's push protection, and by any other scanner a
reader points at the checkout.

    python3 scripts/make_sample_tree.py [--dest /tmp/kwsample]

Then, and this is what the page says to run:

    python3 -m keyhawk scan /tmp/kwsample
"""

from __future__ import annotations

import argparse
import os

AWS_ID = "AKIA" + "QYLPMN5HHHFPZAM2"
AWS_SECRET = "wJalrXUtnFEMI/" + "K7MDENG/bPxRfiCY9Q4aTz8"
DB_PASSWORD = "Sup3r" + "S3cretPw"
KEY_BODY = ("MIIEowIBAAKCAQEA" + "u7Vd1n2Q4r8Xk3Lm5Tp9Za6Cw0Rj4Hs8Gy2Fb7Nd1Qe5")
APP = '''"""The app the sample tree is scanned for: nothing secret lives here."""

import os

DEBUG = os.environ.get("DEBUG", "") == "1"


def add(a, b):
    return a + b
'''

ENV = (
    "# a committed environment file: the finding is the file itself\n"
    "AWS_ACCESS_KEY_ID={aws_id}\n"
    "APP_SECRET={secret}\n"
    "DATABASE_URL=postgres://app:{password}@db.internal:5432/app\n"
)

PEM = (
    "-----BEGIN RSA PRIVATE KEY-----\n"
    "{body}\n"
    "{body}\n"
    "-----END RSA PRIVATE KEY-----\n"
)


def build(dest: str) -> str:
    os.makedirs(os.path.join(dest, "src"), exist_ok=True)
    # newline="" keeps the bytes identical on every platform: written in text mode,
    # Windows turns each \n into \r\n and the page's byte count - which is a real
    # count of a real tree - is 577 instead of 560, so the page check fails on a page
    # that is right. The tree is a fixture; the fixture should be the same tree
    # wherever it is built.
    with open(os.path.join(dest, ".env"), "w", encoding="utf-8", newline="") as fh:
        fh.write(ENV.format(aws_id=AWS_ID, secret=AWS_SECRET, password=DB_PASSWORD))
    with open(os.path.join(dest, "src", "deploy.pem"), "w", encoding="utf-8", newline="") as fh:
        fh.write(PEM.format(body=KEY_BODY))
    with open(os.path.join(dest, "src", "app.py"), "w", encoding="utf-8", newline="") as fh:
        fh.write(APP)
    return dest


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dest", default=os.path.join("/tmp", "kwsample"))
    args = ap.parse_args()
    print(build(args.dest))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
