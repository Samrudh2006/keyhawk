"""The literal gate skips a rule without changing what a scan reports.

A rule is skipped before its pattern is called when a literal every match of it must
contain is absent from the line. The saving is only honest if the literal really is
required, so these tests fix both halves: which literals the extractor may take, and that
switching the gate off changes no finding.
"""

import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from keyhawk import engine


class TestRequiredLiteral(unittest.TestCase):
    def test_a_literal_inside_a_group_is_required(self):
        self.assertEqual(
            engine._required_literal(re.compile(r"(?i)authorization\s*:\s*bearer")),
            "authorization")

    def test_a_literal_inside_an_alternation_is_not_required(self):
        self.assertEqual(engine._required_literal(re.compile(r"(?i)api_(alpha|beta)_key")),
                         "api_")

    def test_an_optional_group_supplies_nothing(self):
        self.assertEqual(engine._required_literal(re.compile(r"(?i)abcd(?:efgh)?")), "abcd")

    def test_a_repeat_that_runs_at_least_once_still_supplies_its_literal(self):
        self.assertEqual(engine._required_literal(re.compile(r"(?i)x(?:yzw)+")), "yzw")


class TestTheGateChangesNoFinding(unittest.TestCase):
    def _gated(self, line):
        return [f.rule_id for f in engine.scan_line(line, "app.py", 1)]

    def _ungated(self, line):
        saved = engine._RULE_LITERAL
        engine._RULE_LITERAL = [None] * len(engine.RULES)
        try:
            return [f.rule_id for f in engine.scan_line(line, "app.py", 1)]
        finally:
            engine._RULE_LITERAL = saved

    def test_a_real_credential_is_reported_the_same_way_with_the_gate_off(self):
        line = 'token = "ghp_' + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8" + '"'
        self.assertIn("github-pat-classic", self._ungated(line))
        self.assertEqual(self._gated(line), self._ungated(line))

    def test_a_line_no_rule_matches_is_quiet_both_ways(self):
        line = "the quick brown fox jumps over the lazy dog and keeps running"
        self.assertEqual(self._gated(line), self._ungated(line))

    def test_every_gated_literal_is_long_enough_to_be_worth_the_test(self):
        for index, rule in enumerate(engine.RULES):
            gate = engine._RULE_LITERAL[index]
            if gate is None:
                continue
            literal, ignore_case = gate
            self.assertGreaterEqual(len(literal), engine._LITERAL_GATE_MIN, rule.id)
            self.assertTrue(literal.isascii(), rule.id)
            if ignore_case:
                self.assertEqual(literal, literal.lower(), rule.id)


if __name__ == "__main__":
    unittest.main()
