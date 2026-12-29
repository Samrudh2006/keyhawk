import os
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GUARD = os.path.join(ROOT, "scripts", "check_mechanisms.py")
PAGE = os.path.join(ROOT, "docs", "index.html")


class MechanismTests(unittest.TestCase):
    def guard(self, *args):
        return subprocess.run([sys.executable, GUARD] + list(args),
                              capture_output=True, text=True, cwd=ROOT)

    def test_every_mechanism_is_demonstrated(self):
        result = self.guard()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("each demonstrated by a canary or a proof", result.stdout)

    def test_a_mechanism_with_no_demonstration_fails(self):
        """The entropy pass sat on the page for months with nothing behind it."""
        page = open(PAGE, encoding="utf-8").read()
        broken = page.replace("<h3>History walk</h3>", "<h3>Neural pass</h3>", 1)
        self.assertNotEqual(broken, page)
        with tempfile.NamedTemporaryFile("w", suffix=".html", delete=False, encoding="utf-8") as handle:
            handle.write(broken)
            path = handle.name
        try:
            result = self.guard("--page", path)
        finally:
            os.unlink(path)
        self.assertNotEqual(result.returncode, 0, "an undemonstrated mechanism passed")
        self.assertIn("Neural pass", result.stdout + result.stderr)
        self.assertIn("no demonstration", result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
