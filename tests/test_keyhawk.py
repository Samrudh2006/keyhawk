import json
import os
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from keyhawk.engine import scan_path, scan_text, scan_file_rules
from keyhawk.entropy import redact, shannon_entropy
from keyhawk.report import to_sarif, to_json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from temp_root import mkcase  # noqa: E402

# Fixtures are assembled at run time so this file does not itself carry a
# credential-shaped literal, which would trip GitHub push protection and any
# secret scanner reading the repository.
GHP = "ghp_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8"
AWS_ID = "AKIA" + "QYLPMN5HHHFPZAM2"
STRIPE = "sk_live_" + "4eC39HqLyjWDarjtT1zdp7dcZZ"
OPENAI = "sk-proj-" + "AbCdEfGhIjKlMnOpQrStUvWxYz0123456789"
FINE_GRAINED = "github_pat_" + "u8jzPde0IgxLd6GncfB9Qm" + "_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8S9t0U1v2W3x4Y5z6A7b8C9d"
DB_URL = "postgres://admin:" + "Sup3rS3cretPw" + "@db.internal:5432/app"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def ids(text, **kw):
    return {f.rule_id for f in scan_text(text, **kw)}


class TestDetection(unittest.TestCase):
    def test_github_pat(self):
        self.assertIn("github-pat-classic", ids('token = "' + GHP + '"'))

    def test_github_fine_grained_pat(self):
        # The format GitHub has issued since 2022, and the one its docs tell you to create.
        # The rule existed, but a thirty-six character length check written for the classic
        # family rejected every fine-grained token, so this shape was never reported.
        self.assertIn("github-fine-grained", ids("GH_TOKEN=" + FINE_GRAINED))
        self.assertIn("github-fine-grained",
                      ids("here is a token " + FINE_GRAINED + " in a sentence"))

    def test_github_fine_grained_pat_truncated_is_not_one(self):
        # A paste that lost its tail is not a credential, and the rule's shape says so.
        self.assertNotIn("github-fine-grained", ids("GH_TOKEN=" + FINE_GRAINED[:-4]))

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


class TestAwsCredentials(unittest.TestCase):
    """The pair that signs a request: the id names it, the secret uses it.

    A .env file assigns both bare, and the secret rule used to require quotes, so
    an env file with a full AWS key pair reported the id and nothing else.
    """

    # Assembled from parts so the checkout carries no credential-shaped literal, the same way
    # scripts/make_sample_tree.py builds its sample: a scanner should be able to scan its own
    # repository, and GitHub push protection blocks a whole literal before it can be pushed.
    SECRET = "wJalrXUtnFEMI/K7MDENG/" + "bPxRfiCY9Q4aTz8kLm"

    def test_every_current_key_id_prefix_fires(self):
        for prefix in ("AKIA", "ASIA", "ABIA", "ACCA", "AGPA", "AIDA", "AIPA",
                       "ANPA", "ANVA", "AROA", "ASCA", "A3T0"):
            with self.subTest(prefix=prefix):
                value = prefix + "QYLPMN5HHHFPZAM2"[-16:]
                self.assertIn("aws-access-key-id", ids("AWS_ACCESS_KEY_ID=" + value))

    def test_secret_access_key_fires_bare_in_an_env_file(self):
        self.assertIn("aws-secret-access-key",
                      ids("AWS_SECRET_ACCESS_KEY=" + self.SECRET))

    def test_secret_access_key_fires_quoted_in_json(self):
        self.assertIn("aws-secret-access-key",
                      ids('{"aws_secret_access_key": "' + self.SECRET + '"}'))

    def test_a_full_env_file_reports_both_halves(self):
        text = ("AWS_ACCESS_KEY_ID=AKIA" + "QYLPMN5HHHFPZAM2\n"
                "AWS_SECRET_ACCESS_KEY=" + self.SECRET + "\n"
                "AWS_REGION=ap-south-1\n")
        found = ids(text)
        self.assertIn("aws-access-key-id", found)
        self.assertIn("aws-secret-access-key", found)

    def test_a_39_character_secret_is_not_an_aws_secret(self):
        self.assertNotIn("aws-secret-access-key",
                         ids("AWS_SECRET_ACCESS_KEY=" + self.SECRET[:-1]))


class TestEnvCredentialRule(unittest.TestCase):
    def test_password_line_fires(self):
        self.assertIn("env-credential-assignment", ids("DB_PASSWORD=Sup3rS3cretPw"))

    def test_placeholder_value_is_quiet(self):
        for value in ("change_this_super_secret_key_please", "your_api_key_here",
                      "replace_me_with_a_real_token"):
            with self.subTest(value=value):
                self.assertNotIn("env-credential-assignment",
                                 ids("JWT_SECRET=" + value))

    def test_a_reference_is_quiet(self):
        self.assertNotIn("env-credential-assignment", ids("DB_PASSWORD=${DB_PASSWORD}"))

    def test_identifier_names_are_quiet(self):
        """The rule is anchored to an UPPER_SNAKE name, so code cannot reach it."""
        text = 'has_pending = "yes"\nCardiology = "Cardiology"\npublication_status = "published"\n'
        self.assertNotIn("env-credential-assignment", ids(text))


