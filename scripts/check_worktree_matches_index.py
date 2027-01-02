#!/usr/bin/env python3
"""Every tracked file on disk is the content git holds, whatever git's status says.

`git add -A` can answer "unmodified" from its stat cache: when the index already holds a path with
the same size, ctime and mtime, git skips hashing it and the edit never reaches the commit. The
commit message then describes a change the commit does not contain, and the working tree - the one
place the file is right - cannot show it, because the file there is correct.

So this compares content with content: it reads each tracked file from disk and the same path from
the repository with `git cat-file`, and fails when they differ. The blob id is not the thing being
trusted here, because an id is the id of the stored bytes: a blob that itself holds CRLF would
mismatch a normalised comparison forever if the id were the reference.

Line endings: a match on either the raw bytes or the CRLF-to-LF form is accepted, because a Windows
checkout writes CRLF for a blob that holds LF, and a binary file holds `\\r\\n` as content rather
than as a line ending. The cost is stated plainly: a change that only alters line endings is not
caught by this guard. A change to content is.

A file git already calls dirty is skipped: the commit will not claim it, and the failure worth
catching is the one git calls clean while the content has moved.
"""

from __future__ import annotations

import os
import subprocess
import sys


def tracked(root: str) -> list:
    out = subprocess.run(["git", "-C", root, "ls-files", "-s", "-z"],
                         capture_output=True, text=True)
    if out.returncode != 0:
        raise SystemExit("FAIL this is not a git checkout, so the index cannot be compared")
    entries = []
    for entry in out.stdout.split("\0"):
        if not entry:
            continue
        meta, path = entry.split("\t", 1)
        _mode, sha, stage = meta.split()
        if stage == "0":
            entries.append((path, sha))
    return entries


def dirty_paths(root: str) -> set:
    out = subprocess.run(["git", "-C", root, "status", "--porcelain", "-z"],
                         capture_output=True, text=True)
    return {item[3:] for item in out.stdout.split("\0") if len(item) > 3}


def blobs(root: str, shas: list) -> dict:
    """The stored bytes for each blob, read through git rather than assumed."""
    if not shas:
        return {}
    payload = "".join("%s\n" % sha for sha in shas).encode()
    out = subprocess.run(["git", "-C", root, "cat-file", "--batch"], input=payload,
                         capture_output=True)
    if out.returncode != 0:
        raise SystemExit("FAIL git cat-file failed: %s" % out.stderr.decode()[-300:])
    data, pos, found = out.stdout, 0, {}
    for sha in shas:
        end = data.index(b"\n", pos)
        header = data[pos:end].split()
        pos = end + 1
        if len(header) < 3 or header[1] != b"blob":
            continue
        size = int(header[2])
        found[sha] = data[pos:pos + size]
        pos += size + 1
    return found


def forms(data: bytes):
    return (data, data.replace(b"\r\n", b"\n"))


def main() -> int:
    # A guard whose instrument is missing is cannot-decide, not red: it did not look, so it
    # cannot say a fault exists. 3 is the runner's undecided outcome and it names what is absent.
    import shutil
    if shutil.which("git") is None:
        print("CANNOT DECIDE: git is not on PATH, so this guard cannot read the repository")
        return 3
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    entries = tracked(root)
    skip = dirty_paths(root)
    wanted = [(path, sha) for path, sha in entries if path not in skip]
    stored = blobs(root, [sha for _path, sha in wanted])
    bad, checked = [], 0
    for path, sha in wanted:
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
        blob = stored.get(sha)
        if blob is None:
            bad.append((path, "the index names a blob git cannot read"))
            continue
        checked += 1
        if not (set(forms(data)) & set(forms(blob))):
            bad.append((path, "content differs from the blob git holds"))
    for path, why in bad[:20]:
        print("FAIL %s: %s" % (path, why))
    if bad:
        print("%d of %d tracked files differ from what git holds - git's stat cache can hide an "
              "edit from git add, so check the commit, not the working tree" % (len(bad), checked))
        return 1
    print("all %d tracked files on disk are the content git holds" % checked)
    return 0


if __name__ == "__main__":
    sys.exit(main())
