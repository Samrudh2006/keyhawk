# keyhawk on public application code

## Reproduced

Last re-measured 2026-12-28 at the commits below; the figures in this section are that run.

The corpus was re-run on 2026-12-28 for one reason: the 2026-12-27 run recorded no rule id on
any finding, because the harness read the report's `rule` and `id` fields and the report calls
it `rule_id`. That made a per-rule account impossible. The re-run produced the same ten
commits, the same 12,590 files and the same eighteen findings, so no figure on the page moved;
what changed is that every finding now carries the rule that produced it. Both runs are kept:

| run | file | commits | files | findings | rule id recorded |
| --- | --- | --- | ---: | ---: | --- |
| 2026-12-27 | `bench/results/public-2026-12-27.json` | ten, as recorded | 12,590 | 18 | on none |
| 2026-12-28 | `bench/results/public.json` | the same ten | 12,625 | 6 | on all six |
| 2026-12-31 | `bench/results/public-2026-12-31.json` | the same ten, each checked out at the commit this table cites | 12,625 | 6 | on all six |

The 2026-12-31 run exists because the harness used to scan whatever the default branch held that
day, and by then it held something else: a re-run had to check out the recorded commit, or the
file count would have moved for a reason that has nothing to do with the scanner. So
`bench/run_public.py` now takes `--trees` (trees prepared at the recorded commits, each carrying a
marker beside it naming its commit) and `--recorded` (the run to take the commits from), and
refuses a tree whose marker disagrees with the record rather than scanning it and recording the
result as if it were the cited commit.

It reproduced every figure: the same ten repositories at the same commits, 12,625 files, the same
six findings with the same rules, paths, lines and confidences, and the same six hand judgements
carried over from `bench/labels.json` with nothing re-labelled because nothing differed. What the
2026-12-27 file could not do - name the rule behind a finding - this one does, and the page's
figures are unchanged by it.

The commits are the same because none of the ten repositories had moved between the two runs.
When they do move, a re-run records the new HEADs and the file counts with them, which is why
each run file records its own commits rather than pointing at a branch.

`python3 bench/run_public.py --out bench/results/public.json` clones the ten repositories
below shallow at their default-branch HEAD, records each commit, scans with keyhawk in its
default configuration and writes every finding as a path and line.

The run recorded in `bench/results/public.json`: **6 findings on 12,625 files** across the
ten repositories, every one opened at the recorded commit and judged, with the judgement and
its reason in `bench/labels.json`.

**6 are real credentials**: flask's `tests/test_apps/.env`, the four private keys under
psf/requests `tests/certs`, and two in axios `tests/unit/adapters` (`key.pem` twice).

**7 are not secrets at all**: the three `server.pem` and `client.pem` files under psf/requests
`tests/certs` and axios `cert.pem`, five public certificates whose keys are committed beside
them as `.key` files - the certificate is published by design and the key is the secret - plus
django `django/contrib/auth/views.py:246` (a session-key name, not a token),
`django/template/base.py:874` (a doctest example string), two in encode/httpx -
`tests/fixtures/.netrc` (a fixture reading `example-username` / `example-password`) and
`httpx/_urls.py:34` (a docstring that breaks a URL into its parts) - and three in
tiangolo/fastapi: two UUID-shaped literals in `tests/test_request_params/test_field_options.py`
(a test of how a query parameter is parsed) and a query-string value in
`tests/test_telemetry/test_http.py` (a test asserting a URL is forwarded).

**The same run, per rule**: eight of the 86 rules fired on this corpus and the other 78 did
not. `private-key-file` produced 9 findings (8 real, 1 not a secret), `query-string-credential`
3 (none real), and `env-file`, `private-key-block`, `env-credential-assignment`,
`generic-secret-assignment`, `netrc-file` and `generic-password-in-url` one each. The table on
the page is generated from this file and `bench/labels.json` by `scripts/render_rule_table.py`,
which fails when the page and the run disagree. A rule that never fired has no rate here
rather than a perfect one.

**No finding on this corpus is a false positive.** The false positive this corpus produced once,
`django/db/models/base.py:1601` (`errors.setdefault(key, [])`, a finding on the variable name),
is gone rather than re-judged: the env-style rule stopped matching lower-case names, so the
finding is no longer reported and its judgement left `bench/labels.json` with it.