class TestPublishedExamples(unittest.TestCase):
    """A vendor's documented example key must not be reported - and must not be
    hidden either. AWS prints AKIAIOSFODNN7EXAMPLE with its matching secret, and
    that pair is what a stranger pastes first; a silent zero there reads as a
    broken scanner, so the scan counts what it set aside.
    """

    DOCS = ("AWS_ACCESS_KEY_ID=AKIA" + "IOSFODNN7EXAMPLE\n"
            "AWS_SECRET_ACCESS_KEY=wJalrXUtnFEMI/K7MDENG/bPxRfiCY" + "EXAMPLEKEY\n")

    def test_the_documented_pair_is_not_reported(self):
        self.assertEqual(ids(self.DOCS), set())

    def test_the_documented_pair_is_counted_as_set_aside(self):
        import os
        import tempfile
        from keyhawk.engine import scan_tree
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, ".env"), "w", encoding="utf-8") as fh:
                fh.write(self.DOCS)
            _findings, coverage = scan_tree(tmp)
        self.assertEqual(len(coverage["suppressed"]), 2)
        self.assertIn("published example", coverage.line())

    def test_a_real_key_beside_it_is_still_reported(self):
        text = self.DOCS + "OTHER_KEY=AKIA" + "QYLPMN5HHHFPZAM2\n"
        self.assertIn("aws-access-key-id", ids(text))


class TestIdentifierValues(unittest.TestCase):
    """A quoted literal after the word "key" is usually a dictionary key.

    On his own repos this rule produced 95 of 111 findings, every one of them a
    slug, a single word or an object field. The values that are real - a hardcoded
    password, a provider key - still have to come through.
    """

    def test_a_slug_is_quiet(self):
        for text in ("key: 'lunar_timing'", "const KEY = 'av-feedback-hidden-until';",
                     "{ key: 'last_verified' }"):
            with self.subTest(text=text):
                self.assertNotIn("generic-secret-assignment", ids(text))

    def test_a_single_word_is_quiet(self):
        self.assertNotIn("generic-secret-assignment", ids("{ key: 'published', label: 'Published' }"))

    def test_prose_is_quiet(self):
        self.assertNotIn("generic-secret-assignment", ids('note = "see the docs for the key"'))

    def test_a_random_literal_still_fires(self):
        self.assertIn("generic-secret-assignment", ids("api_key = 'Kx7Qm2Lp9Rt4Wz8Nv3'"))

    def test_a_hardcoded_password_in_code_still_fires(self):
        self.assertIn("generic-secret-assignment", ids("password: 'DoctorSafe@2026'"))


class TestPathSeparators(unittest.TestCase):
    """The same tree must be judged the same on Windows as on Linux.

    A path is what a test-path or documentation-path judgement is made on, and Windows hands
    backslashes. The self-scan reported four HIGH findings on Windows and none on Linux from
    exactly this: "tests\\test_keyhawk.py" never matched the test-path rule, so the confidence
    factor that puts a fixture below the threshold was never applied.
    """

    LINE = """                     'api_password = "kR8vQ2mX7pL4nT9zB6wJ3sY1"'):"""

    def test_a_windows_path_is_judged_as_the_posix_one(self):
        posix = [f.rule_id for f in scan_text(self.LINE, path="tests/test_keyhawk.py")]
        windows = [f.rule_id for f in scan_text(self.LINE, path="tests\\test_keyhawk.py")]
        dotted = [f.rule_id for f in scan_text(self.LINE, path=".\\tests\\test_keyhawk.py")]
        self.assertEqual(posix, windows, "a backslash path is judged differently from a slash path")
        self.assertEqual(posix, dotted, "a .\\ path is judged differently from a relative one")


