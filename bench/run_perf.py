#!/usr/bin/env python3
"""How long a scan of the corpus actually takes, recorded so a speed change can be proved.

The repository publishes precision and recall and had no throughput figure at all, which
means an optimisation could not be told from a no-op: there was nothing to compare
against. This measures a scan of the same ten public repositories the accuracy figures
come from, one tree at a time, and writes the seconds, the files, the bytes and the rate
per tree, plus the machine it ran on - a rate without its machine is not a measurement.

    python3 bench/run_perf.py --corpus /tmp/corpus10 --out bench/results/perf-2026-12-28.json
    python3 bench/run_perf.py --corpus /tmp/corpus10 --repeat 3   # median of three passes

The corpus is a directory of already-cloned trees (bench/run_public.py --keep leaves them
in place). Nothing here downloads anything, so two runs on the same commit are comparable.
"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))

import atomic_io  # noqa: E402  - the writer that cannot leave a partial file

import argparse
import json
import os
import platform
import statistics
import sys
import time

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "scripts"))
import stamp  # noqa: E402


def machine() -> dict:
    """What a rate has to be read with."""
    cpu = platform.processor() or platform.machine()
    try:
        with open("/proc/cpuinfo", encoding="utf-8") as fh:
            for line in fh:
                if line.lower().startswith("model name"):
                    cpu = line.split(":", 1)[1].strip()
                    break
    except OSError:
        pass
    return {"cpu": cpu, "cpus": os.cpu_count(), "platform": platform.platform(),
            "python": platform.python_version()}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--corpus", required=True, help="directory of cloned trees")
    ap.add_argument("--out", required=True)
    ap.add_argument("--repeat", type=int, default=1)
    ap.add_argument("--only", default="", help="comma-separated tree names")
    args = ap.parse_args()

    from keyhawk.engine import dedupe, scan_tree, sort_findings

    names = sorted(d for d in os.listdir(args.corpus) if os.path.isdir(os.path.join(args.corpus, d)))
    if args.only:
        wanted = {w.strip() for w in args.only.split(",") if w.strip()}
        names = [n for n in names if n in wanted]
    if not names:
        raise SystemExit("no trees under %s" % args.corpus)

    rows = []
    for name in names:
        path = os.path.join(args.corpus, name)
        times, findings, files, size = [], 0, 0, 0
        for _ in range(max(1, args.repeat)):
            started = time.perf_counter()
            found, coverage = scan_tree(path)
            times.append(time.perf_counter() - started)
            found = sort_findings(dedupe(found))
            measured = coverage.to_dict()
            findings, files = len(found), measured["files"]
            size = measured["bytes_read"] + measured["bytes_skipped"]
        seconds = statistics.median(times)
        rows.append({"tree": name, "files": files, "bytes": size, "findings": findings,
                     "seconds": round(seconds, 3),
                     "files_per_second": round(files / seconds, 1) if seconds else None,
                     "mib_per_second": round(size / seconds / (1024 * 1024), 2) if seconds else None,
                     "passes": len(times)})
        print("%-24s %6d files %8.2fs %8.1f files/s" % (name, files, seconds, files / seconds),
              flush=True)

    seconds = sum(r["seconds"] for r in rows)
    files = sum(r["files"] for r in rows)
    size = sum(r["bytes"] for r in rows)
    _stamp = stamp.measurement_time()  # the run was timed now; that is the fact it records
    result = {
        "measured_at": _stamp["time"], "measured_at_from": _stamp["from"],
        "corpus": os.path.abspath(args.corpus),
        "note": "one pass per tree in the scanner's default configuration, timed with "
                "time.perf_counter around scan_tree; the rate is for the machine below, "
                "not a claim about another one",
        "machine": machine(),
        "passes_per_tree": max(1, args.repeat),
        "trees": rows,
        "totals": {"trees": len(rows), "files": files, "bytes": size,
                   "findings": sum(r["findings"] for r in rows),
                   "seconds": round(seconds, 3),
                   "files_per_second": round(files / seconds, 1) if seconds else None,
                   "mib_per_second": round(size / seconds / (1024 * 1024), 2) if seconds else None},
    }
    atomic_io.write_text(args.out, json.dumps(result, indent=2, sort_keys=True) + "\n")
    print("\n%d trees, %d files, %d bytes in %.2fs: %.1f files/s, %.2f MiB/s"
          % (len(rows), files, size, seconds, files / seconds, size / seconds / (1024 * 1024)))
    print("wrote " + args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
