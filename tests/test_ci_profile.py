"""The ci profile refuses what it cannot account for, proved on each refusal.

A profile is the only thing standing between "CI runs the guards" and "CI runs the guards somebody
remembered to name". It is read from scripts/check_all.json at run time, so the four ways it can go
wrong are the four things this file tests: a profile nobody declared, an exclusion naming a guard
that does not exist, an exclusion with no reason, and an exclusion whose route is not one of the
three a guard can run by. Each of those has to be a red build rather than a quiet skip, because an
exclusion that cannot be read is a guard that stopped running without anyone being told.
"""

import json
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import check_all  # noqa: E402  - the runner is the thing under test


def a_guard(name="scripts/check_probe.py"):
    path = os.path.join(ROOT, name)
    return [(path, [])]


class TestProfileRefusals(unittest.TestCase):
    def setUp(self):
        self.real = check_all.CONFIG
        handle = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False)
        json.dump({"guard_floor": 1, "profiles": {}}, handle)
        handle.close()
        self.addCleanup(os.remove, handle.name)
        self.addCleanup(setattr, check_all, "CONFIG", self.real)
        check_all.CONFIG = handle.name

    def write(self, profiles):
        with open(check_all.CONFIG, "w", encoding="utf-8") as handle:
            json.dump({"guard_floor": 1, "profiles": profiles}, handle)

    def test_an_undeclared_profile_is_refused(self):
        self.write({"ci": {"exclude": {}}})
        with self.assertRaises(check_all.ProfileError) as caught:
            check_all.resolve_profile("nightly", a_guard())
        self.assertIn("no profile named", str(caught.exception))

    def test_an_exclusion_naming_no_guard_is_refused(self):
        self.write({"ci": {"exclude": {"scripts/check_gone.py": {
            "reason": "a reason long enough to read", "route": "nightly .github/workflows/live.yml"}}}})
        with self.assertRaises(check_all.ProfileError) as caught:
            check_all.resolve_profile("ci", a_guard())
        self.assertIn("not a guard this repository has", str(caught.exception))

    def test_an_exclusion_with_no_reason_is_refused(self):
        self.write({"ci": {"exclude": {"scripts/check_probe.py": {
            "reason": "", "route": "nightly .github/workflows/live.yml"}}}})
        with self.assertRaises(check_all.ProfileError) as caught:
            check_all.resolve_profile("ci", a_guard())
        self.assertIn("no reason", str(caught.exception))

    def test_an_exclusion_with_no_route_is_refused(self):
        self.write({"ci": {"exclude": {"scripts/check_probe.py": {
            "reason": "a reason long enough to read", "route": ""}}}})
        with self.assertRaises(check_all.ProfileError) as caught:
            check_all.resolve_profile("ci", a_guard())
        self.assertIn("names none of", str(caught.exception))

    def test_a_route_that_is_not_one_of_the_three_is_refused(self):
        self.write({"ci": {"exclude": {"scripts/check_probe.py": {
            "reason": "a reason long enough to read", "route": "sometimes, when someone looks"}}}})
        with self.assertRaises(check_all.ProfileError) as caught:
            check_all.resolve_profile("ci", a_guard())
        self.assertIn("names none of", str(caught.exception))

    def test_a_complete_exclusion_keeps_every_other_guard(self):
        self.write({"ci": {"exclude": {"scripts/check_probe.py": {
            "reason": "it reads the deployed page, which a push has not deployed yet",
            "route": "nightly .github/workflows/live.yml"}}}})
        selected, exclusions = check_all.resolve_profile(
            "ci", a_guard() + a_guard("scripts/check_other.py"))
        names = [os.path.basename(path) for path, _ in selected]
        self.assertEqual(names, ["check_other.py"])
        self.assertEqual(list(exclusions), ["scripts/check_probe.py"])
        # The floor falls by exactly the guard that was named, and never to zero: a profile that
        # excluded everything would otherwise pass by running nothing at all.
        self.assertEqual(check_all._profile_floor("ci", exclusions), 1)


if __name__ == "__main__":
    unittest.main()
