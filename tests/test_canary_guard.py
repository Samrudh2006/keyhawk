import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GUARD = os.path.join(ROOT, "scripts", "check_canary.py")


class CanaryTests(unittest.TestCase):
    def guard(self, *args):
        return subprocess.run([sys.executable, GUARD] + list(args),
                              capture_output=True, text=True, cwd=ROOT)

    def test_every_mechanism_still_detects_its_value(self):
        result = self.guard()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("mechanisms still detect their value", result.stdout)
        for rule_id in ("credential-named-key", "bearer-token", "query-string-credential",
                        "env-credential-assignment", "generic-jwt"):
            self.assertIn(rule_id, result.stdout)

    def test_the_guard_fails_when_the_value_is_not_there(self):
        """A canary nobody has seen fail is a number, not a guard."""
        with tempfile.TemporaryDirectory(prefix="keyhawk-canary-") as tmp:
            names = ("plain.py", "escaped.json", "query.txt", "shipped.env", "token.jwt")
            for name in names:
                body = '{"a": 1}\n' if name.endswith(".json") else "VALUE = 1\n"
                with open(os.path.join(tmp, name), "w", encoding="utf-8") as handle:
                    handle.write(body)
            result = self.guard("--canary-dir", tmp)
        self.assertNotEqual(result.returncode, 0, "a clean directory passed the canary guard")
        self.assertIn("did not report", result.stdout + result.stderr)
        self.assertIn("This guard cannot tell which", result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
