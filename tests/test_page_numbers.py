import os
import re
import subprocess
import sys
import tempfile
import unittest


class PageNumberTests(unittest.TestCase):
    def setUp(self):
        self.root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        self.page_path = os.path.join(self.root, "docs", "index.html")
        self.page = open(self.page_path, encoding="utf-8").read()

    def guard(self, page=None):
        cmd = [sys.executable, os.path.join(self.root, "scripts", "check_page.py")]
        if page:
            cmd += ["--page", page]
        return subprocess.run(cmd, cwd=self.root, capture_output=True, text=True)

    def broken_page(self, broken):
        """Run the guard against a copy of the page, so a real page is never edited."""
        self.assertNotEqual(broken, self.page, "the break changed nothing: the check is untested")
        handle = tempfile.NamedTemporaryFile("w", suffix=".html", delete=False, encoding="utf-8")
        with handle:
            handle.write(broken)
        try:
            return self.guard(handle.name)
        finally:
            os.unlink(handle.name)

    def assert_fails(self, broken, expected):
        result = self.broken_page(broken)
        self.assertNotEqual(result.returncode, 0, "a broken page passed: " + expected)
        self.assertIn(expected, result.stdout + result.stderr)

    def test_the_page_numbers_match_the_committed_run(self):
        result = self.guard()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_the_guard_fails_when_the_files_scanned_moves(self):
        self.assertIn("<b data-count>12,621</b>", self.page)
        self.assert_fails(self.page.replace("<b data-count>12,621</b>", "<b data-count>12,521</b>", 1),
                          "12,521")

    def test_the_guard_fails_when_the_finding_count_moves(self):
        self.assert_fails(self.page.replace("13 findings", "15 findings"), "'13 findings'")

    def test_the_guard_fails_when_the_measurement_date_moves(self):
        """The stamp is the run's own date, so a different date is a failure."""
        stamp = re.search(r"measured \d{4}-\d{2}-\d{2}, UTC", self.page).group(0)
        self.assertIn("measured 2026-12-28, UTC", self.page)
        self.assert_fails(self.page.replace(stamp, "measured 2026-12-24, UTC", 1), "measured")

    def test_the_guard_fails_when_a_number_written_as_a_word_moves(self):
        """A number word is the same claim as its digits, so it is guarded the same way."""
        self.assertIn("Thirteen findings is a small sample", self.page)
        self.assert_fails(self.page.replace("Thirteen findings is a small sample",
                                            "Twenty findings is a small sample", 1), "small sample")

    def test_the_guard_fails_when_the_rule_counts_move(self):
        """The counts are imported from the package, so a typed one cannot pass."""
        self.assertIn("86 content rules", self.page)
        self.assert_fails(self.page.replace("86 content rules", "77 content rules"), "86 content rules")

    def test_the_guard_fails_on_a_number_no_committed_file_produces(self):
        self.assert_fails(self.page.replace("the one number", "the one number 412", 1), "412")


    def test_the_guard_fails_when_a_terminal_figure_moves(self):
        """The block is a re-run of the sample tree, so a figure in it is checkable."""
        self.assertIn("0.93  aws-access-key-id", self.page)
        self.assert_fails(self.page.replace("0.93  aws-access-key-id", "0.94  aws-access-key-id", 1),
                          "where the run says")

    def test_the_guard_fails_when_the_bar_finding_count_moves(self):
        self.assertIn("3 files &middot; 5 findings", self.page)
        self.assert_fails(self.page.replace("3 files &middot; 5 findings",
                                            "3 files &middot; 6 findings", 1), "5 findings")

    def test_the_guard_fails_when_the_block_is_called_a_real_run(self):
        """It is a synthetic tree built by a script, so the page may not call it real."""
        self.assert_fails(self.page.replace("a run you can repeat", "a real run", 1), "real run")

    def test_the_guard_fails_when_a_terminal_line_is_dropped(self):
        self.assert_fails(self.page.replace("shipped-env-credential", "shipped-env-rule", 1),
                          "where the run says")

if __name__ == "__main__":
    unittest.main()
