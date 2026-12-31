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


def source_time(root: str, paths) -> str:
    """The UTC timestamp a generated file should carry, as YYYY-MM-DDTHH:MM:SSZ."""
    epoch = os.environ.get("SOURCE_DATE_EPOCH", "").strip()
    if epoch:
        try:
            return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(int(epoch)))
        except ValueError:
            # Said out loud: a malformed SOURCE_DATE_EPOCH that was silently ignored would leave a
            # build that looks pinned and is not.
            print("note: SOURCE_DATE_EPOCH=%r is not a number, so the stamp comes from the inputs"
                  % epoch)
    newest = 0.0
    for rel in paths:
        if rel in GENERATED:
            continue
        try:
            newest = max(newest, os.path.getmtime(os.path.join(root, rel)))
        except OSError:
            continue
    if newest == 0.0:
        # No inputs to point at. Zero is not a plausible time to publish, so say so rather than
        # write 1970 into a file and let a reader think it means something.
        print("note: no input file was readable, so the stamp falls back to the clock")
        newest = time.time()
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(newest))
