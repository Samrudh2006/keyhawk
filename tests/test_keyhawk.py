import json
import os
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from keyhawk.engine import scan_text, scan_file_rules
from keyhawk.entropy import redact, shannon_entropy
from keyhawk.report import to_sarif, to_json

# Fixtures are assembled at run time so this file does not itself carry a
# credential-shaped literal, which would trip GitHub push protection and any
# secret scanner reading the repository.
GHP = "ghp_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8"
AWS_ID = "AKIA" + "QYLPMN5HHHFPZAM2"
STRIPE = "sk_live_" + "4eC39HqLyjWDarjtT1zdp7dcZZ"
OPENAI = "sk-proj-" + "AbCdEfGhIjKlMnOpQrStUvWxYz0123456789"
DB_URL = "postgres://admin:" + "Sup3rS3cretPw" + "@db.internal:5432/app"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def ids(text, **kw):
    return {f.rule_id for f in scan_text(text, **kw)}


class TestDetection(unittest.TestCase):
    def test_github_pat(self):
        self.assertIn("github-pat-classic", ids('token = "' + GHP + '"'))

    def test_aws_key_id(self):
        self.assertIn("aws-access-key-id", ids("AWS_ACCESS_KEY_ID=" + AWS_ID))

    def test_stripe_live(self):
        self.assertIn("stripe-secret-key", ids('stripe.api_key = "' + STRIPE + '"'))

    def test_openai_project_key(self):
        self.assertIn("openai-key-project", ids("OPENAI_API_KEY=" + OPENAI))

    def test_private_key_block(self):
        self.assertIn("private-key-block", ids("-----BEGIN " + "RSA PRIVATE KEY-----"))

    def test_database_url(self):
        self.assertIn("database-url", ids('DATABASE_URL = "' + DB_URL + '"'))

    def test_clean_code_is_quiet(self):
        text = '''
        def add(a, b):
            return a + b

        API_URL = "https://api.example.com/v1/users"
        '''
        self.assertEqual(ids(text), set())


class TestFalsePositiveControl(unittest.TestCase):
    def test_documented_aws_example_is_suppressed(self):
        self.assertEqual(ids("key = AKIAIOSFODNN7EXAMPLE"), set())

    def test_placeholder_password_is_suppressed(self):
        self.assertEqual(ids('password = "changeme"'), set())
        self.assertEqual(ids('api_key = "YOUR_API_KEY_HERE"'), set())
        self.assertEqual(ids('token = "<your-token>"'), set())

    def test_expression_is_not_a_literal(self):
        self.assertEqual(ids('SECRET_KEY = os.environ.get("SECRET_KEY")'), set())

    def test_documentation_example_is_quieter(self):
        hits = scan_text('SECRET_KEY = "5f352379324c22463451387a0aec5d2f"', path="docs/config.rst")
        self.assertTrue(all(f.confidence < 0.4 for f in hits))

    def test_inline_allow_marker(self):
        self.assertEqual(ids('token = "' + GHP + '"  # keyhawk:allow'), set())


class TestReporting(unittest.TestCase):
    def test_redaction(self):
        self.assertNotIn("A1b2C3d4E5f6G7h8", redact(GHP))

    def test_entropy(self):
        self.assertLess(shannon_entropy("password"), 3.0)
        self.assertGreater(shannon_entropy("kR8vQ2mX7pL4nT9zB6wJ3sY1"), 3.5)

    def test_sarif_is_valid_json_with_results(self):
        findings = scan_text('token = "' + GHP + '"')
        sarif = json.loads(to_sarif(findings))
        self.assertEqual(sarif["version"], "2.1.0")
        self.assertEqual(len(sarif["runs"][0]["results"]), 1)
        region = sarif["runs"][0]["results"][0]["locations"][0]["physicalLocation"]["region"]
        self.assertEqual(region["startLine"], 1)

    def test_json_has_no_full_secret(self):
        payload = to_json(scan_text('token = "' + GHP + '"'))
        self.assertNotIn("A1b2C3d4E5f6G7h8I9j0", payload)

    def test_file_rules(self):
        self.assertTrue(scan_file_rules("config/.env"))
        self.assertTrue(scan_file_rules("keys/id_rsa"))
        self.assertFalse([f for f in scan_file_rules("src/app.py") if f.confidence >= 0.4])


class TestCli(unittest.TestCase):
    def test_scan_directory_exit_codes(self):
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, "app.py"), "w") as fh:
                fh.write('TOKEN = "' + GHP + '"\n')
            proc = subprocess.run([sys.executable, "-m", "keyhawk", "scan", tmp, "--quiet"],
                                  cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(proc.returncode, 1, proc.stderr)
            clean = subprocess.run([sys.executable, "-m", "keyhawk", "scan", tmp,
                                    "--fail-on", "never", "--quiet"],
                                   cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(clean.returncode, 0, clean.stderr)

    def test_stdin_paste(self):
        proc = subprocess.run([sys.executable, "-m", "keyhawk", "scan", "-", "-f", "json"],
                              cwd=ROOT, input='key = "' + GHP + '"\n',
                              capture_output=True, text=True)
        self.assertEqual(json.loads(proc.stdout)["summary"]["findings"], 1)


if __name__ == "__main__":
    unittest.main()
