#!/usr/bin/env python3
"""A throughput figure is only a measurement if its own arithmetic holds.

bench/results/perf-*.json is the only record of how long a scan takes, and it is written
by a script that could be edited, or a file that could be hand-tweaked after the fact.
The numbers it states have to be the numbers its rows produce: the files and bytes are
the sum of the trees, the seconds are the sum, and every rate is that sum divided by that
time. A rate with no machine beside it is rejected too, because a rate without its
hardware is a claim about every computer.

    python3 scripts/check_perf_result.py
    python3 scripts/check_perf_result.py --file /tmp/perf.json
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RESULTS = sorted(glob.glob(os.path.join(ROOT, "bench", "results", "perf-*.json")))


def check(path: str) -> list[str]:
    data = json.load(open(path, encoding="utf-8"))
    name = os.path.relpath(path, ROOT)
    failures: list[str] = []
    rows = data.get("trees") or []
    totals = data.get("totals") or {}
    if not rows:
        return ["%s records no trees, so it measures nothing" % name]
    if not (data.get("machine") or {}).get("cpu"):
        failures.append("%s records a rate with no machine beside it, and a rate without its "
                        "hardware is a claim about every computer" % name)

    files = sum(r["files"] for r in rows)
    size = sum(r["bytes"] for r in rows)
    seconds = sum(r["seconds"] for r in rows)
    if files != totals.get("files"):
        failures.append("%s: the rows add to %d files and the total says %s"
                        % (name, files, totals.get("files")))
    if size != totals.get("bytes"):
        failures.append("%s: the rows add to %d bytes and the total says %s"
                        % (name, size, totals.get("bytes")))
    if abs(seconds - totals.get("seconds", 0)) > 0.01:
        failures.append("%s: the rows add to %.2fs and the total says %s"
                        % (name, seconds, totals.get("seconds")))

    for row in rows:
        for field, numerator, unit in (("files_per_second", row["files"], "files"),
                                       ("mib_per_second", row["bytes"] / (1024 * 1024), "MiB")):
            want = numerator / row["seconds"] if row["seconds"] else None
            if want is None or row.get(field) is None or abs(row[field] - want) > max(0.02, want * 0.01):
                failures.append("%s: %s says %s %s/s in %.3fs, which is %s"
                                % (name, row["tree"], row.get(field), unit, row["seconds"],
                                   "undefined" if want is None else "%.2f" % want))
    for field, numerator, unit in (("files_per_second", files, "files"),
                                   ("mib_per_second", size / (1024 * 1024), "MiB")):
        want = numerator / seconds if seconds else None
        if want is None or totals.get(field) is None or abs(totals[field] - want) > max(0.02, want * 0.01):
            failures.append("%s: the total %s says %s %s/s for %d files in %.2fs, which is %s"
                            % (name, field, totals.get(field), unit, files, seconds,
                               "undefined" if want is None else "%.2f" % want))
    return failures


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", action="append", default=None)
    args = ap.parse_args(argv)
    paths = args.file or RESULTS
    if not paths:
        print("FAIL there is no perf result file to check")
        return 1
    failures: list[str] = []
    for path in paths:
        failures.extend(check(path))
    for failure in failures:
        print("FAIL " + failure)
    if failures:
        return 1
    data = json.load(open(paths[-1], encoding="utf-8"))
    totals = data["totals"]
    print("%s: %d trees, %d files in %.1fs = %.1f files/s, %.2f MiB/s, and every rate is its "
          "own rows' arithmetic" % (os.path.relpath(paths[-1], ROOT), totals["trees"], totals["files"],
                                    totals["seconds"], totals["files_per_second"],
                                    totals["mib_per_second"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