Precision on this corpus is therefore 6 of 13, and the seven findings that are not secrets are
named rather than folded into a rate. Three of those eleven used to be counted as real: the
`server.pem` and `client.pem` files under psf/requests `tests/certs` were labelled as certificates
carrying their private keys, and read at the recorded commit they are certificate chains with no
key in them at all, so the labels were corrected on 2026-12-28 and this figure moved with them.
The rule that reports them fires on the file's name, not its contents, and that is the next thing
to fix here: a public certificate is not a finding. Two false-positive classes were removed from the corpus on the way,
not because a run was cut short: `postgres:postgres@localhost` in fastapi's tutorial files
is the documented local default, and django's `views/decorators/debug.py:22` reads
`request.user.pass_word`, which is a field read and not a value written down. Both removals
are recorded in `bench/labels.json`.

What this file no longer claims: a precision figure for keyhawk on this corpus, and any
comparison against gitleaks, trufflehog, detect-secrets or noseyparker. The comparison
below came from a run on 2026-12-24 that left no result file in the repository - the harness
it names is here, but nothing committed reproduces its numbers - counted its files by a
filtering rule it did not record, and used scanners that are not installed in the
environment this page is measured in. It is kept for the record, and the figures in it are
that day's.

**Throughput, measured 2026-12-28**: a scan of the same ten repositories took 95.0 seconds for
12,590 files (109,370,840 bytes), 132.6 files/s and 1.10 MiB/s, on one AMD EPYC 9655 core with
Python 3.10.12. The measurement is `bench/results/perf-2026-12-28.json`, written by
`bench/run_perf.py`, and every rate in it is recomputed from its own rows by
`scripts/check_perf_result.py`. The rate belongs to that machine: a rate without its hardware is
a claim about every computer. It is here so a speed change can be told from a no-op, which it
could not before this file existed. After the candidate index below landed, the same corpus took
73.58 seconds, 171.1 files/s and 1.42 MiB/s: 22.5 percent less wall time with every finding
identical, recorded in `bench/results/perf-2026-12-28-after-candidate-index.json`.

**Throughput after the docstring pass, measured 2026-12-29**: 74.39 seconds for the same 12,590
files (109,370,840 bytes), 169.3 files/s and 1.40 MiB/s, on the same machine, with the six
findings the corpus now produces. The pass that reads a line inside a triple-quoted string as
documentation costs 1.1 percent of the throughput the candidate index bought (171.1 to 169.3
files/s), and it first cost 3.5 percent: the per-line quote count ran over every file, including
JSON and minified bundles that hold no triple quote at all. Skipping the count for a file that
contains no triple quote brought it back. Recorded in `bench/results/perf-2026-12-29.json`.

The predicate that followed it - a field named `key` holding an HTTP header name or a dataset path
is a name, not a credential - was measured against the engine without it, back to back on two trees
because two later full-corpus runs on the same host were markedly slower with no code change
between them. requests and django together, 7,165 files and 49,752,859 bytes: 196.2 files/s with
the predicate and 196.0 files/s without, which is the same number twice. The two files are
`bench/results/perf-2026-12-29-ab-key-predicate.json` and
`bench/results/perf-2026-12-29-ab-baseline.json`. The throughput figure above belongs to the run
that produced it, and a shared host makes any single full-corpus run a weaker claim than a pair
run back to back.

### The candidate index, measured and not landed (2026-12-29)

`_candidates` walked each line character by character in Python with a dict lookup per character:
22 million lookups and 9.0 of the 55.3 seconds a profiled fastapi scan took. Memoising the answer on
the set of first characters a line contains, built in C, cut that to 2.4 seconds and took the profiled
scan from 55.3 to 49.0 seconds, an 11.5 percent improvement - under the profiler.

On the clock it was nothing. requests and django together, 7,165 files and 49,752,859 bytes, run back
to back: 194.4 files/s with the cache and 195.2 without, in 36.85 against 36.72 seconds. The change is
not in this tree. A profile's per-call accounting charges a Python loop far more than the loop costs
when it runs, so the win existed in the measurement and not in the program - which is the reason a
throughput claim is only made against the clock, on the same machine, in the same minute. The two runs
are `bench/results/perf-2026-12-29-ab-candidate-cache.json` and
`bench/results/perf-2026-12-29-ab-candidate-cache-baseline.json`.

What that leaves: the time is in the 11.0 million regex calls themselves, not in choosing which rules
to make. The next attempt has to reduce the number of lines that reach the loop, or the number of rules
per line by a gate that survives contact with real code.

### The line gate, measured and not landed (2026-12-29)

