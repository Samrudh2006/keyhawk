"""A returning reader can hold yesterday's markup and run today's script.

Pages serves index.html with `max-age=600` and no header control, so inside that
window the two halves of the page can come from different builds. The contract:
every control skips an element that is not there (no console errors), and when
the markup's build does not match the script's, the page says it is an older
cached copy and offers a reload.

These run the real files in a real browser, in a copy of docs/ on disk.
"""

import json
import os
import re
import shutil
import subprocess
import unittest
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from temp_root import mkcase  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS = os.path.join(ROOT, "docs")

CHROME = next((p for p in ("google-chrome", "chromium", "chromium-browser")
               if shutil.which(p)), None)

HARNESS = """<script>
window.__errs=[];
window.addEventListener('error',function(e){window.__errs.push('error: '+(e.message||e.type));});
window.addEventListener('unhandledrejection',function(e){window.__errs.push('rejection: '+e.reason);});
(function(){var ce=console.error;console.error=function(){window.__errs.push('console.error: '+[].slice.call(arguments).join(' '));ce.apply(console,arguments);};})();
</script>
"""

REPORT = """<script>
setTimeout(function(){
  var d=document.createElement('div'); d.id='test-report';
  d.textContent='ERRS='+JSON.stringify(window.__errs)+' STALE='+(document.querySelector('.sys-stale')?'yes':'no');
  document.body.appendChild(d);
},2500);
</script>
"""


def _write_page(tmpdir, html, name):
    html = html.replace('<meta charset="utf-8">', '<meta charset="utf-8">' + HARNESS, 1)
    html = html.replace("</body>", REPORT + "</body>", 1)
    path = os.path.join(tmpdir, name)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(html)
    return path


def _run(path):
    out = subprocess.run(
        [CHROME, "--headless=new", "--disable-gpu", "--no-sandbox",
         "--virtual-time-budget=6000", "--dump-dom", "file://" + path],
        capture_output=True, text=True, timeout=120,
    ).stdout
    m = re.search(r'id="test-report">([^<]*)', out)
    if not m:
        raise AssertionError("the page never reported: " + out[-400:])
    body = m.group(1)
    return {"errs": json.loads(re.search(r"ERRS=(\[.*?\])", body).group(1)),
            "stale": re.search(r"STALE=(\w+)", body).group(1)}


@unittest.skipUnless(CHROME, "no chrome in this environment")
class PageStampTests(unittest.TestCase):
    def setUp(self):
        self.tmp = mkcase(prefix="keyhawk-stamp-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        for name in os.listdir(DOCS):
            src = os.path.join(DOCS, name)
            dst = os.path.join(self.tmp, name)
            if os.path.isdir(src):
                shutil.copytree(src, dst)
            else:
                shutil.copy2(src, dst)
        with open(os.path.join(DOCS, "index.html"), encoding="utf-8") as fh:
            self.current = fh.read()

    def test_current_markup_with_current_script_is_silent(self):
        got = _run(_write_page(self.tmp, self.current, "current.html"))
        self.assertEqual(got["errs"], [])
        self.assertEqual(got["stale"], "no")

    def test_yesterday_markup_with_today_script_says_so(self):
        """The previous page carried no build stamp and no #gone section."""
        old = re.sub(r'<html([^>]*?)\sdata-build="[^"]*"', r"<html\1", self.current, count=1)
        start = old.find('<section id="gone"')
        self.assertGreater(start, 0, "the page no longer has the section this test removes")
        end = old.find("</section>", start)
        old = old[:start] + old[end + len("</section>"):]
        self.assertNotIn('id="gone"', old)
        got = _run(_write_page(self.tmp, old, "old.html"))
        self.assertEqual(got["errs"], [])
        self.assertEqual(got["stale"], "yes")


if __name__ == "__main__":
    unittest.main()
