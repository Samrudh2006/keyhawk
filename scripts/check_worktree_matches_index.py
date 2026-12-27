#!/usr/bin/env python3
"""Every tracked file on disk is the blob git holds, whatever git's status says.

`git add -A` can answer "unmodified" from its stat cache: when the index already holds a path with
the same size, ctime and mtime, git skips hashing it and the edit never reaches the commit. The
commit message then describes a change the commit does not contain, and the working tree - the one
place the file is right - cannot show it, because the file there is correct.

This hashes every tracked file and compares it with the blob id in the index. A file git calls
clean whose content differs is a FAIL, named by path.
"""

from __future__ import annotations

import hashlib
import os
import subprocess
import sys


def blob_id(data: bytes) -> str:
    h = hashlib.sha1(b"blob %d\0" % len(data))
    h.update(data)
    return h.hexdigest()


def main() -> int:
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    out = subprocess.run(["git", "-C", root, "ls-files", "-s", "-z"],
                         capture_output=True, text=True)
    if out.returncode != 0:
        print("FAIL this is not a git checkout, so the index cannot be compared")
        return 1
    # A file git already calls dirty is not this guard's business: the commit will not claim it,
    # and the failure worth catching is the one git calls clean while the content has moved.
    dirty = set()
    st = subprocess.run(["git", "-C", root, "status", "--porcelain", "-z"],
                        capture_output=True, text=True)
    for item in st.stdout.split("\0"):
        if len(item) > 3:
            dirty.add(item[3:])
    bad = []
    checked = 0
    for entry in out.stdout.split("\0"):
        if not entry:
            continue
        meta, path = entry.split("\t", 1)
        _mode, sha, stage = meta.split()
        if stage != "0":
            continue
        if path in dirty:
            continue
        full = os.path.join(root, path)
        if not os.path.exists(full):
            bad.append((path, "tracked but missing from disk"))
            continue
        try:
            with open(full, "rb") as fh:
                data = fh.read()
        except OSError as exc:
            bad.append((path, "unreadable: %s" % exc))
            continue
        checked += 1
        if blob_id(data) != sha:
            bad.append((path, "content differs from the blob git holds"))
    for path, why in bad[:20]:
        print("FAIL %s: %s" % (path, why))
    if bad:
        print("%d of %d tracked files differ from what git holds - git's stat cache can hide an "
              "edit from git add, so check the commit, not the working tree" % (len(bad), checked))
        return 1
    print("all %d tracked files on disk are the blobs git holds" % checked)
    return 0


if __name__ == "__main__":
    sys.exit(main())
