"""The measured claims have to agree with each other, not only with their own guard.

Tonight the same mistake happened three times in three files: a judgement that was retired
stayed in the labels, a table that was hand-written drifted from the run, and a rule that could
not be named made a per-rule promise unkeepable. Each now has its own guard. This file is the
cross-check those guards cannot do alone: the page's rule table, the page's findings table, the
per-entry recall table and bench/labels.json are all claims about the same committed run, so a
test reads them all and requires them to agree.
"""

from __future__ import annotations

import importlib.util
import json
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGE = os.path.join(ROOT, "docs", "index.html")
RESULTS = os.path.join(ROOT, "bench", "results", "public.json")
LABELS = os.path.join(ROOT, "bench", "labels.json")
SECRET = os.path.join(ROOT, "bench", "results", "secret-corpus.json")
DOC = os.path.join(ROOT, "bench", "RESULTS.md")


def module(name: str, path: str):
    spec = importlib.util.spec_from_file_location(name, path)
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


class MeasuredClaimsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.page = open(PAGE, encoding="utf-8").read()
        cls.data = json.load(open(RESULTS, encoding="utf-8"))
        cls.labels = json.load(open(LABELS, encoding="utf-8"))
        cls.secret = json.load(open(SECRET, encoding="utf-8"))
        cls.doc = open(DOC, encoding="utf-8").read()
        cls.rule_table = module("render_rule_table",
                                os.path.join(ROOT, "scripts", "render_rule_table.py"))

    def findings(self):
        return [f for repo in self.data["repos"] for f in repo["findings"]]

    def test_the_page_rule_table_is_the_run(self):
        want = self.rule_table.table(self.data).strip()
        have = self.page.split("<!-- rule-table:begin -->", 1)[1].split("<!-- rule-table:end -->", 1)[0].strip()
        self.assertEqual(have, want, "the page's per-rule table is not the committed run")

    def test_every_rule_row_adds_up_to_the_findings(self):
        rows = re.findall(r'<tr><td class="fp">([\w-]+)</td><td class="ln">(\d+)</td><td class="ln">(\d+)</td>'
                          r'<td class="ln">(\d+)</td><td class="ln">(\d+)</td></tr>',
                          self.page.split("<!-- rule-table:begin -->", 1)[1])
        self.assertTrue(rows, "the page has no per-rule rows")
        for rule, findings, real, not_secret, false_positive in rows:
            self.assertEqual(int(findings), int(real) + int(not_secret) + int(false_positive),
                             "the row for %s does not add up" % rule)
        self.assertEqual(sum(int(r[1]) for r in rows), len(self.findings()),
                         "the per-rule rows do not add up to the run's findings")

    def test_the_rule_table_and_the_labels_agree(self):
        tallies: dict = {}
        for repo in self.data["repos"]:
            for finding in repo["findings"]:
                label = self.labels["labels"].get("%s/%s" % (repo["repo"].replace("/", "__"), finding["path"]))
                self.assertIsNotNone(label, "%s has no judgement" % finding["path"])
                key = finding["rule"]
                tallies.setdefault(key, {"known-real": 0, "not-a-secret": 0, "false-positive": 0})
                tallies[key][label["label"]] += 1
        rows = re.findall(r'<tr><td class="fp">([\w-]+)</td><td class="ln">\d+</td><td class="ln">(\d+)</td>'
                          r'<td class="ln">(\d+)</td><td class="ln">(\d+)</td></tr>',
                          self.page.split("<!-- rule-table:begin -->", 1)[1])
        self.assertEqual({r[0] for r in rows}, set(tallies), "the rules on the page are not the rules that fired")
        for rule, real, not_secret, false_positive in rows:
            self.assertEqual((int(real), int(not_secret), int(false_positive)),
                             (tallies[rule]["known-real"], tallies[rule]["not-a-secret"],
                              tallies[rule]["false-positive"]),
                             "the row for %s disagrees with the judgements" % rule)

    def test_every_hit_entry_names_a_rule_that_exists_and_is_on_the_page(self):
        from keyhawk.rules import BY_ID

        hits = [e for e in self.secret["entries"] if e.get("hit")]
        self.assertEqual(len(hits), self.secret["totals"]["hit"])
        for entry in hits:
            rule = entry.get("hit_rule")
            self.assertIn(rule, BY_ID, "%s records a rule that does not exist: %r" % (entry["repo"], rule))
            self.assertIn(rule, self.page, "the page does not name %s, which found %s" % (rule, entry["repo"]))
            self.assertIn(entry["commit"][:9], self.doc,
                          "the per-entry table does not carry the commit the entry was measured at")

    def test_the_recall_figures_are_the_corpus_ones(self):
        totals = self.secret["totals"]
        self.assertEqual(totals["hit"] + totals["missed"], totals["entries"])
        self.assertIn("finds %d of the %d entries" % (totals["hit"], totals["entries"]), self.page)


if __name__ == "__main__":
    unittest.main()
