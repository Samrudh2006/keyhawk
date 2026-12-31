"""A generated file that changes on every build cannot be compared, resumed against, or proved.

Measured on 2026-12-31: bench/run_public.py stamped `datetime.now(timezone.utc)`, run_perf.py and
run_own_repos.py stamped `time.gmtime()`, and scripts/render_figures.py copies the public run's
stamp into results/figures.json as `measurement_generated` - so the file this tool publishes carried
a wall clock, and regenerating unchanged inputs produced different bytes.

What these cases prove: two builds a second apart produce identical content, and SOURCE_DATE_EPOCH is
honoured when it is set. What they deliberately do not prove: that a build on another machine matches
this one. A fresh clone stamps from its checkout times, so a stamp derived from modification times
answers "same tree, twice" and not "same commit, anywhere" - scripts/stamp.py says so, and a commit
time would be the stronger input when someone needs that.
"""
from __future__ import annotations

import contextlib
import io
import subprocess
import json
import os
import sys
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import stamp  # noqa: E402


class StampIsDerivedFromInputs(unittest.TestCase):
    def setUp(self):
        self.before = os.environ.get("SOURCE_DATE_EPOCH")

    def tearDown(self):
        if self.before is None:
            os.environ.pop("SOURCE_DATE_EPOCH", None)
        else:
            os.environ["SOURCE_DATE_EPOCH"] = self.before

    def test_source_date_epoch_is_honoured_when_set(self):
        """A deliberate epoch - one after the repository existed - still wins."""
        os.environ["SOURCE_DATE_EPOCH"] = "1900000000"
        self.assertEqual(stamp.source_time(ROOT, ["bench/labels.json"]),
                         "2030-03-17T17:46:40Z")

    def test_an_epoch_older_than_the_repository_is_refused_and_said_out_loud(self):
        """This sandbox exports SOURCE_DATE_EPOCH=1641013200, which is 2022-01-01: an environment
        leak, not a build epoch, and honouring it silently is how a wrong date reaches a page."""
        os.environ["SOURCE_DATE_EPOCH"] = "1641013200"
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed):
            derived = stamp.stamp_of(ROOT, ["bench/labels.json"])
        said = printed.getvalue()
        self.assertIn("1641013200", said)
        self.assertIn("earlier than this repository's first commit", said)
        self.assertNotEqual(derived["time"], "2022-01-01T05:00:00Z")
        self.assertEqual(derived["from"], "commit time of the newest input")

    def test_a_malformed_source_date_epoch_is_said_out_loud(self):
        os.environ["SOURCE_DATE_EPOCH"] = "not-a-number"
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed):
            value = stamp.source_time(ROOT, ["bench/labels.json"])
        self.assertIn("SOURCE_DATE_EPOCH", printed.getvalue())
        self.assertNotEqual(value, "2023-11-14T22:13:20Z")

    def test_the_stamp_says_which_of_the_three_sources_it_came_from(self):
        os.environ.pop("SOURCE_DATE_EPOCH", None)
        derived = stamp.stamp_of(ROOT, ["bench/labels.json"])
        self.assertEqual(derived["from"], "commit time of the newest input")
        committed = subprocess.run(["git", "-C", ROOT, "log", "-1", "--format=%ct", "--",
                                    "bench/labels.json"], capture_output=True, text=True).stdout
        self.assertEqual(derived["time"], time.strftime("%Y-%m-%dT%H:%M:%SZ",
                                                         time.gmtime(int(committed.strip()))))
        os.environ["SOURCE_DATE_EPOCH"] = "1900000000"
        self.assertEqual(stamp.stamp_of(ROOT, ["bench/labels.json"])["from"], "SOURCE_DATE_EPOCH")

    def test_the_stamp_does_not_move_between_two_calls_a_second_apart(self):
        os.environ.pop("SOURCE_DATE_EPOCH", None)
        first = stamp.source_time(ROOT, ["bench/labels.json"])
        time.sleep(1.1)
        second = stamp.source_time(ROOT, ["bench/labels.json"])
        self.assertEqual(first, second,
                         "the stamp moved between two calls over unchanged inputs, so it still "
                         "reads the clock")

    def test_a_generated_file_is_never_its_own_input(self):
        """Touch the output and the stamp must not move: the output is not an input."""
        import tempfile
        os.environ.pop("SOURCE_DATE_EPOCH", None)
        with tempfile.TemporaryDirectory() as tmp:
            for rel in ("bench/labels.json", "results/figures.json"):
                path = os.path.join(tmp, rel)
                os.makedirs(os.path.dirname(path), exist_ok=True)
                open(path, "w").close()
                os.utime(path, (1_600_000_000, 1_600_000_000))     # 2020-09-13
            before = stamp.source_time(tmp, ["bench/labels.json", "results/figures.json"])
            os.utime(os.path.join(tmp, "results/figures.json"), (1_700_000_000, 1_700_000_000))
            after = stamp.source_time(tmp, ["bench/labels.json", "results/figures.json"])
        self.assertEqual(before, after,
                         "results/figures.json is being read as its own input")
        self.assertEqual(before, "2020-09-13T12:26:40Z")


class FiguresAreReproducible(unittest.TestCase):
    def test_two_figure_builds_a_second_apart_are_identical(self):
        sys.path.insert(0, os.path.join(ROOT, "scripts"))
        import render_figures
        first = json.dumps(render_figures.build(), sort_keys=True)
        # A wall-clock stamp inside the same second would match by accident, so the second build
        # has to land in a different second for this to mean anything.
        time.sleep(1.1)
        second = json.dumps(render_figures.build(), sort_keys=True)
        self.assertEqual(first, second,
                         "two builds over unchanged inputs differ: something in the figures reads "
                         "the clock")


if __name__ == "__main__":
    unittest.main()