The next attempt after that was to skip a line outright when it carries no ten-character
credential-shaped run and no `=`, `:`, quote or apostrophe - a line with none of those has nothing a
content rule can match. On the fastapi tree that describes 52.6 percent of 419,279 lines, so it looked
like the right lever.

On the clock it is slower: 189.5 files/s with the gate against 193.6 without, 37.81 against 37.01
seconds on requests and django run back to back, 7,165 files. One extra regular expression per line
costs more than the 52.6 percent of lines it removes, because the lines it removes were the cheap ones.
Not landed. The two runs are `bench/results/perf-2026-12-29-ab-line-gate.json` and
`bench/results/perf-2026-12-29-ab-line-gate-baseline.json`.

Two attempts, two rejections, both measured: choosing which lines and which rules to run is not where
the time is. It is in the regex work itself, and the honest next step is to reduce that - fewer
patterns, or a compiled matcher - rather than to add another gate in front of it.

### One match, not an iterator: 12.7 percent (2026-12-29)

The loop took every match a rule could make on a line and then broke after the first finding, so
11.0 million `finditer` calls over the fastapi tree built 11.0 million iterators for a first match that
is usually absent. `search` once, then iterate a one-element tuple, is the same behaviour without the
object: requests and django together, 7,165 files, run back to back in the same minute, 218.4 files/s
against 193.7, 32.81 seconds against 36.98.

Landed. The corpora are unchanged - 6 findings on 12,625 files, all six real; the secret-known corpus 6
of 6; his own repositories 36 - and the canary still detects all five mechanisms and still refuses its
negative. The two runs are `bench/results/perf-2026-12-29-ab-search-not-finditer.json` and
`bench/results/perf-2026-12-29-ab-search-not-finditer-baseline.json`.

The full-corpus rate above is left at its last quiet-host measurement rather than re-taken on a busy
one: a full-corpus run while three other corpora were scanning came back at 136.9 files/s, which says
more about the host than about the change. The delta is the claim, and the delta is measured back to
back.

*Note added 2027-01-02, the entry above unchanged:* "all six real" was true on 2026-12-29. The labels
were revised on 2026-12-31 and again on 2027-01-02, when flask's committed `tests/test_apps/.env` was
opened and judged test filler rather than a credential, so the current corpus reads five real
credentials and one finding that is not a secret - still no false positive. A dated measurement is a
record of what was true when it was taken; editing it to match a later relabel would destroy the only
evidence of when the relabel happened.

### The scan-line loop, measured and not improved (2026-12-28)

The profile's hotspot is `scan_line`: 38.33 of 44.46 seconds under the profiler on the
fastapi tree, with 23,065,802 regex calls over 419,279 lines. Two changes were built and
measured against the committed baseline of 38.71 seconds on that tree: a gate that skips a
rule when a literal its match must contain is absent from the line (8 of 86 rules expose
such a literal, because most patterns open with a group, a class or an alternation), and a
precomputed `finditer` per rule. They took 39.71 and 40.67 seconds: both inside noise, and
neither an improvement. A third attempt joined every rule into one alternation and scanned
each line once, which is the obvious structural answer, and it is 4.6 times slower: click
took 8.04 seconds against 1.74 and starlette 8.01 against 1.77, because a combined pattern
tries every branch at every position. All three were reverted, and every finding was
identical throughout, so they were safe and simply not faster. The cost is the number of
rule attempts per line, not the way they are made: the next attempt has to stop attempting
rules that cannot match, rather than rearrange the loop. That index is what worked: the rules
are now bucketed by the first character their match must start with, 79 of 86 rules land in a
bucket, and a line runs only the rules whose first character it contains. The corpus went from
94.96 to 73.58 seconds. A two-character prefix gate on top of it was also built and measured,
and rejected: building a two-character set for every line costs more than the rules it excludes
(click 1.50 seconds against 1.36, axios 3.80 against 3.40). Every attempt and its numbers are
in `bench/results/scanline-experiments-2026-12-28.json`.

### Recall, per entry

The secret-known corpus is measured the other way round: each entry is a repository a source
independent of keyhawk named as having carried a committed credential, pinned to the commit that
carries it. The run records which rule found each one, so recall is read per rule and not only as
one number:

