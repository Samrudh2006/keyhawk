"""Verification is opt-in, and the only secret that leaves is the canary."""

import http.server
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# Assembled at runtime on purpose: this repository scans itself with keyhawk in CI,
# and a key-shaped literal in a fixture would turn that scan red for a string that
# was never a credential.
CANARY = "AKIA" + "IOSFODNN7EXAMPLX"
OTHER = "AKIA" + "IOSFODNN7OTHERXX"


class Recorder(http.server.BaseHTTPRequestHandler):
    seen = []
    status = 200

    def do_GET(self):  # noqa: N802 - the base class names it
        Recorder.seen.append(self.headers.get("Authorization", ""))
        self.send_response(Recorder.status)
        self.end_headers()
        self.wfile.write(b"{}")

    def log_message(self, *args):
        pass


class CanaryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = http.server.HTTPServer(("127.0.0.1", 0), Recorder)
        cls.url = "http://127.0.0.1:%d/canary" % cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        Recorder.seen = []
        Recorder.status = 200
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = os.path.join(self.tmp.name, "leak.py")
        with open(self.repo, "w", encoding="utf-8") as fh:
            fh.write('aws_access_key_id = "%s"\n' % CANARY)
        self.canary = os.path.join(self.tmp.name, "canary.txt")
        with open(self.canary, "w", encoding="utf-8") as fh:
            fh.write(CANARY + "\n")

    def tearDown(self):
        self.tmp.cleanup()

    def scan(self, *extra):
        result = subprocess.run(
            [sys.executable, "-m", "keyhawk", "scan", self.repo, "-f", "json",
             "--fail-on", "never"] + list(extra),
            capture_output=True, text=True, cwd=ROOT,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_nothing_is_sent_without_asking(self):
        body = self.scan()
        self.assertEqual(body["findings"][0]["verification"]["state"], "unverified")
        self.assertIn("nothing was sent", body["findings"][0]["verification"]["reason"])
        self.assertEqual(Recorder.seen, [])

    def test_the_canary_is_verified_and_it_is_the_only_request(self):
        body = self.scan("--verify-canary", self.url, "--canary-file", self.canary)
        verification = body["findings"][0]["verification"]
        self.assertEqual(verification["state"], "live")
        self.assertEqual(verification["status"], 200)
        self.assertEqual(len(Recorder.seen), 1)
        self.assertIn(CANARY, Recorder.seen[0])

    def test_a_discovered_secret_is_never_sent_even_when_verification_is_on(self):
        with open(self.repo, "w", encoding="utf-8") as fh:
            fh.write('aws_access_key_id = "%s"\n' % OTHER)
        body = self.scan("--verify-canary", self.url, "--canary-file", self.canary)
        verification = body["findings"][0]["verification"]
        self.assertEqual(verification["state"], "unverified")
        self.assertIn("never sent", verification["reason"])
        self.assertEqual(Recorder.seen, [])

    def test_a_rejected_canary_reads_as_dead(self):
        Recorder.status = 401
        body = self.scan("--verify-canary", self.url, "--canary-file", self.canary)
        self.assertEqual(body["findings"][0]["verification"]["state"], "dead")

    def test_an_unreachable_endpoint_is_unknown_not_live(self):
        body = self.scan("--verify-canary", "http://127.0.0.1:9/canary", "--canary-file", self.canary)
        self.assertEqual(body["findings"][0]["verification"]["state"], "unknown")


if __name__ == "__main__":
    unittest.main()
