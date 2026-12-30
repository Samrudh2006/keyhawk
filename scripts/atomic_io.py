#!/usr/bin/env python3
"""Write a tracked file so a killed run cannot leave it empty or half-written.

`open(path, "w")` truncates first and fills after, so everything between the two is a window
where the file on disk is a prefix of what it should be, or nothing at all. On 2026-12-30 a
sibling repository's gate run was killed inside that window and its docs page came back at 0
bytes; the next run then failed on a figure that was correct, because the page stating it was
empty. A 60%-written page is worse than an empty one: it still draws its header, and it ships.

This closes the window. The text goes to a temporary file beside the target, is flushed to the
disk, and is moved onto the target with os.replace, which is atomic within one filesystem. A
reader - the next guard, git, a browser - sees either the old file or the new one.

What this does not promise: durability against a power cut on a filesystem that ignores fsync.
It promises the target is never observed as a partial write.
"""

from __future__ import annotations

import os
import tempfile


def write_text(path: str, text: str, encoding: str = "utf-8") -> None:
    """Replace `path` with `text`, atomically, keeping the file's mode."""
    path = os.path.abspath(str(path))
    directory = os.path.dirname(path) or "."
    try:
        mode = os.stat(path).st_mode & 0o777
    except FileNotFoundError:
        mode = 0o644
    fd, tmp = tempfile.mkstemp(dir=directory, prefix=".atomic-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding=encoding, newline="") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
