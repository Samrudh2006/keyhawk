#!/usr/bin/env python3
"""The console has to scan the visitor's input, not a recording of a scan.

The page claims that the findings are computed from what you give it. That claim
fails silently: a page can keep its input box, keep its Run button, and still
print a stored report under it. So this checks the things that make the claim
true, and it uses the package's own scanner to prove the page carries no
credential-shaped literal that a stored result would have to be built from.

    python3 scripts/check_console.py [--page docs/console.html] [--index docs/index.html]

One rule, learned here: a guard that searches a document for a value will find
that value in the wrong place. The size-limit check passed a wrong hint for
exactly that reason - "2 MB per file" appears in the error strings as well as in
the sentence a visitor reads. Read the specific element the claim lives in.
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGE = os.path.join(ROOT, "docs", "console.html")
INDEX = os.path.join(ROOT, "docs", "index.html")


def package_modules() -> list:
    return sorted(os.path.basename(p) for p in glob.glob(os.path.join(ROOT, "keyhawk", "*.py")))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--page", default=PAGE)
    ap.add_argument("--index", default=INDEX)
    args = ap.parse_args(argv)

    if not os.path.exists(args.page):
        print("FAIL the console page is missing, so the Use now button leads nowhere")
        return 1
    page = open(args.page, encoding="utf-8").read()
    index = open(args.index, encoding="utf-8").read() if os.path.exists(args.index) else ""

    failures = []
    checks = 0

    def want(condition: bool, message: str) -> None:
        nonlocal checks
        checks += 1
        if not condition:
            failures.append(message)

    # 1. The visitor can supply their own input, in two ways.
    want('id="paste"' in page and "<textarea" in page,
         "the console has no paste box, so the visitor cannot supply their own text")
    want('type="file"' in page and 'id="files"' in page,
         "the console has no file picker, so the visitor cannot supply their own file")
    want('id="name"' in page,
         "the console does not let the visitor name the file, and the name is what makes .env and .pem findings")

    # 2. The run path calls the package's own CLI on the directory it just wrote, with the
    #    format the visitor chose. A console that offers a format and does not pass it
    #    would print the table under a JSON label.
    want(re.search(r'\["scan",\s*dir\]', page) is not None,
         "the run path does not build the CLI arguments from the visitor's directory")
    want("cli.main(list(scan_args))" in page,
         "the run path does not call the package's CLI with the arguments it built")
    want(re.search(r'fmtArgs\s*=\s*fmt\s*&&\s*fmt\s*!==\s*"table"\s*\?\s*\["--format",\s*fmt\]', page) is not None,
         "the console does not pass the chosen format to the CLI")

    # 2b. The formats it offers are the formats the CLI has, read from the CLI's own help.
    offered = re.search(r'<select id="format"[^>]*>(.*?)</select>', page, re.S)
    checks += 1
    if not offered:
        failures.append("the console has no format selector")
    else:
        offered_values = re.findall(r'<option value="([a-z]+)"', offered.group(1))
        help_text = subprocess.run([sys.executable, "-m", "keyhawk", "scan", "--help"],
                                   capture_output=True, text=True).stdout
        choices = re.search(r"--format\s*\{([a-z,\-]+)\}", help_text)
        checks += 1
        if not choices:
            failures.append("the CLI's --format choices cannot be read, so the console's selector "
                            "cannot be checked against them")
        elif sorted(offered_values) != sorted(choices.group(1).split(",")):
            failures.append("the console offers formats %s and the CLI has %s"
                            % (", ".join(offered_values) or "none", choices.group(1)))

    # 2c. A machine-readable report has no summary line, so the verdict strip must not be
    #    built from one: a failed match there would print zero findings over a real finding.
    want('if (fmt && fmt !== "table")' in page,
         "the console builds its verdict strip the same way for a machine-readable format, "
         "where there is no summary line to count")
    want("function countsFromReport(" in page,
         "the console has no way to count a machine-readable report, so choosing JSON would "
         "leave the headline number blank")
    for fmt_name in ("json", "sarif", "csv", "markdown"):
        want('fmt === "%s"' % fmt_name in page,
             "the console cannot count a %s report" % fmt_name)
    want('showVerdict("" + counted.findings' in page,
         "the console counts a machine-readable report and then does not show the count")
    want('var n = counted ? String(counted.findings)' in page,
         "the console passes its counted report through the table's summary regex, so a report "
         "whose sentence does not match prints zero findings")
    want('sev[1] === null ? "&ndash;"' in page,
         "the console prints a zero for a severity a format does not carry, which is a number "
         "it did not measure")

    # 2d. The report can be copied out, and the copy is the engine's text rather than the
    #    coloured DOM: innerText of that markup collapses the line breaks the report is made
    #    of, and a JSON report copied that way is not JSON.
    want('id="copy"' in page and 'type="button"' in page,
         "the console has no copy control, so a visitor cannot keep the report")
    want(re.search(r'<button id="copy"[^>]*disabled', page) is not None,
         "the copy control ships enabled, so it would copy nothing before a scan")
    want("navigator.clipboard.writeText(lastReport)" in page,
         "the copy control does not copy the report the engine printed")
    want(re.search(r'lastReport = text\.replace\(/\\nexit \\d\+\\s\*\$/, ""\);', page) is not None,
         "the console does not keep the engine's own report text to copy, or copies it with the "
         "console's own exit line on the end, which makes a JSON or SARIF report invalid")
    want(re.search(r'lastReport = "";\s*\n\s*copyBtn.disabled = true;', page) is not None,
         "a new scan does not clear the previous report, so the copy control would hand back a stale one")

    # 3. Nothing is printed before a scan: the result containers ship empty.
    out_tag = re.search(r'<pre id="out">(.*?)</pre>', page, re.S)
    want(out_tag is not None and "waiting for the engine" in out_tag.group(1).lower(),
         "the output block ships with something other than a waiting message in it")
    want(re.search(r'<div class="verdict" id="verdict"></div>', page) is not None,
         "the verdict block ships with a result in it instead of empty")

    # 4. The page carries no credential-shaped literal: its example values are
    #    assembled at run time, so a stored report has nothing to be stored from.
    sys.path.insert(0, ROOT)
    from keyhawk.engine import scan_text

    found = scan_text(page, path="docs/console.html")
    checks += 1
    if found:
        failures.append("the console page carries %d credential-shaped literal(s) of its own: %s"
                        % (len(found), ", ".join(sorted({f.rule_id for f in found}))))

    # 5. The browser loads every module the package has: a module added to the
    #    package and missed here would make the page run an older engine.
    declared = re.search(r"var FILES = \[(.*?)\];", page, re.S)
    checks += 1
    if not declared:
        failures.append("the console does not declare which package modules it loads")
    else:
        listed = sorted(re.findall(r'"([\w.]+\.py)"', declared.group(1)))
        expected = package_modules()
        if listed != expected:
            failures.append("the console loads %s but the package ships %s"
                            % (", ".join(listed) or "nothing", ", ".join(expected)))

    # 6. The two limits that make the page honest rather than magic.
    flat = re.sub(r"\s+", " ", page)
    want("fetched on first load from a CDN" in flat,
         "the console does not say the runtime comes from a CDN on first load")
    want("Folders cannot be dropped here" in flat,
         "the console does not say that dropping a folder does nothing")

    # 7. The engine the page loads is the engine in the package, byte for byte.
    engine_dir = os.path.join(os.path.dirname(os.path.abspath(args.page)), "engine")
    for name in package_modules():
        shipped = os.path.join(engine_dir, name)
        source = os.path.join(ROOT, "keyhawk", name)
        checks += 1
        if not os.path.exists(shipped):
            failures.append("docs/engine/%s is missing, so the console would import a package that is not there" % name)
        elif open(shipped, "rb").read() != open(source, "rb").read():
            failures.append("docs/engine/%s differs from keyhawk/%s; run scripts/sync_engine.py" % (name, name))

    # 8. The page says why a file full of vendor example keys comes back empty.
    checks += 1
    if "AKIAIOSFODNN7EXAMPLE" not in page or "published example" not in flat:
        failures.append("the console does not say that vendor example keys are recognised and not reported, "
                        "so its first correct 'No findings' reads as a broken scanner")

    # 8b. The console says where its engine comes from, and it is not "main at run
    # time" any more: the engine ships beside the page, which is what keeps a push
    # from taking minutes to reach a visitor through a CDN cache.
    checks += 1
    if "fetched from main at run time" in page:
        failures.append("the console still says its engine is fetched from main at run time; it ships in "
                        "docs/engine/ beside the page")
    checks += 1
    if "engine/" not in page:
        failures.append("the console does not say that the engine ships beside the page")

    # 8c. The limits the page states are the limits the code enforces.
    checks += 1
    m = re.search(r"MAX_FILE\s*=\s*(\d+)\s*\*\s*1024\s*\*\s*1024", page)
    t = re.search(r"MAX_TOTAL\s*=\s*(\d+)\s*\*\s*1024\s*\*\s*1024", page)
    if not m or not t:
        failures.append("the console's size limits are not readable from its own script, so the "
                        "numbers it states cannot be checked")
    else:
        # The hint is the sentence a visitor reads; the error strings repeat the numbers,
        # so checking the whole page would pass on an error message while the hint lied.
        hint = re.search(r'<span class="hint" id="hint">(.*?)</span>', page, re.S)
        checks += 1
        if not hint:
            failures.append("the console has no hint line, so the limits it states cannot be checked")
        else:
            stated = re.sub(r"<[^>]+>", " ", hint.group(1))
            checks += 1
            if "%s MB per file" % m.group(1) not in stated:
                failures.append("the console's hint states a per-file limit that is not its MAX_FILE "
                                "(%s MB): %r" % (m.group(1), stated.strip()))
            checks += 1
            if "%s MB in total" % t.group(1) not in stated:
                failures.append("the console's hint states a total limit that is not its MAX_TOTAL "
                                "(%s MB): %r" % (t.group(1), stated.strip()))

    # 8c-bis. The runtime the page fetches is stated in the sizes it was measured at. The CDN
    # cannot be asked at build time - this guard runs offline in CI - so the measurement is a
    # committed record and the sentence has to agree with it, digit for digit.
    runtime = os.path.join(os.path.dirname(os.path.abspath(args.page)), "..", "bench", "results",
                           "console-runtime-2027-01-02.json")
    checks += 1
    if not os.path.exists(runtime):
        failures.append("the console states the size of the Python runtime and there is no record "
                        "of the measurement it came from")
    else:
        with open(runtime, encoding="utf-8") as fh:
            measured = json.load(fh)
        checks += 1
        for phrase in ("%s MB" % measured["total_mb"],
                       "%s MiB WebAssembly" % measured["wasm_mib"],
                       "%s MiB standard library" % measured["stdlib_mib"]):
            if phrase not in flat:
                failures.append("the console does not state the runtime size it was measured at "
                                "(%r is missing from the page)" % phrase)

    # 8d. The limits list says how the count above a machine-readable report is obtained, and
    # that a SARIF severity is not keyhawk's severity.
    checks += 1
    if "code-scanning level" not in flat or "show a dash there" not in flat:
        failures.append("the console does not say that a SARIF report carries the code-scanning level "
                        "and that the severity cells show a dash there")

    # 8e. The console shows what the scan actually read, in every format the command has, and
    # clears it between runs.
    want("function coverageFromReport(" in page,
         "the console does not show what the scan read, so a clean scan and a scan that could "
         "not look read the same to a visitor")
    for fmt_name in ("json", "sarif", "csv", "markdown"):
        checks += 1
        if ('fmt === "%s"' % fmt_name) not in page:
            failures.append("the console cannot read the coverage line out of a %s report" % fmt_name)
    want("coverageEl.textContent = covered" in page,
         "the console reads the coverage line and does not show it")
    want('coverageEl.textContent = "";' in page,
         "the console does not clear the coverage line between runs")

    # 8f. The console says which rules fired, in every format, and clears it between runs.
    want("function rulesFromReport(" in page,
         "the console does not say which rules fired, so the per-rule account it publishes for "
         "the measured corpus has no counterpart in the run in front of the visitor")
    for fmt_name in ("json", "sarif", "csv", "markdown"):
        checks += 1
        if ('fmt === "%s"' % fmt_name) not in page:
            failures.append("the console cannot read the rules that fired out of a %s report" % fmt_name)
    want("rulesEl.textContent = \"rules that fired: \"" in page,
         "the console reads the rules that fired and does not show them")
    want('rulesEl.textContent = "";' in page,
         "the console does not clear the rules line between runs")

    # 8g. A rule's severity is shown where the format carries keyhawk's own severity, and not
    # where it carries a different scale: SARIF's level is not keyhawk's severity.
    want("function add(id, severity)" in page,
         "the console's rules line cannot carry a severity at all")
    want('if (severity) seen[id].severities[String(severity).toLowerCase()] = true;' in page,
         "the console does not record each rule's severity")
    want('add(r.ruleId, null)' in page,
         "the console reads a severity out of a SARIF report, which carries the code-scanning level "
         "rather than keyhawk's severity")
    want('var tag = names.length === 1 ? " (" + names[0] + ")" : "";' in page,
         "the console prints a severity for a rule whose findings do not share one")

    # 8b. One click from the landing page to a real report. The button carries ?run=1, the console
    # reads the parameter, loads that example and runs it. Two clicks was the audit's finding.
    want('new URLSearchParams(location.search).get("run")' in page,
         "the console does not read the run parameter, so the landing page's button cannot land a result")
    want("runBtn.click();" in page,
         "the console reads the run parameter and does not run the scan it asks for")
    want("autoRunFromUrl();" in page,
         "the console defines the one-click path and never calls it on boot")

    # 9. The landing page describes what the console now does.
    checks += 1
    if index:
        if "sample files in this tab" in index:
            failures.append("the landing page still says Use now scans sample files")
        if "console.html" not in index:
            failures.append("the landing page does not link to the console")
        if "console.html?run=1" not in index:
            failures.append("the landing page's Use now button does not carry ?run=1, so it lands on "
                            "a console that has scanned nothing")

    for f in failures:
        print("FAIL %s" % f)
    if failures:
        print("%d of %d checks failed" % (len(failures), checks))
        return 1
    print("the console scans the visitor's input: %d checks, %d modules declared, no stored result"
          % (checks, len(package_modules())))
    return 0


if __name__ == "__main__":
    sys.exit(main())
