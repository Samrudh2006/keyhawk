"""A remembered line must answer the way the line would have answered.

The cache only stores a line that reported nothing, and only under a key that carries
everything the verdict reads: the path class, the flags, and whether a suppression ledger
was passed. These tests fix each of those in place.
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from keyhawk import engine

GITHUB = 'token = "ghp_' + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8" + '"'
CLEAN = "the quick brown fox jumps over the lazy dog and keeps on running"


class TestTheLineCache(unittest.TestCase):
    def setUp(self):
        engine._LINE_CACHE.clear()

    def test_a_line_answers_the_same_cold_and_warm(self):
        first = engine.scan_text(GITHUB, "app.py")
        second = engine.scan_text(GITHUB, "app.py")
        self.assertEqual([f.rule_id for f in first], [f.rule_id for f in second])
        self.assertTrue(first)

    def test_a_reported_line_is_not_remembered(self):
        engine.scan_text(GITHUB, "app.py")
        self.assertEqual(len(engine._LINE_CACHE), 0)

    def test_a_quiet_line_is_remembered_once(self):
        engine.scan_text(CLEAN + "\n" + CLEAN + "\n", "app.py")
        self.assertEqual(len(engine._LINE_CACHE), 1)

    def test_the_same_line_in_a_documentation_path_is_not_shared(self):
        self.assertNotEqual(engine._path_class("docs/guide.md"),
                            engine._path_class("app/settings.py"))

    def test_a_published_example_is_still_set_aside_after_the_line_was_scanned_quietly(self):
        pair = ("token = " + "xoxb-" + "123456789012-123456789012-abcdefghijklmnopqrstuvwx")
        engine.scan_text(pair, "app.py")
        ledger = {}
        engine.scan_text(pair, "app.py", suppressed=ledger)
        self.assertEqual(len(ledger), 1)


if __name__ == "__main__":
    unittest.main()
