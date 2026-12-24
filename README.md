# keyhawk

Find leaked credentials in a repository, a directory or a paste, and say how sure it is.

```
pip install git+https://github.com/Samrudh2006/keyhawk.git
keyhawk scan .
```

That is the whole install on Windows (cmd or PowerShell), on any Linux including Kali, and on Termux. Pure Python 3.8+, no compiled dependencies, no network calls, no account, no config file.

## What it does

`keyhawk` walks a tree (or a git history, or stdin) and reports:

- **provider credentials** with real formats: AWS, Google Cloud, Azure, GitHub, GitLab, npm, PyPI, Stripe, Square, Slack, Discord, Telegram, Twilio, SendGrid, Mailgun, Mailchimp, OpenAI, Anthropic, Hugging Face, Replicate, Groq, Perplexity, Notion, Airtable, Linear, Atlassian, Figma, Contentful, Shopify, Datadog, Grafana, SonarQube, Okta, DigitalOcean, Cloudflare, HashiCorp Vault, Terraform Cloud, Docker Hub, Netlify, Vercel, Supabase and more
- **private keys** by content (`BEGIN ... PRIVATE KEY`, PuTTY) and by file name (`.pem`, `.key`, `.p12`, `.jks`)
- **connection strings** that carry a password (`postgres://user:pass@host`, JDBC, Mongo, Redis, AMQP)
- **files that should never be committed** (`.env`, `.aws/credentials`, `.git-credentials`, `.netrc`, `.pgpass`, `.htpasswd`, `terraform.tfstate`)
- **high-entropy strings**, but only when the shape and the surrounding words agree

Every finding carries a **confidence score** built from the format's specificity, the entropy of the value, whether the surrounding text marks it as a placeholder, and what kind of file it is in. Findings below the confidence floor are dropped before you see them. That score is the point of the tool: everyone ships a pattern list, almost nobody tells you how often their pattern list is wrong.

## Measured accuracy

On **1,500 files from six real public repositories** (axios, django, express, fastapi, flask, requests at their default-branch HEAD on 2026-12-24), each tool in its default configuration, every finding hand-labelled:

| Tool | Findings | Real | False | Precision |
| --- | --- | --- | --- | --- |
| **keyhawk 1.0.0** | 8 | 8 | 0 | **8/8** |
| gitleaks 8.30.1 | 11 | 4 | 7 | 4/11 |
| trufflehog 3.101.0 (`--no-verification`) | 98 | 1 of a 16-finding sample | 15 of 16 | 1/16 sampled |
| detect-secrets | did not complete in the harness | - | - | - |

Recall on the eight real findings: keyhawk reported all eight (seven private keys committed under `requests/tests/certs/`, one `.env` committed under `flask/tests/test_apps/`); gitleaks reported four of them; trufflehog's sample contained one.

**Read the sample sizes.** Eight findings is a small sample; the percentages are indicative, not settled. The method, the corpus list, the exact commands and the labelled findings are in [`bench/RESULTS.md`](bench/RESULTS.md), and the harness is in [`bench/run_bench.py`](bench/run_bench.py) so you can re-run it and get your own numbers.

Why the other tools score the way they do, from their own issue trackers:

- gitleaks' most-reported complaint is false positives on documentation and example values. On this corpus, six of its seven false positives are the same `SECRET_KEY = '192b9bdd...'` example repeated across Flask's docs.
- trufflehog's verification step is its strength, and switching it off (as we did, to keep the run offline and repeatable) leaves generic detection that flags usernames, doc prose in five languages and a JSON slug.

keyhawk suppresses exactly those classes: placeholder values, values on lines with example/sample/test wording, documentation paths, and code expressions that look like literals.

## Usage

```bash
keyhawk scan .                          # current directory
keyhawk scan /path/to/repo --git        # every line ever added, per commit
keyhawk scan https://github.com/org/repo # shallow clone into a temp dir
cat config.py | keyhawk scan -          # a paste
keyhawk scan . --format sarif -o out.sarif   # GitHub code scanning
keyhawk scan . --min-confidence 0.7     # only the findings worth waking someone for
keyhawk scan . --baseline old.json      # suppress what you already know about
keyhawk rules                           # every rule, with its severity
```

Exit status: `0` clean, `1` findings at or above `--fail-on` (default `high`), `2` error. That makes it usable as a pre-commit hook or a CI gate.

| Flag | Meaning |
| --- | --- |
| `-f, --format` | `table`, `json`, `sarif`, `markdown`, `csv` |
| `--min-confidence` | drop findings below this score (0-1, default 0.4) |
| `--severity` | report only `critical`, `high`, `medium` or `low` and above |
| `--git` | scan history instead of the working tree |
| `--baseline` | JSON from an earlier run; matching findings are suppressed |
| `--exclude` | glob to skip, repeatable |
| `--no-entropy` | disable entropy thresholds |
| `--show-secrets` | print full values instead of redacting them |
| `--fail-on` | severity that makes the exit code 1 (`never` to always exit 0) |

Values are redacted in every output format unless you ask otherwise. The tool never sends a secret anywhere.

## How a finding is scored

```
confidence = rule.base_confidence
           * context multiplier      (placeholder, example wording, doc path, comment)
           + entropy bonus           (only when the rule defines a floor)
```

`rule.base_confidence` is how specific the format is: a `ghp_` + 36 characters is 0.95, an anchored AWS key ID 0.93, a generic `password = "..."` 0.45. The context multiplier is where most false positives die: a placeholder value multiplies by 0.05, example wording on the line by 0.55, a documentation path by 0.5, an expression such as `os.environ["X"]` by 0.1. The floor defaults to 0.4, so a generic rule needs a real-looking value in a real code file to reach you.

Inline suppression works with the markers other tools already use: `keyhawk:allow`, `gitleaks:allow`, `noseyparker:allow`, `pragma: allowlist secret`.

## Rules

`keyhawk rules` lists all of them: 76 content rules and 10 file rules. Adding one is a single `Rule(...)` entry in [`keyhawk/rules.py`](keyhawk/rules.py) with its pattern, severity, base confidence and, if it needs one, an entropy floor.

## Tests

```bash
python3 -m unittest discover -s tests -v
```

## License

MIT. No paid service, no telemetry, no network access.