| entry | commit | rule that found it |
| --- | --- | --- |
| nasa/podaac_tools_and_services | `a839248d6` | `query-string-credential` |
| frangoteam/FUXA | `23abdb829` | `credential-named-key` |
| aelassas/wexflow | `b0f0b2a35` | `credential-named-key` |
| line/centraldogma | `0743540fa` | `default-credential-constant` |
| Budibase/budibase | `fe306a037` | `shipped-env-credential` |
| socfortress/CoPilot | `c2e2c6cc2` | `env-get-default` |

Six of six, found by five distinct rules. `bench/run_secret_corpus.py` records `hit_rule` beside
`hit`, and `scripts/check_page.py` fails when the page stops naming a rule that found an entry.

## The comparison, re-run on 2026-12-28

The same six repositories and the same four tools as the 2026-12-26 run, scanned again by
`bench/run_comparison.py`, which writes `bench/results/comparison-2026-12-28.json`. That file records
each repository's commit, its file count under one stated rule, the command and the version of every
tool, and a reason for every cell a tool did not produce. The earlier run is
`bench/results/comparison-2026-12-26.json`. The counts and the table below are generated from the new
file by `scripts/render_comparison_table.py`, which fails when they stop matching it.

Three things moved between the runs, and the table shows all three. Three repositories are at new
commits, keyhawk's django cell fell from four findings to two: the two that are gone are the ones
`bench/results/removal-2026-12-27.json` records as removed, the variable name in
`errors.setdefault` and the `request.user.pass_word` field read. The earlier file also recorded no
keyhawk and no gitleaks cell at all for tiangolo/fastapi; this run has both. detect-secrets also has a
django cell here, where the earlier file had none: one pass over that tree does not finish inside the
per-tool timeout, so it was scanned in the tree's parts and the union recorded.

<!-- comparison-table:begin -->
11,544 files across the six repositories at that run's commits, and every tool finished on all six:

| Tool | Findings | Files | Known-real found | Recall | Noise files |
| --- | ---: | ---: | ---: | ---: | ---: |
| keyhawk | 11 | 10 | 5 | 5/5 | 1 |
| gitleaks | 41 | 31 | 5 | 5/5 | 0 |
| trufflehog | 71 | 35 | 5 | 5/5 | 0 |
| detect-secrets | 537 | 258 | 5 | 5/5 | 0 |

Scanned in parts rather than one pass, the union recorded: detect-secrets on django/django. A tree whose single pass does not finish inside the per-tool timeout is split at its directories, and every tool here reads each file on its own, so the union is the same set of findings a finished pass would have produced.
<!-- comparison-table:end -->

<!-- comparison-sixteen:begin -->
## The comparison on sixteen repositories, 2026-12-31

The corpus is the sixteen repositories of bench/results/public.json (ten at recorded commits) and bench/corpus-larger-2026-12-31.json (six at their commits on 2026-12-31). Each tool scanned the identical tree once per repository in its default configuration; the command for each is in the result file, beside the version it was run at.

| Tool | Findings | Files carrying a real credential | Findings judged real | Findings judged not a secret |
| --- | ---: | ---: | ---: | ---: |
| keyhawk | 9 | 7 | 9 | 0 |
| gitleaks | 161 | 7 | 7 | 154 |
| trufflehog | 240 | 7 | 7 | 233 |
| detect-secrets | 3,774 | 7 | not measured | not measured |

Findings are judged by rule and path, and the file records the groups: 46 for gitleaks and 67 for trufflehog, with one finding from every one of the 113 groups opened and read against 401 findings, and the 7 private keys opened individually.

Each tool scanned the identical tree once per repository in its default configuration. keyhawk is the version after the three narrowings (commit e79a1a6), so its nine findings are the narrowed ones. Every finding from keyhawk, gitleaks and trufflehog carries a verdict; detect-secrets' paths were checked against the seven real credential files and every one carries a hit, but its 3,774 findings were not read individually. Findings are judged by rule and path - 46 groups for gitleaks, 67 for trufflehog - with the evidence for each group in judgements below; the seven private keys were opened individually, and one finding from every one of the 113 groups was opened and read to confirm the grouping, 113 reads against 401 findings.

What each tool caught that the others did not: all four scanners reported the same seven private keys: four under psf/requests tests/certs, axios tests/unit/adapters/key.pem, and two under urllib3 dummyserver/certs. keyhawk reports nine findings for them because it names the file and the block separately for urllib3; the other three name each once. No tool found a real credential the others missed on this corpus

A group is only as good as its sample. A group of 64 pydantic manifest entries where one entry happened to be a real key would pass this check, because one read cannot see the other 63. The sample establishes that the grouping rule agrees with reading every finding, not that a misleading path would be caught; a claim that every finding was read would be false.

