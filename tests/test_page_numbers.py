import os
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
        self.assertIn("<b data-count>11,428</b>", self.page)
        self.assert_fails(self.page.replace("<b data-count>11,428</b>", "<b data-count>11,429</b>", 1),
                          "11,429")

    def test_the_guard_fails_when_the_finding_count_moves(self):
        self.assert_fails(self.page.replace("17 findings", "18 findings", 1), "18")

    def test_the_guard_fails_when_the_rule_counts_move(self):
        """The counts are imported from the package, so a typed one cannot pass."""
        self.assertIn("76 content rules", self.page)
        self.assert_fails(self.page.replace("76 content rules", "77 content rules", 1), "77")

    def test_the_guard_fails_on_a_number_no_committed_file_produces(self):
        self.assert_fails(self.page.replace("the one number", "the one number 412", 1), "412")


    def test_the_guard_fails_when_the_console_block_is_called_a_real_run(self):
        """The sample tree is not committed, so the page may not imply it is repeatable."""
        self.assertIn("captured output", self.page)
        self.assert_fails(self.page.replace("captured output", "real run", 1), "real run")

    def test_the_guard_fails_when_the_reproducibility_note_is_dropped(self):
        self.assert_fails(
            self.page.replace("not something a\n    reader can reproduce", "not something", 1),
            "cannot be reproduced")

if __name__ == "__main__":
    unittest.main()
