# The secret-known corpus: how a repository gets in

The public corpus in `bench/results/public.json` answers "what does keyhawk do on ordinary
application code". It cannot answer "does keyhawk find a credential that was really there",
because a real credential is rare in maintained code: sixteen findings over ten repositories
produced ten, and every one of them arrived by luck.

This corpus is the other half. It is chosen for secrets, not for size, and the rule for
choosing it is written here so the next person cannot drift it.

## The rule

**A repository enters this corpus only when a source independent of keyhawk names it as having
carried a committed credential.** That source is a public postmortem, a CVE, a disclosure
write-up, a bug-bounty disclosure or a regulator's filing, and its URL is recorded for every
entry. keyhawk's own output is never a reason to include a repository: selecting on "where
keyhawk found something" would make the corpus a mirror of the tool's rules, and a rule that
never fires could never be shown to be wrong.

Three things follow from that, and they are not negotiable:

1. **The commit is part of the entry.** A disclosure usually describes a tree that no longer
   exists: the credential gets rotated and deleted. The entry records the commit that carries
   the credential, so the measurement is repeatable, and it records whether that commit is the
   default branch at the time of measurement or an ancestor of it.
2. **A miss is a result.** When keyhawk does not report the credential the source names, that
   is the corpus working: it is a recall gap with a public source behind it, and it gets fixed
   as a bug, with a recall guard beside whatever changes.
3. **The source must name a committed credential, and the tree must carry it.** A disclosure that
   describes a credential exposure mechanism - a token reaching the client through configuration,
   a key in a deployed page - does not qualify however it is labelled, and an advisory's CWE tag
   is not evidence about what is in the repository. Each candidate is opened before it becomes an
   entry.
4. **The tree must not be a collection of planted credentials.** A security benchmark, a scanner's
   own results directory or a deliberately vulnerable training repository is unusable however
   good its source is: a hit cannot be attributed to the entry's credential rather than to the
   noise, and picking one out would be selecting by where keyhawk found something.
5. **A finding on the entry has to be attributable to the credential the source named.** Two
   candidates failed this after they were accepted as candidates: KeygraphHQ/shannon's tree is a
   scanner's own benchmark output, and frangoteam/FUXA's spelling-rule findings were 20 lockfile
   hashes before lockfiles were rejected. An entry whose findings cannot be told apart from noise
   measures the noise. Check the tree before trusting the hit, not after.
6. **The source is quoted, not summarised into a claim.** Each entry states what the source
   says was committed, in the source's own terms, and links it. An entry whose source cannot be
   re-read is removed rather than softened.

## How the entries are measured

`bench/secret-corpus.json` is the manifest, and `python3 bench/run_secret_corpus.py --out
bench/results/secret-corpus.json` clones each entry at its recorded commit, scans it with
keyhawk from this tree, and records whether the finding the source named is reported. A miss is
written as `hit: false` rather than dropped, because an entry the tool cannot find is the reason
this corpus exists. The committed result is `bench/results/secret-corpus.json`; a number that
was measured and not committed would not exist.

## The entries

