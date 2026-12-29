"""Detection rules.

Every rule is a compiled pattern plus the facts that decide how much a match
deserves to be trusted: an entropy floor, the characters a real value of that
kind uses, and a base confidence that the format itself is specific enough to
matter (an anchored ``ghp_`` prefix is worth more than the word "password").

Rules are deliberately ordered from most specific to least specific so the
engine can attribute a line to the strongest rule that fires.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional, Pattern, Tuple

CRITICAL = "critical"
HIGH = "high"
MEDIUM = "medium"
LOW = "low"

SEVERITY_ORDER = {CRITICAL: 4, HIGH: 3, MEDIUM: 2, LOW: 1}


@dataclass(frozen=True)
class Rule:
    id: str
    name: str
    pattern: Pattern
    severity: str = HIGH
    # Confidence the format alone earns before context is considered.
    base_confidence: float = 0.75
    # Minimum Shannon entropy (bits/char) for the captured value, when set.
    entropy_min: Optional[float] = None
    # Captured group that holds the secret itself (0 = whole match).
    secret_group: int = 1
    # Words that must appear in the line for the rule to fire.
    keywords: Tuple[str, ...] = ()
    # Human-readable note shown in the report and the docs.
    note: str = ""
    tags: Tuple[str, ...] = field(default_factory=tuple)
    # True when the rule's evidence is the value itself, so a documentation or example
    # path must not halve it. Documentation carries example JWTs and example passwords;
    # it does not carry a random query-string credential. Last field on purpose: rules
    # are built with positional arguments and an inserted field silently moved them.
    doc_exempt: bool = False


def _r(pattern: str, flags: int = 0) -> Pattern:
    return re.compile(pattern, flags)


# Shared fragments -----------------------------------------------------------
# Credential names, including the fused spellings: "APIKEY" has no word boundary between
# API and KEY, so \bkey\b never sees it, and a config that writes APIKEY is a config that
# carries a key. The fused forms are named rather than spelled as api[-_]?key so a name like
# "monkey" or "turkey" cannot reach the rule.
_KW = (r"(?:key|secret|token|passwd|password|pwd|credential|auth|api[-_]?key|access[-_]?key"
        r"|apikey|apitoken|authkey|authsecret|secretkey|accesskey|privatekey|clientsecret)")

RULES = [
    # --- Cloud providers ---------------------------------------------------
    Rule(
        "aws-access-key-id",
        "AWS access key ID",
        _r(r"\b((?:AKIA|ASIA|ABIA|ACCA|AGPA|AIDA|AIPA|ANPA|ANVA|AROA|ASCA|A3T[A-Z0-9])[A-Z0-9]{16})\b"),
        CRITICAL,
        0.93,
        note="20-character key ID with an AWS-issued prefix.",
    ),
    Rule(
        "aws-secret-access-key",
        "AWS secret access key",
        # Quoted or not: a .env file assigns it bare, which is where this rule
        # used to miss the half of the pair that can actually sign a request.
        _r(r"(?i)\b(?:aws[_-]?(?:secret|private)[_-]?(?:access[_-]?)?key|secret[_-]?access[_-]?key)\b"
           r"['\"]?\s*[:=]\s*['\"]?([A-Za-z0-9/+=]{40})\b"),
        CRITICAL,
        0.88,
        entropy_min=4.0,
        note="40-character base64 body assigned to an AWS secret access key.",
    ),
    Rule(
        "aws-session-token",
        "AWS session token",
        _r(r"(?i)\baws[_-]?session[_-]?token\b\s*[:=]\s*['\"]?([A-Za-z0-9/+=]{100,})"),
        HIGH,
        0.8,
        note="Session token that travels with temporary AWS credentials.",
    ),
    Rule(
        "gcp-api-key",
        "Google API key",
        _r(r"\b(AIza[0-9A-Za-z_\-]{35})\b"),
        HIGH,
        0.9,
        note="Google API keys are 39 characters and always start with AIza.",
    ),
    Rule(
        "gcp-oauth-secret",
        "Google OAuth client secret",
        _r(r"\b(GOCSPX-[A-Za-z0-9_\-]{28})\b"),
        HIGH,
        0.9,
    ),
    Rule(
        "gcp-service-account",
        "Google service-account private key",
        _r(r'"private_key"\s*:\s*"-----BEGIN PRIVATE KEY-----'),
        CRITICAL,
        0.95,
        secret_group=0,
    ),
    Rule(
        "azure-storage-key",
        "Azure storage account key",
        _r(r"(?i)AccountKey\s*=\s*([A-Za-z0-9+/=]{60,})"),
        CRITICAL,
        0.9,
        entropy_min=4.0,
    ),
    Rule(
        "azure-client-secret",
        "Azure AD client secret",
        _r(r"(?i)azure[^\n]{0,30}(?:client[_-]?secret|tenant[_-]?secret)[^\n]{0,10}[:=]\s*['\"]?([A-Za-z0-9~._\-]{30,})"),
        HIGH,
        0.72,
        entropy_min=3.5,
    ),
    Rule(
        "digitalocean-token",
        "DigitalOcean token",
        _r(r"\b(dop_v1_[a-f0-9]{64})\b"),
        HIGH,
        0.92,
    ),
    Rule(
        "cloudflare-api-token",
        "Cloudflare API token",
        _r(r"(?i)cloudflare[^\n]{0,30}(?:token|key)[^\n]{0,10}[:=]\s*['\"]?([A-Za-z0-9_\-]{40})"),
        HIGH,
        0.7,
        entropy_min=4.0,
    ),

    # --- Source hosts ------------------------------------------------------
    Rule("bearer-token", "Bearer token in an authorization header",
         _r(r"(?i)authorization\s*:\s*bearer\s+([A-Za-z0-9\-._~+/]{20,}=*)"), HIGH, 0.85,
         note="A bearer token is a credential wherever it is written: an Authorization header in a "
              "log, a curl example in a README, or a captured request. The value is the token, not "
              "the header."),
    Rule("github-pat-classic", "GitHub personal access token",
         _r(r"\b(ghp_[A-Za-z0-9]{36})\b"), CRITICAL, 0.95),
    Rule("github-oauth-token", "GitHub OAuth token",
         _r(r"\b(gho_[A-Za-z0-9]{36})\b"), HIGH, 0.95),
    Rule("github-app-token", "GitHub App token",
         _r(r"\b(ghs_[A-Za-z0-9]{36})\b"), HIGH, 0.95),
    Rule("github-refresh-token", "GitHub refresh token",
         _r(r"\b(ghr_[A-Za-z0-9]{36})\b"), HIGH, 0.95),
    Rule("github-fine-grained", "GitHub fine-grained token",
         _r(r"\b(github_pat_[A-Za-z0-9_]{82})\b"), CRITICAL, 0.95),
    Rule("gitlab-pat", "GitLab personal access token",
         _r(r"\b(glpat-[A-Za-z0-9_\-]{20})\b"), CRITICAL, 0.93),
    Rule("bitbucket-app-password", "Bitbucket app password",
         _r(r"(?i)bitbucket[^\n]{0,30}(?:password|token)[^\n]{0,10}[:=]\s*['\"]?([A-Za-z0-9]{32,})"),
         HIGH, 0.7, entropy_min=3.5),
    Rule("npm-token", "npm access token",
         _r(r"\b(npm_[A-Za-z0-9]{36})\b"), HIGH, 0.92),
    Rule("npmrc-auth-token", "npm registry auth token",
         _r(r"//[^\s]*registry[^\s]*/:_authToken\s*=\s*([^\s\"']{8,})"), HIGH, 0.85),
    Rule("pypi-token", "PyPI upload token",
         _r(r"\b(pypi-[A-Za-z0-9_\-]{50,})\b"), CRITICAL, 0.93),

    # --- Payments ----------------------------------------------------------
    Rule("stripe-secret-key", "Stripe secret key",
         _r(r"\b((?:sk|rk)_live_[0-9a-zA-Z]{20,})\b"), CRITICAL, 0.95),
    Rule("stripe-test-key", "Stripe test key",
         _r(r"\b((?:sk|rk)_test_[0-9a-zA-Z]{20,})\b"), LOW, 0.9,
         note="Test-mode key: no money moves, but it still belongs in an env var."),
    Rule("stripe-webhook-secret", "Stripe webhook secret",
         _r(r"\b(whsec_[A-Za-z0-9]{32,})\b"), HIGH, 0.9),
    Rule("square-token", "Square access token",
         _r(r"\b(sq0atp-[0-9A-Za-z\-_]{22}|sq0csp-[0-9A-Za-z\-_]{43})\b"), CRITICAL, 0.92),
    Rule("paypal-braintree", "Braintree access token",
         _r(r"\b(access_token\$production\$[0-9a-z]{16}\$[0-9a-f]{32})\b"), CRITICAL, 0.92),

    # --- Messaging / SaaS --------------------------------------------------
    Rule("slack-token", "Slack token",
         _r(r"\b(xox[baprs]-[0-9A-Za-z\-]{10,72})\b"), CRITICAL, 0.93),
    Rule("slack-webhook", "Slack incoming webhook",
         _r(r"(https://hooks\.slack\.com/services/T[A-Za-z0-9_]{8,}/B[A-Za-z0-9_]{8,}/[A-Za-z0-9_]{20,})"),
         HIGH, 0.93),
    Rule("discord-webhook", "Discord webhook URL",
         _r(r"(https://(?:ptb\.|canary\.)?discord(?:app)?\.com/api/webhooks/\d{15,}/[A-Za-z0-9_\-]{60,})"),
         HIGH, 0.9),
    Rule("discord-bot-token", "Discord bot token",
         _r(r"\b([MNO][A-Za-z0-9_\-]{23}\.[A-Za-z0-9_\-]{6}\.[A-Za-z0-9_\-]{27,})\b"), HIGH, 0.8),
    Rule("telegram-bot-token", "Telegram bot token",
         _r(r"\b(\d{8,10}:AA[A-Za-z0-9_\-]{33})\b"), HIGH, 0.9),
    Rule("twilio-api-key", "Twilio API key",
         _r(r"\b(SK[0-9a-fA-F]{32})\b"), HIGH, 0.8),
    Rule("sendgrid-key", "SendGrid API key",
         _r(r"\b(SG\.[A-Za-z0-9_\-]{22}\.[A-Za-z0-9_\-]{43})\b"), CRITICAL, 0.93),
    Rule("mailgun-key", "Mailgun API key",
         _r(r"\b(key-[0-9a-f]{32})\b"), HIGH, 0.8),
    Rule("mailchimp-key", "Mailchimp API key",
         _r(r"\b([0-9a-f]{32}-us\d{1,2})\b"), HIGH, 0.85),
    Rule("postmark-token", "Postmark server token",
         _r(r"(?i)postmark[^\n]{0,30}token[^\n]{0,10}[:=]\s*['\"]?([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})"),
         MEDIUM, 0.7),
    Rule("resend-key", "Resend API key",
         _r(r"\b(re_[A-Za-z0-9]{11}_[A-Za-z0-9]{20,})\b"), HIGH, 0.9),

    # --- AI providers ------------------------------------------------------
    Rule("openai-key-legacy", "OpenAI API key",
         _r(r"\b(sk-[A-Za-z0-9]{20}T3BlbkFJ[A-Za-z0-9]{20})\b"), CRITICAL, 0.95),
    Rule("openai-key-project", "OpenAI project key",
         _r(r"\b(sk-(?:proj|svcacct|admin)-[A-Za-z0-9_\-]{20,})\b"), CRITICAL, 0.93),
    Rule("anthropic-key", "Anthropic API key",
         _r(r"\b(sk-ant-[a-z0-9]{2,10}-[A-Za-z0-9_\-]{40,})\b"), CRITICAL, 0.93),
    Rule("huggingface-token", "Hugging Face token",
         _r(r"\b(hf_[A-Za-z0-9]{34,40})\b"), HIGH, 0.9),
    Rule("replicate-token", "Replicate token",
         _r(r"\b(r8_[A-Za-z0-9]{37})\b"), HIGH, 0.9),
    Rule("groq-key", "Groq API key",
         _r(r"\b(gsk_[A-Za-z0-9]{52})\b"), HIGH, 0.9),
    Rule("perplexity-key", "Perplexity API key",
         _r(r"\b(pplx-[A-Za-z0-9]{48})\b"), HIGH, 0.9),
    Rule("cohere-key", "Cohere API key",
         _r(r"(?i)cohere[^\n]{0,30}(?:key|token)[^\n]{0,10}[:=]\s*['\"]?([A-Za-z0-9]{40})"),
         MEDIUM, 0.65, entropy_min=3.8),

    # --- Data and infra ----------------------------------------------------
    Rule("private-key-block", "Private key block",
         _r(r"(-----BEGIN (?:RSA|EC|DSA|OPENSSH|PGP|ENCRYPTED) PRIVATE KEY(?: BLOCK)?-----)"),
         CRITICAL, 0.97, secret_group=0,
         note="A private key in the tree is a finding even when it is passphrase-protected."),
    Rule("putty-private-key", "PuTTY private key",
         _r(r"(PuTTY-User-Key-File-\d+:)"), CRITICAL, 0.95, secret_group=0),
    Rule("database-url", "Database URL with credentials",
         _r(r"\b((?:postgres(?:ql)?|mysql|mariadb|mongodb(?:\+srv)?|redis|rediss|amqp|mssql|clickhouse)://[^\s:@/'\"]{1,64}:[^\s:@/'\"]{1,128}@[^\s'\"<>]+)"),
         CRITICAL, 0.85,
         note="Connection string with a user and a password embedded."),
    Rule("jdbc-credential", "JDBC URL with credentials",
         _r(r"(?i)jdbc:[a-z]+://[^\s'\"]*password=([^&;\s'\"]{4,})"), HIGH, 0.75),
    Rule("supabase-service-role", "Supabase service-role key",
         _r(r"\b(eyJ[A-Za-z0-9_\-]{8,}\.eyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,})\b"),
         CRITICAL, 0.9,
         note="A Supabase JWT whose payload names the service_role: it bypasses row-level security."),
    Rule("generic-jwt", "JSON Web Token",
         _r(r"\b(eyJ[A-Za-z0-9_\-]{8,}\.eyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,})\b"),
         MEDIUM, 0.6,
         note="A JWT is only a secret when it is long-lived; check exp before rotating."),
    Rule("vault-token", "HashiCorp Vault token",
         _r(r"\b(hvs\.[A-Za-z0-9_\-]{24,}|s\.[A-Za-z0-9]{24})\b"), CRITICAL, 0.85),
    Rule("terraform-cloud-token", "Terraform Cloud token",
         _r(r"\b([A-Za-z0-9]{14}\.atlasv1\.[A-Za-z0-9_\-]{60,})\b"), HIGH, 0.88),
    Rule("docker-pat", "Docker Hub token",
         _r(r"\b(dckr_pat_[A-Za-z0-9_\-]{27})\b"), HIGH, 0.9),
    Rule("netlify-token", "Netlify token",
         _r(r"\b(nfp_[A-Za-z0-9]{40})\b"), HIGH, 0.9),
    Rule("vercel-token", "Vercel token",
         _r(r"(?i)vercel[^\n]{0,30}token[^\n]{0,10}[:=]\s*['\"]?([A-Za-z0-9]{24})"), MEDIUM, 0.65),
    Rule("heroku-key", "Heroku API key",
         _r(r"(?i)heroku[^\n]{0,40}(?:api[_-]?key|token)[^\n]{0,10}[:=]\s*['\"]?([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})"),
         HIGH, 0.72),
    Rule("supabase-service-key", "Supabase service-role key",
         _r(r"(?i)supabase[^\n]{0,40}(?:service[_-]?role|service_key)[^\n]{0,10}[:=]\s*['\"]?(eyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,})"),
         CRITICAL, 0.85),
    Rule("firebase-server-key", "Firebase server key",
         _r(r"\b(AAAA[A-Za-z0-9_\-]{7}:APA91b[A-Za-z0-9_\-]{100,})\b"), HIGH, 0.88),
    Rule("sentry-dsn", "Sentry DSN with secret",
         _r(r"(https://[0-9a-f]{32}@o\d+\.ingest\.sentry\.io/\d+)"), MEDIUM, 0.7),

    # --- Other SaaS --------------------------------------------------------
    Rule("notion-token", "Notion integration token",
         _r(r"\b(secret_[A-Za-z0-9]{43})\b"), HIGH, 0.9),
    Rule("airtable-key", "Airtable API key",
         _r(r"\b(key[A-Za-z0-9]{14})\b"), HIGH, 0.8),
    Rule("linear-key", "Linear API key",
         _r(r"\b(lin_api_[A-Za-z0-9]{40})\b"), HIGH, 0.92),
    Rule("atlassian-token", "Atlassian API token",
         _r(r"\b(ATATT3[A-Za-z0-9_\-=]{180,})\b"), HIGH, 0.9),
    Rule("figma-token", "Figma personal access token",
         _r(r"\b(figd_[A-Za-z0-9_\-]{40,})\b"), HIGH, 0.9),
    Rule("contentful-token", "Contentful token",
         _r(r"\b(CFPAT-[A-Za-z0-9_\-]{40,})\b"), HIGH, 0.9),
    Rule("shopify-token", "Shopify access token",
         _r(r"\b(shp(?:at|ca|pa|ss)_[0-9a-fA-F]{32})\b"), HIGH, 0.9),
    Rule("datadog-key", "Datadog API key",
         _r(r"(?i)datadog[^\n]{0,30}(?:api[_-]?key|app[_-]?key)[^\n]{0,10}[:=]\s*['\"]?([0-9a-f]{32,40})"),
         MEDIUM, 0.68, entropy_min=3.5),
    Rule("grafana-token", "Grafana service token",
         _r(r"\b(glsa_[A-Za-z0-9_]{32}_[A-Fa-f0-9]{8})\b"), HIGH, 0.9),
    Rule("sonarqube-token", "SonarQube token",
         _r(r"\b(squ_[a-z0-9]{40})\b"), HIGH, 0.9),
    Rule("okta-token", "Okta API token",
         _r(r"\b(00[A-Za-z0-9_\-]{40})\b"), MEDIUM, 0.6),
    Rule("algolia-key", "Algolia admin key",
         _r(r"(?i)algolia[^\n]{0,30}(?:admin[_-]?key|api[_-]?key)[^\n]{0,10}[:=]\s*['\"]?([A-Za-z0-9]{32})"),
         MEDIUM, 0.65),
    Rule("mapbox-token", "Mapbox secret token",
         _r(r"\b(sk\.eyJ[A-Za-z0-9_\-]{40,}\.[A-Za-z0-9_\-]{20,})\b"), HIGH, 0.85),
    Rule("aws-cognito-secret", "Cognito app client secret",
         _r(r"(?i)cognito[^\n]{0,40}client[_-]?secret[^\n]{0,10}[:=]\s*['\"]?([A-Za-z0-9]{40,})"),
         HIGH, 0.7),

    # --- Generic, keyword-anchored ----------------------------------------
    Rule(
        "generic-secret-assignment",
        "Secret-looking assignment",
        # A JSON key is quoted, so the separator comes after the closing quote:
        # "apiKey": "..." never matched a pattern that expected the name to be bare, which is
        # how a config key a CVE was named for went unreported.
        _r(r"(?i)\b(" + _KW + r")\b['\"]?\s*[:=]\s*['\"]([^'\"\s]{8,120})['\"]"),
        MEDIUM,
        0.45,
        secret_group=2,
        entropy_min=3.0,
        note="A keyword such as key or password assigned a literal string. "
             "Context decides whether it is a real value or a placeholder.",
    ),
    Rule(
        "env-get-default",
        "Credential default passed to a lookup",
        # os.environ.get("JWT_SECRET", "<literal>") is a credential written as a fallback: not an
        # assignment and not a quoted value after a credential name, which is why CoPilot's shipped
        # JWT secret went unreported in a tree keyhawk otherwise reported 57 findings on.
        # The variable name has to read as a credential: os.environ.get("PATHEXT", ".COM;.EXE") is a
        # default extension list, and process.env.NODE_ENV || "development" is a mode.
        _r(r"(?i)(?:os\.environ\.get|os\.getenv|getenv)\(\s*[\"']([A-Za-z0-9_]*"
           r"(?:SECRET|TOKEN|KEY|PASSWORD|PASSWD|CREDENTIAL)[A-Za-z0-9_]*)[\"']\s*,\s*"
           r"[\"']([^\"'\s]{8,200})[\"']"),
        MEDIUM,
        0.55,
        secret_group=2,
        entropy_min=3.0,
        note="A default value passed to an environment lookup. If the variable is unset, that "
             "literal is the credential.",
    ),
    Rule(
        "env-or-default",
        "Credential default after a fallback operator",
        # process.env.JWT_SECRET || "<literal>", the same shape in JavaScript and TypeScript.
        _r(r"(?i)(?:process|import\.meta)\.env\.([A-Za-z0-9_]*(?:SECRET|TOKEN|KEY|PASSWORD|PASSWD|"
           r"CREDENTIAL)[A-Za-z0-9_]*)\s*(?:\|\||\?\?)\s*[\"']([^\"'\s]{8,200})[\"']"),
        MEDIUM,
        0.55,
        secret_group=2,
        entropy_min=3.0,
        note="A default value after a fallback operator on an environment variable.",
    ),
    Rule(
        "shipped-env-credential",
        "Credential in a shipped .env",
        # A .env file that ships with the source is read by every deployment that does not replace
        # it, and its values are often words: Budibase shipped INTERNAL_API_KEY=budibase, which
        # every length and entropy rule reads as a word rather than a key. The file is the evidence.
        _r(r"(?m)^[ \t]*(?:export[ \t]+)?([A-Z][A-Z0-9_]*(?:API_?KEY|TOKEN|SECRET|PASSWORD|PASSWD|"
           r"CREDENTIAL)[A-Z0-9_]*)[ \t]*=[ \t]*[\"']?([A-Za-z0-9][^\s\"'#]{5,120})[\"']?[ \t]*$"),
        MEDIUM,
        0.5,
        secret_group=2,
        entropy_min=1.8,
        note="A credential assigned in a .env file that ships with the source. If a deployment does "
             "not replace it, that value is the credential.",
    ),
    Rule(
        "default-credential-constant",
        "Shipped default credential",
        # A default that ships in the source is a credential whenever nobody overrides it, and the
        # value is often short because it is meant to be typed: ZooKeeperReplicationConfig shipped
        # "ch4n3m3", leetspeak for "change me", and every length rule reads that as a word.
        _r(r"(?i)\b(?:DEFAULT|FALLBACK|SHIPPED|BUILTIN)[_\- ]?(?:SECRET|PASSWORD|PASSWD|TOKEN|"
           r"KEY|CREDENTIAL|SIGNING_KEY)\b\s*[:=]\s*[\"']([^\"'\s]{6,120})[\"']"),
        MEDIUM,
        0.55,
        secret_group=1,
        note="A default credential constant shipped in the source. If nothing overrides it, it is "
             "the credential, however short it is.",
    ),
    Rule(
        "credential-named-key",
        "Credential under any spelling of its name",
        # Configs name the same thing four ways: JWT_SECRET in a JSON or YAML file, jwt-secret in
        # YAML, config.apiSecret in code, api_key in an env file. A word-boundary match on the
        # credential word catches none of them, because the name is fused or prefixed. The name
        # shape is matched instead, and the value has to look like a key rather than a word.
        _r(r"(?i)[\"']?([A-Za-z0-9_.\-]*(?:secret|token|apikey|api[_-]key|access[_-]?key|"
           r"private[_-]?key|password|passwd|pwd|credential)[A-Za-z0-9_.\-]*)[\"']?"
           r"\s*[:=]\s*[\"']([^\s'\"]{12,120})[\"']"),
        HIGH,
        0.6,
        secret_group=2,
        entropy_min=3.5,
        note="A credential named in any of the spellings configs use - SCREAMING_SNAKE, "
             "camelCase, dotted or hyphenated - holding a value that is not a word.",
    ),
    Rule(
        "fused-credential-assignment",
        "Credential under a fused name",
        # Config and code name credentials in camelCase: secretCode, jwtSecret, authToken.
        # A word boundary before "secret" never occurs inside those names, so the generic
        # assignment rule cannot see them. The names are listed rather than guessed from a
        # suffix pattern, because a suffix pattern reads "secretary" as a credential.
        _r(r"(?i)\b(secretCode|jwtSecret|secretKey|authToken|accessToken|refreshToken|apiKey|"
           r"apiToken|clientSecret|privateKey|signingKey|signingSecret|sessionSecret|"
           r"encryptionKey|encryptionSecret)\b\s*[:=]\s*['\"]([^'\"\s]{8,120})['\"]"),
        MEDIUM,
        0.5,
        secret_group=2,
        entropy_min=3.0,
        note="An assignment to a camelCase credential name, which a word-boundary rule cannot see.",
    ),
    Rule(
        "static-api-key",
        "Static key in a config file",
        # A shared key is often a readable phrase, not a random string: a CVE was filed
        # against one that reads "shannon-router-key". The slug rejection that keeps
        # generic-secret-assignment quiet does not apply when the name itself is APIKEY,
        # because a CSS class is never assigned to a field called APIKEY.
        _r(r"(?i)[\"']?(apikey|api_key|api-key|api_token|apitoken|auth_key|authkey|"
           r"access_key|accesskey|secret_key|secretkey|client_secret|clientsecret)[\"']?"
           r"\s*[:=]\s*[\"']([A-Za-z][A-Za-z0-9]*(?:[-_.][A-Za-z0-9]+){1,4})[\"']"),
        LOW,
        0.4,
        secret_group=2,
        entropy_min=3.0,
        note="A field named as an API key holding a readable phrase. Static shared keys are "
             "often written this way, and the phrase is the key.",
    ),
    Rule(
        "env-credential-assignment",
        "Credential in an environment file",
        # A whole-line UPPER_SNAKE assignment whose name names a credential. The
        # name is the anchor, so an identifier in code (has_pending, Cardiology)
        # cannot reach it, and the value has to be a literal, not a reference.
        _r(r"^[ \t]*(?:export[ \t]+)?([A-Z][A-Z0-9_]*(?:PASSWORD|PASSWD|PWD|SECRET|TOKEN|"
           r"API_?KEY|ACCESS_KEY|PRIVATE_KEY|CREDENTIAL|AUTH)[A-Z0-9_]*)"
           r"[ \t]*=[ \t]*[\"']?([^\s\"'#]{8,200})[\"']?[ \t]*$"),
        HIGH,
        0.72,
        secret_group=2,
        entropy_min=3.0,
        note="An environment assignment whose name is a credential, with a literal value.",
    ),
    Rule(
        "generic-secret-env",
        "Secret-looking environment value",
        # No (?i): this rule is about env files, whose names are UPPER_SNAKE. Case-insensitive
        # matching made it fire on a Python assignment (token_generator = default_token_generator),
        # which is a class reference, not a value written down.
        _r(r"^\s*(?:export\s+)?([A-Z0-9_]*(?:" + _KW.upper() + r")[A-Z0-9_]*)\s*=\s*([^\s#'\"]{12,120})\s*$"),
        MEDIUM,
        0.45,
        secret_group=2,
        entropy_min=3.2,
        note="An env-style assignment whose name looks like a credential.",
    ),
    Rule(
        "generic-password-in-url",
        "Password in URL",
        _r(r"\b[a-z][a-z0-9+.\-]{1,20}://[^\s:@/'\"]{1,64}:([^\s@/'\"]{4,64})@[^\s'\"<>]+"),
        HIGH,
        0.7,
        note="A URL that carries a password in its userinfo section.",
    ),
    Rule(
        "query-string-credential",
        "Credential in a URL query string",
        _r(r"(?i)[?&;](?:api[_-]?key|apikey|access[_-]?key|auth[_-]?key|key|token|secret|"
           r"client[_-]?secret|password|pwd|sig|signature)=([A-Za-z0-9_\-\.~%]{16,128})"),
        HIGH,
        0.72,
        secret_group=1,
        entropy_min=3.0,
        doc_exempt=True,
        note="A credential carried in a URL query string: it reaches logs, proxies and referrer "
             "headers, and a URL is copied far more casually than a config file.",
    ),
    Rule(
        "high-entropy-string",
        "High-entropy string",
        _r(r"['\"]([A-Za-z0-9+/=_\-]{20,64})['\"]"),
        LOW,
        0.3,
        entropy_min=4.2,
        note="A long random-looking literal with no provider format. "
             "Reported only when entropy and context agree.",
    ),
]

# File rules: a file whose name matches is a finding on its own.
FILE_RULES = [
    Rule("env-file", "Environment file committed",
         _r(r"(^|/)(?:\.env(\.[A-Za-z0-9_]+)?|env\.(?:local|prod|production|staging|dev))$"),
         HIGH, 0.8, secret_group=0,
         note="Environment files hold live values; the repository should carry .env.example."),
    # A .pem is as often a certificate as a key, and a certificate is published by design: the
    # secret is the key beside it. Reporting the name alone made four public certificates on the
    # public corpus read as critical private keys, which is a false positive a reader pays for in
    # trust. A .pem that actually holds a key is caught by private-key-block, on its contents.
    Rule("private-key-file", "Private key file",
         _r(r"(^|/)(?:id_(?:rsa|dsa|ecdsa|ed25519)|[^/]*\.(?:key|p12|pfx|jks|keystore|ppk))$"),
         CRITICAL, 0.85, secret_group=0,
         note="A private key is named by its file: a .key, a keystore or a PKCS#12 bundle. A .pem "
              "is not in this list, because a .pem is as often a public certificate; a .pem holding "
              "a key is reported by private-key-block."),
    Rule("netrc-file", ".netrc with credentials",
         _r(r"(^|/)\.netrc$"), HIGH, 0.8, secret_group=0),
    Rule("pgpass-file", ".pgpass file",
         _r(r"(^|/)\.pgpass$"), HIGH, 0.8, secret_group=0),
    Rule("aws-credentials-file", "AWS credentials file",
         _r(r"(^|/)\.aws/credentials$"), CRITICAL, 0.9, secret_group=0),
    Rule("git-credentials-file", "Git credentials store",
         _r(r"(^|/)\.git-credentials$"), CRITICAL, 0.9, secret_group=0),
    Rule("htpasswd-file", ".htpasswd file",
         _r(r"(^|/)\.htpasswd$"), HIGH, 0.8, secret_group=0),
    Rule("kubeconfig-file", "kubeconfig",
         _r(r"(^|/)(?:kubeconfig|\.kube/config)$"), MEDIUM, 0.7, secret_group=0),
    Rule("terraform-state", "Terraform state file",
         _r(r"(^|/)terraform\.tfstate(\.backup)?$"), MEDIUM, 0.7, secret_group=0),
    Rule("npmrc-file", ".npmrc with an auth token",
         _r(r"(^|/)\.npmrc$"), LOW, 0.35, secret_group=0,
         note="Only a finding when the file actually carries an _authToken line; the file alone is configuration."),
]

BY_ID = {r.id: r for r in RULES}
FILE_BY_ID = {r.id: r for r in FILE_RULES}

# Combined prefilter: one regex pass per line decides whether the full rule set
# needs to run. It is intentionally looser than the rules themselves.
PREFILTER = re.compile(
    r"(?i)(?:"
    r"akia|asia|abia|acca|agpa|aida|aipa|anpa|anva|aroa|asca|a3t|"
    r"ghp_|gho_|ghs_|ghr_|github_pat_|glpat-|npm_|pypi-|sk_live_|sk_test_|"
    r"whsec_|xox[baprs]-|hooks\.slack|AIza|GOCSPX-|dop_v1_|hf_|r8_|gsk_|pplx-|sk-ant-|"
    r"sk-proj-|sk-svcacct-|sq0atp-|sq0csp-|SG\.|key-[0-9a-f]{32}|[0-9a-f]{32}-us[0-9]|"
    r"dckr_pat_|nfp_|glsa_|squ_|lin_api_|CFPAT-|figd_|shp(?:at|ca|pa|ss)_|secret_[A-Za-z0-9]{40}|"
    r"ATATT3|hvs\.|atlasv1|AAAA[A-Za-z0-9_\-]{7}:APA91b|re_[A-Za-z0-9]{11}_|whsec|"
    r"BEGIN [A-Z ]*PRIVATE KEY|PuTTY-User-Key|eyJ[A-Za-z0-9_\-]{8,}\.|"
    r"://[^\s:@/]{1,64}:[^\s@/]{4,64}@|"
    # A quoted JSON key puts its closing quote between the name and the separator, and a
    # fused name like APIKEY has no word boundary before KEY, so both spellings are named
    # here: "APIKEY": "..." is a config key, and the prefilter is the gate every rule sits behind.
    r"(?:key|secret|token|passwd|password|pwd|credential|auth|passphrase"
    r"|apikey|api_key|api-key|apitoken|api_token|authkey|auth_key|accesskey|access_key"
    r"|secretkey|secret_key|clientsecret|client_secret|secretCode|jwtSecret|secretKey|authToken"
    r"|accessToken|refreshToken|apiKey|apiToken|clientSecret|privateKey|signingKey|signingSecret"
    r"|sessionSecret|encryptionKey|encryptionSecret)['\"]?\s*[:=]|"
    # any name that ends in a credential word, in any of the spellings a config uses
    r"|(?:os\.environ\.get|os\.getenv|getenv)\(\s*[\"'][A-Za-z0-9_]+[\"']\s*,\s*[\"'][^\"'\s]{8,}"
    r"|(?:process\.env|import\.meta\.env)\.[A-Za-z0-9_]+\s*(?:\|\||\?\?)\s*[\"'][^\"'\s]{8,}"
    r"|[A-Z][A-Z0-9_]*(?:API_?KEY|TOKEN|SECRET|PASSWORD|PASSWD|CREDENTIAL)[A-Z0-9_]*[ \t]*=[ \t]*[^\s]"
    r"|(?:DEFAULT|FALLBACK|SHIPPED|BUILTIN)[_\- ]?(?:SECRET|PASSWORD|PASSWD|TOKEN|KEY|CREDENTIAL|SIGNING_KEY)[\"']?\s*[:=]"
    r"|[A-Za-z0-9_.\-]*(?:secret|token|apikey|api[_-]key|access[_-]?key|private[_-]?key|password|passwd|pwd|credential)[A-Za-z0-9_.\-]*['\"]?\s*[:=]|"
    r"['\"][A-Za-z0-9+/=_\-]{20,}['\"]"
    r")"
)
