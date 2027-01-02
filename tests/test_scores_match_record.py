"""The Lighthouse table has to be the run it names, column by column.

check_docs_numbers can tell that a figure on the page comes from some committed file; it cannot
tell which column a figure belongs to, which is why swapping accessibility's 91 for performance's
100 left it green. This is the assertion that can: the dated row in docs/SCORES.md is compared with
the record of that run, position by position.
"""

from __future__ import annotations

import json
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCORES = os.path.join(ROOT, "docs", "SCORES.md")
RECORD = os.path.join(ROOT, "bench", "results", "lighthouse-2027-01-02.json")
CONSOLE_RECORD = os.path.join(ROOT, "bench", "results", "lighthouse-2027-01-02-console.json")


class ScoresMatchRecordTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = open(SCORES, encoding="utf-8").read()
        cls.record = json.load(open(RECORD, encoding="utf-8"))

    def row(self):
        match = re.search(r"^\| ([^|]*Lighthouse 13\.9\.1[^|]*) \|([^\n]*)\|\s*$", self.text, re.M)
        self.assertIsNotNone(match, "docs/SCORES.md has no row for the Lighthouse 13.9.1 run")
        cells = [cell.strip() for cell in match.group(2).split("|")]
        return cells

    def test_the_row_is_the_record(self):
        cells = self.row()
        stated = self.record["stated"]
        self.assertEqual(cells[0], str(stated["performance"]))
        self.assertEqual(cells[1], str(stated["accessibility"]))
        self.assertEqual(cells[2], str(stated["best_practices"]))
        self.assertEqual(cells[3], str(stated["seo"]))
        self.assertEqual(float(cells[4]), stated["cls"])

    def test_the_metrics_sentence_is_the_record(self):
        stated = self.record["stated"]
        self.assertIn("Largest Contentful Paint %ss" % stated["lcp_seconds"], self.text)
        self.assertIn("Total Blocking Time %dms" % stated["tbt_ms"], self.text)
        self.assertIn("Cumulative Layout Shift %s" % stated["cls"], self.text)

    def test_the_console_row_is_its_record(self):
        # The docs guard does not see the figures in this file's tables - a planted 70 for the
        # console's 69 stayed green - so the table is asserted here, cell by cell.
        match = re.search(r"^\| console, 2027-01-02 \|([^\n]*)\|\s*$", self.text, re.M)
        self.assertIsNotNone(match, "docs/SCORES.md has no row for the console page")
        cells = [cell.strip() for cell in match.group(1).split("|")]
        record = json.load(open(CONSOLE_RECORD, encoding="utf-8"))
        stated = record["stated"]
        self.assertEqual(cells[0], str(stated["performance"]))
        self.assertEqual(cells[1], str(stated["accessibility"]))
        self.assertEqual(cells[2], str(stated["best_practices"]))
        self.assertEqual(cells[3], str(stated["seo"]))
        self.assertEqual(float(cells[4]), record["metrics"]["cumulative_layout_shift"])
        self.assertIn("Total Blocking Time {:,}ms".format(stated["tbt_ms"]), self.text)
        self.assertIn("Largest Contentful Paint %ss" % stated["lcp_seconds"], self.text)
        self.assertIn("%d" % stated["accessibility_before"], self.text,
                      "the console's accessibility before the heading fix is not stated")

    def test_the_failing_audits_are_named_with_their_counts(self):
        for audit in self.record["failed_audits"]:
            if audit["instances"]:
                self.assertIn("%d instance" % audit["instances"], self.text,
                              "%s failed %d times and the doc does not say so"
                              % (audit["id"], audit["instances"]))


if __name__ == "__main__":
    unittest.main()
