"""The served-page guard has to tell "wrong" from "cannot tell yet".

On 2026-12-31 check_live.py returned 1 - a failure - for a deploy that had simply not
picked the newest commit up yet, and the workflow was about to be given a retry loop to
work around it. A retry is not the place to fix a wrong exit code, so the codes are fixed
here and this file proves each branch without a network: the page, the served bytes, the
commit the served page names and the ancestry answer are all injected.
"""

from __future__ import annotations

import importlib.util
import os
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GUARD = os.path.join(ROOT, "scripts", "check_live.py")
HERE = "a" * 40
OLDER = "b" * 40


def module(name: str, path: str):
    spec = importlib.util.spec_from_file_location(name, path)
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


class LiveExitCodeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.live = module("check_live_under_test", GUARD)

    def run_guard(self, served, committed, *, fetch_error=False, here=HERE,
                  has_commit=True, ancestor=True, shallow=False, api=""):
        live = self.live
        names = ("ROOT", "fetch", "head", "has_commit", "is_ancestor", "shallow", "newest_page_commit")
        saved = {name: getattr(live, name) for name in names}
        with tempfile.TemporaryDirectory() as root:
            os.makedirs(os.path.join(root, "docs"))
            with open(os.path.join(root, "docs", "index.html"), "w", encoding="utf-8") as handle:
                handle.write(committed)

            def fetch(url, timeout=20):
                if fetch_error:
                    raise OSError("no network")
                return served

            try:
                live.ROOT = root
                live.fetch = fetch
                live.head = lambda: here
                live.has_commit = lambda sha: has_commit
                live.is_ancestor = lambda a, b: ancestor
                live.shallow = lambda: shallow
                live.newest_page_commit = lambda: api
                return live.main()
            finally:
                for name, value in saved.items():
                    setattr(live, name, value)

    def test_identical_pages_pass(self):
        page = "<meta name=\"build\" content=\"%s\">the page" % OLDER
        self.assertEqual(self.run_guard(page, page), 0)

    def test_a_deploy_that_has_not_caught_up_cannot_be_decided(self):
        served = '<meta name="build" content="%s">the served page' % OLDER
        self.assertEqual(self.run_guard(served, "the committed page"), 3)

    def test_the_deploy_naming_this_checkout_but_serving_another_page_is_wrong(self):
        served = '<meta name="build" content="%s">the served page' % HERE[:16]
        self.assertEqual(self.run_guard(served, "the committed page"), 1)

    def test_a_stamp_naming_an_unknown_commit_is_wrong(self):
        served = '<meta name="build" content="%s">the served page' % OLDER
        self.assertEqual(self.run_guard(served, "the committed page", has_commit=False), 1)

    def test_a_shallow_clone_that_cannot_judge_ancestry_does_not_call_it_wrong(self):
        served = '<meta name="build" content="%s">the served page' % OLDER
        self.assertEqual(self.run_guard(served, "the committed page", has_commit=False, shallow=True), 3)

    def test_a_deploy_naming_a_commit_that_is_not_behind_this_checkout_cannot_be_decided(self):
        served = '<meta name="build" content="%s">the served page' % OLDER
        self.assertEqual(self.run_guard(served, "the committed page", ancestor=False), 3)

    def test_a_failed_fetch_is_not_a_verdict(self):
        self.assertEqual(self.run_guard("anything", "the committed page", fetch_error=True), 3)

    def test_a_page_with_no_stamp_falls_back_to_the_recorded_commit(self):
        served = "the served page"
        self.assertEqual(self.run_guard(served, "the committed page", api=OLDER), 3)
        self.assertEqual(self.run_guard(served, "the committed page", api=""), 1)


if __name__ == "__main__":
    unittest.main()
