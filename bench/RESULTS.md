# Measured accuracy, 2026-12-24

This file is the evidence behind the numbers in the README. Re-run it yourself with
`python3 bench/run_bench.py`; the harness is in this directory.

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