class TestHostileTrees(unittest.TestCase):
    """A tree can hold things that are not files with contents, and a scan must still return."""

    @unittest.skipUnless(hasattr(os, "mkfifo"), "mkfifo is POSIX only")
    def test_a_named_pipe_is_skipped_rather_than_opened(self):
        import tempfile
        from keyhawk.engine import scan_tree
        with tempfile.TemporaryDirectory() as tmp:
            os.mkfifo(os.path.join(tmp, "pipe.txt"))
            with open(os.path.join(tmp, "ok.env"), "w", encoding="utf-8") as fh:
                fh.write("APP_ENV=production\n")
            findings, coverage = scan_tree(tmp)
            skipped = coverage.to_dict().get("skipped", {})
            self.assertIn("not a regular file", skipped,
                          "a FIFO in the tree was not recorded as skipped")
            self.assertGreaterEqual(coverage.to_dict().get("files", 0), 2)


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

    # The documentation penalty is what keeps example values quiet, and one rule is exempt
    # from it. These three tests are the guard on that exemption: the penalty still applies
    # to every other rule, the exempt rule is reported from a documentation path, and only
    # that rule declares the exemption, so the next rule that wants one has to argue for it.
    def test_the_documentation_penalty_still_applies_to_every_rule_it_applied_to(self):
        # Rules whose format alone earns 0.9 or more were already exempt before this change;
        # the ones the penalty governs are the weaker shapes, and they must stay quiet.
        from keyhawk.rules import RULES
        governed = [r for r in RULES if r.base_confidence < 0.9 and not r.doc_exempt]
        self.assertGreater(len(governed), 30, "the penalty is meant to govern the weaker rules")
        for text in ('SECRET_KEY = "5f352379324c22463451387a0aec5d2f"',
                     'api_password = "kR8vQ2mX7pL4nT9zB6wJ3sY1"'):
            for path in ("docs/config.rst", "README.md", "notes/setup.txt"):
                hits = scan_text(text, path=path)
                self.assertTrue(all(f.confidence < 0.4 for f in hits),
                                "%s in %s was reported above the threshold" % (text[:20], path))

    def test_a_query_string_credential_is_reported_from_a_documentation_path(self):
        key = "715b412c" + "00f0b95e" + "918a3e7a" + "be6e6ee4"
        text = "url = 'https://api.datahub.io/search?query=all&APIKey=" + key + "'"
        hits = [f for f in scan_text(text, path="retreive_CYGNSS/retreive_CYGNSS.ipynb.txt")
                if f.rule_id == "query-string-credential"]
        self.assertEqual(len(hits), 1, "a real query-string credential in a notebook export was not reported")
        self.assertGreaterEqual(hits[0].confidence, 0.4)

    # A static shared key is often a readable phrase: a CVE was filed for one that reads
    # "shannon-router-key". The rule that reports it must not become a rule that reports
    # every slug, so the recall guard sits beside the precision guard.
    def test_a_readable_static_key_is_reported(self):
        hits = [f for f in scan_text('  "APIKEY": "shannon-router-key",',
                                     path="configs/router-config.json")
                if f.rule_id == "static-api-key"]
        self.assertEqual(len(hits), 1, "the key a CVE names was not reported")

    def test_a_slug_after_a_plain_key_name_is_still_quiet(self):
        for text in ("key: 'published'", "key: 'av-feedback-hidden-until'",
                     '  "key": "lunar-timing-slug"'):
            self.assertNotIn("static-api-key", ids(text))

    def test_an_instruction_is_not_a_static_key(self):
        for value in ("your-api-key-here", "replace-me-now", "example-router-key"):
            text = '  "api_key": "%s"' % value
            self.assertNotIn("static-api-key", ids(text), value)

    # A credential named in camelCase has no word boundary before "secret", which is how a
    # JWT signing secret a CVE names went unreported. The names are listed, not guessed.
    def test_a_fused_credential_name_is_reported(self):
        # Either rule may be the one that reports it: the broad spelling rule takes the span when
        # both match, and the fused rule exists for the names the broad rule cannot see.
        hits = [f for f in scan_text("var secretCode = 'frangoteam751';",
                                     path="server/api/jwt-helper.js")
                if f.rule_id in ("fused-credential-assignment", "credential-named-key")]
        self.assertEqual(len(hits), 1, "the FUXA signing secret was not reported")

    def test_a_word_that_only_starts_like_a_credential_is_quiet(self):
        for text in ("secretary = 'Ms. Smith'", "const tokenizer = 'bert-base-uncased'",
                     "this.secretaryName = 'front desk'"):
            self.assertNotIn("fused-credential-assignment", ids(text), text)

    def test_a_fused_name_holding_an_instruction_is_quiet(self):
        for value in ("your-secret-here", "change-me-please", "example-secret-value"):
            self.assertNotIn("fused-credential-assignment",
                             ids("const jwtSecret = '%s';" % value), value)

    # Two shapes that are references rather than values, both found on the user's own code:
    # a token that names the environment variable it comes from, and a token prefix.
    def test_a_value_that_names_an_environment_variable_is_quiet(self):
        for text in ('TOKEN_VAR = "PHISHSCOPE_INGEST_TOKEN"',
                     'const KEY_NAME = "STRIPE_SECRET_KEY";',
                     '  "password_var": "APP_DB_PASSWORD",'):
            self.assertNotIn("credential-named-key", ids(text), text)

    def test_a_prefix_is_quiet_and_the_finished_value_is_not(self):
        self.assertNotIn("credential-named-key",
                         ids('var AUTH_TOKEN_PREFIX = "base64url.bearer.phx.";'))
        self.assertIn("credential-named-key",
                      ids('var authToken = "kR8vQ2mX7pL4nT9zB6wJ3sY1";'))

    # A shipped default is a credential when nobody overrides it, however short the value is.
    def test_a_shipped_default_credential_is_reported(self):
        hits = [f for f in scan_text('    private static final String DEFAULT_SECRET = "ch4n3m3";',
                                     path="ZooKeeperReplicationConfig.java")
                if f.rule_id == "default-credential-constant"]
        self.assertEqual(len(hits), 1, "the centraldogma default secret was not reported")

    def test_a_default_that_is_an_instruction_is_quiet(self):
        for text in ('DEFAULT_PASSWORD = "changeme"', 'DEFAULT_TOKEN = "your-token-here"',
                     'default_password: "secret"', 'DEFAULT_SECRET = "password"'):
            self.assertNotIn("default-credential-constant", ids(text), text)

    def test_a_generated_default_is_reported(self):
        for text in ('DEFAULT_KEY = "b7a3c04f10e84c3f95a3f3497bda8e32"',
                     'FALLBACK_SIGNING_KEY = "abc123def456"'):
            self.assertIn("default-credential-constant", ids(text), text)

    # A .env that ships with the source is where a default credential lives, and its value is
    # often a word: Budibase shipped INTERNAL_API_KEY=budibase.
    def test_a_shipped_env_credential_is_reported(self):
        hits = [f for f in scan_text("INTERNAL_API_KEY=budibase", path="hosting/.env")
                if f.rule_id == "shipped-env-credential"]
        self.assertEqual(len(hits), 1, "the Budibase default was not reported")

    def test_the_shipped_env_rule_stays_out_of_other_files(self):
        for path in ("src/config.js", "appsettings.json", "README.md"):
            self.assertNotIn("shipped-env-credential",
                             ids("INTERNAL_API_KEY=budibase", path=path), path)

    def test_a_shipped_env_instruction_or_reference_is_quiet(self):
        for text in ("API_KEY=changeme", "API_KEY=your-key-here", "API_KEY=${API_KEY}"):
            self.assertNotIn("shipped-env-credential", ids(text, path="hosting/.env"), text)

    # A default passed to an environment lookup is a credential when the variable is unset, and
    # the variable name is what separates it from a default that is a mode or an extension list.
    def test_a_credential_default_in_an_environment_lookup_is_reported(self):
        for text, rule in (('secret = os.environ.get("JWT_SECRET", "bL4unrkoxtFs1MT6A7Ns2yMLkduyuqrkTxDV9CjlbNc=")', "env-get-default"),
                           ('const key = process.env.API_KEY || "kR8vQ2mX7pL4nT9zB6wJ3sY1";', "env-or-default")):
            self.assertIn(rule, ids(text), text)

    def test_a_lookup_default_that_is_not_a_credential_is_quiet(self):
        for text in ('pathext = os.environ.get("PATHEXT", ".COM;.EXE;.BAT;.CMD")',
                     "var env = process.env.NODE_ENV || 'development';",
                     'token = os.getenv("TOKEN", "your-token-here")'):
            self.assertNotIn("env-get-default", ids(text), text)
            self.assertNotIn("env-or-default", ids(text), text)

    def test_only_the_query_string_rule_declares_the_exemption(self):
        from keyhawk.rules import RULES
        self.assertEqual([r.id for r in RULES if r.doc_exempt], ["query-string-credential"])

    def test_a_placeholder_in_a_query_string_is_quiet(self):
        for value in ("YOUR_API_KEY_HERE", "changeme", "xxxxxxxxxxxxxxxx"):
            text = "url = 'https://api.datahub.io/x?key=" + value + "'"
            self.assertNotIn("query-string-credential", ids(text), value)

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