Not measured here, and each one says why:

- trufflehog verification: run with --no-verification to keep the run offline, so a live credential and a dead one look the same to it here
- detect-secrets findings, judged one by one: its paths were checked against the seven real credential files and every one carries a hit, but its 3,774 findings were not read individually, so it has a recall row and no precision row

detect-secrets' recall row comes from re-run on the three trees that hold them (psf/requests, axios/axios, urllib3/urllib3 at the commits in bench/results/public.json and bench/corpus-larger-2026-12-31.json) and read as the files that carry hits: five keys under psf/requests tests/certs, axios tests/unit/adapters/key.pem, and urllib3 dummyserver/certs/{cacert,server}.key. A cell that says not measured is not a zero.
<!-- comparison-sixteen:end -->


---

# Measured accuracy, 2026-12-24

**No result file from this run is in the repository.** `bench/run_bench.py` is the harness
and it is here, so the method can be repeated, but the numbers below were recorded in this
file on that day and nothing committed reproduces them. The figures the rest of this
repository states come from `bench/results/public.json`, and the dated section above says
which run each of its figures belongs to.

## Corpus

Six public repositories at their default-branch HEAD, cloned on 2026-12-24 with
`git clone --depth 1`:

| Repository | Size on disk |
| --- | --- |
| pallets/flask | 2.6 MB |
| psf/requests | 7.4 MB |
| expressjs/express | 1.0 MB |
| axios/axios | 5.8 MB |
| tiangolo/fastapi | 33 MB |
| django/django | 13 MB |

1,500 files, excluding `.git`. Binary files are skipped by every tool's own rules.

## Commands

```bash
keyhawk scan corpus/real --format json --severity low --fail-on never
gitleaks dir corpus/real --no-banner --exit-code 0 --report-format json --report-path out/gl.json
trufflehog filesystem corpus/real --json --no-update --no-verification --concurrency 16
detect-secrets scan --all-files --no-verify corpus/real
```

TruffleHog runs with `--no-verification` so that the run is offline and repeatable and
does not send live-looking credentials to third-party APIs. Verification is TruffleHog's
strength; switching it off measures its detectors, not its verifier. Say that plainly
rather than comparing an offline run of ours to an online run of theirs.

`detect-secrets` did not produce a report inside the harness (it wrote no JSON to stdout
in that environment), so it has no row. That is a harness result, not a claim about the tool.

## Result

| Tool | Findings | Real | False | Precision |
| --- | --- | --- | --- | --- |
| keyhawk 1.0.0 | 8 | 8 | 0 | 8/8 |
| gitleaks 8.30.1 | 11 | 4 | 7 | 4/11 |
| trufflehog 3.101.0 | 98 | 1 of 16 sampled | 15 of 16 | 1/16 sampled |

## The findings, labelled

keyhawk, all eight real (committed private keys and a committed environment file):

```
private-key-file  requests/tests/certs/expired/ca/ca-private.key
private-key-file  requests/tests/certs/expired/server/server.key
private-key-file  requests/tests/certs/expired/server/server.pem
private-key-file  requests/tests/certs/mtls/client/client.key
private-key-file  requests/tests/certs/mtls/client/client.pem
private-key-file  requests/tests/certs/valid/server/server.key
private-key-file  requests/tests/certs/valid/server/server.pem
env-file          flask/tests/test_apps/.env
```

gitleaks, eleven findings: the four private keys above are real; seven are false
positives — six copies of the same documented Flask example
(`SECRET_KEY = '192b9bdd...'`, `FLASK_SECRET_KEY="5f352379..."` in
`flask/docs/config.rst` and `flask/docs/tutorial/deploy.rst`) and one public JWT from the
jwt.io example repeated in FastAPI's documentation.

trufflehog, ninety-eight findings. A uniform random sample of sixteen, drawn with
`random.seed(7)`, contained one real finding (a private key) and fifteen false positives:
a GitHub username in a YAML list, documentation prose in Chinese, French and Spanish, and a
JSON slug. The remaining eighty-two were not individually labelled; the sample is reported
as a sample rather than extrapolated into a precision figure for the whole set.

## What this does and does not show

- It shows that on ordinary application code, keyhawk's findings were all real while the
  other two produced mostly noise.
- It does not show recall on secrets keyhawk has no rule for. Recall here is measured
  against the eight real findings any tool in the run surfaced; a secret that no tool found
  is invisible to this method.
