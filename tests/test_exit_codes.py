import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GUARD = os.path.join(ROOT, "scripts", "check_exit_codes.py")


class ExitCodeTests(unittest.TestCase):
    def guard(self, *args):
        return subprocess.run([sys.executable, GUARD] + list(args),
                              capture_output=True, text=True, cwd=ROOT)

    def test_the_cli_exits_as_a_gate_requires(self):
        result = self.guard()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("cases exit as the gate requires", result.stdout)

    def test_the_guard_fails_against_a_cli_that_always_exits_zero(self):
        """The failure that reports success: findings printed, exit code 0, pipeline green."""
        with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False, encoding="utf-8") as handle:
            handle.write("import sys\nsys.exit(0)\n")
            broken = handle.name
        try:
            result = self.guard("--cli", "%s %s" % (sys.executable, broken))
            self.assertNotEqual(result.returncode, 0, "an always-zero CLI passed the guard")
            self.assertIn("expected 1", result.stdout + result.stderr)
        finally:
            os.unlink(broken)


if __name__ == "__main__":
    unittest.main()
