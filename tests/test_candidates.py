"""The candidate index still names exactly the rules the line can match.

Rules are indexed by the first character their match can start with, and a line's
candidates are now the union of the masks its distinct characters name. An index that is
wrong does not fail loudly: it silently stops asking rules about lines they would have
matched, and a scan that finds less looks exactly like a scan that had less to find. So
the bitmask answer is compared with the bucket answer it replaced, line by line.
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from keyhawk import engine

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def reference(line):
    """The bucket walk this file replaces, kept as the answer to compare against."""
    if not engine._BY_FIRST:
        return list(range(len(engine.RULES)))
    indexes = list(engine._ALWAYS)
    seen = set(indexes)
    for char in line:
        bucket = engine._BY_FIRST.get(char)
        if bucket is None:
            continue
        for index in bucket:
            if index not in seen:
                seen.add(index)
                indexes.append(index)
    indexes.sort()
    return indexes


class TestCandidateIndex(unittest.TestCase):
    def test_every_rule_the_bucket_walk_names_is_still_named(self):
        lines = ["", "x", "AWS_SECRET_ACCESS_KEY=abc", '{"apiKey": "value"}',
                 "authorization: bearer abcdef", "ghp_" + "A" * 36,
                 "nothing to see here", "Ünïcödé line with no ascii at all"]
        path = os.path.join(ROOT, "tests", "test_keyhawk.py")
        with open(path, encoding="utf-8") as fh:
            lines.extend(fh.read().splitlines()[:400])
        for line in lines:
            self.assertEqual(engine._candidates(line), reference(line), line[:60])

    def test_the_answer_is_in_rule_order_and_names_no_rule_twice(self):
        candidates = engine._candidates("AWS_SECRET_ACCESS_KEY=abc ghp_" + "A" * 36)
        self.assertEqual(candidates, sorted(candidates))
        self.assertEqual(len(candidates), len(set(candidates)))

    def test_a_rule_that_cannot_be_read_is_always_a_candidate(self):
        for index in engine._ALWAYS:
            self.assertIn(index, engine._candidates("plain words with no rule in them"))


if __name__ == "__main__":
    unittest.main()
