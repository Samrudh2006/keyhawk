"""One time for a generated file, derived from what it was generated from.

A stamp that moves on every run makes the file it sits in different every run, and a file that is
different every run cannot be compared, resumed against, or proved to be the file a gate measured.
Measured across the fleet on 2026-12-31: dangle's bench/metrics.json and results/figures.json carried
built_at and measurement_generated set to now(), every regeneration produced a different tree, and its
landing gate refused four landings in a row over it.

keyhawk had the same shape in three places: bench/run_public.py stamped `datetime.now(timezone.utc)`
and bench/run_perf.py and bench/run_own_repos.py stamped `time.gmtime()`, and
scripts/render_figures.py copies the public run's stamp into results/figures.json as
`measurement_generated`. So the file the hub reads carried a wall clock.

So the stamp is a fact about the inputs, not about the clock: SOURCE_DATE_EPOCH when it is set (the
convention reproducible-build tooling reads), otherwise the newest modification time among the inputs
the file was built from, excluding the generated files themselves - their mtimes move precisely
because they are regenerated.

What this does not do: make a measurement reproducible when the thing measured is not. Two runs over
the same inputs produce the same stamp, and the same bytes if nothing else reads the clock.
tests/test_generated_is_reproducible.py asserts that by hashing two builds a second apart.
"""
from __future__ import annotations

import os
import subprocess
import time

# Files this pipeline writes. Excluded from the input scan, because their modification time is a
# consequence of the build rather than an input to it - including them would make every stamp depend
# on the previous build, which is the same defect wearing a smaller number.
GENERATED = {
    "bench/results/public.json",
    "bench/results/perf.json",
    "bench/results/own-repos.json",
    "results/figures.json",
}


def _commit_time(root: str, rel: str) -> int:
    """When this input last changed in git, or 0 when git cannot say."""
    out = subprocess.run(["git", "-C", root, "log", "-1", "--format=%ct", "--", rel],
                         capture_output=True, text=True)
    try:
        return int(out.stdout.strip() or 0)
    except ValueError:
        return 0


def _first_commit_time(root: str) -> int:
    """When this repository's history begins, or 0 when git cannot say."""
    out = subprocess.run(["git", "-C", root, "rev-list", "--max-parents=0", "--format=%ct", "HEAD"],
                         capture_output=True, text=True)
    stamps = [int(line) for line in out.stdout.split() if line.strip().isdigit()]
    return min(stamps) if stamps else 0


def _record(stamp: dict, ignored) -> dict:
    """The stamp, plus why an epoch was thrown away if one was."""
    if ignored:
        stamp["ignored_epoch"] = ignored
    return stamp


def stamp_of(root: str, paths) -> dict:
    """The timestamp a generated file should carry, and which of the three sources it came from.

    The source is part of the answer. A bare timestamp does not tell a reader whether it is the
    capture time, the commit time or a checkout artefact, and on 2026-12-31 an mtime-derived stamp
    put 2022-01-01 into a December file because this sandbox's checkout mtimes are pinned there.

    A SOURCE_DATE_EPOCH that was set and rejected is part of the answer too, so the record carries
    `ignored_epoch` with the reason and leaves it out when no epoch was rejected.
    """
    epoch = os.environ.get("SOURCE_DATE_EPOCH", "").strip()
    # Why an epoch was thrown away, when one was. Saying it on stdout is not enough: a build's
    # stdout is not kept, so a rejected epoch left the artefact identical to one built with no
    # epoch at all, and a reader could not tell the two apart. Measured 2026-12-31, both cases
    # produced {"time": ..., "from": "commit time of the newest input"} and nothing else.
    ignored = None
    if epoch:
        try:
            value = int(epoch)
        except ValueError:
            # Said out loud and refused: a malformed SOURCE_DATE_EPOCH that was silently ignored
            # would leave a build that looks pinned and is not.
            ignored = "not a number"
            print("note: SOURCE_DATE_EPOCH=%r is not a number, so the stamp comes from the inputs"
                  % epoch)
            value = None
        if value is not None:
            first = _first_commit_time(root)
            if first and value < first:
                ignored = "earlier than the first commit"
                # An epoch older than the repository is an environment leak, not a build epoch: a
                # deliberate one is set by someone who knows what the artefact is. Honouring it
                # silently is how 2022-01-01 reached a December 2026 file on 2026-12-31.
                print("note: SOURCE_DATE_EPOCH=%s is %s, earlier than this repository's first "
                      "commit (%s), so it is treated as an environment leak and the stamp comes "
                      "from the inputs" % (value,
                                           time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(value)),
                                           time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(first))))
            else:
                return {"time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(value)),
                        "from": "SOURCE_DATE_EPOCH"}
    inputs = [rel for rel in paths if rel not in GENERATED]
    newest = max([_commit_time(root, rel) for rel in inputs] or [0])
    if newest:
        return _record({"time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(newest)),
                        "from": "commit time of the newest input"}, ignored)
    newest = 0.0
    for rel in inputs:
        try:
            newest = max(newest, os.path.getmtime(os.path.join(root, rel)))
        except OSError:
            continue
    if newest:
        return _record({"time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(newest)),
                        "from": "mtime of the newest input (no git history)"}, ignored)
    # No inputs to point at. Zero is not a plausible time to publish, so say so rather than write
    # 1970 into a file and let a reader think it means something.
    print("note: no input file was readable, so the stamp falls back to the clock")
    return _record({"time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "from": "the clock"},
                   ignored)


def measurement_time() -> dict:
    """The time a measurement was taken, which only the measurement can know.

    A measurement artefact - a results file, a figures summary - records when its numbers were
    captured. That is not a build stamp: deriving it from an input's commit time, or overriding it
    with SOURCE_DATE_EPOCH, dates December figures as whatever the build environment says, which is
    the fault this whole file exists to remove, wearing a reproducibility badge. Re-running the
    measurement is *supposed* to move it; regenerating the summary from the same measurement is not.
    """
    return {"time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "from": "the measurement"}


def source_time(root: str, paths) -> str:
    """The UTC timestamp alone, for callers that only need the value."""
    return stamp_of(root, paths)["time"]
