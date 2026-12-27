import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GUARD = os.path.join(ROOT, "scripts", "check_console.py")
PAGE = os.path.join(ROOT, "docs", "console.html")
INDEX = os.path.join(ROOT, "docs", "index.html")


def run_guard(page_path=PAGE, index_path=INDEX):
    return subprocess.run([sys.executable, GUARD, "--page", page_path, "--index", index_path],
                          cwd=ROOT, capture_output=True, text=True)


class ConsoleInputTests(unittest.TestCase):
    """The console has to compute its report from the visitor's input.

    The guard is what enforces that, so these tests break the page on purpose and
    require the guard to notice. A guard that cannot fail is a script that prints
    OK.
    """

    def setUp(self):
        with open(PAGE, encoding="utf-8") as fh:
            self.page = fh.read()
        with open(INDEX, encoding="utf-8") as fh:
            self.index = fh.read()

    def broken(self, page=None, index=None):
        """Run the guard against copies, so a real page is never edited."""
        paths = {}
        for name, content, original, real in (("page", page, self.page, PAGE),
                                              ("index", index, self.index, INDEX)):
            if content is None:
                paths[name] = real
                continue
            self.assertNotEqual(content, original, "the break changed nothing: the check is untested")
            handle = tempfile.NamedTemporaryFile("w", suffix=".html", delete=False, encoding="utf-8")
            with handle:
                handle.write(content)
            paths[name] = handle.name
        try:
            return run_guard(paths["page"], paths["index"])
        finally:
            for name, path in paths.items():
                if path not in (PAGE, INDEX):
                    os.unlink(path)

    def assert_fails(self, broken, expected):
        result = self.broken(**broken)
        self.assertNotEqual(result.returncode, 0, "a broken page passed: " + expected)
        self.assertIn(expected, result.stdout + result.stderr)

    def test_the_console_passes(self):
        result = run_guard()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_a_console_without_a_paste_box_fails(self):
        self.assert_fails({"page": self.page.replace('id="paste"', 'id="readonly-paste"', 1)},
                          "no paste box")

    def test_a_console_without_a_file_picker_fails(self):
        self.assert_fails({"page": self.page.replace('id="files"', 'id="chosen"', 1)},
                          "no file picker")

    def test_a_console_that_prints_a_stored_verdict_fails(self):
        broken = self.page.replace('<div class="verdict" id="verdict"></div>',
                                   '<div class="verdict on" id="verdict"><b>6</b></div>', 1)
        self.assert_fails({"page": broken}, "verdict block ships with a result")

    def test_a_console_that_ships_a_finding_literal_fails(self):
        literal = "AKIA" + "QYLPMN5HHHFPZAM2"
        broken = self.page.replace('<div class="give drop" id="give">',
                                   '<div class="give drop" id="give" data-demo="' + literal + '">', 1)
        self.assert_fails({"page": broken}, "credential-shaped literal")

    def test_a_console_missing_a_package_module_fails(self):
        broken = self.page.replace('"report.py",', '', 1)
        self.assert_fails({"page": broken}, "the package ships")

    def test_a_console_that_drops_the_cdn_limit_fails(self):
        broken = self.page.replace("fetched on first load from a CDN", "loaded once", 1)
        self.assert_fails({"page": broken}, "CDN on first load")

    def test_a_landing_page_that_still_says_sample_files_fails(self):
        broken = self.index.replace("the file you paste or drop", "sample files in this tab", 1)
        self.assert_fails({"index": broken}, "still says Use now scans sample files")


if __name__ == "__main__":
    unittest.main()
