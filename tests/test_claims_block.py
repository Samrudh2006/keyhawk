"""A generated claim must not be able to render with a placeholder still in it.

The fault this file exists for is one level below a wrong number: a sentence built from a
template whose substitution silently did not happen. It reads as prose, no number check can see
it, and it would ship. So `fill()` refuses to return a string with braces in it, and these tests
hold that refusal in place - first by proving the refusal, then by proving the page is the
render.
"""

from __future__ import annotations

import importlib.util
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGE = os.path.join(ROOT, "docs", "index.html")


def module(name: str, path: str):
    spec = importlib.util.spec_from_file_location(name, path)
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


class ClaimsBlockTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.claims = module("render_claims", os.path.join(ROOT, "scripts", "render_claims.py"))
        cls.page = open(PAGE, encoding="utf-8").read()
        cls.values = cls.claims.values()
        cls.block = cls.claims.block(cls.values)

    def test_a_missing_substitution_is_refused(self):
        with self.assertRaises(KeyError) as raised:
            self.claims.fill("{findings} findings on {files} files", {"findings": 6})
        self.assertIn("files", str(raised.exception))

    def test_an_empty_value_is_still_a_substitution(self):
        # The failure that matters is a sentence that renders but says nothing where a number
        # belongs. An empty string is a rendered placeholder, so fill() cannot catch it; this
        # asserts the boundary so nobody later mistakes fill() for a completeness check.
        self.assertEqual(self.claims.fill("n is {findings}", {"findings": ""}), "N is ")

    def test_every_placeholder_in_every_row_has_a_value(self):
        for title, _c, _w, sentence, _p, _u in self.claims.ROWS:
            named = set(re.findall(r"\{(\w+)\}", sentence))
            missing = named - set(self.values)
            self.assertFalse(missing, "%s states {%s} with no value behind it"
                             % (title, "}, {".join(sorted(missing))))
            self.claims.fill(sentence, self.values)  # raises rather than leaving braces

    def test_the_page_is_the_render(self):
        start = self.page.find(self.claims.BEGIN)
        end = self.page.find(self.claims.END)
        self.assertGreaterEqual(start, 0, "the page has no claim-block markers")
        self.assertEqual(self.page[start:end + len(self.claims.END)], self.block,
                         "the claim block is not what the committed runs render")

    def test_the_corrected_rows_state_the_corrected_numbers(self):
        rows = re.findall(r'<td class="why">(.*?)</td>', self.block, re.S)
        recall, sample = rows[1], rows[5]
        self.assertIn("the same %d real credential files" % self.values["real_files"], recall)
        self.assertIn("%d keyhawk findings" % self.values["kh_findings"], recall)
        self.assertIn("a tie", recall)
        self.assertNotIn("9 of 9 known-real files, against 5 of 9", recall.split("<b>Correction:</b>")[0],
                         "the retracted claim is stated as current again")
        self.assertIn(self.claims.WORDS[self.values["ten_judgements"]].capitalize(), sample)
        self.assertIn(self.claims.WORDS[self.values["six_judgements"]], sample)
        self.assertNotIn("Thirteen", self.block)

    def test_the_proof_files_exist(self):
        for title, _c, _w, _s, proof, _u in self.claims.ROWS:
            self.assertTrue(os.path.exists(os.path.join(ROOT, proof)),
                            "%s cites %s, which is not in the tree" % (title, proof))


if __name__ == "__main__":
    unittest.main()
