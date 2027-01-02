"""A corpus run refuses a tree that is not the commit it says it is.

The run this file protects is the one the page's headline comes from: ten repositories at ten
recorded commits. The harness used to clone the default branch, so a re-run measured today's HEAD
and reported it as the cited commit, which is a number that drifts for a reason that has nothing to
do with the scanner. `--trees` and `--recorded` exist to stop that, and the check that stops it is
the marker beside each tree: a marker naming a commit the record does not name has to be refused,
not scanned. This holds the refusal, and the match, from both sides.
"""

import importlib.util
import json
import os
import sys
import unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from temp_root import mkcase  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

_spec = importlib.util.spec_from_file_location(
    "run_public", os.path.join(ROOT, "bench", "run_public.py"))
run_public = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(run_public)  # noqa: E402  - the harness is the thing under test

RECORDED = "0" * 40


class TestPreparedTrees(unittest.TestCase):
    def setUp(self):
        self.tmp = mkcase()
        self.trees = os.path.join(self.tmp, "trees")
        os.makedirs(os.path.join(self.trees, "pallets__flask"))
        self.recorded = os.path.join(self.tmp, "recorded.json")
        with open(self.recorded, "w", encoding="utf-8") as handle:
            json.dump({"repos": [{"repo": "pallets/flask", "commit": RECORDED}]}, handle)
        self.out = os.path.join(self.tmp, "out.json")

    def marker(self, sha):
        with open(os.path.join(self.trees, "pallets__flask.sha"), "w", encoding="utf-8") as handle:
            handle.write(sha + "\n")

    def run_corpus(self):
        argv = sys.argv
        sys.argv = ["run_public.py", "--out", self.out, "--repos", "pallets/flask",
                    "--trees", self.trees, "--recorded", self.recorded]
        try:
            run_public.main()
        finally:
            sys.argv = argv
        with open(self.out, encoding="utf-8") as handle:
            return json.load(handle)

    def test_a_marker_that_disagrees_with_the_record_is_refused(self):
        self.marker("1" * 40)
        result = self.run_corpus()
        self.assertIn("error", result["repos"][0])
        self.assertIn("the record says", result["repos"][0]["error"])
        self.assertEqual(result["totals"]["repos"], 0, "a refused tree was counted as scanned")
        self.assertFalse(result["cloned_at_head"])

    def test_a_tree_with_no_marker_is_refused(self):
        result = self.run_corpus()
        self.assertIn("no prepared tree", result["repos"][0]["error"])
        self.assertEqual(result["totals"]["files"], 0)

    def test_a_marker_that_matches_is_scanned_and_records_its_commit(self):
        self.marker(RECORDED)
        result = self.run_corpus()
        self.assertNotIn("error", result["repos"][0])
        self.assertEqual(result["repos"][0]["commit"], RECORDED)
        self.assertTrue(result["repos"][0]["commit_matches_record"])
        self.assertEqual(result["repos"][0]["tree_source"], "codeload tarball at the recorded commit")


if __name__ == "__main__":
    unittest.main()
