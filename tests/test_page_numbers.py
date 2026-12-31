import json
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
        # The figures these tests move come from the committed run, so a test that hardcodes
        # one goes stale the moment the corpus moves - which is what happened when the run
        # went from 8 findings to 6 and two tests kept asserting the old sentence.
        results = json.load(open(os.path.join(self.root, "bench", "results", "public.json"),
                                 encoding="utf-8"))
        self.findings = sum(r.get("finding_count", 0) for r in results["repos"])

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
        # Read from the committed run, so a corpus that moves a file does not leave this test
        # asserting yesterday's count.
        files = "%d" % json.load(open(os.path.join(self.root, "bench", "results", "public.json"),
                                      encoding="utf-8"))["totals"]["files"]
        formatted = "{:,}".format(int(files))
        self.assertIn("<b data-count>%s</b>" % formatted, self.page)
        self.assert_fails(self.page.replace("<b data-count>%s</b>" % formatted,
                                            "<b data-count>12,523</b>", 1), "12,523")

    def test_the_guard_fails_when_the_finding_count_moves(self):
        claim = "%d findings" % self.findings
        self.assertIn(claim, self.page)
        # Every occurrence, so the guard sees the claim gone rather than one of several.
        self.assert_fails(self.page.replace(claim, "%d findings" % (self.findings + 2)),
                          "'%s'" % claim)

    def test_the_guard_fails_when_the_measurement_date_moves(self):
        """The stamp is the run's own date, so a different date is a failure."""
        stamp = re.search(r"measured \d{4}-\d{2}-\d{2}, UTC", self.page).group(0)
        measured = json.load(open(os.path.join(self.root, "bench", "results", "public.json"),
                                  encoding="utf-8"))["measured_at"][:10]
        self.assertIn("measured %s, UTC" % measured, self.page)
        self.assert_fails(self.page.replace(stamp, "measured 2026-12-24, UTC", 1), "measured")

    def test_the_guard_fails_when_a_number_written_as_a_word_moves(self):
        """A number word is the same claim as its digits, so it is guarded the same way."""
        words = {1: "One", 2: "Two", 3: "Three", 4: "Four", 5: "Five", 6: "Six", 7: "Seven",
                 8: "Eight", 9: "Nine", 10: "Ten", 11: "Eleven", 12: "Twelve"}
        claim = "%s findings is a small sample" % words[self.findings]
        self.assertIn(claim, self.page)
        # Every occurrence: the page states this sentence twice now, and replacing one of them
        # leaves the claim present, which the guard is right to accept.
        self.assert_fails(self.page.replace(claim, "Ninety-nine findings is a small sample"),
                          "no committed file produces 99")

    def test_the_guard_fails_when_the_rule_counts_move(self):
        """The counts are imported from the package, so a typed one cannot pass."""
        # Read from the package, so adding a rule does not leave this test asserting an old count.
        from keyhawk.rules import FILE_RULES, RULES
        content = len(RULES)
        claim = "%d content rules" % content
        self.assertIn(claim, self.page)
        self.assert_fails(self.page.replace(claim, "%d content rules" % (content - 9)), claim)
        self.assertTrue(FILE_RULES)

    def test_the_guard_fails_on_a_number_no_committed_file_produces(self):
        self.assert_fails(self.page.replace("the one number", "the one number 412", 1), "412")


    def test_the_guard_fails_when_a_terminal_figure_moves(self):
        """The block is a re-run of the sample tree, so a figure in it is checkable."""
        self.assertIn("0.93  aws-access-key-id", self.page)
        self.assert_fails(self.page.replace("0.93  aws-access-key-id", "0.94  aws-access-key-id", 1),
                          "where the run says")

    def test_the_guard_fails_when_the_summary_line_moves(self):
        # The block moved to #install; the line check_page compares is the run's own summary,
        # so that is the line the mutation has to break.
        self.assertIn("5 findings in 2 files", self.page)
        self.assert_fails(self.page.replace("5 findings in 2 files", "5 findings in 3 files", 1),
                          "5 findings")

    def test_the_guard_fails_when_the_block_is_called_a_real_run(self):
        """It is a synthetic tree built by a script, so the page may not call it real."""
        self.assert_fails(self.page.replace("a run you can repeat", "a real run", 1), "real run")

    def test_the_guard_fails_when_a_terminal_line_is_dropped(self):
        # The rule name appears in prose too, so the mutation names the terminal row it means:
        # a replacement that lands in a paragraph proves nothing about the block.
        self.assert_fails(self.page.replace("MEDIUM    0.54  shipped-env-credential",
                                            "MEDIUM    0.54  shipped-env-rule", 1),
                          "where the run says")

if __name__ == "__main__":
    unittest.main()
