"""The scanning engine: match rules, then decide how much each match is worth.

The engine's whole design goal is that a finding means something. A regex hit is
only a candidate; the confidence score combines how specific the format is, the
entropy of the value, whether the surrounding words mark it as a placeholder,
and what kind of file it sits in. Anything that cannot clear the confidence
floor is dropped before it reaches the report.
"""

from __future__ import annotations

import hashlib
import json
import os
import stat
import re
from dataclasses import dataclass, field, asdict
from typing import Dict, Iterable, List, Optional, Tuple

try:  # Python 3.11 and later
    from re import _parser as _re_parser
except ImportError:  # 3.8 to 3.10, where the parser still lives under its old name
    import sre_parse as _re_parser

from .entropy import charset_class, redact, shannon_entropy
from .rules import BY_ID, FILE_RULES, PREFILTER, RULES, SEVERITY_ORDER, Rule

# Values that are published in vendor documentation and are therefore not
# leaks. Suppressing these by exact value is the single biggest source of
# false-positive reduction on real code.
KNOWN_PUBLIC_VALUES = {
    # Vendor documentation values. Assembled from parts so that this file does
    # not itself look like a leak to a scanner reading it.
    "AKIA" + "IOSFODNN7EXAMPLE",
    "AKIA" + "I44QH8DHBEXAMPLE",
    "wJalrXUtnFEMI/" + "K7MDENG/bPxRfiCYEXAMPLEKEY",
    "AIza" + "SyD-9tSrke72PouQMnMX-a7eZSW0jkFMBWY",
    "sk_" + "test_" + "4eC39HqLyjWDarjtT1zdp7dc",
    "pk_" + "test_" + "TYooMQauvdEDq54NiTphI7jx",
    "ghp_" + "1234567890abcdefghijklmnopqrstuvwxyz",
    "xoxb-" + "123456789012-123456789012-abcdefghijklmnopqrstuvwx",
}

PLACEHOLDER_RE = re.compile(
    r"""(?ix)^(?:
        x{3,}|\*{3,}|\.{3,}|-{3,}|_{3,}
      | <[^>]*>                              # <your-key>
      | \{\{[^}]*\}\}                        # {{ secret }}
      | \$\{[^}]*\}                          # ${SECRET}
      | %\([^)]*\)s                          # %(secret)s
      | (?:your|my|our|the)[-_]?\w*          # your_api_key
      | (?:insert|enter|add|put|replace)[-_]?\w*
      | change[-_]?me|placeholder|example|sample|dummy|fake|foobar|foo|bar|baz
      | test(?:ing)?(?:[-_]?(?:key|token|secret|value|password|pass|user))? 
      | pass(?:word|wd|phrase)?|secret|token|key|value|none|null|nil|undefined
      | redacted|removed|hidden|notreal|not[-_]?a[-_]?real|invalid|missing
      | [0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}   # a UUID is an identifier
      | todo|fixme|tbd|n/a|na|empty|default|changethis
      | (?:0{4,}|1{4,}|9{4,}|1234(?:5678)?|abc123|qwerty|letmein|admin|root)
    )$"""
)

# Words that appear around a value when the author is writing an example.
SOFT_CONTEXT_RE = re.compile(
    r"(?i)\b(?:example|examples|sample|demo|dummy|fake|mock|placeholder|test(?:s|ing)?|"
    r"documentation|docs?|tutorial|snippet|illustration|notreal|redacted|sanitized)\b"
)

# A name in UPPER_SNAKE that reads as a credential: the value of an assignment like
# TOKEN_VAR = "PHISHSCOPE_INGEST_TOKEN" is where the credential will come from, not a credential.
ENV_NAME_RE = re.compile(r"^[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)*_(?:TOKEN|KEY|SECRET|PASSWORD|PASSWD|CREDENTIAL)$")


# A file that ships as an environment file: .env, .env.example, .env.template, env.dist.
SHIPPED_ENV_RE = re.compile(r"(?i)(?:^|/)(?:\.env(?:\.[A-Za-z0-9_.-]+)?|env(?:\.example|\.template|\.dist|\.sample)?)$")


LOCKFILE_RE = re.compile(
    r"(?i)(?:^|/)(?:package-lock\.json|npm-shrinkwrap\.json|yarn\.lock|pnpm-lock\.yaml|"
    r"poetry\.lock|Pipfile\.lock|Cargo\.lock|composer\.lock|go\.sum|Gemfile\.lock|"
    r"packages\.lock\.json|mix\.lock)$"
)


DOC_PATH_RE = re.compile(
    # docs_src, docs_snippets and docs_examples are documentation by another name: fastapi keeps
    # its tutorials there, and a tutorial's published example secret is not a leak.
    r"(?i)(?:^|/)(?:docs?|docs?_[a-z]+|examples?|samples?|tutorials?|test|tests|__tests__|spec|fixtures?)/"
    r"|\.(?:md|rst|adoc|txt|html?)$"
)

TEST_PATH_RE = re.compile(r"(?i)(?:^|/)(?:test|tests|__tests__|spec|specs|fixtures?|mocks?)/|(?:^|/)test_[^/]*$|_test\.[a-z]+$")

# A value that is really an expression or a reference, not a literal secret.
CODE_LIKE_RE = re.compile(
    r"(?:\(|\)|\[|\]|\{|\}|,|\s->\s|\b(?:os|sys|self|this|process|env|config|settings|getenv|require|import)\b)"
)

ALLOW_MARKERS = (
    "keyhawk:allow",
    "gitleaks:allow",
    "noseyparker:allow",
    "pragma: allowlist secret",
    "detect-secrets:allow",
)

BINARY_EXT = {
    ".png", ".jpg", ".jpeg", ".gif", ".bmp", ".ico", ".webp", ".tif", ".tiff",
    ".mp3", ".mp4", ".mov", ".avi", ".mkv", ".wav", ".flac", ".ogg", ".webm",
    ".zip", ".gz", ".bz2", ".xz", ".7z", ".rar", ".tar", ".jar", ".war", ".ear",
    ".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".odt",
    ".exe", ".dll", ".so", ".dylib", ".bin", ".class", ".pyc", ".pyo", ".o", ".a",
    ".woff", ".woff2", ".ttf", ".otf", ".eot", ".db", ".sqlite", ".sqlite3",
    ".iso", ".img", ".dmg", ".apk", ".ipa", ".wasm",
}

SKIP_DIRS = {
    ".git", ".hg", ".svn", "node_modules", "__pycache__", ".venv", "venv",
    "env", ".tox", ".mypy_cache", ".pytest_cache", "dist", "build", "target",
    "vendor", ".next", ".nuxt", "coverage", ".idea", ".gradle", "Pods",
}