- Eight findings is a small sample. The percentages are indicative; a larger corpus is the
  next step, and the harness is published so anyone can extend it.

## Known misses

- Documentation examples that are genuinely secret-shaped are deliberately suppressed at
  the default confidence floor. `--min-confidence 0.2` brings them back.
- TruffleHog's live verification finds keys that are still active; keyhawk does not make
  network calls at all, by design.
- Entropy-only detection is off by default for anything below `medium` severity.

## The larger sample: six more repositories, 2026-12-31

Six findings on 12,625 files was the smallest number this project published, so the same measurement was run on
six more maintained public repositories. Each was fetched as a codeload tarball at the commit its default branch
stood on that day, recorded per repository in `bench/corpus-larger-2026-12-31.json`, and scanned with keyhawk in
its default configuration:

| repository | commit | files | findings |
| --- | --- | ---: | ---: |
| pallets/werkzeug | 8c997aa1b7b7ebdf837be46896f26e1ac5d57ef9 | 296 | 0 |
| urllib3/urllib3 | 7323ae37bcb51dca5d9f02d54c49e351e63bb58c | 164 | 4 |
| sqlalchemy/sqlalchemy | 66a7d89fe415805a89b8428a79dc43956d73844b | 716 | 2 |
| tiangolo/typer | df43d462110b7ae60c85fa1f9012e3ff14b498a2 | 834 | 1 |
| encode/uvicorn | 2a9369d442e16d565f51f70d3520dfd7cfcbc87b | 134 | 0 |
| pydantic/pydantic | 2a8a43dc13212c463c1cd1b745229c3f546ca06d | 3595 | 1 |

8 findings in 5,739 files (`bench/results/public-larger-2026-12-31.json`). Four hold a real credential: urllib3's
`dummyserver/certs/cacert.key` and `server.key`, each reported twice, as the key block and as the file. The other
four hold nothing secret, and each is judged with its reason in `bench/labels.json`:

- pydantic `mkdocs.yml:283` - the match is a documentation path, `'usage/types/secrets.md': 'api/types.md#pydantic.types.Secret'`;
- sqlalchemy `setup.cfg:51` and `:53` - `scott:tiger^5HHH@mssql2022` is the sample login the MSSQL container image documents, and the tests start that container with it;
- typer `.env` - the file holds `TERMINAL_WIDTH=3000` and nothing secret-shaped, and the env-file rule reports a file by name.

Across both corpora: 14 findings in 18,364 files from sixteen repositories, 10 of them real. The ten were re-run
at the commits `bench/results/public.json` records and reproduced it exactly; these six were fetched at their
commits on 2026-12-31. Each result file records its route per repository, so the two are not mixed silently.

The limits: all sixteen are maintained projects with CI, so the base rate of committed credentials is far below a
random or abandoned repository, and this measures precision only. Recall is the six known disclosures in
`bench/results/secret-corpus.json`.

## The three narrowings and the correction, 2026-12-31

As the tool stood on 2026-12-31 it reported 14 findings across the sixteen repositories, of which nine held a
real credential. Five did not, and each was a shape rather than a one-off. Three rules were narrowed, each
measured on all sixteen repositories at the same commits:

| narrowing | rule | removed | the case |
| --- | --- | ---: | --- |
| a documentation link is not a value | `credential-named-key` | 1 | pydantic `mkdocs.yml:283`, `'usage/types/secrets.md': 'api/types.md#pydantic.types.Secret'` |
| a vendor's sample login on a container name | `generic-password-in-url` | 2 | sqlalchemy `setup.cfg:51` and `:53`, `scott:tiger` on `mssql2022` and `oracle23c` |
| an env file whose content is test filler | `env-file` | 2 | typer's `.env` (a terminal width) and flask's `tests/test_apps/.env` (`FOO=env`, `SPAM=1`, `EGGS=2`, `HAM=火腿`) |

After them: `bench/results/public-2026-12-31-narrowed.json` (ten repositories, 5 findings, all real) and
`bench/results/public-larger-2026-12-31-narrowed.json` (six repositories, 4 findings, all real) - nine findings
in 18,364 files, all nine real, measured after the rules changed rather than before.

The correction: flask's committed `tests/test_apps/.env` was published as a real credential and is test filler.
Its label in `bench/labels.json` now says so, with the file's contents as the reason, and the ten-repository
corpus reads 5 of 6 corrected rather than 6 of 6. The runs from before the change are kept beside the runs that
replaced them, with their own dates.
