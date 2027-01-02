#!/usr/bin/env python3
"""Write the build a page is into the page, so a measurement can say what it measured.

GitHub Pages serves HTML with max-age=600, so a check run inside ten minutes of a deploy reads the
previous page, and there is no way to tell from the outside which build answered. That cost several
lanes an hour of arguing about faults that were already fixed. This stamps the commit and a hash of
the page's own bytes into a meta tag and into docs/build.json; the served page then names its own
build, and a guard can fail when the stamp is stale.

This repository deploys Pages from the branch, not from a workflow, so there is no CI step to hook:
the stamp is written and committed with the change it describes.

The commit the stamp records has to exist in this repository, and that is checked rather than
assumed. A patch applied with a plain `git am` re-commits with a new committer date and produces
new shas, so a stamp naming the sha it was written under names a commit no repository will ever
have - and the hashes cannot catch it, because they are the identity and the commit is only the
record. A clone that cannot answer says so with exit 3 instead of passing.

    python3 scripts/stamp_build.py            # stamp the current checkout
    python3 scripts/stamp_build.py --check    # fail when the stamp does not match the tree
"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import atomic_io  # noqa: E402  - the writer that cannot leave a partial file

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGE = os.path.join(ROOT, "docs", "index.html")
OUT = os.path.join(ROOT, "docs", "build.json")
STAMP = re.compile(r'<meta name="build" content="([^"]*)">')


def digest(path: str) -> str:
    """A hash of the file's content, with line endings folded so a Windows checkout agrees.

    GitHub Pages serves LF, and a checkout with core.autocrlf writes CRLF for the same blob, so a
    hash over raw bytes differs on the leg nobody runs locally - the Windows one. Text is hashed
    after folding CRLF to LF. A file that is not UTF-8, or carries a NUL in its first 8 KiB, is
    hashed as bytes: a binary is never normalised into something a reader does not download.
    """
    raw = open(path, "rb").read()
    if b"\0" in raw[:8192]:
        return hashlib.sha256(raw).hexdigest()[:16]
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return hashlib.sha256(raw).hexdigest()[:16]
    return hashlib.sha256(text.replace("\r\n", "\n").encode("utf-8")).hexdigest()[:16]


def page_digest() -> str:
    """The page's hash with the stamp itself blanked, so writing the stamp cannot change it."""
    text = STAMP.sub('<meta name="build" content="">', open(PAGE, encoding="utf-8").read(), count=1)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def head() -> str:
    result = subprocess.run(["git", "-C", ROOT, "rev-parse", "--short", "HEAD"],
                            capture_output=True, text=True)
    return result.stdout.strip() if result.returncode == 0 else "unknown"


def commit_exists(sha: str) -> bool:
    """Is this a commit in this repository at all? A sha nothing points at is a phantom."""
    result = subprocess.run(["git", "-C", ROOT, "cat-file", "-e", sha + "^{commit}"],
                            capture_output=True, text=True)
    return result.returncode == 0


def files_map() -> dict:
    """{path as served: sha256 of its bytes} for every file under the Pages root.

    The record named the page, the stylesheet, the theme and a commit, and nothing could compare the
    rest of what the site hands a reader - a served-files sweep found this repository among the ones
    that cannot prove what they serve. The map is walked from docs/ rather than typed, so it cannot
    drift from the directory Pages publishes.

    Keys are relative to docs/, which is the Pages root: a key carrying the repository path would be
    wrong by one directory and the whole map uncheckable. The record itself is left out, or it would
    have to hash the bytes it is about to write.

    Raw bytes, not digest()'s folded form: a served-files check compares what the server hands over,
    and folding line endings there would hide a file that really did change.
    """
    found = {}
    root = os.path.join(ROOT, "docs")
    # Tracked files, not a directory walk: a walk records an untracked file as served, and a map
    # that names something git never publishes is a record that cannot be true.
    listed = subprocess.run(["git", "-C", ROOT, "ls-files", "--", "docs"], capture_output=True,
                            text=True)
    for path in sorted(listed.stdout.splitlines()):
        rel = path[len("docs/"):]
        # A dotfile at the Pages root is a control file, not a file a reader fetches: .nojekyll
        # tells Pages to skip Jekyll and answers 404 to anyone who asks for it. Recording it made
        # the record uncheckable against the site - a record that names a file nobody can download
        # cannot be compared to what a reader receives.
        if rel.startswith(".") or rel == "build.json" or not os.path.isfile(os.path.join(root, rel)):
            continue
        with open(os.path.join(root, rel), "rb") as handle:
            found[rel] = hashlib.sha256(handle.read()).hexdigest()
    return found


def is_record_commit(sha: str) -> bool:
    """Whether this commit changed nothing but the record and the page's own build meta.

    A record commit writes the commit it names into the page, so without this the record commit
    becomes the newest commit and the stamp is stale the moment it is committed - a stamp naming a
    commit which names a stamp, one turn round. Identified by what it changes, not by its message:
    a subject string is a convention nobody can be made to type.
    """
    paths = subprocess.run(["git", "-C", ROOT, "show", "--name-only", "--format=", sha],
                           capture_output=True, text=True).stdout.split()
    if not paths or set(paths) - {"docs/build.json", "docs/index.html"}:
        return False
    diff = subprocess.run(["git", "-C", ROOT, "show", "--unified=0", "--format=", sha, "--",
                           "docs/index.html"], capture_output=True, text=True).stdout
    lines = [l for l in diff.splitlines()
             if l[:1] in ("+", "-") and not l.startswith(("+++", "---"))]
    return all('name="build"' in l for l in lines)