def _jwt(payload_json: str) -> str:
    import base64
    enc = lambda b: base64.urlsafe_b64encode(b).decode().rstrip("=")
    head = enc(b'{"alg":"HS256","typ":"JWT"}')
    body = enc(payload_json.encode())
    sig = enc(b"signature-bytes-0123456789abcdefghij")
    return head + "." + body + "." + sig


class TestTemplateValues(unittest.TestCase):
    """A template, an identifier and a build output are not a leak.

    Each of these fired on Farm_Intellect, a real repository of his: a
    postgres://user:password@host template counted as three critical findings, an
    .env.example counted as a committed env file, React setting names counted as
    assigned secrets, and three names inside a minified vendor bundle.
    """

    def test_database_url_template_is_not_a_finding(self):
        line = "DATABASE_URL=postgresql://user:password@localhost:5432/app?schema=public"
        self.assertNotIn("database-url", ids(line))

    def test_database_url_with_a_real_password_still_is(self):
        self.assertIn("database-url", ids("DATABASE_URL=" + DB_URL))

    def test_env_example_is_the_file_the_rule_asks_for(self):
        self.assertNotIn("env-file", {f.rule_id for f in scan_file_rules("backend/.env.example")})
        self.assertIn("env-file", {f.rule_id for f in scan_file_rules("backend/.env")})

    def test_camel_case_setting_name_is_an_identifier(self):
        line = '        { key: "enableRegistration", label: "Enable New Registrations" },'
        self.assertNotIn("generic-secret-assignment", ids(line))

    def test_placeholder_env_value_is_an_instruction(self):
        self.assertNotIn("generic-secret-env", ids("JWT_SECRET=replace-with-strong-secret"))

    def test_localhost_url_is_not_a_secret(self):
        self.assertNotIn("generic-secret-env", ids("VITE_API_BASE_URL=http://localhost:3001"))

    def test_service_role_key_is_critical(self):
        key = _jwt('{"iss":"supabase","ref":"abc","role":"service_role","exp":2095023512}')
        found = [f for f in scan_text("SUPABASE_SERVICE_ROLE_KEY=" + key) if f.rule_id == "supabase-service-role"]
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0].severity, "critical")

    def test_anon_key_is_not_called_a_service_role_key(self):
        key = _jwt('{"iss":"supabase","ref":"abc","role":"anon","exp":2095023512}')
        self.assertNotIn("supabase-service-role", ids("VITE_SUPABASE_ANON_KEY=" + key))


class TestMinifiedBundle(unittest.TestCase):
    """A build output is where a variable named like a secret lives.

    The weak generic rules are judged harder inside one; a provider format keeps
    its confidence, because a real key in a bundle is still a real key.
    """

    def _bundle(self, line):
        return "var a=1;" * 2500 + "\n" + line + "\n" + "var b=2;" * 2500

    def test_weak_generic_assignment_falls_below_the_threshold(self):
        text = self._bundle('e.key="Zx8Qw2Lp9Rt4Vb6N"')
        self.assertNotIn("generic-secret-assignment", {f.rule_id for f in scan_text(text, path="assets/index-CGmJMiyt.js")})

    def test_provider_key_in_a_bundle_is_still_reported(self):
        text = self._bundle('var k="' + AWS_ID + '";')
        self.assertIn("aws-access-key-id", {f.rule_id for f in scan_text(text, path="assets/index-CGmJMiyt.js")})

    def test_the_same_line_outside_a_bundle_is_judged_normally(self):
        text = 'e.key="Zx8Qw2Lp9Rt4Vb6N"'
        self.assertIn("generic-secret-assignment", {f.rule_id for f in scan_text(text, path="src/app.js")})


