"""The note is the reason a reader acts on a finding or dismisses it, so every format carries it.

A note reached the JSON report and the terminal table and nothing else. SARIF is what a code-scanning
UI shows, markdown is what lands in a pull-request comment, and CSV is what goes into a spreadsheet -
three places a reader looks, none of them carrying the sentence that says what the value is.
"""

import json
import unittest

from keyhawk.engine import scan_text
from keyhawk.report import to_csv, to_markdown, to_sarif

# A recorded capture: the finding keeps its note wherever the report goes.
LINE = ("GET http://localhost:8080/tienda1/publico/autenticar.jsp?modo=entrar"
        "&login=grimshaw&pwd=" + "G%2F%2FlAc" + "%2CIAr" + " HTTP/1.1")
NOTE = "recorded HTTP traffic"


class NotesTravelWithTheFinding(unittest.TestCase):
    def setUp(self):
        self.findings = scan_text(LINE, path="samples/http-capture-sample.txt")
        self.assertTrue(self.findings, "the sample line produced no finding, so this proves nothing")
        self.assertIn(NOTE, self.findings[0].note)

    def test_sarif_message_and_properties_carry_the_note(self):
        payload = json.loads(to_sarif(self.findings))
        result = payload["runs"][0]["results"][0]
        self.assertIn(NOTE, result["message"]["text"])
        self.assertIn(NOTE, result["properties"]["note"])

    def test_markdown_has_a_note_column(self):
        body = to_markdown(self.findings)
        self.assertIn("| Note |", body)
        self.assertIn(NOTE, body)

    def test_csv_has_a_note_column(self):
        body = to_csv(self.findings)
        self.assertIn("note", body.splitlines()[0])
        self.assertIn(NOTE, body)


if __name__ == "__main__":
    unittest.main()
