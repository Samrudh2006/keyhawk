"""The docs guard has to fail, or it is a script that prints OK.

check_docs_numbers binds every measurement claim in README.md and
bench/RESULTS.md to a committed result file. These tests call its section
checker directly: a claim the files do not produce must fail, in digits and in
words, and a figure that sits next to a date is still a claim - the section it
is in carries any exemption, not the figure's own date.
"""

import importlib.util
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _guard():
    spec = importlib.util.spec_from_file_location(
        "check_docs_numbers", os.path.join(ROOT, "scripts", "check_docs_numbers.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class DocsNumberTests(unittest.TestCase):
    def setUp(self):
        self.guard = _guard()
        self.accounted = self.guard.accounted_values()
        self.allowed = {k.replace(",", "").rstrip("%") for k in self.guard.check_page.ALLOWED}

    def failures(self, text):
        return self.guard.check_section(text, self.accounted, self.allowed, "README")

    def test_the_real_figures_pass(self):
        self.assertEqual(self.failures("18 findings on 12,590 files, 10 are real"), [])

    def test_a_digit_that_no_file_produces_fails(self):
        self.assertTrue(self.failures("18 findings on 11,438 files"))

    def test_a_number_word_that_no_file_produces_fails(self):
        self.assertTrue(self.failures("Eighteen findings on 11,438 files"))

    def test_a_figure_next_to_a_date_is_still_a_claim(self):
        # This used to pass by naming its run. Every figure in the throughput paragraphs names
        # its run, so that exemption covered exactly the numbers most likely to move.
        self.assertTrue(self.failures("the 2026-12-24 comparison: 1,500 files, 8 findings"))

    def test_a_number_that_is_not_a_claim_is_not_read_as_one(self):
        self.assertEqual(self.failures("a UTF-16 file is text; the timeout is 1440 seconds"), [])


if __name__ == "__main__":
    unittest.main()