class TestMockValues(unittest.TestCase):
    """A value that says mock is a mock.

    OmniRevive-OS ships `.env.example` with `RAZORPAY_KEY_SECRET=mock_razorpay_secret_key`
    and `GEMINI_API_KEY=mock_gemini_api_key`; three high findings, none of them a secret.
    """

    def test_mock_prefixed_values_are_not_secrets(self):
        for line in ("RAZORPAY_KEY_SECRET=mock_razorpay_secret_key",
                     "GEMINI_API_KEY=mock_gemini_api_key",
                     "RAZORPAY_KEY_ID=rzp_test_mock123456789"):
            self.assertNotIn("env-credential-assignment", ids(line), line)

    def test_a_real_looking_secret_in_the_same_shape_is_still_reported(self):
        line = "RAZORPAY_KEY_SECRET=9fQ2xLm7Rt4Vb1Kp8Zs3Wd6Yh5Nc0Ej"
        self.assertIn("env-credential-assignment", ids(line))


class TestNotACommittedCredential(unittest.TestCase):
    """A value built at run time, and a key that is a fixture.

    shruti builds its push URL as https://x-access-token:$TOK@github.com/... and
    vajra's bench carries a one-line "-----BEGIN OPENSSH PRIVATE KEY-----\\n..."
    string literal; neither is a credential in the tree.
    """

    def test_url_with_a_variable_password_is_not_a_leak(self):
        line = 'git push -q "https://x-access-token:$TOK@github.com/me/repo.git" HEAD:main'
        self.assertNotIn("generic-password-in-url", ids(line))

    def test_url_with_a_literal_password_still_is(self):
        line = "conn = https://admin:" + "Sup3rS3cretPw" + "@internal.corp/api"
        self.assertIn("generic-password-in-url", ids(line))

    def test_a_one_line_pem_fixture_is_not_a_key_block(self):
        line = '    key = "-----BEGIN OPENSSH PRIVATE KEY-----\\nb3BlbnNzaC1rZXktdjEAAAAA\\n"'
        self.assertNotIn("private-key-block", ids(line))


class TestDocumentedLocalDefault(unittest.TestCase):
    """postgres:postgres@localhost is what the tutorial prints.

    fastapi's docs_src carries it twice, and both were recorded as findings and
    hand-labelled "not a secret". A rule that keeps reporting them makes the
    precision figure depend on the reader ignoring two rows.
    """

    def test_documented_local_default_is_not_reported(self):
        line = 'engine = create_engine("postgresql+psycopg://postgres:postgres@localhost/db")'
        self.assertNotIn("generic-password-in-url", ids(line))

    def test_the_same_pair_on_a_real_host_is_still_reported(self):
        line = 'engine = create_engine("postgresql+psycopg://postgres:postgres@db.prod.internal/app")'
        self.assertIn("generic-password-in-url", ids(line))

    def test_a_real_password_on_localhost_is_still_reported(self):
        line = "conn = https://admin:" + "Sup3rS3cretPw" + "@localhost:5432/app"
        self.assertIn("generic-password-in-url", ids(line))


class TestIdentifierValues(unittest.TestCase):
    """A name being read is not a value being leaked.

    His trees carry four shapes of this: `const KEY = 'anveshana.cases.v1'`,
    `targetCouncilKey = val.council`, `'patient.home.vitalStatus.' + status` and
    `key="launch_studio_"+...`.
    """

    def test_dotted_path_is_not_a_secret(self):
        self.assertNotIn("generic-secret-assignment", ids("const KEY = 'anveshana.cases.v1';"))

    def test_dotted_prefix_with_a_trailing_dot_is_not_a_secret(self):
        self.assertNotIn("generic-secret-assignment", ids("const key = 'patient.home.vitalStatus.' + status;"))

    def test_field_access_is_not_a_secret(self):
        self.assertNotIn("generic-secret-assignment", ids('api_key = val.council;'))
        self.assertNotIn("generic-secret-assignment", ids('secret_key = userPreferences.identityId;'))

    def test_a_short_fragment_ending_in_an_underscore_is_not_a_secret(self):
        self.assertNotIn("generic-secret-assignment", ids('val key="launch_studio_"+(initial?.id?:"new")'))

    def test_a_long_key_that_ends_in_an_underscore_is_still_reported(self):
        self.assertIn("generic-secret-assignment",
                      ids("const KEY='sb_publishable_9GRTEFAqidSGxt5GY9dLKA_KsgAFBo_';"))

    def test_a_real_value_in_the_same_shapes_is_still_reported(self):
        self.assertIn("generic-secret-assignment", ids('api_key="Zx8Qw2Lp9Rt4Vb6N"'))
        # the stronger env-credential rule takes this span; what matters is that it is reported
        self.assertTrue(ids("API_TOKEN=Zx8Qw2Lp9Rt4Vb6Np3"))


