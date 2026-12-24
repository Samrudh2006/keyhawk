"""Input sources: a directory tree, a git history, or text piped in."""

from __future__ import annotations

import os
import re
import subprocess
import sys
from typing import Iterable, Iterator, List, Optional, Tuple

from .engine import Finding, scan_file_rules, scan_line, scan_path, scan_text

_HUNK_RE = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@")
_COMMIT_RE = re.compile(r"^commit ([0-9a-f]{7,40})")
_PLUS_RE = re.compile(r"^\+\+\+ (?:b/)?(.+)$")


def scan_paste(text: str, path: str = "<stdin>", **kwargs) -> List[Finding]:
    return scan_text(text, path=path, **kwargs)


def scan_directory(root: str, **kwargs) -> List[Finding]:
    return scan_path(root, **kwargs)


def scan_git_history(
    repo: str,
    min_confidence: float = 0.4,
    use_entropy: bool = True,
    max_commits: Optional[int] = None,
) -> List[Finding]:
    """Scan every line ever added in a repository's history.

    A secret that was committed and then deleted is still leaked: it lives in
    the object database and in every clone. This walks ``git log -p`` and scans
    added lines only, attributing each hit to the commit that introduced it.
    """
    cmd = ["git", "-C", repo, "log", "-p", "--all", "--no-color", "--unified=0", "--no-renames"]
    if max_commits:
        cmd.append(f"-n{max_commits}")
    try:
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            errors="replace",
            bufsize=1,
        )
    except OSError as exc:  # git not installed
        raise RuntimeError(f"git is not available: {exc}") from exc

    findings: List[Finding] = []
    commit = ""
    path = ""
    lineno = 0
    assert proc.stdout is not None
    for raw in proc.stdout:
        line = raw.rstrip("\n")
        if line.startswith("commit "):
            m = _COMMIT_RE.match(line)
            if m:
                commit = m.group(1)[:12]
            continue
        if line.startswith("+++ "):
            m = _PLUS_RE.match(line)
            if m:
                path = m.group(1)
                if path == "/dev/null":
                    path = ""
                else:
                    findings.extend(scan_file_rules(path))
            continue
        if line.startswith("--- "):
            continue
        if line.startswith("@@"):
            m = _HUNK_RE.match(line)
            if m:
                lineno = int(m.group(1))
            continue
        if not path:
            continue
        if line.startswith("+"):
            for f in scan_line(line[1:], path, lineno, min_confidence, use_entropy):
                f.source = f"git@{commit}"
                findings.append(f)
            lineno += 1
    proc.stdout.close()
    proc.wait()
    return findings


def looks_like_git_url(value: str) -> bool:
    return bool(
        re.match(r"^(?:https?://|git@|ssh://)", value) or value.endswith(".git")
    )


def clone_shallow(url: str, dest: str, depth: int = 50) -> None:
    subprocess.run(
        ["git", "clone", "--quiet", "--depth", str(depth), url, dest],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )
