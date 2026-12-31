"""The build stamp hashes content, not the bytes a particular checkout happens to write.

GitHub Pages serves LF. A checkout with core.autocrlf writes CRLF for the same blob, so a stamp
computed over raw bytes is right on Linux and macOS and wrong on Windows - the leg nobody runs
locally. These three cases pin the shape: the same content in the other line ending is the same
stamp, a real change is still a change, and a binary is never normalised.
"""

import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import build_stamp  # noqa: E402  - the digest is the thing under test


def a_file(name, data):
    handle = tempfile.NamedTemporaryFile("wb", suffix=name, delete=False)
    handle.write(data)
    handle.close()
    return handle.name


class TestStampLineEndings(unittest.TestCase):
    def test_crlf_and_lf_are_the_same_content(self):
        lf = a_file(".css", b"body {\n  color: red;\n}\n")
        crlf = a_file(".css", b"body {\r\n  color: red;\r\n}\r\n")
        self.addCleanup(os.remove, lf)
        self.addCleanup(os.remove, crlf)
        self.assertEqual(build_stamp.digest(lf), build_stamp.digest(crlf))

    def test_a_real_difference_is_still_a_difference(self):
        one = a_file(".css", b"body {\n  color: red;\n}\n")
        two = a_file(".css", b"body {\n  color: blue;\n}\n")
        self.addCleanup(os.remove, one)
        self.addCleanup(os.remove, two)
        self.assertNotEqual(build_stamp.digest(one), build_stamp.digest(two))

    def test_a_binary_is_hashed_as_its_bytes(self):
        # A NUL in the first 8 KiB means "not text": line endings inside it are content, not
        # formatting, and folding them would hash a file nobody downloads.
        one = a_file(".png", b"\x89PNG\r\n\x1a\n\x00\x00binary\r\n")
        two = a_file(".png", b"\x89PNG\r\n\x1a\n\x00\x00binary\n")
        self.addCleanup(os.remove, one)
        self.addCleanup(os.remove, two)
        self.assertNotEqual(build_stamp.digest(one), build_stamp.digest(two))


if __name__ == "__main__":
    unittest.main()