| repository | commit | what the source says was committed | source | measured |
| --- | --- | --- | --- | --- |
| `socfortress/CoPilot` | `c2e2c6c` (tag `v0.1.56`, the last affected release) | a hardcoded JWT signing secret shipped as the fallback in `backend/app/auth/utils.py:28` and verbatim in `.env.example`; patched in 0.1.57 | GHSA-4gxj-hw3c-3x2x, 2026-04-24: https://github.com/socfortress/CoPilot/security/advisories/GHSA-4gxj-hw3c-3x2x | **found** by the `env-get-default` rule, after a first measurement that missed it. `backend/app/auth/utils.py:28` is `secret = os.environ.get("JWT_SECRET", "bL4unrkoxtFs1MT6A7Ns2yMLkduyuqrkTxDV9CjlbNc=")`. keyhawk reports 57 findings on that tree and none of them is this line: the credential is the second argument to `os.environ.get`, which is a shape no rule reads - not an assignment, not a quoted value after a credential name. The same literal in `.env.example` is a different question, and it is the shape the shipped-.env rule was written for. |
| `Budibase/budibase` | `fe306a03` (commit behind the annotated tag `v4.1.0`, the affected release) | the `hosting/.env` the docs tell users to download ships `INTERNAL_API_KEY=budibase`, and the worker accepts it as the internal API key; patched in 4.5.0 | GHSA-5fwm-m2ww-93vv, 2026-12-09: https://github.com/Budibase/budibase/security/advisories/GHSA-5fwm-m2ww-93vv | **found** by the `shipped-env-credential` rule, after a first measurement that missed it. `hosting/.env:14` is `INTERNAL_API_KEY=budibase`. keyhawk reports 63 findings on that tree, including one in `hosting/.env` itself, but none on line 14: the value is a product name, eight characters, and every credential rule wants either twelve characters or a digit. The hit test caught this the hard way - it counted a path before it counted a line, and the first run called it a hit off a different line in the same file. |
| `line/centraldogma` | `0743540` (tag `centraldogma-0.83.0`, the last release before the fix) | a hard-coded ZooKeeper replication secret `ch4n63m3` substituted whenever the operator omits `replication.secret`, in a client-facing SASL context; patched in 0.84.0 | GHSA-2j95-gqxf-v3vg, 2026-06-22: https://github.com/line/centraldogma/security/advisories/GHSA-2j95-gqxf-v3vg | **found** by the `default-credential-constant` rule, after a first measurement that missed it. `server/src/main/java/com/linecorp/centraldogma/server/ZooKeeperReplicationConfig.java:53` is `private static final String DEFAULT_SECRET = "ch4n3m3";`. keyhawk reports one finding on that tree and it is not this line: the value is seven characters, and every rule that reads a credential name requires at least twelve, because a shorter literal is far more often a word than a key. The advisory's own words are that the constant is leetspeak for "change me", which is the shape the placeholder filter exists to keep quiet - and it is a real secret in the shipped default. |
| `aelassas/wexflow` | `b0f0b2a` (tag `v10.2`, the last affected release) | a literal `JwtSecret` shipped in `appsettings.json`, so anyone who reads the public repository knows the HS256 signing key of a default deployment; patched in 10.4 | GHSA-mr7r-4p97-52m2, 2026-11-16: https://github.com/aelassas/wexflow/security/advisories/GHSA-mr7r-4p97-52m2 | **found.** `src/netcore/Wexflow.Server/appsettings.json:20` is `"JwtSecret": "b7a3c04f10e84c3f95a3f3497bda8e32"`, and the same literal ships in the three `setup/netcore/*/appsettings.json` files. Reported by `credential-named-key`, which is the rule that reads a camelCase credential name in a JSON file. |
| `frangoteam/FUXA` | `23abdb8` (tag `v1.2.11`, the last affected release) | a static fallback JWT signing secret `frangoteam751`, used when no `secretCode` is configured, high severity, patched in 1.3.0 | CVE-2025-69971 / GHSA-c8m8-3jcr-6rj5, 2026-03-06: https://github.com/advisories/GHSA-c8m8-3jcr-6rj5 | **found** by the `fused-credential-assignment` rule, after a first measurement that missed it. The literal is at `server/api/jwt-helper.js:6` as `var secretCode = 'frangoteam751';`; the first run read the tree (1,196 files considered, 1,079 read), reported 7 findings and not this line, because the assignment rule wants a word boundary before `secret` and `secretCode` has none. The rule names the camelCase spellings rather than guessing from a suffix, so `secretary` is not read as a credential. |
| `nasa/podaac_tools_and_services` | `a839248d6` (2025-05-05, default branch at measurement) | a hardcoded Elsevier Scopus API key in a public NASA repository, giving access to licensed academic data | Bugcrowd disclosure, 2025-05-12: https://bugcrowd.com/disclosures/9355808f-9f75-4631-95fb-b590c0219004/hardcoded-api-key-found-in-public-nasa-github-repository | **found** by the `query-string-credential` rule, after a first measurement that missed it. The key is at `retreive_CYGNSS/retreive_CYGNSS.ipynb.txt:160` as `APIKey=<32 hex characters>` in a URL query string. The first run read the file (53 files considered, 42 read, 11 skipped) and reported 0: the `.txt` path took the documentation penalty and the finding fell under the threshold. |

### What the first entry already says

The disclosure is marked "Resolved" on Bugcrowd, and the key is still in the default branch at
this commit. That is not a contradiction in the corpus: the entry records what the tree holds
and what the source says, and a credential that survived its own fix is the ordinary case, not
the exception.

The miss is a recall gap of a specific shape: a 32-character hexadecimal value in a URL query
parameter named `APIKey`. Fixing it means a rule for credentials carried in a query string,
and a rule for that shape needs a recall guard beside it - a real secret of the shape the rule
rejects that must still be reported - before it lands.

### Why the first entry is missed, as of 2026-12-28

The cause is the documentation-path penalty, not the absence of a rule for query strings. A
line whose path matches `DOC_PATH_RE` - which includes any `.txt` file - has its confidence
halved before the threshold is applied, and this file is a notebook export named
`retreive_CYGNSS.ipynb.txt`. A credential in a notebook export is treated as a credential in
documentation.