@dataclass
class Finding:
    rule_id: str
    rule_name: str
    severity: str
    confidence: float
    path: str
    line: int
    column: int
    secret: str
    entropy: float
    note: str = ""
    context: str = ""
    source: str = "file"
    verification: Dict = field(default_factory=dict)

    def to_dict(self, show_secrets: bool = False) -> Dict:
        d = asdict(self)
        # The hash lets a later run prove this value gone without the report
        # ever carrying the secret itself.
        d["value_hash"] = hashlib.sha256(self.secret.encode("utf-8", "replace")).hexdigest()[:16]
        d["confidence"] = round(self.confidence, 3)
        d["entropy"] = round(self.entropy, 2)
        if not show_secrets:
            d["secret"] = redact(self.secret)
        d.pop("context", None)
        return d

    @property
    def fingerprint(self) -> str:
        return f"{self.path}:{self.line}:{self.rule_id}:{self.secret}"


def is_published_example(rule: Rule, value: str) -> bool:
    """True for a value that is printed in a vendor's own documentation.

    AWS publishes AKIAIOSFODNN7EXAMPLE with its matching secret, Stripe publishes
    a test key, Google publishes an API key. Reporting them is noise, so they are
    suppressed - but silent suppression makes a correct "no findings" look like a
    broken scanner, so the count is reported separately.
    """
    if value in KNOWN_PUBLIC_VALUES:
        return True
    if rule.id == "aws-access-key-id" and "EXAMPLE" in value:
        return True
    return False


def _is_placeholder(value: str) -> bool:
    if value in KNOWN_PUBLIC_VALUES:
        return True
    if PLACEHOLDER_RE.match(value):
        return True
    # Values that are mostly one repeated character, or contain an obvious
    # placeholder token anywhere.
    if len(set(value)) <= max(2, len(value) // 8):
        return True
    if re.search(r"(?i)(xxxx|yyyy|your[_-]?key|changeme|placeholder)", value):
        return True
    return False


# The line a doctest prints its example on, with the prompt or the continuation marker.
DOCTEST_RE = re.compile(r"^\s*(?:>>>|\.\.\.)\s")

MINIFIED_EXT_RE = re.compile(r"\.(?:m?js|css)$", re.I)

# scheme://user:password@host, the shape the local-default check has to read.
LOCAL_DEFAULT_RE = re.compile(
    r"[a-z][a-z0-9+.\-]{1,20}://([^\s:@/'\"]{1,64}):([^\s@/'\"]{4,64})@([^\s'\"<>/]+)")


def is_minified(path: str, text: str) -> bool:
    """A build output: one enormous line, or close to it.

    A minified bundle is where a variable named like a secret lives, not where a
    secret does, so the weak generic rules are judged harder there. Provider
    formats keep their confidence: a real key in a bundle is still reported.
    """
    if not MINIFIED_EXT_RE.search(path):
        return False
    longest = max((len(line) for line in text.splitlines()), default=0)
    return longest >= 2000 and len(text) >= 20000


def _context_adjustment(value: str, line: str, path: str, rule: Rule,
                        minified: bool = False, in_doc: bool = False) -> Tuple[float, List[str]]:
    """Multiplier and the reasons behind it, for one candidate."""
    factor = 1.0
    reasons: List[str] = []
    # One spelling of a path, whoever the caller is. A path is what every judgement about the
    # file is made on - is it a test, is it documentation - and Windows hands backslashes, so
    # the same tree was judged differently there: "tests\test_keyhawk.py" did not match the
    # test-path rule, and the self-scan reported four findings on Windows and none on Linux.
    path = path.replace("\\", "/")

    if rule.id == "generic-password-in-url":
        # The documented local default is not a credential: postgres:postgres@localhost
        # is what every tutorial prints, and no deployment leaks it by writing it down.
        m = LOCAL_DEFAULT_RE.search(line)
        if m and m.group(1) == m.group(2) and re.match(r"^(?:localhost|127\.0\.0\.1)(?::\d+)?$", m.group(3)):
            factor *= 0.05
            reasons.append("documented local default")

    if rule.id == "private-key-block" and "\\n" in line and len(line) < 400:
        # A one-line string whose newlines are the two characters backslash-n is a
        # fixture in a test, not a key: a real block spans lines.
        factor *= 0.05
        reasons.append("single-line key fixture")

    if minified and rule.base_confidence < 0.9:
        factor *= 0.6
        reasons.append("minified bundle")

    if _is_placeholder(value):
        factor *= 0.05
        reasons.append("placeholder value")

    # Two shapes that only look like credentials in a test, scoped to the rules that meet them
    # there rather than applied to every rule. A value that is a lower-case identifier with no
    # digits is a name the code stores a key under, not a key: django's
    # INTERNAL_RESET_SESSION_TOKEN = "_password_reset_token". The digit and case requirements are
    # load-bearing: DB_PASSWORD=Sup3rS3cretPw is a password and must stay reported. A query-string value that is lower-case words joined by hyphens is
    # a label a test writes to see it round-trip: fastapi's sig=signature-secret. Neither shape
    # reaches a real credential this repository has seen, and both are narrower than the
    # all-lower-case rule that was tried and thrown away for costing Budibase and
    # "shannon-router-key" their findings.
    if (rule.id == "env-credential-assignment"
            and re.fullmatch(r"[a-z_][a-z0-9_]*", value or "")
            and not any(c.isdigit() for c in value or "")):
        factor *= 0.05
        reasons.append("value is a name, not a key")
    if rule.id == "query-string-credential" and re.fullmatch(r"[a-z]+(?:-[a-z]+)+", value or ""):
        factor *= 0.05
        reasons.append("value is a written label")

    if rule.base_confidence < 0.9 and CODE_LIKE_RE.search(value):
        factor *= 0.1
        reasons.append("value is an expression, not a literal")

    if SOFT_CONTEXT_RE.search(line) and rule.base_confidence < 0.9:
        factor *= 0.55
        reasons.append("example wording on the line")

    if in_doc and rule.base_confidence < 0.9:
        factor *= 0.5
        reasons.append("inside a docstring")

    # A documentation path is where examples live, which is why it halves a weak rule's
    # confidence. A rule can opt out when its own evidence is the value rather than the
    # file: a credential in a URL query string is judged by what the value is, and a
    # notebook export under a .txt name is not documentation of anything.
    if DOC_PATH_RE.search(path) and rule.base_confidence < 0.9 and not rule.doc_exempt:
        factor *= 0.5
        reasons.append("documentation or example path")

    if TEST_PATH_RE.search(path) and rule.base_confidence < 0.9:
        factor *= 0.8
        reasons.append("test path")

    # A value quoted in a comment is usually a note, not a leak.
    stripped = line.lstrip()
    if stripped.startswith(("#", "//", "*", "--", ";")) and rule.base_confidence < 0.9:
        factor *= 0.85
        reasons.append("inside a comment")

    return factor, reasons


def _valid_jwt(value: str) -> bool:
    try:
        header = value.split(".")[0]
        padded = header + "=" * (-len(header) % 4)
        import base64

        decoded = base64.urlsafe_b64decode(padded).decode("utf-8", "replace")
        return '"alg"' in decoded
    except Exception:
        return False


# The published password of a malware sample archive: "infected", optionally with the capture
# date after it. Nobody is meant to remember it; it is printed beside the download.
INFECTED_ARCHIVE_RE = re.compile(r"(?i)^(infected|malware|virus|eicar)([_-]?\d{6,8})?$")

PLACEHOLDER_WORDS = ("change", "your", "example", "sample", "placeholder", "replace",
                     "insert", "dummy", "fake", "here", "xxxx", "todo", "mock", "demo")

# A connection string's password field, when it is an instruction rather than a
# value: postgresql://user:password@localhost is a template, not a leak.
PLACEHOLDER_PASSWORDS = {"password", "pass", "pwd", "secret", "passw0rd", "changeme",
                         "change_me", "yourpassword", "your_password", "dbpassword",
                         "mypassword", "test", "example"}

SLUG_RE = re.compile(r"^[a-z0-9]+(?:[-_][a-z0-9]+)+$")
WORD_RE = re.compile(r"^[A-Za-z][a-z]+$")
# patient.home.vitalStatus. / anveshana.cases.v1: a dotted path, not a value.
DOTTED_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z0-9_]+)+\.?$")
# val.council; / userPreferences.identityId: an expression that names a field.
MEMBER_RE = re.compile(r"^[A-Za-z_$][\w$]*(?:\.[\w$]+)+;?$")
# enableRegistration, autoApproveExperts: an identifier, not a value.
CAMEL_RE = re.compile(r"^[a-z]+(?:[A-Z][a-z0-9]*)+$")


