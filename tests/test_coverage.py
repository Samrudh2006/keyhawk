import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from keyhawk.engine import Coverage, decode_text, scan_tree
from keyhawk.report import to_json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from temp_root import mkcase  # noqa: E402

SECRET = "ghp_" + "8fJ2kLm9QrS4tUvW6xYz1AbC3dE5fG7hI9jK"


class CoverageTests(unittest.TestCase):
    """A report has to say what it could not read.

    "No findings" over a tree the scanner never opened is the failure this guards
    against, and the way it happens in practice is a UTF-16 file (text, with NUL
    bytes) being mistaken for a binary one.
    """

    def setUp(self):
        self.dir = mkcase()
        with open(os.path.join(self.dir, "app.py"), "w", encoding="utf-8") as fh:
            fh.write("print('hello')\n")
        with open(os.path.join(self.dir, "leak.py"), "w", encoding="utf-8") as fh:
            fh.write('TOKEN = "' + SECRET + '"\n')
        with open(os.path.join(self.dir, "image.png"), "wb") as fh:
            fh.write(b"\x89PNG\r\n\x1a\n" + b"\x00" * 32)
        # Text extension, binary content: only the NUL check can catch this one.
        with open(os.path.join(self.dir, "notes.txt"), "wb") as fh:
            fh.write(b"text\x00with\x00nuls")
        with open(os.path.join(self.dir, "big.txt"), "w", encoding="utf-8") as fh:
            fh.write("x" * 5000)
        # A Windows config file: real text, and full of NUL bytes once encoded.
        with open(os.path.join(self.dir, "windows.env"), "w", encoding="utf-16") as fh:
            fh.write("AWS_SECRET_ACCESS_KEY=" + "wJalrXUtnFEMI/K7MDENG/bPxRfiCY9Q4aTz8kLm\n")

    def test_utf16_is_text_not_binary(self):
        text, encoding = decode_text(open(os.path.join(self.dir, "windows.env"), "rb").read())
        self.assertEqual(encoding, "utf-16")
        self.assertIn("AWS_SECRET_ACCESS_KEY", text)

    def test_a_secret_in_a_utf16_file_is_found(self):
        findings, coverage = scan_tree(self.dir)
        self.assertEqual(coverage["encodings"].get("utf-16"), 1)
        self.assertTrue(any(f.path == "windows.env" for f in findings))

    def test_every_file_is_either_read_or_skipped_with_a_reason(self):
        _findings, coverage = scan_tree(self.dir)
        self.assertEqual(coverage["files"], 6)
        self.assertEqual(coverage["read"] + sum(coverage["skipped"].values()), coverage["files"])
        self.assertEqual(coverage["skipped"].get("binary extension"), 1)
        self.assertEqual(coverage["skipped"].get("binary content"), 1)

    def test_the_size_cap_is_counted(self):
        _findings, coverage = scan_tree(self.dir, max_bytes=1000)
        self.assertGreaterEqual(coverage["skipped"].get("over the size cap", 0), 1)

    def test_the_line_says_what_happened(self):
        _findings, coverage = scan_tree(self.dir)
        line = coverage.line()
        self.assertIn("6 files considered", line)
        self.assertIn("skipped (", line)
        self.assertIn("bytes inspected", line)

    def test_json_carries_the_coverage(self):
        findings, coverage = scan_tree(self.dir)
        payload = json.loads(to_json(findings, False, coverage))
        self.assertIn("coverage", payload)
        self.assertEqual(payload["coverage"]["files"], 6)
        self.assertEqual(payload["coverage"]["read"], coverage["read"])

    def test_an_empty_tree_is_zero_and_says_so(self):
        empty = mkcase()
        _findings, coverage = scan_tree(empty)
        self.assertEqual(coverage["files"], 0)
        self.assertEqual(coverage.line(), "0 files considered.")


if __name__ == "__main__":
    unittest.main()