class TestFieldReads(unittest.TestCase):
    """A field being read is not a credential being written down.

    Precision guard: the shapes his trees and django carry. Recall guard: a value
    of the same shape that is a real secret is still reported - the pair is what
    keeps a widening of the rule from eating findings quietly.
    """

    def test_env_field_reads_are_not_secrets(self):
        for line in ("targetCouncilKey = val.council;",
                     "targetCouncilKey = userPreferences.identityId;",
                     "password = request.user.pass_word"):
            self.assertNotIn("generic-secret-env", ids(line), line)

    def test_a_real_value_assigned_the_same_way_is_still_reported(self):
        for line in ("CACHE_TOKEN=Zx8Qw2Lp9Rt4Vb6Np3",
                     "SIGNING_SECRET=Q7m2Xr9Tv4Lp8Kw3Nd6B"):
            self.assertTrue(ids(line), line)


class TestArrowValues(unittest.TestCase):
    """An arrow in a string is code being described, not a secret being stored.

    Brahma carries `// key: "causeNode->effectNode"`. Recall guard: a real value
    with hyphens in it - a Stripe key, an OpenAI key - must still be reported.
    """

    def test_arrow_expression_is_not_a_secret(self):
        self.assertNotIn("generic-secret-assignment",
                         ids('this.causalEdges = new Map(); // key: "causeNode->effectNode"'))
        self.assertNotIn("generic-secret-assignment", ids('secret_key: "a=>b"'))

    def test_a_hyphenated_key_is_still_reported(self):
        # a provider rule takes this span; what matters is that it is reported
        # assembled at run time: the rule needs an OpenAI-shaped value to fire on,
        # and the self-scan (keyhawk scan . --fail-on high) must not find a key
        # literal in this repository to prove that.
        openai_shaped = "sk-" + "proj-" + "AbCdEfGhIjKlMnOpQrSt"
        self.assertTrue(ids('api_key="%s"' % openai_shaped))
        self.assertIn("generic-secret-assignment", ids('api_key="Zx8-Qw2Lp9Rt4Vb6N"'))


class TestCoverageInEveryFormat(unittest.TestCase):
    """Every report says what it read, in the shape its format allows.

    The page and the README both promise this, and table and json were the only
    formats that kept it: sarif, csv and markdown reported findings with no word
    about how much of the tree had been opened.
    """

    def test_every_format_carries_the_counts(self):
        import subprocess
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, "a.env"), "w", encoding="utf-8") as fh:
                fh.write("AWS_ACCESS_KEY_ID=%s\n" % AWS_ID)
            for fmt in ("table", "json", "sarif", "csv", "markdown"):
                out = subprocess.run(
                    [sys.executable, "-m", "keyhawk", "scan", tmp, "--format", fmt,
                     "--fail-on", "never"],
                    cwd=ROOT, capture_output=True, text=True)
                self.assertEqual(out.returncode, 0, out.stderr)
                text = out.stdout.lower()
                if fmt in ("json", "sarif"):
                    # a structured report carries the counts as fields
                    self.assertIn('"coverage"', text, fmt)
                    self.assertIn('"bytes_read"', text, fmt)
                else:
                    self.assertIn("considered", text, fmt)
                    self.assertIn("bytes inspected", text, fmt)


class TestARecordedCaptureIsNotATemplate(unittest.TestCase):
    """A capture exists to hold what the wire carried, so a credential in one is real-shaped."""

    # Assembled from parts: the self-scan guard reads this file, and a whole credential-shaped
    # literal here would make the test file the finding it is proving gets a note.
    LINE = ("GET http://localhost:8080/tienda1/publico/autenticar.jsp?modo=entrar"
            "&login=grimshaw&pwd=" + "G%2F%2FlAc" + "%2CIAr" + " HTTP/1.1")

    def test_a_credential_in_recorded_traffic_reports_with_where_it_sits(self):
        found = scan_text(self.LINE, path="samples/http-capture-sample.txt")
        self.assertEqual([f.rule_id for f in found], ["query-string-credential"])
        self.assertIn("recorded HTTP traffic", found[0].note)
        self.assertIn("confirm the capture is not of a live system", found[0].note)

    def test_the_same_shape_in_code_carries_no_capture_note(self):
        found = scan_text('url = "https://api.example/x?token=kR8vQ2mX7pL4nT9zB6wJ3sY1"',
                          path="app.py")
        self.assertEqual([f.rule_id for f in found], ["query-string-credential"])
        self.assertNotIn("recorded HTTP traffic", found[0].note)

    def test_a_placeholder_in_a_capture_is_quiet(self):
        line = "GET http://localhost/x?pwd=YOUR_KEY_HERE HTTP/1.1"
        self.assertEqual([f.rule_id for f in scan_text(line, path="samples/cap.txt")], [])


class TestAnExampleEnvFileIsJudgedNotExempt(unittest.TestCase):
    """A real value in .env.example is the leak least expected, so the file is not exempt."""

    JWT = ("eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9."
           "eyJpc3MiOiJzdXBhYmFzZSIsInJvbGUiOiJhbm9uIn0."
           "c2lnbmF0dXJlLXBsYWNlaG9sZGVyLXZhbHVl")

    def test_a_real_value_in_an_example_file_reports_with_where_it_sits(self):
        found = scan_text("VITE_KEY=" + self.JWT, path=".env.example")
        self.assertEqual([f.rule_id for f in found], ["generic-jwt"])
        self.assertIn("example environment file", found[0].note)
        self.assertIn("service-role key", found[0].note)

    def test_the_same_value_in_code_carries_no_example_note(self):
        found = scan_text("VITE_KEY=" + self.JWT, path="src/config.js")
        self.assertEqual([f.rule_id for f in found], ["generic-jwt"])
        self.assertNotIn("example environment file", found[0].note)

    def test_placeholders_in_an_example_file_are_quiet(self):
        for value in ("YOUR_KEY_HERE", "changeme", "<your-key>", "xxx", "TODO", ""):
            line = "VITE_KEY=" + value
            self.assertEqual([f.rule_id for f in scan_text(line, path=".env.example")], [], value)

    def test_a_truncated_shape_is_quiet_under_every_rule(self):
        for value in ("eyJhbGciOiJIUzI1NiJ9...", "sk-...", "ghp_..."):
            line = "TOKEN=" + value
            self.assertEqual([f.rule_id for f in scan_text(line, path=".env.example")], [], value)