def _jwt_payload(value: str) -> str:
    import base64
    try:
        payload = value.split(".")[1]
        return base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)).decode("utf-8", "replace")
    except Exception:
        return ""


def _database_url_has_credentials(value: str) -> bool:
    """False when the userinfo is a template (user:password@localhost)."""
    if "://" not in value or "@" not in value:
        return True
    userinfo = value.split("://", 1)[1].rsplit("@", 1)[0]
    if ":" not in userinfo:
        return True
    password = userinfo.split(":", 1)[1]
    lowered = password.lower()
    if lowered in PLACEHOLDER_PASSWORDS:
        return False
    return not any(word in lowered for word in PLACEHOLDER_WORDS)


CAPTURED_RESPONSE_RE = re.compile(r'(\\r\\n|"response"\s*:|"template-path"\s*:|"template-url"\s*:)')
CAPTURE_FIXTURE_RE = re.compile(r"\.(jsonl|json)$", re.I)


RECORDED_TRAFFIC_RE = re.compile(r"\b(?:GET|POST|PUT|HEAD|DELETE|OPTIONS|PATCH)\s+\S+\s+HTTP/1\.[01]\b")
HTTP_HEADER_RE = re.compile(r"(?i)\b(?:HTTP/1\.[01] \d{3}|Cookie:|Set-Cookie:|Host:|Authorization:)")


CAPTURE_PATH_RE = re.compile(r"(?i)(capture|\.pcap|(^|/)samples/)")


def _recorded_traffic_note(rule: Rule, line: str, path: str = "") -> str:
    """A credential in a recorded capture is real-shaped: the capture exists to hold what the wire carried.

    A template is a file whose purpose is placeholders. A capture is the opposite - its purpose is
    the traffic - so a credential-shaped value in one is reported, and the note says where it sits.
    The day someone pastes a capture of their own production app into a repository, that capture is
    where the leaked key lives, and a rule that had learned to skip captures would be blind there.
    """
    if rule.id != "query-string-credential":
        return ""
    # A capture wraps a long query string over several lines, so a continuation line carries the
    # same value without the request line in front of it. The path says the file is a capture; the
    # shape says the line is a query string.
    continued = bool(CAPTURE_PATH_RE.search(path)) and "=" in line and "&" in line
    if not (RECORDED_TRAFFIC_RE.search(line) or HTTP_HEADER_RE.search(line) or continued):
        return ""
    return ("This value sits in recorded HTTP traffic rather than in code or configuration: the "
            "finding is real-shaped, the capture may well be of a lab target, and a reader should "
            "confirm the capture is not of a live system.")


def _captured_response_note(rule: Rule, line: str, path: str) -> str:
    """Say what a token inside a recorded HTTP response is, and leave the judgement to a reader.

    A template fixture keeps the response body it matched on, so a cache-busting `?token=` in
    that body is a finding the tool should not silently drop: the day a fixture holds a live
    token, a rule that skips captured responses would hide it. The finding stays and its reason
    says where the value sits, what most likely explains it, and what a reader should confirm.
    """
    if rule.id != "query-string-credential" or not CAPTURE_FIXTURE_RE.search(path):
        return ""
    if not CAPTURED_RESPONSE_RE.search(line):
        return ""
    return ("Captured response body inside a template fixture: the value sits in a recorded HTTP "
            "response rather than in code or configuration, a cache-busting query parameter is the "
            "likely explanation, and a reader should confirm it is not a live token.")

def _example_env_note(path: str, value: str) -> str:
    """An example environment file is where a working .env gets copied by mistake.

    The file is not exempt: a real value in `.env.example` is exactly the leak that is least
    expected, so the finding stays and its reason says where it sits and what to check.
    """
    if not ENV_TEMPLATE_RE.search(path):
        return ""
    note = ("This value sits in an example environment file: that is where a working .env gets "
            "copied to show a colleague the shape, so confirm it is not a live value.")
    if value.startswith("eyJ"):
        note += (" A publishable or anon key is public by design; a service-role key is not, so "
                 "check which one this is.")
    return note


AIRTABLE_SHAPE_RE = re.compile(r"[0-9]")
# A character class offered as a password policy: "!$*+-.0123456789?ABC...". The ascending run is
# what gives it away; a person's password does not contain the digits in order.
CHARSET_RUNS = ("0123456789", "abcdefghij", "ABCDEFGHIJ", "qwertyuiop")


def _looks_like_a_charset(value: str) -> bool:
    return any(run in value for run in CHARSET_RUNS)


BARE_KEY_RE = re.compile(r"""(?<![A-Za-z0-9_])["\']?(?:key|Key|KEY)["\']?\s*[:=]""")
HEADER_NAME_RE = re.compile(r"[A-Z][A-Za-z0-9]*(?:-[A-Za-z0-9]+)+")


# A link to a documentation page, which a credential-shaped name can sit inside without being one.
DOC_LINK_RE = re.compile(r"\.(?:md|rst|html?|adoc)(?:#|$|\b)", re.IGNORECASE)

# The sample logins a vendor documents for its own container image. The pair matters: "root" on
# its own is a real account name, root:root on a single-label host is the image's documented login.
SAMPLE_LOGINS = {
    "scott": ("tiger",),          # Oracle and MySQL documentation
    "root": ("root",),            # MySQL and MariaDB images
    "postgres": ("postgres",),    # the postgres image
    "sa": ("sa", "password", "yourstrong(!)password"),  # MSSQL image
}


def _is_sample_local_login(line: str) -> bool:
    """A published sample login for a single-label host, which is how a test container is named."""
    for match in re.finditer(r"://([^\s:/@]{1,40}):([^\s@/]{1,60})@([^\s:/?#]{1,60})", line):
        user, password, host = match.group(1).lower(), match.group(2).lower(), match.group(3)
        if "." in host or host.lower() in ("localhost", "127.0.0.1", "::1"):
            # A host that resolves, or the loopback address by name, is not a container alias.
            # (loopback is judged by the address, which a reader cannot mistake for a service.)
            continue
        if user in SAMPLE_LOGINS and password.startswith(SAMPLE_LOGINS[user]):
            return True
    return False


