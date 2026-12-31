"""A measurement's time and a build's time are two different facts, and neither may be invented.

keyhawk stamped `measured_at` with `datetime.now(timezone.utc)` in bench/run_public.py and
`time.gmtime()` in run_perf.py and run_own_repos.py, and scripts/render_figures.py copies the public
run's stamp into results/figures.json as `measurement_generated`. For a measurement that is correct:
the file records when its numbers were captured, and re-running the probe is supposed to move it.

What is not correct is a *build* stamp taken from the clock, or a measurement date overridden by a
build variable. This sandbox exports SOURCE_DATE_EPOCH=1641013200, which is 2022-01-01T05:00:00Z -
four years before this repository's first commit - and honouring that silently bakes a wrong date
into a committed artefact.

So: `measurement_time()` for anything whose numbers describe data captured at a time, and
`stamp_of()` for anything with no measurement inside it, where a real epoch still wins.
"""
from __future__ import annotations

import contextlib
import io
import json
import os
import subprocess
import sys
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import stamp  # noqa: E402


class MeasurementTimeIsTheMeasurement(unittest.TestCase):
    def test_a_measurement_carries_its_own_time_and_says_so(self):
        before = time.time()
        derived = stamp.measurement_time()
        after = time.time()
        self.assertEqual(derived["from"], "the measurement")
        stamped = time.mktime(time.strptime(derived["time"], "%Y-%m-%dT%H:%M:%SZ")) - time.timezone
        self.assertGreaterEqual(stamped, before - 1)
        self.assertLessEqual(stamped, after + 1)

    def test_a_measurement_is_not_overridden_by_a_build_epoch(self):
        os.environ["SOURCE_DATE_EPOCH"] = "1641013200"
        try:
            self.assertNotEqual(stamp.measurement_time()["time"], "2022-01-01T05:00:00Z")
        finally:
            os.environ.pop("SOURCE_DATE_EPOCH", None)


class BuildStampIsDerivedFromInputs(unittest.TestCase):
    def setUp(self):
        self.before = os.environ.get("SOURCE_DATE_EPOCH")

    def tearDown(self):
        if self.before is None:
            os.environ.pop("SOURCE_DATE_EPOCH", None)
        else:
            os.environ["SOURCE_DATE_EPOCH"] = self.before

    def test_source_date_epoch_is_honoured_when_it_is_after_the_repository(self):
        os.environ["SOURCE_DATE_EPOCH"] = "1900000000"
        self.assertEqual(stamp.source_time(ROOT, ["bench/labels.json"]),
                         "2030-03-17T17:46:40Z")

    def test_an_epoch_older_than_the_repository_is_refused_and_said_out_loud(self):
        os.environ["SOURCE_DATE_EPOCH"] = "1641013200"
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed):
            derived = stamp.stamp_of(ROOT, ["bench/labels.json"])
        said = printed.getvalue()
        self.assertIn("1641013200", said)
        self.assertIn("earlier than this repository's first commit", said)
        self.assertEqual(derived["from"], "commit time of the newest input")

    def test_a_malformed_epoch_is_recorded_in_the_stamp_not_only_printed(self):
        os.environ["SOURCE_DATE_EPOCH"] = "not-a-number"
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed):
            derived = stamp.stamp_of(ROOT, ["bench/labels.json"])
        self.assertIn("not a number", printed.getvalue())
        self.assertEqual(derived["from"], "commit time of the newest input")
        self.assertEqual(derived["ignored_epoch"], "not a number")

    def test_an_epoch_older_than_the_repository_is_recorded_as_ignored(self):
        os.environ["SOURCE_DATE_EPOCH"] = "1641013200"
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed):
            derived = stamp.stamp_of(ROOT, ["bench/labels.json"])
        self.assertEqual(derived["ignored_epoch"], "earlier than the first commit")

    def test_no_ignored_epoch_is_recorded_when_none_was_rejected(self):
        os.environ.pop("SOURCE_DATE_EPOCH", None)
        self.assertNotIn("ignored_epoch", stamp.stamp_of(ROOT, ["bench/labels.json"]))
        os.environ["SOURCE_DATE_EPOCH"] = "1900000000"
        honoured = stamp.stamp_of(ROOT, ["bench/labels.json"])
        self.assertEqual(honoured["from"], "SOURCE_DATE_EPOCH")
        self.assertNotIn("ignored_epoch", honoured)

    def test_the_build_stamp_says_which_source_it_came_from(self):
        os.environ.pop("SOURCE_DATE_EPOCH", None)
        derived = stamp.stamp_of(ROOT, ["bench/labels.json"])
        self.assertEqual(derived["from"], "commit time of the newest input")
        committed = subprocess.run(["git", "-C", ROOT, "log", "-1", "--format=%ct", "--",
                                    "bench/labels.json"], capture_output=True, text=True).stdout
        self.assertEqual(derived["time"], time.strftime("%Y-%m-%dT%H:%M:%SZ",
                                                        time.gmtime(int(committed.strip()))))

    def test_the_build_stamp_does_not_move_between_two_calls_a_second_apart(self):
        os.environ.pop("SOURCE_DATE_EPOCH", None)
        first = stamp.source_time(ROOT, ["bench/labels.json"])
        time.sleep(1.1)
        self.assertEqual(first, stamp.source_time(ROOT, ["bench/labels.json"]))

    def test_a_generated_file_is_never_its_own_input(self):
        import tempfile
        os.environ.pop("SOURCE_DATE_EPOCH", None)
        with tempfile.TemporaryDirectory() as tmp:
            for rel in ("bench/labels.json", "results/figures.json"):
                path = os.path.join(tmp, rel)
                os.makedirs(os.path.dirname(path), exist_ok=True)
                open(path, "w").close()
                os.utime(path, (1_600_000_000, 1_600_000_000))
            before = stamp.source_time(tmp, ["bench/labels.json", "results/figures.json"])
            os.utime(os.path.join(tmp, "results/figures.json"), (1_700_000_000, 1_700_000_000))
            after = stamp.source_time(tmp, ["bench/labels.json", "results/figures.json"])
        self.assertEqual(before, after, "results/figures.json is being read as its own input")


class FiguresAreReproducible(unittest.TestCase):
    def test_two_figure_builds_a_second_apart_are_identical(self):
        import render_figures
        first = json.dumps(render_figures.build(), sort_keys=True)
        time.sleep(1.1)
        second = json.dumps(render_figures.build(), sort_keys=True)
        self.assertEqual(first, second,
                         "two builds over unchanged inputs differ: something in the figures reads "
                         "the clock")


if __name__ == "__main__":
    unittest.main()