class TestAnIdentifierIsNotAGeneratedKey(unittest.TestCase):
    """A name that starts with "key" is not an Airtable key; a generated key carries digits."""

    def test_a_camel_case_name_beginning_with_key_is_quiet(self):
        for line in ("export async function keystoreEnsureKey() {",
                     "export async function keystoreDeleteKey() {",
                     "const ok = await bridgeEnsureKey();"):
            self.assertEqual([f.rule_id for f in scan_text(line, path="src/mobile/a.js")], [], line)

    def test_a_generated_airtable_key_still_reports(self):
        line = 'const k = "keyA1b2C3d4E5f6G7";'
        self.assertEqual([f.rule_id for f in scan_text(line, path="app.js")], ["airtable-key"])


class TestACharacterClassIsNotAPassword(unittest.TestCase):
    def test_a_password_policy_charset_is_quiet(self):
        for rule_field in ('"password"', '"pwd"', "password"):
            line = '   %s: "!$*+-.0123456789?ABCDEFGHIJ",' % rule_field
            self.assertEqual([f.rule_id for f in scan_text(line, path="rules/profile.json")], [],
                             line)

    def test_a_password_without_an_ascending_run_still_reports(self):
        line = '   "password": "kR8vQ2mX7pL4nT9zB6wJ3sY1",'
        self.assertEqual([f.rule_id for f in scan_text(line, path="rules/profile.json")],
                         ["credential-named-key"])


class TestAKeyShapedFileNeedsAKey(unittest.TestCase):
    def test_a_passphrase_in_a_key_shaped_file_is_quiet(self):
        self.assertEqual([f.rule_id for f in
                          scan_text("correct horse battery staple\n", path="bench/case.key")], [])

    def test_a_real_key_in_a_key_shaped_file_still_reports(self):
        body = "-----BEGIN PRIVATE KEY-----\nMIIEabc\n-----END PRIVATE KEY-----\n"
        self.assertEqual([f.rule_id for f in scan_text(body, path="fixtures/ca.key")],
                         ["private-key-file"])


class TestACapturedResponseSaysWhatItIs(unittest.TestCase):
    """A token in a recorded response stays a finding, with the reason a reader needs."""

    LINE = ('{"template": "http/takeovers/x.yaml", "template-url": "https://example/public/x", '
            '"response": "HTTP/1.1 200 OK\\r\\nLocation: https://cdn.example/x?token=a911645e011396bc6cecf3e83b0704dd06c96f38-json"}' )

    def test_the_finding_stays_and_says_where_the_value_sits(self):
        found = scan_text(self.LINE, path="bench/data/nuclei-tags-positive.jsonl")
        self.assertEqual([f.rule_id for f in found], ["query-string-credential"])
        self.assertIn("Captured response body inside a template fixture", found[0].note)
        self.assertIn("confirm it is not a live token", found[0].note)

    def test_a_query_string_in_code_carries_no_such_note(self):
        found = scan_text('url = "https://api.example/x?token=a911645e011396bc6cecf3e83b0704dd06c96f38-json"',
                          path="app.py")
        self.assertEqual([f.rule_id for f in found], ["query-string-credential"])
        self.assertNotIn("Captured response body", found[0].note)


class TestAMalwareSamplePassword(unittest.TestCase):
    """A published sample archive carries a fixed password so nobody runs it by accident."""

    def test_the_published_infected_password_is_quiet(self):
        for value in ("infected", "infected_20260810", "INFECTED-20260810", "malware"):
            line = '   "zip_password": "%s",' % value
            self.assertEqual([f.rule_id for f in scan_text(line, path="bench/captures.json")], [],
                             value)

    def test_a_real_password_under_the_same_field_still_reports(self):
        line = '   "zip_password": "kR8vQ2mX7pL4nT9zB6wJ3sY1",'
        self.assertEqual([f.rule_id for f in scan_text(line, path="bench/captures.json")],
                         ["credential-named-key"])
        line = "const mobileGatewayToken = 'BRAHMA-SECURE-MOBILE-NODE-991A';"
        self.assertEqual([f.rule_id for f in scan_text(line, path="src/a.jsx")],
                         ["credential-named-key"])