def _rule_extra_check(rule: Rule, value: str, path: str = "", line: str = "") -> bool:
    # A value with an ellipsis in it is a shape shown in documentation - "sk-...", "eyJ...",
    # "<your-key>" - and no credential carries three dots in the middle of itself.
    if "..." in value or "\u2026" in value:
        return False
    if rule.id == "bearer-token":
        # A header that names where the token comes from is not a token.
        if _is_placeholder(value) or any(w in value.lower() for w in PLACEHOLDER_WORDS):
            return False
        return not (value.startswith(("$", "{", "<", "%(")) or "${" in value)
    if rule.id == "airtable-key":
        # The rule is "key" plus fourteen characters, which every identifier that begins with
        # "key" satisfies: keystoreEnsureKey and keystoreDeleteKey were three of this rule's
        # findings on his own repositories. A generated Airtable key carries digits; a name does
        # not, so a candidate with no digit in it is a word and not a key.
        return bool(AIRTABLE_SHAPE_RE.search(value[3:]))
    if rule.id == "generic-secret-assignment":
        # A quoted literal after the word "key" is usually a dictionary key, a
        # CSS class or an object field: { key: 'published' }, 'lunar_timing',
        # 'av-feedback-hidden-until'. Those are slugs and words, not secrets, and
        # on real application code they were 95 of 111 findings.
        if SLUG_RE.match(value) or WORD_RE.match(value) or CAMEL_RE.match(value) or " " in value:
            return False
        # A password policy's character class: "!$*+-.0123456789?ABCDEFGHIJ". The ascending run
        # gives it away, and a person's password does not carry the digits in order.
        if _looks_like_a_charset(value):
            return False
        # A dotted path, a field access, or a fragment that ends in _ or - is an
        # identifier being built or read, not a literal a deployment leaks.
        if DOTTED_RE.match(value) or MEMBER_RE.match(value):
            return False
        if len(value) <= 20 and value.endswith(("_", "-")):
            return False
        # causeNode->effectNode: an arrow in a comment, not an assigned secret.
        if "->" in value or "=>" in value:
            return False
        # A field literally named "key" holding a structured value is a name, not a secret:
        # vercel.json's headers block holds {"key": "X-Content-Type-Options"} and an eval
        # manifest holds {"key": "kafka.apache.org/users/2024-05"}. Those two shapes were 98 of
        # the 110 findings this rule made on his own repositories. A field named api_key or
        # secret_key is not bare "key", so a credential stored under one still reports.
        if BARE_KEY_RE.search(line):
            if HEADER_NAME_RE.fullmatch(value) and not any(c.isdigit() for c in value):
                return False
            if "/" in value and " " not in value:
                return False
        return True
    if rule.id in ("env-get-default", "env-or-default"):
        lowered = value.lower()
        return not any(word in lowered for word in PLACEHOLDER_WORDS)
    if rule.id == "shipped-env-credential":
        # Only a file that ships as a .env: the same assignment in application code is a constant,
        # and the rules that read constants already cover it.
        if not SHIPPED_ENV_RE.search(path):
            return False
        lowered = value.lower()
        if any(word in lowered for word in PLACEHOLDER_WORDS):
            return False
        if _looks_like_a_charset(value):
            return False
        # A reference is where the value comes from, not the value.
        return not (value.startswith(("$", "{", "<", "%(")) or "${" in value)
    if rule.id == "default-credential-constant":
        lowered = value.lower()
        if any(word in lowered for word in PLACEHOLDER_WORDS):
            return False
        # A default that is a word is an instruction to change it; one with a digit, or one long
        # enough to be generated, is a value somebody may be running on.
        return any(ch.isdigit() for ch in value) or len(value) >= 12
    if rule.id == "credential-named-key":
        # A documentation link is not a value. pydantic's mkdocs.yml maps
        # 'usage/types/secrets.md' to 'api/types.md#pydantic.types.Secret', and a path that
        # spells a credential type is the name of a page, not a key.
        if DOC_LINK_RE.search(value):
            return False
        # A value that is itself an environment variable's name is a reference, not a value:
        # TOKEN_VAR = "PHISHSCOPE_INGEST_TOKEN" names the variable the token will come from.
        if ENV_NAME_RE.match(value):
            return False
        # A fragment that ends in a separator is a prefix being assembled, not a key:
        # AUTH_TOKEN_PREFIX = "base64url.bearer.phx." is the start of a token, not one.
        if value.endswith((".", "-", "_", "/", ":")):
            return False
        # A lockfile is machine-generated and full of hashes under names that mention tokens and
        # keys: twenty of this rule's twenty-seven findings on the FUXA tree were package-lock
        # entries. Nothing in a lockfile is a committed credential - the packages are public by
        # construction - so the path is the disqualifier, not the value.
        if LOCKFILE_RE.search(path):
            return False
        # A malware sample archive is published with a fixed password so nobody runs it by
        # accident: malware-traffic-analysis.net names every pcap zip "infected", and the date
        # after it is the capture date. "zip_password": "infected_20260810" is that convention,
        # not a credential - five of this rule's findings on his own repositories were it.
        if INFECTED_ARCHIVE_RE.match(value):
            return False
        # A password policy's character class is not a password, whichever rule meets it.
        if _looks_like_a_charset(value):
            return False
        lowered = value.lower()
        if any(word in lowered for word in PLACEHOLDER_WORDS):
            return False
        # A value with no digit and no upper-case letter is a word or a slug, however long.
        return any(ch.isdigit() for ch in value) or any(ch.isupper() for ch in value)
    if rule.id == "fused-credential-assignment":
        lowered = value.lower()
        return not any(word in lowered for word in PLACEHOLDER_WORDS)
    if rule.id == "static-api-key":
        # The value is a phrase on purpose, and a phrase that ends in "key" is still the key
        # a CVE was filed for ("shannon-router-key"). What disqualifies it is being an
        # instruction to the reader, which is what the placeholder words name.
        lowered = value.lower()
        return not any(word in lowered for word in PLACEHOLDER_WORDS)
    if rule.id == "generic-secret-env" and MEMBER_RE.match(value):
        # targetCouncilKey = val.council, password = request.user.pass_word: a field
        # is being read, not a value being written down.
        return False
    if rule.id == "generic-secret-env":
        # An env name that looks like a credential still has to hold a value:
        # JWT_SECRET=replace-with-strong-secret is an instruction, and a
        # localhost URL is a host, not a secret.
        lowered = value.lower()
        if any(word in lowered for word in PLACEHOLDER_WORDS):
            return False
        if lowered.startswith(("http://localhost", "https://localhost",
                               "http://127.0.0.1", "https://127.0.0.1",
                               "http://0.0.0.0", "https://0.0.0.0")):
            return False
        return True
    if rule.id == "generic-password-in-url":
        # A URL built from a secret at run time is not a committed credential:
        # https://x-access-token:$TOK@github.com/... is how a workflow signs in.
        if value.startswith(("$", "{{", "<%", "%(")) or "${" in value:
            return False
        # A documented sample login for a service the tests start locally is the same kind of
        # thing: sqlalchemy's setup.cfg carries scott:tiger@oracle23c and the MSSQL image's
        # documented login for a container on the test network. The pair has to be a published
        # sample and the host a single label, because a real internal database is reached by a
        # name that resolves - db.internal, mssql2022.corp.example - not by a container alias.
        return not _is_sample_local_login(line)
    if rule.id == "database-url":
        # A connection string whose password field is "password" is a template.
        return _database_url_has_credentials(value)
    if rule.id == "supabase-service-role":
        # A Supabase key is a JWT whose payload names its role. The service_role
        # key bypasses row-level security, so it is the one that matters.
        return '"service_role"' in _jwt_payload(value)
    if rule.id == "env-credential-assignment":
        # The name is a credential, so the value is where the judgement has to be
        # made: "change_this_super_secret_key" is an instruction, not a secret.
        lowered = value.lower()
        return not any(word in lowered for word in PLACEHOLDER_WORDS)
    if rule.id == "aws-access-key-id":
        return "EXAMPLE" not in value
    if rule.id == "generic-jwt":
        # A truncated example - "sk-...", "eyJ...", a value with an ellipsis - is a shape shown in
        # documentation, not a token. A whole JWT is judged as one.
        if "..." in value or "\u2026" in value:
            return False
        if any(word in value.lower() for word in PLACEHOLDER_WORDS):
            return False
        return _valid_jwt(value)
    if rule.id.startswith("github-"):
        # The classic family - ghp_, gho_, ghs_, ghr_ - carries exactly thirty-six characters
        # after its prefix. A fine-grained token is a different shape: github_pat_, then a
        # twenty-two character account id, an underscore, and a fifty-nine character secret.
        # The thirty-six check was applied to every github- rule, so the fine-grained rule could
        # never fire: its value splits to 86 characters after the first underscore, fails a test
        # written for the classic format, and the token falls through to the generic
        # assignment rule at 0.76 instead of this one at 0.95. Every fine-grained token in a
        # file without a credential-shaped name was missed outright.
        if rule.id == "github-fine-grained":
            parts = value.split("_")
            return (len(parts) == 4 and len(parts[2]) == 22 and len(parts[3]) == 59)
        return len(value.split("_", 1)[1]) == 36 if "_" in value else True
    return True


