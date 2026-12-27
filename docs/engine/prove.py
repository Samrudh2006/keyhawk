"""Is the credential actually gone?

Every scanner answers "what is in this repository". None answers the question an
incident responder asks next: the file was deleted and the key rotated, so is the
value gone, or is it still recoverable? Git keeps what a later commit removes. The
object database holds every blob a commit ever wrote, and a rewrite leaves the old
commit reachable from nothing until something prunes it.

`prove` takes an earlier keyhawk report - which can stay redacted, because values
are matched by hash - and looks for each credential on three surfaces:

    head      the tree HEAD points at, read from the object database
    history   every line a reachable commit added, walked from ``git log -p``
    objects   every blob no ref reaches: amended commits, reset index entries,
              deleted branches

A value found on none of them is reported gone, and the caveat is written down
rather than hidden: a copy taken before the rewrite, the remote, and forks are
outside what a local repository can prove.

Nothing here puts a value on a command line, where ``ps`` would read it, and
nothing leaves the machine.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
from typing import Dict, Iterable, Iterator, List, Optional, Set, Tuple

from .engine import decode_text, scan_line

HASH_LEN = 16

_COMMIT_RE = re.compile(r"^commit ([0-9a-f]{7,40})")
_PLUS_RE = re.compile(r"^\+\+\+ (?:b/)?(.+)$")
_HUNK_RE = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@")


class GitError(RuntimeError):
    """git could not answer, and the answer is not "no"."""


def value_hash(value: str) -> str:
    """The identifier a report carries instead of the secret itself."""
    return hashlib.sha256(value.encode("utf-8", "replace")).hexdigest()[:HASH_LEN]


def _git(repo: str, *args: str, stdin_bytes: Optional[bytes] = None, timeout: int = 600) -> bytes:
    cmd = ["git", "-C", repo] + list(args)
    try:
        proc = subprocess.run(cmd, input=stdin_bytes, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, timeout=timeout)
    except OSError as exc:
        raise GitError("git is not available: %s" % exc) from exc
    except subprocess.TimeoutExpired as exc:
        raise GitError("git %s timed out after %ds" % (" ".join(args), timeout)) from exc
    if proc.returncode != 0:
        raise GitError("git %s failed: %s" % (" ".join(args),
                                              proc.stderr.decode("utf-8", "replace").strip()[:300]))
    return proc.stdout


def is_git_repo(repo: str) -> bool:
    try:
        return _git(repo, "rev-parse", "--git-dir").strip() != b""
    except GitError:
        return False


def _batch_check(repo: str) -> List[Tuple[str, str, int]]:
    out = _git(repo, "cat-file", "--batch-all-objects", "--batch-check=%(objecttype) %(objectname) %(objectsize)")
    rows: List[Tuple[str, str, int]] = []
    for line in out.decode("ascii", "replace").splitlines():
        parts = line.split()
        if len(parts) == 3:
            rows.append((parts[0], parts[1], int(parts[2])))
    return rows


def _reachable_oids(repo: str) -> Set[str]:
    out = _git(repo, "rev-list", "--objects", "--all")
    return {line.split()[0] for line in out.decode("ascii", "replace").splitlines() if line.split()}


def _read_blobs(repo: str, oids: Iterable[str]) -> Iterator[Tuple[str, bytes]]:
    wanted = list(oids)
    if not wanted:
        return
    out = _git(repo, "cat-file", "--batch", stdin_bytes=("\n".join(wanted) + "\n").encode("ascii"))
    pos = 0
    while pos < len(out):
        end = out.find(b"\n", pos)
        if end < 0:
            break
        header = out[pos:end].decode("ascii", "replace").split()
        pos = end + 1
        if len(header) < 3 or header[1] != "blob":
            continue
        size = int(header[2])
        yield header[0], out[pos:pos + size]
        pos += size + 1


def head_blobs(repo: str) -> Iterator[Tuple[str, bytes]]:
    """Every blob in the tree HEAD points at, as (path, content)."""
    raw = _git(repo, "ls-tree", "-r", "-z", "--long", "HEAD")
    entries: List[Tuple[str, str]] = []
    for record in raw.split(b"\x00"):
        if not record:
            continue
        meta, _, path = record.partition(b"\t")
        parts = meta.split()
        if len(parts) >= 3 and parts[1] == b"blob":
            entries.append((parts[2].decode("ascii"), path.decode("utf-8", "replace")))
    by_oid = {}
    for oid, content in _read_blobs(repo, [o for o, _ in entries]):
        by_oid[oid] = content
    for oid, path in entries:
        if oid in by_oid:
            yield path, by_oid[oid]


def dangling_blobs(repo: str) -> Iterator[Tuple[str, bytes]]:
    """Every blob no ref reaches: what a rewrite leaves behind."""
    rows = _batch_check(repo)
    reachable = _reachable_oids(repo)
    stray = [oid for kind, oid, _size in rows if kind == "blob" and oid not in reachable]
    for oid, content in _read_blobs(repo, stray):
        yield oid, content


def history_lines(repo: str) -> Iterator[Tuple[str, str, int, str]]:
    """Every line a reachable commit added: (commit, path, line, text)."""
    out = _git(repo, "log", "-p", "--all", "--no-color", "--unified=0", "--no-renames")
    commit, path, lineno = "", "", 0
    for raw in out.decode("utf-8", "replace").splitlines():
        if raw.startswith("commit "):
            m = _COMMIT_RE.match(raw)
            if m:
                commit = m.group(1)[:12]
            continue
        if raw.startswith("+++ "):
            m = _PLUS_RE.match(raw)
            if m:
                path = m.group(1)
                if path == "/dev/null":
                    path = ""
            continue
        if raw.startswith("--- "):
            continue
        if raw.startswith("@@"):
            m = _HUNK_RE.match(raw)
            if m:
                lineno = int(m.group(1))
            continue
        if path and raw.startswith("+"):
            yield commit, path, lineno, raw[1:]
            lineno += 1


def tags_containing(repo: str, commits: Iterable[str], limit: int = 20) -> List[str]:
    found: List[str] = []
    for commit in list(dict.fromkeys(commits))[:limit]:
        try:
            out = _git(repo, "tag", "--contains", commit)
        except GitError:
            continue
        for tag in out.decode("utf-8", "replace").split():
            if tag not in found:
                found.append(tag)
    return found


def collect(repo: str, min_confidence: float = 0.4, use_entropy: bool = True,
            max_bytes: int = 2_000_000) -> Dict[str, Dict[str, list]]:
    """Hash every credential-shaped value the repository still holds, by surface."""
    found: Dict[str, Dict[str, list]] = {}

    def note(value: str, surface: str, where) -> None:
        entry = found.setdefault(value_hash(value), {"head": [], "history": [], "objects": [], "rules": set()})
        entry[surface].append(where)

    for path, content in head_blobs(repo):
        if len(content) > max_bytes:
            continue
        text, _encoding = decode_text(content)
        if text is None:
            continue
        for i, line in enumerate(text.splitlines(), start=1):
            for f in scan_line(line, path, i, min_confidence, use_entropy):
                note(f.secret, "head", "%s:%d" % (path, i))

    for commit, path, lineno, line in history_lines(repo):
        for f in scan_line(line, path, lineno, min_confidence, use_entropy):
            note(f.secret, "history", "%s %s:%d" % (commit, path, lineno))

    for oid, content in dangling_blobs(repo):
        if len(content) > max_bytes:
            continue
        text, _encoding = decode_text(content)
        if text is None:
            continue
        for i, line in enumerate(text.splitlines(), start=1):
            for f in scan_line(line, "<blob %s>" % oid[:12], i, min_confidence, use_entropy):
                note(f.secret, "objects", oid[:12])

    return found


def verdict(entry: Dict[str, list]) -> str:
    if entry["head"]:
        return "present"
    if entry["history"]:
        return "in history"
    if entry["objects"]:
        return "dangling"
    return "gone"


def prove(repo: str, report: Dict, min_confidence: float = 0.4) -> Dict:
    """Answer, for each credential in an earlier report, whether it is still here."""
    wanted = []
    for item in report.get("findings", report if isinstance(report, list) else []):
        h = item.get("value_hash")
        if not h:
            continue
        wanted.append({"value_hash": h, "rule_id": item.get("rule_id", ""),
                       "path": item.get("path", ""), "line": item.get("line", 0),
                       "secret": item.get("secret", "")})
    seen = set()
    unique = []
    for item in wanted:
        if item["value_hash"] in seen:
            continue
        seen.add(item["value_hash"])
        unique.append(item)

    found = collect(repo, min_confidence=min_confidence)
    out = []
    for item in unique:
        entry = found.get(item["value_hash"], {"head": [], "history": [], "objects": []})
        state = verdict(entry)
        commits = [h.split(" ")[0] for h in entry["history"]]
        out.append({
            "value_hash": item["value_hash"],
            "rule_id": item["rule_id"],
            "secret": item["secret"],
            "verdict": state,
            "head": entry["head"],
            "history": entry["history"],
            "objects": entry["objects"],
            "tags": tags_containing(repo, commits) if commits else [],
        })
    summary = {
        "checked": len(out),
        "gone": sum(1 for r in out if r["verdict"] == "gone"),
        "present": sum(1 for r in out if r["verdict"] == "present"),
        "in_history": sum(1 for r in out if r["verdict"] == "in history"),
        "dangling": sum(1 for r in out if r["verdict"] == "dangling"),
    }
    return {"repo": os.path.abspath(repo), "summary": summary, "results": out}


def table(result: Dict) -> str:
    rows = [("VERDICT", "RULE", "VALUE", "WHERE IT STILL IS")]
    for item in result["results"]:
        where = "; ".join(item["head"] or item["history"] or item["objects"]) or "-"
        if len(where) > 58:
            where = where[:57] + "\u2026"
        rows.append((item["verdict"], item["rule_id"], item["secret"], where))
    widths = [max(len(str(r[i])) for r in rows) for i in range(len(rows[0]))]
    lines = ["  ".join(str(cell).ljust(widths[i]) for i, cell in enumerate(row)).rstrip() for row in rows]
    lines.insert(1, "  ".join("-" * w for w in widths))
    return "\n".join(lines)


def summary_line(result: Dict) -> str:
    s = result["summary"]
    if not s["checked"]:
        return "0 credentials to check: the report carried no value hashes."
    parts = ["%d credential%s checked" % (s["checked"], "" if s["checked"] == 1 else "s"),
             "%d gone" % s["gone"]]
    if s["present"]:
        parts.append("%d still in HEAD" % s["present"])
    if s["in_history"]:
        parts.append("%d in reachable history" % s["in_history"])
    if s["dangling"]:
        parts.append("%d only in objects no ref reaches" % s["dangling"])
    return ", ".join(parts) + "."