class TestAKeyThatIsOnlyAName(unittest.TestCase):
    """A field named "key" holds a header name or a dataset id, not a credential."""

    def test_a_header_name_in_a_vercel_headers_block_is_quiet(self):
        line = '      "key": "X-Content-Type-Options",'
        self.assertEqual([f.rule_id for f in scan_text(line, path="vercel.json")], [])
        line = '      "key": "Strict-Transport-Security",'
        self.assertEqual([f.rule_id for f in scan_text(line, path="vercel.json")], [])

    def test_a_dataset_path_in_an_eval_manifest_is_quiet(self):
        line = '   "key": "kafka.apache.org/users/2024-05",'
        self.assertEqual([f.rule_id for f in scan_text(line, path="eval/manifest.json")], [])

    def test_a_credential_under_a_named_field_still_reports(self):
        self.assertEqual([f.rule_id for f in
                          scan_text('  "key": "' + "AKIA" + "QYLPMN5HHHFPZAM2" + '",',
                                    path="cfg.json")],
                         ["aws-access-key-id"])
        self.assertEqual([f.rule_id for f in
                          scan_text('api_key = "kR8vQ2mX7pL4nT9zB6wJ3sY1"', path="app.py")],
                         ["credential-named-key"])


class TestWhatAFileHolds(unittest.TestCase):
    """A file's name is a hint; its content is the evidence."""

    def test_netrc_is_judged_by_content_not_by_name(self):
        fixture = "machine netrcexample.org\nlogin example-username\npassword example-password\n"
        self.assertEqual([f.rule_id for f in scan_text(fixture, path="tests/fixtures/.netrc")], [])
        real = "machine db.internal\nlogin deploy\npassword kR8vQ2mX7pL4nT9zB6wJ3sY1\n"
        self.assertEqual([f.rule_id for f in scan_text(real, path="tests/fixtures/.netrc")],
                         ["netrc-file"])

    def test_a_url_in_a_docstring_is_documentation(self):
        doc = '    """\n       https://jo%40email.com:a%20secret@muller.de:1234/pa%20th\n    """\n'
        self.assertEqual([f.rule_id for f in scan_text(doc, path="httpx/_urls.py")], [])
        code = 'url = "https://user:kR8vQ2mX7pL4nT9zB6wJ3sY1@db.prod.internal/app"\n'
        self.assertEqual([f.rule_id for f in scan_text(code, path="config.py")],
                         ["generic-password-in-url"])

    def test_a_tree_scan_and_a_pasted_buffer_agree(self):
        """The tree path and the paste path must run the same scanner.

        They used to be two loops, so a fix on one left the other reporting what the fix
        removed: the httpx fixture and docstring were quiet on a paste and loud on a real
        tree scan, and only the tree scan is what a visitor's corpus run measures.
        """
        root = mkcase(prefix="keyhawk-agree-")
        files = {
            "tests/fixtures/.netrc":
                "machine netrcexample.org\nlogin example-username\npassword example-password\n",
            "pkg/_urls.py":
                '    """\n       https://jo%40email.com:a%20secret@muller.de:1234/pa%20th\n    """\n',
            "pkg/settings.py":
                'DB = "postgres://deploy:kR8vQ2mX7pL4nT9zB6wJ3sY1@db.internal/app"\n',
        }
        for rel, body in files.items():
            full = os.path.join(root, rel)
            os.makedirs(os.path.dirname(full), exist_ok=True)
            open(full, "w", encoding="utf-8").write(body)
        tree = sorted((f.rule_id, f.path, f.line) for f in scan_path(root))
        pasted = []
        for rel, body in files.items():
            pasted.extend((f.rule_id, rel, f.line) for f in scan_text(body, path=rel))
        self.assertEqual(tree, sorted(pasted))
        self.assertEqual([r for r, _p, _l in tree], ["database-url"])


if __name__ == "__main__":
    unittest.main()


class TestNarrowings(unittest.TestCase):
    """The three rules narrowed on 2026-12-31, each held from both sides.

    Every case below was a false positive on the sixteen-repository corpus, and each is a shape
    rather than a one-off: a documentation link, a vendor's sample login for a container the tests
    start, and an env file whose content is test filler. Each narrowing is proved by the case it
    removes AND by the case it must keep, because a rule that stops reporting is indistinguishable
    from a rule that was deleted.
    """

    def test_a_documentation_link_is_not_a_credential_named_key(self):
        # pydantic's mkdocs.yml, which maps a page to a path that spells a credential type.
        line = "        'usage/types/secrets.md': 'api/types.md#pydantic.types.Secret'"
        self.assertNotIn("credential-named-key", ids(line))

    def test_a_sample_login_on_a_container_host_is_not_a_finding(self):
        # sqlalchemy's setup.cfg: the login the MSSQL and Oracle images document, on a container.
        for line in ("pymssql = mssql+pymssql://scott:tiger^5HHH@mssql2022:1433/test",
                     "oracle = oracle+oracledb://scott:tiger@oracle23c/freepdb1"):
            self.assertNotIn("generic-password-in-url", ids(line))

    def test_a_sample_login_reached_by_a_resolving_host_is_still_a_finding(self):
        # The same documented user and password on a host that resolves is a deployment, and the
        # narrowing is about the container alias, not about the word "scott".
        line = "endpoint = https://scott:tiger@api.prod.corp.net/v1/items"
        self.assertIn("generic-password-in-url", ids(line, path="setup.cfg"))

    def test_an_env_file_of_test_filler_is_not_reported(self):
        # flask's tests/test_apps/.env, which the corpus called known-real until it was opened.
        text = "FOO=env\nSPAM=1\nEGGS=2\nHAM=火腿\n"
        self.assertNotIn("env-file", ids(text, path="tests/test_apps/.env"))

    def test_an_env_file_holding_a_secret_is_still_reported(self):
        text = "SECRET_KEY=8f4a2b9c1d3e5f60718293a4b5c6d7e8\n"
        self.assertIn("env-file", ids(text, path=".env"))