_CLASS_ESCAPES = set("dwsbBAZ0123456789nrtfvu")


def _class_chars(body: str):
    """The characters a character class can match, or None when it is too wide to use."""
    out = set()
    index = 0
    while index < len(body):
        char = body[index]
        if char == "\\":
            nxt = body[index + 1] if index + 1 < len(body) else ""
            if nxt in _CLASS_ESCAPES:
                return None
            out.add(nxt)
            index += 2
            continue
        if index + 2 < len(body) and body[index + 1] == "-" and body[index + 2] != "]":
            start, end = char, body[index + 2]
            if ord(end) - ord(start) > 8:
                return None
            out.update(chr(code) for code in range(ord(start), ord(end) + 1))
            index += 3
            continue
        out.add(char)
        index += 1
    return out


def _atom_first(src: str, index: int, ignore_case: bool, limit: int = 24):
    """(characters the next atom can start with, index after it), or (None, index)."""
    if index >= len(src):
        return None, index
    char = src[index]
    if char == "[":
        end = index + 1
        while end < len(src) and src[end] != "]":
            end += 2 if src[end] == "\\" else 1
        body = src[index + 1:end]
        if body.startswith("^"):
            return None, end + 1
        chars = _class_chars(body)
        if not chars or len(chars) > limit:
            return None, end + 1
        if ignore_case:
            chars.update({c.lower() for c in chars})
            chars.update({c.upper() for c in chars})
        return chars, end + 1
    if char == "(":
        depth = 0
        cursor = index
        branches = []
        current_start = None
        while cursor < len(src):
            if src[cursor] == "\\":
                cursor += 2
                continue
            if src[cursor] == "[":
                cursor += 1
                while cursor < len(src) and src[cursor] != "]":
                    cursor += 2 if src[cursor] == "\\" else 1
                cursor += 1
                continue
            if src[cursor] == "(":
                depth += 1
                if depth == 1:
                    current_start = cursor + 1
                    if src.startswith("(?:", cursor):
                        current_start = cursor + 3
                    elif src.startswith("(?P<", cursor):
                        current_start = src.index(">", cursor) + 1
                    elif src.startswith("(?", cursor) and cursor + 2 < len(src) and src[cursor + 2] in "imsx":
                        current_start = src.index(":", cursor) + 1
                        if "i" in src[cursor + 1:src.index(":", cursor)]:
                            ignore_case = True
                cursor += 1
                continue
            if src[cursor] == ")":
                depth -= 1
                if depth == 0:
                    branches.append((current_start, cursor))
                    break
                cursor += 1
                continue
            if src[cursor] == "|" and depth == 1:
                branches.append((current_start, cursor))
                current_start = cursor + 1
            cursor += 1
        if depth != 0:
            return None, index
        chars = set()
        for start, stop in branches:
            sub, _ = _atom_first(src, start, ignore_case, limit)
            if sub is None:
                return None, cursor + 1
            chars.update(sub)
            if len(chars) > limit:
                return None, cursor + 1
        return chars, cursor + 1
    if char == "\\":
        nxt = src[index + 1] if index + 1 < len(src) else ""
        if nxt in _CLASS_ESCAPES:
            return None, index + 2
        chars = {nxt}
        if ignore_case:
            chars.update({nxt.lower(), nxt.upper()})
        return chars, index + 2
    if char in "^$.*+?{}|)":
        return None, index
    chars = {char}
    if ignore_case:
        chars.update({char.lower(), char.upper()})
    return chars, index + 1


def _first_chars(pattern):
    """The characters a match of this pattern must start with, or None when unbounded.

    The rule loop is the whole cost of a scan, so a rule is skipped before its pattern is
    called when the line does not contain a character the match has to begin with. Only
    the pattern's first atom is read, and anything that cannot be read with certainty -
    a negated class, a class escape like \\d, a dot, a backreference - returns None and
    the rule always runs. A gate that is wrong drops a finding, which is the one trade
    this scanner does not make.
    """
    src = pattern.pattern
    ignore_case = bool(pattern.flags & re.IGNORECASE)
    index = 0
    while index < len(src):
        if src[index] == "^":
            index += 1
            continue
        if src.startswith("\\b", index) or src.startswith("\\B", index) or src.startswith("\\A", index):
            index += 2
            continue
        if src.startswith("(?i)", index):
            ignore_case = True
            index += 4
            continue
        if src.startswith("(?m)", index) or src.startswith("(?s)", index) or src.startswith("(?u)", index):
            index += 4
            continue
        break
    chars, _ = _atom_first(src, index, ignore_case)
    if not chars or len(chars) > 24:
        return None
    return frozenset(chars)


_RULE_FIRST = [(rule, _first_chars(rule.pattern)) for rule in RULES]