A rule for credentials in a URL query string was written and measured, then withdrawn rather
than landed half-judged. It reported the NASA key, and it also reported two values in
`fastapi/tests/test_request_params/test_field_options.py`, which are query-string values in
test URLs and need a judgement before they can carry a label. Exempting the rule from the
documentation penalty is the obvious fix for the miss, and applied generally to every rule it
surfaces twenty example JWTs in fastapi's translated documentation - so the exemption has to be
rule-scoped, with the reason stated in the code, and the two new findings judged in the same
commit that moves the figures.

### The two values the rule found, judged before it lands

`fastapi/tests/test_request_params/test_field_options.py:93` and `:116` are
`/?key=12345678-1234-5678-1234-567812345678` - a UUID-shaped literal in a test that checks how a
query parameter is parsed. Not secrets: the URL exercises parameter handling, and the UUID is a
placeholder written for the test, not a credential. They carry that judgement in
`bench/labels.json` when the rule lands, so the page moves to 18 findings, 10 real, 7 not
secrets, 1 false positive in the same commit as the labels.

The exemption is rule-scoped by decision, not by convenience: a `doc_exempt` field that only
the query-string rule sets, with the reason at the point of the exemption - a notebook export is
not documentation of a credential - and a recall guard beside it, a real secret in a genuine
documentation path that must still stay under the threshold, so the exemption cannot be copied
into a hole for every rule.

## Entries that were rejected, and why

A source naming a repository is not proof that the tree carries a credential. Each candidate is
opened before it becomes an entry, and a candidate whose tree does not hold what the source says
is recorded here rather than quietly dropped, so the next person does not re-do the check.

| repository | source | what the source says | what the tree holds |
| --- | --- | --- | --- |
| `MervinPraison/PraisonAI` | CVE-2026-57147 / GHSA-cwj8-7gp2-ggcw, 2026-06-17: https://github.com/advisories/GHSA-cwj8-7gp2-ggcw | a default JWT signing secret `dev-secret-change-me` in `praisonai_platform/services/auth_service.py`, patched in 0.1.6 | neither the default branch nor tag `v0.1.4` of the named repository contains `praisonai_platform` at all: the `praisonai-platform` package's source is not in the repository the advisory names, so there is nothing to clone, pin or measure. A source that names a repository still has to name code that is in it. |
| `KeygraphHQ/shannon` | CVE-2026-29023 / GHSA-QRVR-JQXG-65RV, 2026-03-09: https://github.com/advisories/GHSA-QRVR-JQXG-65RV | a hard-coded API key in the router configuration, exploitable when the router is exposed, mitigated in commit `023cc95` | the key is real and still there at that commit: `configs/router-config.json:3` is `"APIKEY": "shannon-router-key"`. The repository is still unusable as an entry, because its tree is a scanner's own benchmark output: 339 findings, 338 of them inside `xben-benchmark-results/`, where the credentials are planted on purpose. A hit there cannot be told apart from the noise, and an entry chosen from it would be an entry chosen by where keyhawk found something. Recorded as a recall observation, and then fixed: keyhawk did not report the router key, because a kebab-case phrase is a slug and the prefilter did not admit a quoted `APIKEY` name at all. The `static-api-key` rule reports it now, and the ten-repository corpus is unchanged at 18 findings, so the recall came without a precision cost. |
| `nuxtlabs/github-module` | CVE-2023-2138 / GHSA-fp2w-g92g-fgq4, 2023-04-18: https://github.com/advisories/GHSA-fp2w-g92g-fgq4 | a hardcoded GitHub token in the source of nuxt.com, patched in 1.6.2, labelled CWE-798 Use of Hard-coded Credentials | the fix commit `5490c43` stops passing the token into the public runtime config; at its parent the repository carries no credential literal at all, and keyhawk reports nothing on it. The exposure was a token reaching the client through configuration, not a secret committed to the tree, so the CWE label does not make it an entry. |
| `openises/tickets` | CVE-2026-48242 / GHSA-5HXH-6MG6-F5MH, 2026-05-21: https://github.com/advisories/GHSA-5HXH-6MG6-F5MH | hardcoded MySQL connection credentials (host, username, password, database name) in `import_mdb.php`, fixed in v3.44.2 | host `localhost`, user `tickets`, an empty password, database `tickets_320`. That is configuration with no credential in it, at `v3.44.1`, at the commit the advisory names, and in every revision of the file across 200 commits. Nothing for a secret scanner to find, so there is no measurement to record. |