def content_commit() -> str:
    """The newest commit that is not a record commit, short form, or HEAD when git cannot answer."""
    try:
        out = subprocess.run(["git", "-C", ROOT, "log", "-n", "12", "--format=%H", "--", "docs"],
                             capture_output=True, text=True)
    except OSError:
        return head()
    for sha in out.stdout.split():
        if not is_record_commit(sha):
            return sha[:7]
    return head()


def wanted() -> dict:
    return {"commit": content_commit(), "page_sha256": page_digest(),
            "css_sha256": digest(os.path.join(ROOT, "docs", "system.css")),
            "theme_sha256": digest(os.path.join(ROOT, "docs", "theme.css")),
            # every file under the Pages root, by the bytes a reader is handed
            "files": files_map()}


def main(argv=None) -> int:
    # A guard whose instrument is missing is cannot-decide, not red: it did not look, so it
    # cannot say a fault exists. 3 is the runner's undecided outcome and it names what is absent.
    import shutil
    if shutil.which("git") is None:
        print("CANNOT DECIDE: git is not on PATH, so this guard cannot read the repository")
        return 3
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)
    want = wanted()
    page = open(PAGE, encoding="utf-8").read()
    found = STAMP.search(page)
    have = json.load(open(OUT, encoding="utf-8")) if os.path.isfile(OUT) else {}
    if args.check:
        problems = []
        undecided = False
        if not found:
            problems.append("docs/index.html carries no build meta tag")
        # The commit a stamp records is the commit that carried it, so it is stale by exactly one
        # commit the moment the stamp is committed. The hashes are the identity; the commit is
        # what a reader wants to see, not a thing to compare.
        compared = {k: v for k, v in want.items() if k != "commit"}
        recorded_fields = {k: v for k, v in have.items() if k != "commit"}
        if recorded_fields != compared:
            # Name the files. The first version of this printed both dictionaries, which is a wall
            # of JSON that tells a reader the record is wrong and not what to run - and a guard
            # nobody can act on is a guard people route around.
            before = recorded_fields.get("files") or {}
            after = compared.get("files") or {}
            if isinstance(before, dict) and isinstance(after, dict):
                changed = sorted(path for path in set(before) & set(after)
                                 if before[path] != after[path])
                added = sorted(set(after) - set(before))
                gone = sorted(set(before) - set(after))
                for path in changed:
                    problems.append("docs/%s is not the byte the record names" % path)
                for path in added:
                    problems.append("docs/%s is served and the record does not name it" % path)
                for path in gone:
                    problems.append("the record names docs/%s, which is not served here" % path)
                others = sorted(key for key in set(recorded_fields) | set(compared)
                                if key != "files"
                                and recorded_fields.get(key) != compared.get(key))
                for key in others:
                    problems.append("%s says %r and the tree is %r"
                                    % (key, recorded_fields.get(key), compared.get(key)))
            else:
                problems.append("docs/build.json says %r and the tree is %r"
                                % (recorded_fields, compared))
        elif found and found.group(1) != want["commit"]:
            problems.append("the page's build meta says %r and the page hashes to %r"
                            % (found.group(1), want["commit"]))
        # Not compared with HEAD - it is stale by one commit by design - but it has to name a commit
        # this repository has. A sha that no repository has is a page naming a phantom, and the
        # hash comparison above cannot see it, because the field is deliberately not compared.
        recorded = have.get("commit")
        if recorded and want["commit"] == "unknown":
            undecided = True
        elif recorded and not commit_exists(recorded):
            problems.append("docs/build.json names commit %s, which is not a commit in this "
                            "repository: a stamp applied with a plain `git am` carries a sha that "
                            "the application replaced" % recorded)
        for problem in problems:
            print("FAIL " + problem)
        if problems:
            print("FAIL the build stamp is stale, so a measurement cannot name what it measured")
            return 1
        if undecided:
            print("cannot decide: this checkout cannot ask git for the commit docs/build.json "
                  "names, so a phantom sha would pass here")
            return 3
        print("build stamp: commit %s, page %s, css %s, theme %s - the page names its own build"
              % (want["commit"], want["page_sha256"], want["css_sha256"], want["theme_sha256"]))
        return 0
    atomic_io.write_text(
        PAGE, STAMP.sub('<meta name="build" content="%s">' % want["commit"], page, count=1))
    # Hash what the page became, not what it was. page_digest() and files_map() read the file on
    # disk, so computing `want` before the stamp is written records the previous page and every
    # landing then reports "docs/index.html is not the byte the record names" - measured
    # 2027-01-02, when this writer's own record was stale by exactly one stamp and keyhawk's ci
    # went red on a push whose author and content were both right.
    want = wanted()
    atomic_io.write_text(OUT, json.dumps(want, indent=2, sort_keys=True) + "\n")
    print("stamped build %s (page %s) into docs/index.html and docs/build.json"
          % (want["commit"], want["page_sha256"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