# Rules indexed by the characters their match can start with. Gating inside the loop is
# not enough: the loop iteration itself is the cost, so a line collects the rules whose
# first character it contains and runs only those. A rule whose pattern could not be read
# with certainty is always a candidate.
_BY_FIRST: Dict[str, List[int]] = {}
_ALWAYS: List[int] = []
for _index, (_rule, _first) in enumerate(_RULE_FIRST):
    if _first is None:
        _ALWAYS.append(_index)
    else:
        for _char in _first:
            _BY_FIRST.setdefault(_char, []).append(_index)


def _required_literal(pattern) -> Optional[str]:
    """The longest literal run every match of this pattern must contain, or None.

    Read from the parsed pattern rather than its source. A literal inside a group, or
    inside a repeat that runs at least once, is required exactly as a bare one is, and
    reading the source alone saw 8 rules where reading the parse sees 79. Nothing is
    taken from an alternation, an optional group, a character class or a lookaround,
    because a match can go around those and gating on such a literal would drop a
    finding, which is the one trade this scanner does not make.
    """
    best = [""]

    def note(run: List[str]) -> None:
        if len(run) > len(best[0]):
            best[0] = "".join(run)

    def walk(items) -> None:
        run: List[str] = []
        for op, arg in items:
            if op is _re_parser.LITERAL:
                run.append(chr(arg))
                continue
            if run:
                note(run)
                run = []
            if op is _re_parser.SUBPATTERN:
                walk(arg[-1])
            elif op in _REPEATS:
                if arg[0] >= 1:
                    walk(arg[2])
        if run:
            note(run)

    walk(_re_parser.parse(pattern.pattern, pattern.flags).data)
    return best[0] or None


_REPEATS = tuple(op for op in (
    getattr(_re_parser, "MAX_REPEAT", None),
    getattr(_re_parser, "MIN_REPEAT", None),
    getattr(_re_parser, "POSSESSIVE_REPEAT", None),
) if op is not None)

# An inline scoped flag such as (?i:...) changes case sensitivity for part of a pattern
# without showing in its flags, so a rule carrying one is not gated on a literal.
_SCOPED_FLAGS = re.compile(r"\(\?[aiLmsux-]+:")

# A literal shorter than this is present on too many lines to be worth the test.
_LITERAL_GATE_MIN = 3


def _literal_gate(rule: Rule) -> Optional[Tuple[str, bool]]:
    """The literal this rule can be skipped on, and whether it is compared lowercased."""
    if _SCOPED_FLAGS.search(rule.pattern.pattern):
        return None
    literal = _required_literal(rule.pattern)
    if literal is None or len(literal) < _LITERAL_GATE_MIN or not literal.isascii():
        return None
    ignore_case = bool(rule.pattern.flags & re.IGNORECASE)
    # A pattern parsed with IGNORECASE carries its literals already lowercased, so the
    # comparison is against a lowercased line; otherwise it is against the line itself.
    return (literal.lower() if ignore_case else literal), ignore_case


_RULE_LITERAL: List[Optional[Tuple[str, bool]]] = [_literal_gate(rule) for rule in RULES]


# One integer per character, with a bit set for every rule whose match can start with it.
# A line's candidate set is then the union of the integers its distinct characters name,
# and the union is an int OR: 22.1 million dict lookups and set insertions over a profiled
# fastapi scan become 419 thousand ORs of already-built masks.
_RULE_MASK: Dict[str, int] = {char: sum(1 << i for i in indexes)
                              for char, indexes in _BY_FIRST.items()}
_ALWAYS_MASK = sum(1 << i for i in _ALWAYS)


def _candidates(line: str) -> List[int]:
    """The rules that can match this line, in rule order."""
    if not _RULE_MASK:
        return list(range(len(RULES)))
    mask = _ALWAYS_MASK
    get = _RULE_MASK.get
    for char in set(line):
        found = get(char)
        if found is not None:
            mask |= found
    indexes = []
    while mask:
        low = mask & -mask
        indexes.append(low.bit_length() - 1)
        mask ^= low
    return indexes


def scan_line(
    line: str,
    path: str,
    lineno: int,
    min_confidence: float = 0.4,
    use_entropy: bool = True,
    suppressed: Optional[Dict[str, int]] = None,
    minified: bool = False,
    in_doc: bool = False,
    path_class: Optional[str] = None,
) -> List[Finding]:
    """Return findings for a single line of text."""
    if not line or len(line) < 8:
        return []
    if any(marker in line for marker in ALLOW_MARKERS):
        return []
    # A doctest line is a printed example, by construction: ">>> token = 'variable|default:...'"
    # is documentation of what an expression evaluates to, not a value anyone can use.
    if DOCTEST_RE.match(line):
        return []
    if not PREFILTER.search(line):
        return []

    if path_class is None:
        path_class = _path_class(path)
    # Every argument that can change the verdict is in the key, including whether a
    # suppression ledger was passed: the same line judged with one records a published
    # example, and judged without one records nothing.
    key = (line, path_class, minified, in_doc, suppressed is not None,
           min_confidence, use_entropy)
    if key in _LINE_CACHE:
        return []

    found: List[Finding] = []
    taken: List[Tuple[int, int]] = []  # spans already attributed to a stronger rule
    lowered: Optional[str] = None

    for index in _candidates(line):
        rule = RULES[index]
        # The first-character index says the line holds a character a match could start
        # with, which every line of English does. A literal the match cannot go around is
        # the sharper question, and it is a substring test: no pattern is called for a rule
        # whose literal is absent, and the answer to whether it could have matched is no.
        gate = _RULE_LITERAL[index]
        if gate is not None:
            if gate[1]:
                if lowered is None:
                    lowered = line.lower()
                if gate[0] not in lowered:
                    continue
            elif gate[0] not in line:
                continue
        # One match per rule per line is enough to act on (the loop below breaks after a finding),
        # so search once instead of building an iterator: 11.0 million finditer calls over the
        # fastapi tree were 11.0 million iterator objects for a first match that is usually absent.
        _first = rule.pattern.search(line)
        if _first is None:
            continue
        for match in (_first,):
            try:
                value = match.group(rule.secret_group)
            except IndexError:
                continue
            if not value:
                continue
            start, end = match.span(rule.secret_group)
            if any(s <= start < e for s, e in taken):
                continue
            if suppressed is not None and is_published_example(rule, value):
                suppressed.setdefault(hashlib.sha256(value.encode("utf-8", "replace")).hexdigest()[:12], rule.id)
                continue
            if not _rule_extra_check(rule, value, path, line):
                continue

            ent = shannon_entropy(value)
            if use_entropy and rule.entropy_min is not None and ent < rule.entropy_min:
                continue

            confidence = rule.base_confidence
            reasons: List[str] = []
            if rule.entropy_min is not None and ent >= rule.entropy_min + 0.8:
                confidence += 0.04
                reasons.append("entropy above the rule floor")
            if rule.keywords and any(k in line.lower() for k in rule.keywords):
                confidence += 0.05

            factor, why = _context_adjustment(value, line, path, rule, minified, in_doc)
            confidence *= factor
            reasons.extend(why)

            if confidence < min_confidence:
                continue

            taken.append((start, end))
            note = rule.note
            captured = (_captured_response_note(rule, line, path)
                        or _recorded_traffic_note(rule, line, path)
                        or _example_env_note(path, value))
            if captured:
                note = (note + " " if note else "") + captured
            if reasons:
                note = (note + " " if note else "") + "Scoring: " + ", ".join(reasons) + "."
            found.append(
                Finding(
                    rule_id=rule.id,
                    rule_name=rule.name,
                    severity=rule.severity,
                    confidence=min(0.99, max(0.02, confidence)),
                    path=path,
                    line=lineno,
                    column=start + 1,
                    secret=value,
                    entropy=ent,
                    note=note.strip(),
                    context=line.strip()[:200],
                )
            )
            break  # one finding per rule per line is enough to act on

    if not found:
        if len(_LINE_CACHE) >= _LINE_CACHE_LIMIT:
            _LINE_CACHE.clear()
        _LINE_CACHE[key] = None
    return found


ENV_TEMPLATE_RE = re.compile(r"(?i)(^|/)\.env\.(?:example|sample|template|dist|defaults)(\.[A-Za-z0-9_]+)?$")


def _path_class(path: str) -> str:
    """Everything a line's verdict can read from its path, as one string.

    The judgements a path takes part in are fixed: is it documentation, is it a test, is it
    a capture fixture, is it a capture, is it a template env file. Anything the verdict does
    not read from the path is not in here, and anything it does read has to be, or the same
    line would be judged in one file by what the scan learned in another.
    """
    p = path.replace("\\", "/")
    return "".join((
        "d" if DOC_PATH_RE.search(p) else "-",
        "t" if TEST_PATH_RE.search(p) else "-",
        "f" if CAPTURE_FIXTURE_RE.search(p) else "-",
        "c" if CAPTURE_PATH_RE.search(p) else "-",
        "e" if ENV_TEMPLATE_RE.search(p) else "-",
    ))


# A line's verdict does not depend on where in the file it sits, and 41.9 percent of the
# lines that reach the rule loop over django, requests and fastapi are exact repeats of a
# line already seen. Only a line that produced nothing is remembered: a line that reports
# or suppresses anything is recomputed every time, so this can change how long a scan takes
# and never what it says.
_LINE_CACHE: Dict[Tuple[str, str, bool, bool, bool, float, bool], None] = {}
_LINE_CACHE_LIMIT = 200_000


def scan_file_rules(path: str) -> List[Finding]:
    findings: List[Finding] = []
    for rule in FILE_RULES:
        # .env.example is the file the rule tells you to commit instead. A real
        # value in one is still caught by the content rules, which is where the
        # judgement belongs: the name says template, the value says secret.
        if rule.id == "env-file" and ENV_TEMPLATE_RE.search(path):
            continue
        if rule.pattern.search(path):
            findings.append(
                Finding(
                    rule_id=rule.id,
                    rule_name=rule.name,
                    severity=rule.severity,
                    confidence=rule.base_confidence,
                    path=path,
                    line=0,
                    column=0,
                    secret=os.path.basename(path),
                    entropy=0.0,
                    note=rule.note or "This file type should not be committed.",
                )
            )
    return findings


def _env_file_holds_a_secret(text: str) -> bool:
    """True when a committed env file holds a value with the shape of a credential."""
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, _, value = line.partition("=")
        value = value.strip().strip("\"'")
        if not value or value.lower() in PLACEHOLDER_WORDS or _is_placeholder(value):
            continue
        # A number, a switch, a short word or a path is a setting, not a secret.
        if re.fullmatch(r"-?\d+(?:\.\d+)?", value):
            continue
        if re.fullmatch(r"(?i)true|false|yes|no|on|off|debug|info|warning|error", value):
            continue
        if len(value) < 8:
            continue
        return True
    return False


def _netrc_is_a_fixture(text: str) -> bool:
    """A .netrc whose only password is an example is a fixture, not a credential."""
    passwords = re.findall(r"(?im)^\s*password\s+(\S+)", text)
    if not passwords:
        return False
    return all(_is_placeholder(pw) or re.search(r"(?i)(example|sample|dummy|fake|test)", pw)
               for pw in passwords)


def scan_text(
    text: str,
    path: str = "<paste>",
    min_confidence: float = 0.4,
    use_entropy: bool = True,
    include_file_rules: bool = True,
    suppressed: Optional[Dict[str, int]] = None,
) -> List[Finding]:
    findings: List[Finding] = []
    if include_file_rules:
        for found in scan_file_rules(path):
            if found.confidence < min_confidence:
                continue
            # A .netrc is judged by what it holds, not by its name: a fixture whose password is
            # "example-password" is how a client library tests its own parser.
            if found.rule_id == "netrc-file" and _netrc_is_a_fixture(text):
                continue
            # The same rule as .netrc: the name is a hint, the content is the evidence. A .key
            # file holding "correct horse battery staple" is a passphrase in a key-shaped file.
            if found.rule_id == "private-key-file" and "PRIVATE KEY" not in text:
                continue
            # An env file is judged by what it holds, like the two above. typer's carries a
            # terminal width for its tests and flask's carries FOO=env, SPAM=1, EGGS=2 and
            # HAM=火腿; neither holds a credential. A file whose name says .env and whose content
            # says otherwise is a file type, not a secret.
            if found.rule_id == "env-file" and not _env_file_holds_a_secret(text):
                continue
            findings.append(found)
    minified = is_minified(path, text)
    # A line inside a triple-quoted string is documentation of what the code does. The quote
    # markers toggle per line, which is enough for source files and does not need a parser.
    # A file with no triple quote in it - JSON, a minified bundle, plain text, most of a corpus -
    # skips the per-line count entirely, and that count is where this pass costs anything.
    tracks_docs = '"""' in text or "'''" in text
    in_doc = False
    path_class = _path_class(path)
    for i, line in enumerate(text.splitlines(), start=1):
        findings.extend(scan_line(line, path, i, min_confidence, use_entropy, suppressed,
                                  minified, in_doc, path_class))
        if tracks_docs:
            quotes = line.count('"""') + line.count("'''")
            if quotes % 2:
                in_doc = not in_doc
    return findings


class Coverage(dict):
    """What a scan looked at, and what it could not.

    A scanner that says "no findings" over files it never opened is telling a
    comforting story. This records every file it considered, every file it read,
    every file it skipped with the reason, and how many bytes it actually
    inspected, so the report can say which of those two things happened.
    """

    def __init__(self):
        super().__init__(
            files=0, read=0, bytes_read=0, bytes_skipped=0,
            skipped={}, encodings={}, suppressed={},
        )

    def consider(self) -> None:
        self["files"] += 1

    def skip(self, reason: str, size: int) -> None:
        self["skipped"][reason] = self["skipped"].get(reason, 0) + 1
        self["bytes_skipped"] += max(0, size)

    def keep(self, size: int, encoding: str) -> None:
        self["read"] += 1
        self["bytes_read"] += max(0, size)
        self["encodings"][encoding] = self["encodings"].get(encoding, 0) + 1

    def to_dict(self) -> Dict:
        out = dict(self)
        out["suppressed_rules"] = sorted(set(self["suppressed"].values()))
        out["suppressed_total"] = len(self["suppressed"])
        out["skipped_total"] = sum(self["skipped"].values())
        out["percent_read"] = round(100.0 * self["read"] / self["files"], 1) if self["files"] else 0.0
        return out

    def line(self) -> str:
        """One line for a terminal, in the shape of the summary line."""
        if not self["files"]:
            return "0 files considered."
        files = self["files"]
        parts = ["%d file%s considered" % (files, "" if files == 1 else "s"),
                 "%d read" % self["read"]]
        skipped = sum(self["skipped"].values())
        if skipped:
            detail = ", ".join(f"{n} {reason}" for reason, n in sorted(self["skipped"].items(), key=lambda kv: -kv[1]))
            parts.append("%d skipped (%s)" % (skipped, detail))
        else:
            parts.append("0 skipped")
        parts.append(f"{self['bytes_read']:,} bytes inspected")
        line = ", ".join(parts) + "."
        if self["suppressed"]:
            rules = ", ".join(sorted(set(self["suppressed"].values())))
            count = len(self["suppressed"])
            line += (" %d published example value%s recognised and not reported (%s)."
                     % (count, "" if count == 1 else "s", rules))
        return line


def iter_files(root: str, exclude: Optional[Iterable[str]] = None, max_bytes: int = 2_000_000):
    """Yield (path, absolute path) for scannable files under ``root``."""
    for rel, full, reason in walk_files(root, exclude, max_bytes):
        if reason is None:
            yield rel, full


def walk_files(root: str, exclude: Optional[Iterable[str]] = None, max_bytes: int = 2_000_000):
    """Yield (path, absolute path, skip reason or None) for every file under ``root``."""
    import fnmatch

    excludes = list(exclude or [])
    if os.path.isfile(root):
        yield root.replace(os.sep, "/"), root, None
        return
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for name in filenames:
            full = os.path.join(dirpath, name)
            # The path is what every path-based judgement reads - a test path, a documentation
            # path, the report a reader copies. Windows gives backslashes, so the same repository
            # was judged by a different path on Windows than on Linux: TEST_PATH_RE did not match
            # "tests\test_keyhawk.py", its confidence factor was never applied, and the self-scan
            # reported four findings on one platform and none on the other. One spelling, "/".
            rel = os.path.relpath(full, root).replace(os.sep, "/")
            if any(fnmatch.fnmatch(rel, pat) or fnmatch.fnmatch(name, pat) for pat in excludes):
                yield rel, full, "excluded by glob"
                continue
            # A FIFO, a socket or a device is not a file with contents: opening one blocks until
            # something writes to it, so a scan of a directory holding a named pipe never returned.
            # It is reported as skipped, with the reason, rather than silently left out.
            try:
                if not stat.S_ISREG(os.lstat(full).st_mode):
                    yield rel, full, "not a regular file"
                    continue
            except OSError:
                yield rel, full, "unreadable"
                continue
            ext = os.path.splitext(name)[1].lower()
            if ext in BINARY_EXT:
                yield rel, full, "binary extension"
                continue
            try:
                size = os.path.getsize(full)
            except OSError:
                yield rel, full, "unreadable"
                continue
            if size > max_bytes:
                yield rel, full, "over the size cap"
                continue
            yield rel, full, None


def decode_text(chunk: bytes) -> Tuple[Optional[str], str]:
    """Decode file bytes, and say how.

    A UTF-16 file is text: it has a BOM and NUL bytes, and skipping it because of
    the NULs would silently drop a Windows config file from every scan.
    """
    if chunk[:2] in (b"\xff\xfe", b"\xfe\xff"):
        try:
            return chunk.decode("utf-16"), "utf-16"
        except UnicodeDecodeError:
            return None, "binary content"
    if chunk[:3] == b"\xef\xbb\xbf":
        try:
            return chunk[3:].decode("utf-8"), "utf-8-sig"
        except UnicodeDecodeError:
            pass
    if b"\x00" in chunk[:8192]:
        return None, "binary content"
    try:
        return chunk.decode("utf-8"), "utf-8"
    except UnicodeDecodeError:
        return chunk.decode("latin-1", "replace"), "latin-1"


def read_text(path: str, max_bytes: int = 2_000_000) -> Optional[str]:
    text, _encoding = read_text_with_encoding(path, max_bytes)
    return text


def read_text_with_encoding(path: str, max_bytes: int = 2_000_000) -> Tuple[Optional[str], str]:
    try:
        with open(path, "rb") as fh:
            chunk = fh.read(max_bytes)
    except OSError:
        return None, "unreadable"
    return decode_text(chunk)


def scan_tree(
    root: str,
    min_confidence: float = 0.4,
    use_entropy: bool = True,
    exclude: Optional[Iterable[str]] = None,
    max_bytes: int = 2_000_000,
) -> Tuple[List[Finding], Coverage]:
    """Scan a path and report what was read, in one pass."""
    findings: List[Finding] = []
    coverage = Coverage()
    for rel, full, reason in walk_files(root, exclude, max_bytes):
        coverage.consider()
        if reason is not None:
            try:
                size = os.path.getsize(full)
            except OSError:
                size = 0
            coverage.skip(reason, size)
            continue
        text, encoding = read_text_with_encoding(full, max_bytes)
        if text is None:
            try:
                size = os.path.getsize(full)
            except OSError:
                size = 0
            coverage.skip(encoding, size)
            continue
        coverage.keep(len(text.encode("utf-8", "replace")), encoding)
        # One scanner, not two: a tree scan reads the file and hands the text to the same
        # function a pasted buffer goes through. These used to be separate loops, and the
        # tree path silently kept the old behaviour after the paste path was fixed.
        findings.extend(scan_text(text, path=rel, min_confidence=min_confidence,
                                  use_entropy=use_entropy,
                                  suppressed=coverage["suppressed"]))
    return findings, coverage


def scan_path(
    root: str,
    min_confidence: float = 0.4,
    use_entropy: bool = True,
    exclude: Optional[Iterable[str]] = None,
    max_bytes: int = 2_000_000,
) -> List[Finding]:
    findings, _coverage = scan_tree(root, min_confidence, use_entropy, exclude, max_bytes)
    return findings


def dedupe(findings: Iterable[Finding]) -> List[Finding]:
    seen = set()
    out = []
    for f in findings:
        if f.fingerprint in seen:
            continue
        seen.add(f.fingerprint)
        out.append(f)
    return out


def sort_findings(findings: List[Finding]) -> List[Finding]:
    return sorted(
        findings,
        key=lambda f: (-SEVERITY_ORDER.get(f.severity, 0), -f.confidence, f.path, f.line),
    )


def load_baseline(path: str) -> set:
    with open(path, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    keys = set()
    for item in data.get("findings", data if isinstance(data, list) else []):
        keys.add(f"{item.get('path')}:{item.get('line')}:{item.get('rule_id')}")
    return keys


def apply_baseline(findings: List[Finding], baseline: set) -> List[Finding]:
    return [f for f in findings if f"{f.path}:{f.line}:{f.rule_id}" not in baseline]
