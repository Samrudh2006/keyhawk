import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GUARD = os.path.join(ROOT, "scripts", "check_self_scan.py")
PLANTED_NAME = "planted.py"
# Assembled from parts so the checkout carries no credential-shaped literal of its own, and so
# this test file does not become the finding it is proving the guard would catch.
VALUE = "ghp_" + "R7kQ2mX9pL4nT8zB6wJ3sY1vC5dF0gH2jK4mN"


class SelfScanTests(unittest.TestCase):
    def guard(self, *args):
        return subprocess.run([sys.executable, GUARD] + list(args), capture_output=True, text=True)

    def test_the_scanner_reports_nothing_on_its_own_tree(self):
        result = self.guard()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("reports nothing on its own tree", result.stdout)

    def test_the_guard_fails_on_a_planted_credential(self):
        """Proved in a temporary tree: planting one here would race the guard in check_all."""
        with tempfile.TemporaryDirectory(prefix="keyhawk-plant-") as tmp:
            with open(os.path.join(tmp, PLANTED_NAME), "w", encoding="utf-8") as handle:
                handle.write("TOKEN = %r\n" % VALUE)
            result = self.guard("--root", tmp)
        self.assertNotEqual(result.returncode, 0, "a planted credential passed the self-scan")
        self.assertIn(PLANTED_NAME, result.stdout + result.stderr)

    def test_the_real_tree_is_clean(self):
        self.assertEqual(self.guard().returncode, 0)


if __name__ == "__main__":
    unittest.main()
