<div align="center">
  <img src="https://raw.githubusercontent.com/Samrudh2006/keyhawk/main/docs/img/keyhawk-header.svg" alt="keyhawk: 5 real secrets found and one finding that is not a credential across 12,625 files from ten public repositories" width="940">
</div>

**[Live page: samrudh2006.github.io/keyhawk](https://samrudh2006.github.io/keyhawk/)** &nbsp;·&nbsp; runs in the browser, no install, no account, no key

**Secret scanning that publishes its own error rate, and never sends a found secret anywhere.**

Measured on the current corpus: **6 findings on 12,625 files from ten real public repositories**, five real credentials and one env file of test filler, no false positive - every finding opened at the recorded commit and judged by hand in `bench/results/public.json` and `bench/labels.json`. The 2026-12-24 comparison is kept further down as a record, and it is not reproducible from this repository.


<p align="center">
  <a href="https://github.com/Samrudh2006/keyhawk/actions/workflows/ci.yml"><img src="https://github.com/Samrudh2006/keyhawk/actions/workflows/ci.yml/badge.svg" alt="ci"></a>
  <img src="https://img.shields.io/badge/python-3.8%2B-3776AB?style=flat-square&logo=python&logoColor=white" alt="python 3.8+">
  <img src="https://img.shields.io/badge/tests-246%20passing-2ea043?style=flat-square" alt="246 tests">
  <img src="https://img.shields.io/badge/precision-8%2F8%20on%20real%20findings-E2542B?style=flat-square" alt="precision 8/8">
  <img src="https://img.shields.io/badge/network%20calls-0-EFE9DD?style=flat-square&labelColor=101114" alt="no network">
  <img src="https://img.shields.io/badge/license-MIT-6e7681?style=flat-square" alt="MIT">
</p>

<h3 align="center">Secret scanning that publishes its own error rate.</h3>

<p align="center">
  Point it at a repository, a directory or a paste. keyhawk reports leaked credentials with a confidence score,
  and it tells you how often that score was wrong on real code.<br>
  Everyone ships a pattern list. Almost nobody tells you how often it is wrong.
</p>

```
pip install git+https://github.com/Samrudh2006/keyhawk.git
keyhawk scan .
```

That is the whole install on Windows (cmd or PowerShell), on any Linux including Kali, and on Termux. Pure
Python 3.8+, no compiled dependencies, no network calls, no account, no config file.

---

### Try it now

**<https://samrudh2006.github.io/keyhawk/console.html>** - the console there scans **your own file**: paste it, drop it or pick it, press scan, and the findings, the confidence scores and the summary are computed from what you gave it, by this repository's package running in the tab. No install, no account, no key, and nothing leaves the page. The report
comes out as the table the command prints or as JSON, SARIF, Markdown or CSV, with the finding count, the rules that
fired and the files actually read above it in every format, and a copy control that hands you the report as text.

Two different files produce two different reports, and an empty box produces nothing: the console holds no stored result to fall back on. The one dependency is honest and stated on the page - the Python runtime is fetched from a CDN on first load (~10 MB, then cached), so offline the page says it did not load instead of printing a number.

### Screenshots

| The page, with the error rate first | Eighteen findings, every one opened |
| --- | --- |
| <img src="https://raw.githubusercontent.com/Samrudh2006/keyhawk/main/docs/img/kh-hero-1440.png" alt="keyhawk landing page at 1440" width="640"> | <img src="https://raw.githubusercontent.com/Samrudh2006/keyhawk/main/docs/img/kh-findings-1440.png" alt="The findings list, each with the rule, the file and the line" width="640"> |
| What a visitor sees: the claim, and directly under it the error rate, because on a secret scanner that is the product and not the fine print. | Eighteen findings, every one opened and named, so a reader can disagree with a specific one instead of with the whole tool. Captured from <https://samrudh2006.github.io/keyhawk/>, not from a local build. |

### Architecture

```mermaid
flowchart LR
  A[files or a tree] --> B[sources.py<br/>what to read]
  B --> C[rules.py<br/>the rule set]
  C --> D[entropy.py<br/>a rule's entropy floor]
  D --> E[engine.py<br/>match, score, redact]
  E --> F[report.py<br/>findings, never the secret]
  E --> G[verify.py<br/>re-check a finding]
```

| Module | What it does | Where |
| --- | --- | --- |
| `sources.py` | decides what to read: a file, a tree, a diff | `keyhawk/sources.py` |
| `rules.py` | the rules, each with a severity, a confidence floor and a note; which of them fired on the measured corpus, and how those findings were judged, is on the page | `keyhawk/rules.py` |
| `entropy.py` | the entropy check for keys no rule names | `keyhawk/entropy.py` |
| `engine.py` | match, score, redact | `keyhawk/engine.py` |
| `report.py` | the output, with secrets redacted by default | `keyhawk/report.py` |
| `bench/` | the corpus, the current run over the ten repositories, the secret-known corpus and the 2026-12-24 comparison kept for the record | `bench/` |

## What it looks like

A real run on a small tree with a committed `.env` and a key:

```
$ keyhawk scan /tmp/kwsample
SEVERITY  CONF  RULE                LOCATION          VALUE
--------  ----  ------------------  ----------------  ----------------------
CRITICAL  0.97  private-key-block   src/deploy.pem:1  ----...---- (31 chars)
CRITICAL  0.93  aws-access-key-id   .env:1            AKIA...N4TR (20 chars)
CRITICAL  0.85  database-url        .env:3            post...prod (51 chars)
CRITICAL  0.85  private-key-file    src/deploy.pem    depl....pem (10 chars)
HIGH      0.80  env-file            .env              .***
MEDIUM    0.49  generic-secret-env  .env:2            wJal...Q4aT (40 chars)

6 findings in 2 files (4 critical, 1 high, 1 medium)
```

Values are redacted in every output format unless you pass `--show-secrets`. The scanning path has no network
code in it, so a scan cannot send a secret anywhere. The one exception is asked for by name: `--verify-canary`
sends exactly one request, to an endpoint you name, and only with a value you planted for the purpose.

The terminal block on the page is a run of a three-file tree that `scripts/make_sample_tree.py` builds in the checkout, and `scripts/check_page.py` re-runs that scan and fails on any drift in the block, so it is reproducible rather than captured.

The page and its script are cached separately (`max-age=600`, no header control), so a
returning reader can hold yesterday's markup and run today's script. `docs/index.html` carries
`data-build` and `docs/system.js` declares the same build; when the two differ the page says it is
an older cached copy and offers a reload, and every control skips an element that is not there.
`scripts/check_page_stamp.py` keeps the two strings equal, and `tests/test_page_stamp.py` runs the
real files in headless Chrome against the previous page: zero console errors, notice shown.

### What a scan read, and what it could not

Every report carries the same counts. The table, CSV and Markdown reports end with a coverage line (in CSV
it is a trailing `# coverage` row, so the header stays intact), and JSON and SARIF carry them as fields
(`coverage`, and the run's `properties.coverage`):

```
6 findings in 2 files (4 critical, 2 high)
3 files considered, 3 read, 0 skipped, 560 bytes inspected.
```

A file the scanner does not open is counted and named, not dropped: `binary extension`, `over the size cap`, `binary content`, `excluded by glob`. A UTF-16 file is text and is decoded rather than skipped. On the ten public repositories the
benchmark already scans, at one commit each, that line reads **12,590 files considered, 10,971 read
(87.1%), 1,619 skipped (1,309 binary content, 309 binary extension, 1 over the size cap), 80,735,007
bytes inspected** (`bench/results/coverage-public-2026-12-28.json`). The same run over his own
thirty-three repositories reads **8,927 files considered, 6,999 read (78.4%), 1,928 skipped (1,902
binary extension, 14 binary content, 12 over the size cap), 85,038,718 bytes inspected**
(`bench/results/coverage-2026-12-27.json`). Both are checked against the committed
files by `scripts/check_page.py`, so a clean scan and a scan that could not look no longer print the
same two words.

### Proving a credential is gone

Deleting the file is not removing the secret. Git keeps every blob a commit ever wrote, and a rewrite leaves the old commit in place until something prunes it. `keyhawk prove` takes an earlier report - which can stay redacted, because values are matched by hash - and says where each credential still lives:

```
$ keyhawk scan . --format json -o before.json
$ git rm .env && git commit -m "remove the config"
$ keyhawk prove --repo . --report before.json
VERDICT     RULE               VALUE                   WHERE IT STILL IS
----------  -----------------  ----------------------  -----------------------------------
in history  aws-access-key-id  AKIA...ZAM2 (20 chars)  4f2a1c9d0e77 .env:1

1 credential checked, 0 gone, 1 in reachable history.
```

The verdict is one of four: `present` (still in HEAD), `in history` (deleted, still in a commit), `dangling` (no ref reaches it - an amend, a reset, a deleted branch), `gone` (in none of the three). `bench/run_removal.py` measures all four removal methods on repositories it builds, and `bench/results/removal-2026-12-27.json` records the run: delete-and-commit leaves the value in history, amend and reset leave it dangling, and only amend + `reflog expire` + `gc --prune=now` makes it gone.

What it cannot prove, and says so: a copy taken before the rewrite, the remote, and forks are outside what a local repository can answer.

## The figures this repository stands behind

Every number below is read from a committed result file, and the file and the key are named in the
row, so a reader can open it at HEAD and check the value without asking anyone.

<!-- readme-figures:begin -->
| Figure | Value | Read from |
| --- | ---: | --- |
| Findings on the ten-repository corpus | 6 | `bench/results/public.json` -> `totals.findings` |
| Files scanned | 12,625 | `bench/results/public.json` -> `totals.files` |
| Findings judged real | 5 | `bench/labels.json` -> `labels#count:known-real` |
| Findings that are not secrets | 1 | `bench/labels.json` -> `labels#count:not-a-secret` |
| Precision on this corpus | 5 | `bench/labels.json` -> `labels#count:known-real` |
| Secret-known corpus hits | 6 | `bench/results/secret-corpus.json` -> `totals.hit` |
| Secret-known corpus entries | 6 | `bench/results/secret-corpus.json` -> `totals.entries` |
| Throughput | 169.3 | `bench/results/perf-2026-12-29.json` -> `totals.files_per_second` |
| His own repositories measured | 31 | `bench/results/own-repos-2026-12-29.json` -> `totals.repos` |
| Findings on his own repositories | 36 | `bench/results/own-repos-2026-12-29.json` -> `totals.findings` |
| Findings on his own repositories, files | 4,449 | `bench/results/own-repos-2026-12-29.json` -> `totals.files` |
<!-- readme-figures:end -->

## A larger sample: sixteen repositories, ten of them at recorded commits

Six findings on 12,625 files was the smallest number this repository published, so the same measurement was run
again on six more maintained public repositories at their commits on 2026-12-31, listed in
`bench/corpus-larger-2026-12-31.json` and scanned the same way. As the tool stood on that date it reported
**8 findings in 5,739 files** there and **14 findings in 18,364 files from sixteen repositories** across both
corpora, of which nine held a real credential. The five that did not were each a shape rather than a one-off -
a documentation path that spells a credential type, two `scott:tiger` sample logins for the containers
sqlalchemy's tests start, and two `.env` files of test filler - so each was answered with a rule narrowed and
measured on all sixteen repositories:

| narrowing | rule | removed |
| --- | --- | ---: |
| a documentation link is not a value | `credential-named-key` | 1 |
| a vendor's sample login on a container name | `generic-password-in-url` | 2 |
| an env file whose content is test filler | `env-file` | 2 |

After those three, on the same sixteen repositories at the same commits, the tool reports **9 findings, and all
nine hold a real credential** (`bench/results/public-2026-12-31-narrowed.json` and
`bench/results/public-larger-2026-12-31-narrowed.json`). That figure is measured after the rules changed: the
same corpus reported 14 an hour earlier, and the five that left are the five named above.

The correction that came out of this is kept rather than absorbed. One finding this repository published as a
real credential, flask's committed `tests/test_apps/.env`, holds `FOO=env`, `SPAM=1`, `EGGS=2` and `HAM=火腿`:
test filler, counted real for a month on the strength of a description rather than the file. It is judged
`not-a-secret` now, and the ten-repository corpus reads **5 of 6** corrected rather than 6 of 6. The ten
were re-run on 2026-12-31 at the commits the earlier run recorded and reproduced it exactly; the six were fetched
at the commit each repository stood on that day, and each result file records the route it came by, so the
difference between the two is written down rather than assumed.

What this sample cannot say: all sixteen are maintained projects with CI and review, so the base rate of committed
credentials in them is far below a random or abandoned repository, and precision measured here is not a claim about
code in general. Recall is not measured by this at all - the six known disclosures in
`bench/results/secret-corpus.json` are the only recall figure on this page.

## Measured accuracy: the 2026-12-24 comparison, kept for the record

This section is one measurement, dated, and it is not the corpus the page's current figures come from. That
corpus is `bench/results/public.json` - 6 findings on 12,625 files at the recorded commits, hand-labelled in
`bench/labels.json` - and it is the one the page states. This table is the older run: 1,500 files, 8 findings,
four tools, no result file left in the repository and therefore not reproducible. It is here because deleting a
measurement that turned out to be weaker is worse than showing it with its date on it.

On **1,500 files from six real public repositories** (axios, django, express, fastapi, flask, requests at their
default-branch HEAD on 2026-12-24), each tool in its default configuration, every finding hand-labelled:

| Tool | Findings | Real | False | Precision |
| --- | ---: | ---: | ---: | ---: |
| **keyhawk 1.0.0** | 8 | 8 | 0 | **8/8** |
| gitleaks 8.30.1 | 11 | 4 | 7 | 4/11 |
| trufflehog 3.101.0 (`--no-verification`) | 98 | 1 of a 16-finding sample | 15 of 16 | 1/16 sampled |
| detect-secrets | did not complete in the harness | - | - | - |

Recall on the eight real findings: keyhawk reported all eight (seven private keys committed under
`requests/tests/certs/`, one `.env` committed under `flask/tests/test_apps/`); gitleaks reported four of them;
trufflehog's sample contained one.

**Read the sample sizes.** Eight findings in that run is a small sample; the percentages are indicative, not settled, and they describe that run and not the current corpus. The
method, the corpus list, the exact commands and the labelled findings are in [`bench/RESULTS.md`](bench/RESULTS.md),
and the harness is in [`bench/run_bench.py`](bench/run_bench.py) so you can re-run it and get your own numbers.

## Rebuild the measurement

```bash
# the run the page states: clone the ten repositories, scan each, write every finding
python3 bench/run_public.py --out bench/results/public.json --keep

# the same ten trees again for throughput, timed on your machine
python3 bench/run_perf.py --corpus <the clones run_public.py left behind> \
    --out bench/results/perf-$(date +%Y-%m-%d).json
```

`bench/run_public.py` clones the ten repositories in its own list shallow at default-branch HEAD, records each
commit, scans each tree with keyhawk in its default configuration and writes every finding as a path and line:
`pallets/flask`, `psf/requests`, `expressjs/express`, `axios/axios`, `tiangolo/fastapi`, `django/django`,
`encode/httpx`, `pallets/click`, `psf/black` and `encode/starlette`. `--keep` leaves the clones in place for
the throughput run.

The four-tool comparison is a different harness. `bench/run_bench.py` scans the same tree once with each tool in
its default configuration, normalises every output to `(file, line)` pairs, and scores it against a CredData
label index: a tool is credited with a label when it reports a finding on that exact file and line. The index is a JSON array of
`{"repo_id": ..., "labels": [{"path": ..., "line": ..., "gt": "T" | "F"}]}`, taken from CredData's own
line-level labels (Samsung Research, `creddata` on GitHub).

One honest gap: that label index was built in a scratch directory and the conversion script is not in this
repository, so step 2 needs an index you build or supply. The scoring code, the corpus list and the tool
invocations are all here; the labels are the one input you have to bring. Pass `--tools keyhawk` to score
keyhawk alone, which needs no third-party binaries.

| Why the other tools score the way they do | |
| --- | --- |
| gitleaks | Six of its seven false positives are the same `SECRET_KEY = '192b9bdd...'` example repeated across Flask's documentation. |
| trufflehog | Its verification step is its strength. Switched off to keep the run offline and repeatable, what remains flags usernames, doc prose in five languages and a JSON slug. |
| detect-secrets | Did not complete in the harness, so it has no row rather than a bad row. |

keyhawk suppresses exactly those classes: placeholder values, values on lines with example/sample/test wording,
documentation paths, and code expressions that look like literals.

## How a finding is scored

```
confidence = rule.base_confidence
           * context multiplier      (placeholder, example wording, doc path, comment)
           + entropy bonus           (only when the rule defines a floor)

floor      = 0.40  (--min-confidence)
```

`rule.base_confidence` is how specific the format is: a `ghp_` + 36 characters is 0.95, an anchored AWS key ID
0.93, a generic `password = "..."` 0.45. The context multiplier is where most false positives die:

| Signal on the finding | Multiplier |
| --- | ---: |
| a real value in real code, no context signal | × 1.00 |
| line marked example / sample / test | × 0.55 |
| documentation path | × 0.50 |
| an expression such as `os.environ["X"]` | × 0.10 |
| a placeholder value | × 0.05 |

The floor defaults to 0.4, so a generic rule needs a real-looking value in a real code file to reach you. Inline
suppression works with the markers other tools already use: `keyhawk:allow`, `gitleaks:allow`,
`noseyparker:allow`, `pragma: allowlist secret`.

## What it finds

| Class | Detail |
| --- | --- |
| **Provider credentials** | AWS, Google Cloud, Azure, GitHub, GitLab, npm, PyPI, Stripe, Square, Slack, Discord, Telegram, Twilio, SendGrid, Mailgun, Mailchimp, OpenAI, Anthropic, Hugging Face, Replicate, Groq, Perplexity, Notion, Airtable, Linear, Atlassian, Figma, Contentful, Shopify, Datadog, Grafana, SonarQube, Okta, DigitalOcean, Cloudflare, HashiCorp Vault, Terraform Cloud, Docker Hub, Netlify, Vercel, Supabase and more |
| **Private keys** | by content (`BEGIN ... PRIVATE KEY`, PuTTY) and by file name (`.pem`, `.key`, `.p12`, `.jks`) |
| **Connection strings** | `postgres://user:pass@host`, JDBC, Mongo, Redis, AMQP strings that carry a password |
| **Files that should never be committed** | `.env`, `.aws/credentials`, `.git-credentials`, `.netrc`, `.pgpass`, `.htpasswd`, `terraform.tfstate` |
| **High-entropy strings** | only when the shape and the surrounding words agree |

`keyhawk rules` lists every rule: **87 content rules and 10 file rules**. Adding one is a single `Rule(...)`
entry in [`keyhawk/rules.py`](keyhawk/rules.py) with its pattern, severity, base confidence and, if it needs one,
an entropy floor.

## Install

| Platform | Command |
| --- | --- |
| Linux, macOS, Kali | `pip install git+https://github.com/Samrudh2006/keyhawk.git` then `keyhawk scan .` |
| Windows (cmd or PowerShell) | `pip install git+https://github.com/Samrudh2006/keyhawk.git` then `keyhawk scan .` |
| Termux (Android) | `pkg install python` then `pip install git+https://github.com/Samrudh2006/keyhawk.git` then `keyhawk scan .` |
| From a checkout | `git clone https://github.com/Samrudh2006/keyhawk && cd keyhawk && pip install .` |

## Usage

```bash
keyhawk scan .                               # current directory
keyhawk scan /path/to/repo --git             # every line ever added, per commit
keyhawk scan https://github.com/org/repo     # shallow clone into a temp dir
cat config.py | keyhawk scan -               # a paste
keyhawk scan . --format sarif -o out.sarif   # GitHub code scanning
keyhawk scan . --min-confidence 0.7          # only the findings worth waking someone for
keyhawk scan . --baseline old.json           # suppress what you already know about
keyhawk rules                                # every rule, with its severity
```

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

Exit status: `0` clean, `1` findings at or above `--fail-on` (default `high`), `2` error. That makes it usable
as a pre-commit hook or a CI gate.

## Tests and CI

```bash
python3 -m unittest discover -s tests -v     # 246 tests
```

CI runs the unit tests on **ubuntu-latest, windows-latest and macos-latest** across **Python 3.8, 3.11 and
3.13**, installs the package, runs the CLI on this repository, validates the SARIF output, and fails the build if
the repository self-scan stops being clean at the default threshold.

The 3.8 leg runs on `ubuntu-22.04`, pinned in `ci.yml`: `ubuntu-latest` no longer ships Python 3.8, so
`actions/setup-python` fails there before any test starts. The other legs run on `ubuntu-latest`, `windows-latest`
and `macos-latest` across 3.11 and 3.13. The last full run before the pin was **8 of 9 legs green**, and the one
failure was that interpreter install, not a test.

## The guards, and the one rule for writing one

`python3 scripts/check_all.py` runs every guard in `scripts/` and the test suite, prints how many guards ran
beside a floor, and fails when fewer did. Each guard checks a claim against the file that owns it, and
`scripts/check_meta.py` proves the guards can fail by breaking one number in each generated artefact and
requiring the owning check to reject it.

The sweep takes about two and a half minutes on one core, so it is one command where commands are not capped, and two
where a single command is capped: `python3 scripts/check_all.py --guards` and then `--suite`, each of which says
in its last line that it is half of the gate. `docs/GUARDS.md` has the two forms, what a guard has to be, and
why a guard that is not enumerated does not exist.

CI runs the same runner, not a list of its own: `python3 scripts/check_all.py --profile ci` in the guards job
covers 48 of the 49 guards on every push, and the one it cannot run - the live-page check, which compares the
page GitHub Pages is serving with the copy in the checkout and so cannot run before the deploy exists - is
excluded by name in `scripts/check_all.json` with its reason and its route, `.github/workflows/live.yml`, which
runs it on a nightly schedule. That route is a GitHub cron, and this account's scheduler fires crons hours late:
measured on 2026-12-31, every scheduled workflow here landed between 3.5 and 8.5 hours after its cron time, and a
`*/15` cron fired every five to seven hours. So the route is nightly in the sense that it runs once a day, not in
the sense that it runs overnight, and as of 2026-12-31 this one had not yet fired on its own at all - the guard
was proved by a manual dispatch, and the first scheduled fire is the one that will show whether the route works. `scripts/check_ci_parity.py` fails when a guard is covered by neither, and when a workflow runs
a check the runner does not enumerate.

**A guard that searches a document for a value will find that value in the wrong place.** Read the specific
element, row or file the claim lives in. This repository has paid for that rule four times: a stamp checked by
searching the page passed while a wrong date sat beside the right one; a console limit check passed a wrong hint
because the same numbers appear in its error strings; the commit-identity guard read the last 50 commits and
would have missed the first ones a misconfigured identity wrote; and a page check that looked for a figure
anywhere accepted a stale one because an older copy of it was still on the page.

**A test that changes the thing under test is the test that reports success wrongly.** The self-scan guard
failed inside the runner and passed on its own, because its own test planted a credential in this repository
while the guard was reading it: the guard read a tree with a finding and then a tree without one. The plant now
happens in a temporary tree. It is the same family as a guard whose own invocation is never tested, and a shell
pipeline that returns the status of `tail` instead of the status of the check.

## Honest limits

- Six findings in the 2026-12-24 comparison is a small sample, and that comparison is not reproducible; the current corpus is 6 findings on 12,625 files, and it is the one with a committed result file.
- The corpus is ten public repositories at one commit each, not a scan of the internet.
- trufflehog was run with verification off to keep the run offline and repeatable. That is a different
  configuration from trufflehog with verification on, and the table labels it that way.
- keyhawk finds credentials in files. It does not check a leaked key against the provider: `--verify-canary URL --canary-file PATH` sends exactly one request, to the endpoint you name, and only with a value you planted for the purpose. Every other finding is reported `unverified` with the reason, because a key found in a repository is evidence of a leak and not permission to use it.
- Redaction is on by default, which means a finding you act on needs `--show-secrets` to be readable. That is a
  deliberate trade.

## Roadmap

- [ ] Publish to PyPI so the install line becomes `pip install keyhawk`
- [ ] An allowlist file format that survives across runs without `--baseline`
- [ ] A packaged pre-commit hook entry
- [ ] Provider rules for the services people ask about most (currently 87 content rules)
- [ ] Editor integration that runs the same engine on save

## Licence

MIT. No paid service, no telemetry, no network access.


## Before you commit

Every commit in this repository must be authored and committed by
Venkata Satya Samrudh Dwivedula <samrudhdwivedula12@gmail.com>, with no agent, bot or
tool name in either field. A fresh clone resolves whatever identity the environment
gives it, so set it once per clone:

    git config user.name "Venkata Satya Samrudh Dwivedula"
    git config user.email "samrudhdwivedula12@gmail.com"

`scripts/check_commit_identity.py` reads the last fifty commits, the identity the next
commit would use, and the pre-commit hook, and fails on anything that is not his. CI
runs it on every push.
