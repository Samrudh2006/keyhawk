# Changelog

## Unreleased

- 12.7 percent of the scan time, from one line. The loop took every match a rule could make on a line
  and broke after the first finding, so 11.0 million `finditer` calls over the fastapi tree built 11.0
  million iterators for a first match that is usually absent; `search` once and iterate a one-element
  tuple is the same behaviour without the object. Requests and django run back to back in the same
  minute: 218.4 files/s against 193.7, 32.81 seconds against 36.98. Corpora unchanged at 6 findings on
  12,625 files (express moved two files at HEAD), secret-known corpus 6 of 6, his own repositories 36,
  and the canary still detects all five mechanisms and refuses its negative.
- A guard that every mechanism named on the page is demonstrated. The entropy claim stood for months
  because every guard here checks numbers, files and verdicts, and none checked the sentences that
  describe what the tool does. Each mechanism now has to be demonstrated one of two ways, written
  down in `scripts/check_mechanisms.py`: a canary that `check_canary.py` runs and names the rule
  beside, or a proof - a committed file that implements it plus the guard or test that exercises it.
  A mechanism with neither fails, a canary the guard does not run fails, a proof file that does not
  exist fails, and so does a mechanism with no reason written down. Proved failing by renaming a
  heading to "Neural pass": `'Neural pass' is on the page with no demonstration`.
- A negative canary, because the entropy floor is a mechanism that stops a finding and the only way to
  demonstrate it is a value it correctly refuses: `canary/low_entropy.txt` holds a credential name
  followed by twenty-four identical characters and must report nothing. The canary guard now prints
  both halves: "5 of 5 mechanisms still detect their value, 1 still refuse theirs".
- The page claimed a mechanism the tool does not have, and a canary attempt found it. "Entropy pass: a
  high-entropy string is reported even when no rule matches it", with `--no-entropy turns it off`, sat
  in the mechanisms list. There is no such rule: entropy is a floor a rule applies to the value it
  captures (`entropy_min`), and `--no-entropy` turns that floor off. Nothing in the rule set reports an
  unmatched high-entropy string, so a reader was told about a detector that does not exist. The page
  and the README diagram now say what the code does: "a rule can require a minimum entropy in the
  value it captures, so a word that happens to sit after token does not report".
- Three more canaries, one per mechanism, because a single canary only proves one path: a credential
  in a URL query string (`query-string-credential`), an environment file that ships with its source
  (`env-credential-assignment`), and a whole JWT (`generic-jwt`). Five mechanisms, five values, each
  with the rule named beside its verdict, and the guard still demonstrated failing against a directory
  of clean files.
- A second performance attempt, measured and not landed. Skipping a line with no ten-character
  credential-shaped run, no assignment, no separator and no quote describes 52.6 percent of the
  fastapi tree's lines, and on the clock it is slower: 189.5 files/s against 193.6, 37.81 against
  37.01 seconds on requests and django back to back. One extra regex per line costs more than the
  lines it removes, because the lines it removes are the cheap ones. Together with the rejected
  candidate-index memoisation, that says the time is in the regex work itself, not in choosing what
  to run.
- A positive canary, because every guard here checked that the tool does not say something false and
  none checked that it still says the true thing. `canary/plain.py` holds a credential-shaped value
  that `credential-named-key` must catch on every pass; `canary/escaped.json` holds one inside a JSON
  string with an escaped quote - the shape a regex change breaks first and silently - that
  `bearer-token` must catch. `scripts/check_canary.py` names the mechanism beside each verdict, and a
  failure names both possible causes and claims neither: the rule stopped matching, or the file
  changed. Demonstrated failing by pointing it at a directory of clean files.
- The canary found a real gap on its first run: no rule matched `Authorization: Bearer <token>` at all,
  escaped or not, which is how a leaked token appears in a captured curl command or a README. The
  `bearer-token` rule reports it now, and placeholders - `YOUR_TOKEN_HERE`, `${TOKEN}`, `<your-token>` -
  stay quiet. Ten-repository corpus unchanged at 6 findings, all six real; secret-known corpus 6 of 6;
  his own repositories 36 findings, unchanged. 97 rules, 87 content.
- A performance change measured, not landed. Memoising the candidate index on the set of first
  characters a line contains cut `_candidates` from 9.0 to 2.4 seconds of a profiled fastapi scan and
  the profiled scan from 55.3 to 49.0 seconds, and changed the clock by nothing: 194.4 files/s against
  195.2 on requests and django run back to back. A profile charges a Python loop more than the loop
  costs when it runs, so the win was in the measurement and not in the program. The change is not in
  this tree; both runs are committed and the section in `bench/RESULTS.md` says what is left - the
  time is in the 11.0 million regex calls, not in choosing which rules to make.
- The note travels with the finding in every format. It reached the JSON report and the terminal table
  and nothing else, so the sentence that says what a value is - the one that lets a reader dismiss a
  captured response in a second, or confirm an example environment file is not live - was missing from
  exactly the three places a reader looks: SARIF, which a code-scanning UI shows; markdown, which lands
  in a pull-request comment; and CSV, which goes into a spreadsheet. SARIF now carries it in the message
  text and in `properties.note`, markdown has a Note column, and CSV has a note column. A note that
  cannot reach the reader is a note that does not exist.
- The exit-code guard runs on Windows. `shlex.split` in posix mode eats the backslashes of a Windows
  interpreter path - `C:\...\python.exe` comes back as `C:hostedtoolcachewindows...` - so the test
  that points the guard at a deliberately broken CLI handed it a path that does not exist and the
  Windows jobs failed with FileNotFoundError. The default command is a list now rather than a string
  split back apart, and a value passed in is split in the mode of the platform it runs on. Caught by
  the windows-latest 3.11 and 3.13 jobs on 8e307ac, which is the reason those jobs exist.
- A recorded HTTP capture is not a template class, and it is not exempt. A template is a file whose whole
  purpose is to hold placeholders; a capture's whole purpose is to hold what the wire actually carried, so a
  credential-shaped value in one is the thing a scanner exists to find. loghawk's six query-string findings in
  `samples/http-capture-sample.txt` now carry a note saying the value sits in recorded traffic rather than in
  code or configuration, that the capture may well be of a lab target, and that a reader should confirm it is
  not of a live system; a continuation line of a wrapped query string gets the same note, because the value is
  the same. A placeholder in a capture stays quiet under the rule that already covers placeholders. The seventh
  finding, in loghawk's own `tests/fixtures/rule_samples.json`, keeps reporting with no traffic note: that file
  is a fixture holding sample lines for its rule suite, which is the template case. The day someone pastes a
  capture of their own production app into a repository, that capture is where the leaked key lives. Findings on
  his own repositories stay at 36; the corpus and the secret corpus are untouched by a note.
- A guard on the exit codes, because the exit code is the whole product when keyhawk gates a build.
  A scanner that prints findings and exits zero is the failure that reports success: the pipeline
  goes green and the leak ships. Six cases, each built at run time: a CRITICAL finding at
  `--fail-on critical` exits 1 and at `--fail-on never` exits 0; a MEDIUM finding exits 1 at
  `--fail-on medium` and 0 at `--fail-on high`, because the threshold is the user's and a tool that
  failed every build over a medium finding would be turned off within a week; a clean tree exits 0;
  a path that does not exist exits 2, because a scan that could not run is not a clean scan. Proved
  to fail by pointing it at a CLI that always exits zero: three of the six cases go red. 27 guards,
  floor 27, 163 tests.
- A guard that the scanner reports nothing on its own tree, and that the scan actually read
  something. Two failures it catches, and the second is the dangerous one: a finding the tool cannot
  defend in its own source, and a scan that reads nothing and reports nothing - a clean scan and a
  scan that could not look print the same two words. It checks the file count against a floor for
  that reason. Proved both ways: the tree reads clean over 185 files, and a planted GitHub-shaped
  token fails it with `_planted.py:1 generic-secret-assignment`. 26 guards, floor 26, 161 tests.
- An example environment file is judged, not exempt. `.env.example` is where a working `.env` gets
  copied to show a colleague the shape, so a real value there is the leak least expected and the file
  class stays scanned. The value decides: a real-format secret reports and its reason says it sits in
  an example file, and for a JWT that a publishable or anon key is public by design while a
  service-role key is not. A placeholder does not report - `YOUR_KEY_HERE`, `changeme`,
  `<your-key>`, `xxx`, `TODO`, an empty value - and neither does a truncated shape: no credential
  carries an ellipsis inside itself, so `sk-...`, `ghp_...` and `eyJ...` are quiet under every rule.
  Both directions are tests. Farm_Intellect's `.env.example` keeps its two Supabase publishable keys
  with that note attached rather than losing them. Ten-repository corpus unchanged at 6 findings,
  all six real; secret-known corpus 6 of 6; his own repositories 36 findings, unchanged.
- Three shapes that name a credential without being one, all found by judging his own 42 findings by
  content. `airtable-key` is "key" plus fourteen characters, which every identifier beginning with
  "key" satisfies - `keystoreEnsureKey` and `keystoreDeleteKey` were three of its findings - so a
  candidate with no digit in it is now a word and not a key, while a generated key still reports. A
  password policy's character class (`"password": "!$*+-.0123456789?ABCDEFGHIJ"`) is quiet now: the
  ascending run is what gives it away, and a password without one still reports. And
  `private-key-file` judges content the way `.netrc` does - a `.key` file holding "correct horse
  battery staple" is a passphrase in a key-shaped file, not a private key, while a real PEM block
  still reports. Ten-repository corpus unchanged at 6 findings, all six real; secret-known corpus 6
  of 6; his own repositories 42 findings before this, 36 after.
- A token inside a recorded HTTP response stays a finding, and its reason says what it is. A nuclei
  template fixture keeps the response body it matched on, so `?token=` in that body is a real
  finding the tool should not drop: the day a fixture holds a live token, a rule that skips
  captured responses would hide it. The finding now carries the sentence "Captured response body
  inside a template fixture: the value sits in a recorded HTTP response rather than in code or
  configuration, a cache-busting query parameter is the likely explanation, and a reader should
  confirm it is not a live token." A query string in code carries no such note, and both are tests.
- The published password of a malware sample archive is not a credential. Every pcap zip on
  malware-traffic-analysis.net is published with the password `infected`, and a dataset that
  indexes those captures carries it as `"zip_password": "infected_20260810"`. `credential-named-key`
  reported five of them across his own repositories, so the rule now stays quiet on the published
  convention - `infected`, `malware`, `virus`, `eicar`, with or without the capture date - while a
  real password under the same field name still reports. Ten-repository corpus unchanged at 6
  findings, all six real; secret-known corpus 6 of 6; his own repositories 47 findings before this,
  42 after.
- A field literally named `key` is a name, not a credential. `vercel.json` carries
  `{"key": "X-Content-Type-Options"}` in its headers block and an eval manifest carries
  `{"key": "kafka.apache.org/users/2024-05"}`; `generic-secret-assignment` reported both. On his
  own 31 repositories that rule made 110 findings and 98 of them were this shape. It now stays
  quiet when the field is bare `key` and the value is an HTTP header name or a path, while a
  credential under `api_key`, `secret_key` or under `key` itself (an AWS key id, for one) still
  reports. Ten-repository corpus unchanged at 6 findings, all six real; secret-known corpus 6 of 6;
  his own repositories 145 findings before this, 47 after. Measured back to back against the engine
  without the predicate: 196.2 files/s against 196.0 on requests and django, so it costs nothing.
- A file is judged by what it holds, not by its name, and a tree scan runs the same scanner a paste
  does. Two findings left the ten-repository corpus and neither was relabelled: `encode/httpx`
  `tests/fixtures/.netrc` is a client library's own parser fixture (`machine netrcexample.org`,
  `password example-password`), and `httpx/_urls.py:34` is a docstring that breaks a URL into its
  parts. A `.netrc` now has to hold a password that is not a placeholder, and a line inside a
  triple-quoted string scores at half confidence, which quiets the documentation example while a
  real `postgres://user:secret@host` in code is still reported at full confidence. The tree path was
  a second copy of the per-line loop, so the first version of this fix was quiet on a paste and loud
  on a real scan; `scan_tree` now calls `scan_text`, and a test asserts the two agree. Ten-repository
  corpus: 6 findings on 12,623 files, all six real, no false positive, precision 6 of 6. Secret-known
  corpus: 6 of 6. 141 tests. The pass costs 1.1 percent of throughput (171.1 to 169.3 files/s on
  the ten-repository corpus, 74.39 seconds) after it was changed to skip the per-line quote count
  for a file that holds no triple quote; the first version cost 3.5 percent.
- A credential default passed to an environment lookup is reported: `os.environ.get("JWT_SECRET",
  "<literal>")` and `process.env.API_KEY || "<literal>"`. CoPilot shipped its JWT signing secret
  exactly that way and keyhawk reported 57 findings on the tree without it, because a default inside
  a call is neither an assignment nor a quoted value after a credential name. The variable name has
  to read as a credential, so `os.environ.get("PATHEXT", ".COM;.EXE")` and
  `process.env.NODE_ENV || "development"` stay quiet - both were reported in the first version, and
  both are in the tests now. Precision on the ten-repository corpus is unchanged at 18 findings, and
  the secret-known corpus reads 6 of 6. 86 content rules, 96 in total.
- A sixth secret-known entry, and a miss of a shape no rule reads: `socfortress/CoPilot` at `v0.1.56`
  ships a hardcoded JWT signing secret as the second argument to `os.environ.get` in
  `backend/app/auth/utils.py:28`, named by GHSA-4gxj-hw3c-3x2x. keyhawk reports 57 findings on that
  tree and none on that line: a default passed to `os.environ.get` is neither an assignment nor a
  quoted value after a credential name, so no rule sees it. The page reads 5 of the 6 entries.
- The secret-corpus runner resumes. Six entries at one clone each outlasted a single command, so it
  now keeps what it has measured and continues, the same way the own-repositories runner does.
- A credential in a `.env` file that ships with the source is reported. Budibase shipped
  `INTERNAL_API_KEY=budibase` in `hosting/.env`, and every rule read that as a word: eight
  characters, no digit, entropy 2.75 - the same entropy as "changeme", which is the instruction the
  placeholder filter exists to keep quiet. `shipped-env-credential` reads the file instead of the
  value's shape, is scoped to files that ship as environment files, and still keeps `changeme`,
  `your-key-here` and `${API_KEY}` quiet. Precision on the ten-repository corpus is unchanged at 18
  findings, and the secret-known corpus reads 5 of 5. 84 content rules, 94 in total.
- A fifth secret-known entry, and a miss that exposes a weak test rather than a weak rule: `Budibase`
  at `v4.1.0` ships `INTERNAL_API_KEY=budibase` in `hosting/.env:14`, named by
  GHSA-5fwm-m2ww-93vv, and keyhawk reports 63 findings on that tree - one of them in that same
  file - but none on that line. The value is a product name of eight characters, and every
  credential rule wants twelve characters or a digit.
- The corpus hit test is line-accurate now. It counted the expected path and called the entry a hit
  when any finding landed in the file, so the first Budibase run read as a hit off a different line
  in `hosting/.env`. A hit is the finding the source named, and when the line is missed the runner
  says so by name. The page reads 4 of the 5 entries.
- A shipped default credential is reported, however short. `line/centraldogma` shipped
  `DEFAULT_SECRET = "ch4n3m3"` and keyhawk read it as a word, because every credential rule wanted
  twelve characters and this one is seven. `default-credential-constant` reads the name instead:
  DEFAULT, FALLBACK, SHIPPED or BUILTIN followed by a credential word, with a value that carries a
  digit or is long enough to be generated, and an instruction such as `changeme` or `your-token-here`
  still quiet. Precision on the ten-repository corpus is unchanged at 18 findings, and the
  secret-known corpus goes from 3 of 4 to 4 of 4. 83 content rules, 93 in total.
- A fourth secret-known entry, and a miss that names a real limit: `line/centraldogma` at tag
  `centraldogma-0.83.0` carries `private static final String DEFAULT_SECRET = "ch4n3m3";` in
  `ZooKeeperReplicationConfig.java:53`, named by GHSA-2j95-gqxf-v3vg, and keyhawk does not report
  it. The value is seven characters; every rule that reads a credential name requires at least
  twelve, because a short literal is far more often a word than a key, and this one is leetspeak for
  "change me", which is exactly what the placeholder filter is built to keep quiet - while being a
  real secret in the shipped default. The page reads 3 of the 4 entries, which is the honest number.
- A third secret-known entry, and a hit: `aelassas/wexflow` at tag `v10.2` ships a literal
  `JwtSecret` in `appsettings.json` that GHSA-mr7r-4p97-52m2 names, and `credential-named-key`
  reports it - the rule that reads a camelCase credential name in a JSON file, which is the same
  shape as the FUXA signing secret it was written for. The page reads 3 of the 3 entries, from
  `bench/results/secret-corpus.json`.
- `bench/run_own_repos.py` and `bench/results/own-repos-2026-12-28.json`: the rules added today
  measured against the user's own repositories, so "what the new rules find in his code" is a
  committed, re-runnable number rather than a claim in a message. 32 repositories, 3,794 files,
  14 findings, with the limits recorded in the file rather than implied: dependency trees skipped by
  name, a 300-file cap and a 40-second budget per repository, and the four repositories those limits
  truncated named (`truncated_repos`). The number is a floor, not a census, and the file says so.
  Findings are path, line, rule and confidence only - no secret value is written, because the report
  is committed.
- Two shapes the spelling rule read as credentials are references, both found by scanning the
  user's own repositories with the wider rule surface: `TOKEN_VAR = "PHISHSCOPE_INGEST_TOKEN"`
  names the environment variable the token comes from, and
  `AUTH_TOKEN_PREFIX = "base64url.bearer.phx."` is a fragment being assembled. A value that is
  itself an UPPER_SNAKE credential name, and a value that ends in a separator, are now quiet, each
  with a recall guard beside it - the finished token under the same name is still reported.
  Precision on the ten-repository corpus is unchanged at 18 findings.
- A lockfile is not a place a credential is committed. The spelling rule produced 20 findings in
  `client/package-lock.json` on the FUXA tree, where every value is a package hash under a name
  that mentions tokens and keys; the rule now rejects lockfile paths by name (package-lock, yarn,
  pnpm, poetry, Cargo, composer, go.sum, Gemfile, packages.lock, mix.lock), so the tree reads 10
  findings rather than 27 and the secret-known entry still hits. The cost is stated where the
  rejection lives: a credential committed inside a lockfile would not be reported by this rule.
- The guard floor equals the number of guards that run, 15, so deleting a guard is a red build
  rather than a quiet slide to the floor. Every guard is unconditional; none is skipped, so there
  is nothing conditional for the floor to accommodate.
- A credential named in any of the spellings configs use is reported: `JWT_SECRET` in a JSON or
  YAML file, `jwt-secret` in YAML, `config.apiSecret` in code, `api_key` in an env file. The name
  shape is matched rather than a word boundary on the credential word, which is why none of the
  four reached a rule before; the value has to hold a digit or an upper-case letter, so a word or a
  slug under a credential name stays quiet. Measured on the ten-repository corpus: 18 findings,
  unchanged, and the composition moved in the right direction - the corpus's only false positive,
  `django/db/models/base.py` on `errors.setdefault(key, [])`, is gone because the env-style rule
  stopped matching lower-case names, and one new finding is a query-string value in a fastapi
  telemetry test, judged not a secret. The page now reads 10 real, 8 not secrets, no false
  positive, precision 10 of 18.
- The documentation path pattern counts `docs_src/` and its siblings as documentation. fastapi
  keeps its tutorials there, and a tutorial's published example secret is not a leak; without that,
  four tutorial lines became findings the moment the spelling rule landed.
- The worktree guard compares content with content, not a hash with a blob id. An id is the id of
  the stored bytes, so a blob that itself holds CRLF would mismatch a normalised comparison
  forever. It now reads each file from disk and the same path through `git cat-file --batch`, and
  accepts a match on either the raw or the CRLF-to-LF form, which keeps a Windows checkout and a
  binary file (where `\r\n` is content) from being reported. The cost is in the docstring: a
  change that only alters line endings is not caught. Re-proven in the order that matters - a clean
  tree passes, a CRLF-only rewrite passes, a one-character change with the mtime restored fails by
  name, and restoring it passes again.
- The worktree guard survives a Windows checkout. A blob holds LF and a Windows checkout writes
  CRLF, so a byte comparison called two CSVs edits that git was right to call clean, and the
  windows-latest CI job would have gone red while every other job stayed green. The guard now
  accepts a match on either form, which also keeps binary files - where `\r\n` is content, not a
  line ending - from being reported: normalising unconditionally instead failed 27 PNGs and fonts
  in this very tree. The cost is stated in the docstring: a change that only alters line endings is
  not caught; a change to content is. Re-proven after the change, since a guard relaxed into a
  no-op is worse than no guard: an assume-unchanged file with different content still fails, and a
  CRLF-only rewrite of a tracked file now passes.
- `scripts/check_worktree_matches_index.py`: git's stat cache can answer "unmodified" for a file
  whose content changed, so `git add -A` leaves the edit out and the commit describes a change it
  does not contain. The guard hashes every tracked file and compares it with the blob the index
  holds, skips the paths git already calls dirty, and fails only on the case that hides: a file git
  calls clean whose content is not the blob. Proven by making a file assume-unchanged, editing it
  and watching the guard name it and exit 1; the suite now runs 15 guards.
- A credential named in camelCase is reported. `frangoteam/FUXA` at `v1.2.11` carries the fallback
  JWT signing secret CVE-2025-69971 names, `var secretCode = 'frangoteam751';`, and keyhawk
  reported seven findings on that tree without this one: a word boundary before "secret" never
  occurs inside `secretCode`. `fused-credential-assignment` names the camelCase spellings -
  secretCode, jwtSecret, secretKey, authToken, accessToken, refreshToken, apiKey, apiToken,
  clientSecret, privateKey, signingKey, signingSecret, sessionSecret, encryptionKey - rather than
  guessing from a suffix, because a suffix pattern reads "secretary" as a credential. Precision on
  the ten-repository corpus is unchanged at 18 findings, and the secret-known corpus goes from 1 of
  2 to 2 of 2. 81 content rules, 91 in total.
- A second entry in the secret-known corpus, and it is a miss, which is the point of the corpus:
  `frangoteam/FUXA` at tag `v1.2.11` carries the static fallback JWT signing secret
  `frangoteam751` that CVE-2025-69971 names, at `server/api/jwt-helper.js:6`, and keyhawk reports
  seven findings on that tree without reporting it. The name is a fused `secretCode`, so the
  assignment rule never sees a word boundary before `secret`. The page now reads 1 of the 2
  entries, from `bench/results/secret-corpus.json`, and it is the honest number rather than the
  flattering one.
- The page states recall, not only precision. A second corpus, `bench/results/secret-corpus.json`,
  holds repositories a source independent of keyhawk named as having carried a committed credential,
  each pinned to the commit that carries it; the page now says keyhawk finds 1 of the 1 entries, and
  `scripts/check_page.py` fails if that sentence and the result file disagree. A fourth candidate was
  rejected before it became an entry: CVE-2026-57147 names `MervinPraison/PraisonAI`, and neither its
  default branch nor tag `v0.1.4` contains the `praisonai_platform` package at all, so there is
  nothing to pin or measure.
- A static key written as a readable phrase is reported. `KeygraphHQ/shannon` carries the router
  key CVE-2026-29023 names, `configs/router-config.json:3` is `"APIKEY": "shannon-router-key"`,
  and keyhawk reported nothing: the prefilter that every rule sits behind required a bare name
  followed by a separator, so a quoted JSON key never reached a rule, and a kebab-case value is a
  slug, which the generic assignment rule rejects on purpose. The prefilter now admits the quoted
  and fused spellings (`"APIKEY":`, `"api_key":`), and `static-api-key` reports a field named as
  an API key holding a phrase. Precision on the ten-repository corpus is unchanged at 18
  findings, so this is recall bought for nothing; the slug protection stays for a plain `key:`,
  and an instruction such as `your-api-key-here` is still quiet. 80 content rules, 90 in total.
- The secret-known corpus is measured rather than asserted. `bench/secret-corpus.json` holds the
  entries and `bench/run_secret_corpus.py` clones each one at its recorded commit, scans it and
  writes `bench/results/secret-corpus.json`: 1 entry, 1 hit, 0 missed. A miss is written as
  `hit: false` with the path the source named, so the corpus cannot quietly lose an entry the
  tool cannot find. Two candidates were rejected before they became entries, and both rejections
  are recorded with what the tree actually holds: a CVE that names a hardcoded MySQL password in
  `openises/tickets` where the file has an empty password, and a CWE-798 label on
  `nuxtlabs/github-module` whose fix stops passing a token through public runtime config rather
  than removing a committed credential.
- A credential in a URL query string is now a rule, and it found the first secret-known corpus
  entry that keyhawk had missed. `nasa/podaac_tools_and_services` at `a839248d6` carries an
  Elsevier Scopus API key in `retreive_CYGNSS/retreive_CYGNSS.ipynb.txt`, named by a Bugcrowd
  disclosure of 2025-05-12, and the scanner reported nothing: the path ends `.ipynb.txt`, the
  documentation penalty halved the confidence, and the finding fell under the threshold. The
  penalty exists because documentation carries example values, which is right, but a notebook
  export is not documentation of a credential. The new rule declares `doc_exempt` - its evidence
  is the value, not the file - and the exemption is a field only that rule sets, so the next rule
  that wants one has to argue for it. Three tests guard that: the penalty still governs every
  other rule, the exempt rule is reported from a documentation path, and the list of exempt rules
  is exactly one.
- The rule costs two findings and both are labelled, in the same commit as the figures: 18
  findings on 12,590 files, 10 real, 7 not secrets, 1 false positive, precision 10 of 18. The two
  are `/?key=<uuid literal>` in a fastapi test of query-parameter parsing, judged not secrets.
  The page, `bench/RESULTS.md`, the run file and the labels move together; nothing here is a
  commit ahead of its evidence. 79 content rules and 10 file rules, 612 page checks.
- The corpus grew to ten public repositories and the published precision fell from ten of fourteen to
  ten of sixteen, in the same commit as the labels and every derived figure, with the reason on the page
  and here: the corpus grew, the tool did not get worse. `encode/httpx`, `pallets/click`, `psf/black` and
  `encode/starlette` were added for being widely used application code, not for anything the scanner
  found in them; the run is 16 findings on 12,590 files at ten recorded commits, and the two new findings
  are both in httpx and both judged not a secret - a fixture `.netrc` reading `example-username` /
  `example-password`, and a docstring in `httpx/_urls.py` that breaks a URL into its parts. Coverage was
  re-measured over the same ten trees (`bench/results/coverage-public-2026-12-28.json`): 12,590 files
  considered, 10,971 read (87.1%), 1,619 skipped with the reason named, 80,735,007 bytes inspected.
- The file count had been taken with an `os.walk` that filtered on the substring `.git`, which dropped
  every `.github` directory and kept files the scanner never opens, so the page carried 12,509 files
  while the coverage run over the same trees said 12,590. `bench/run_public.py` now counts with the
  scanner's own `walk_files`, the two figures agree by construction, and the page's per-repository rows
  are regenerated from the run file rather than typed.
- Two claims written in words are now pinned as words. "Eighteen findings is a small sample" passed the
  guard, because the digit scan only catches a number word whose value no committed file happens to
  produce, and 18 appears in one. The limits sentence, the corpus-size sentence and the comparison row
  are checked as the phrases they are, so a drift fails by name. 611 page checks.
- Every format says what it read. The README promised "every report ends with a coverage line", and
  only table and JSON kept it: SARIF, CSV and Markdown printed findings with no word about how much of
  the tree had been opened, which is exactly the failure the line exists to prevent - a clean scan and a
  scan that could not look printing the same thing. Markdown gets the line, CSV a trailing `# coverage`
  row so the header stays intact, and SARIF a `properties.coverage` block. A test runs the CLI in all
  five formats and requires the counts in each, in the shape that format allows.
- The console's stated size limits are checked against its own constants. The first version of that
  check passed a wrong hint, because the same numbers appear in the error strings - the page still said
  "2 MB per file" in the message it prints when you exceed the limit. The check now reads the hint
  element itself: changing it to "3 MB per file" fails with "the console's hint states a per-file
  limit that is not its MAX_FILE (2 MB)". That is the same shape as a guard that validates a rebuilt
  artefact instead of the committed one, and it took the failing test to see it.
- "Every finding carries a verdict and the reason it got one" was true and unguarded: the label
  accounting only required every finding to carry some judgement, and "unlabelled" is a judgement.
  `scripts/check_page.py` now fails when any finding in the committed run is unlabelled, proven by
  marking one unlabelled in a copy and watching it exit 1. 564 page checks.
- The page's three claims about the package are checked against the package, not trusted:
  `scripts/check_package_claims.py` walks `keyhawk/*.py` with `ast` and requires that nothing outside
  the standard library is imported ("no dependencies"), that no syntax newer than 3.8 appears ("Python
  3.8+"), and that the only module importing a network library is `verify.py` ("no network on the
  scanning path"). 12,013 checks, and it fails when it should: an `import requests` added to
  `entropy.py` is rejected by name. Guard floor 14.
- `scripts/check_live.py`: the guards read `docs/index.html` from disk, which proves the repository
  is self-consistent and says nothing about what Pages serves. The new guard fetches the served page
  and compares it to the committed one. A local edit that is not deployed fails (proven by editing the
  page and watching it exit 1), a deployment that is behind prints "unverified: GitHub Pages last
  deployed X and this checkout is Y" and passes, and a fetch that fails prints "unverified: could not
  fetch" and passes - because failing on either would train everyone to ignore the guard. The guard
  floor goes to 13 with it.
- The console's footer still said its engine was "fetched from main at run time", which stopped
  being true when the engine moved to `docs/engine/` beside the page. It now says the engine ships
  beside the page so it cannot drift from the code, and `scripts/check_console.py` fails if either
  sentence changes back - a provenance claim is the kind that goes stale silently, because the page
  keeps working when it does.
- Two more absolute claims about the network, found by reading for absolutes rather than for
  numbers: "never calls out, so it cannot say whether a credential is still valid" and "there is no
  service, no config file and no network call". Both are true of the scanning path and false of the
  package, which can send one request when `--verify-canary` is asked for. Both now say "on the
  scanning path", and `scripts/check_page.py` forbids the old forms so the absolute cannot come back.
- Three holes a long session finds, closed together. The commit-identity guard read a 50-commit
  window, which is exactly the window that hides the commits a misconfigured identity writes first;
  it now reads the whole history (82 commits today) and says how many it read. `check_all.py` prints
  the guard count beside a floor and fails when fewer guards ran than the floor, so a guard dropped
  from the repository is a red build and not a quieter green one - the floor is 12, and the first run
  with it set to 13 failed, which is the guard doing its job on its own author. And the repository's
  own `user.name`/`user.email` are set to him, so the next command that forgets `-c` still commits as
  him; `core.hooksPath` is left alone because it comes from the environment, not the repository.
- `scripts/check_meta.py` proves the guards can fail. For each artefact - the page, the README,
  bench/RESULTS.md, the shipped engine, the public-corpus and removal files - it changes one number,
  runs the owning check, requires a non-zero exit, and restores the file in a finally. It reports
  "every generator check rejects a broken artefact: 6 of 6 checked" and names the number each check
  caught. Two findings on the way there: the first eight numbers in `docs/index.html` are CSS inside a
  style block that the page guard strips by design, so the meta-guard now ignores style and script
  blocks (a hole that was not one); and the removal file's own numbers were unchecked - the page quoted
  "5 of 5" and nothing verified that a scenario's verdict list agreed with its expected verdict, or
  that it did not claim more gone credentials than it checked. Both are checked now.
- "No network" was one word too strong. `keyhawk/verify.py` can send a request - that is what
  `--verify-canary` is - so "there is no network code in it" was false as written, and the page said
  "no network" in the kicker and "makes no network calls at all" beside the console. The precise claim
  is the one the code supports: the scanning path has no network code, the canary check is asked for by
  name and sends exactly one request to an endpoint the user names, and the console does not ship the
  module that can send it. All three places say that now.
- An arrow in a string is code being described, not a secret being stored. Brahma carries
  `// key: "causeNode->effectNode"`, which the assignment rule read as an assigned secret; a value
  containing `->` or `=>` is rejected now. His 33 repositories: 15 findings to 14, and Brahma scans
  clean. The public corpus is unchanged - re-run and compared finding by finding, 14 on 11,438 files
  with the same paths and lines - and the recall guard beside the rule requires a hyphenated key to
  still be reported.
- The date on the page is bound to the run, not typed. `bench/run_public.py` now records
  `measured_at` in its result file, and `scripts/check_page.py` fails when the page's "measured
  YYYY-MM-DD" is not that date - which is the hole that let a 2026-12-24 stamp sit beside a
  2026-12-27 corpus, because dates were exempt from the number check on the assumption that they
  were the measurement date. The repo-facts block is bound the same way: `bench/results/repo-facts.json`
  records the fetch (licence, open issues, last commit, `fetched_at`) and the page has to carry those
  values, so the snapshot cannot be hand-edited away from what was fetched. A self-test moves the
  stamp and requires the guard to reject it.
- The figures block said when it was measured, and the date was wrong. It read "measured 2026-12-24"
  beside a corpus re-measured on 2026-12-27, and the repo facts beside it - last commit
  2026-12-24T09:21:29Z - described a repository that has moved since. The stamp is now 2026-12-27 with
  the file that records the commits, the facts are refetched from the GitHub API (2026-12-27T19:50Z,
  last commit 5364abc), and the log entry that carries these figures is dated the day it reports
  rather than the day before it.
- The README's figures are guarded now, not only the page's. `scripts/check_docs_numbers.py` checks
  README.md and bench/RESULTS.md for measurement claims - a number in front of findings, files, real,
  not secrets, secrets, repositories, precision or false positives, digits and number words alike -
  and binds them to the committed result files. It is scoped three ways so it cannot become a guard
  people turn off: the dated comparison section is exempt but has to carry its date and name the
  corpus the current figures come from; a figure that names its own measurement within a sentence is
  accepted; and numbers that are not claims (a scoring table, CI legs, timeouts, UTF-16) are not read
  as ones.
  Turning it on found four stale claims, and three of them were in places nothing had ever checked:
  the README header image said "11 real secrets found" and "1,500 files", the alt text repeated it,
  and two sentences quoted the 1,500-file comparison without saying which run it was. The header now
  reads 10 real secrets, 11,438 files, 1 false positive across 14 findings, and the sentences name
  their run.
- Two measurements share the README, and the older one now says so. The "Measured accuracy" section is
  headed as the 2026-12-24 comparison, kept for the record, with a line that names the corpus the page's
  current figures come from (14 findings on 11,438 files in `bench/results/public.json`) and why the older
  run is not reproducible. Its "eight real findings" is correct for that run and was indistinguishable
  from stale to anyone skimming; every figure in the section now carries its date, and the limits list
  says the same thing. Deleting a weaker measurement is worse than showing it with its date on it.
- A number written as a word is the same claim as one written in digits, and the page guard only
  read digits, so "fourteen findings" could go stale in silence. `scripts/check_page.py` now parses
  number words one to ninety-nine where they sit in front of a measurement noun (findings, files,
  rules, repositories, judgements, removal methods, scenarios, and the forms "are not secrets" /
  "a false positive" / "real") and checks them exactly as it checks `14`. Turned on, it immediately
  found two stale claims the digit pass could not see: a card reading "eight findings, six
  repositories" (now 14) and a history note that said "eight findings on a smaller set", which is
  rewritten without a count so the sentence stays true. 544 checks now, and a self-test breaks a
  number word to prove the guard fails on it.
- A field being read is not a value being written down, and this time the published corpus moves
  with it. `targetCouncilKey = val.council` and `password = request.user.pass_word` were reported as
  env-style secrets; the env rule now rejects a member access. Re-measured at the recorded commits:
  14 findings on 11,438 files, 10 real, 3 not secrets, 1 false positive, precision 10 of 14, with
  `bench/labels.json` losing the docstring entry in the same commit and every derived figure on the
  page and in `bench/RESULTS.md` moving with it. The corpus shrank because a false-positive class
  left it, which the page says in those words.
  Every precision rule now lands with a recall guard beside it: the tests that reject a field read
  sit next to tests that require a real value assigned the same way, and a short fragment ending in
  _ is rejected while a 46-character key that ends in _ is still reported.
- An identifier is not a value. Three shapes in his trees were reported as assigned secrets:
  `const KEY = 'anveshana.cases.v1'` (a dotted path), `'patient.home.vitalStatus.' + status` (a
  prefix being built) and `key="launch_studio_"+...` (a fragment). The assignment rule now rejects a
  dotted path, a field access, and a fragment that ends in _ or - when it is short enough to be a
  fragment rather than a key - a 46-character publishable key that ends in _ is still reported, and
  a test pins that. His 33 repositories: 21 findings to 18. The public corpus is unchanged at 15.
  The same shape under the env rule (`targetCouncilKey = val.council`) is left for its own change,
  because dropping it also takes a labelled public finding and that moves the published corpus.
- A documented local default is not a credential, and the published corpus says so. fastapi's
  `docs_src` carries `postgresql+psycopg://postgres:postgres@localhost/db` twice; both were recorded
  as findings and both were hand-labelled "not a secret", which left the precision figure depending
  on a reader ignoring two rows. The rule now rejects a URL whose password equals its user on
  localhost or 127.0.0.1, and the same pair on a real host is still reported.
  The corpus is re-measured at today's HEADs and is smaller for it: 15 findings on 11,438 files
  across six repositories, 10 real, 4 that are not secrets and 1 false positive, so precision is 10
  of 15. `bench/labels.json` moved in the same commit: the two tutorial lines are gone, a django
  session-key name that had been unlabelled is judged, and a documentation label that no longer
  matches a finding is removed. The page says the corpus shrank and why, rather than only quoting a
  better ratio.
- A credential built at run time is not a committed credential. Two more classes, both found by
  reading the findings rather than the code: a URL whose password is a variable
  (`https://x-access-token:$TOK@github.com/...`, how a workflow pushes) was reported as a password in
  a URL, and a one-line `"-----BEGIN OPENSSH PRIVATE KEY-----\\n..."` string in a bench script - a
  fixture whose newlines are the two characters backslash-n, not a key - was reported as a key block.
  His 33 repositories go from 24 findings to 21; the public corpus is unchanged at 17.
- The coverage paragraph is two paragraphs. One block carried the public run, his run, the two
  file names and the reason the line exists, which is four claims in one breath; it now reads public
  first, his second, and says which guard checks both against the page.
- The prove table demonstrates all four verdicts, not three. It listed the removal methods and
  their outcomes, so `present` - the verdict a reader starts from - was defined in the paragraph and
  never shown. `bench/run_removal.py` now runs a control first: nothing is done, the credential is
  still in HEAD, and the verdict is `present` (5 of 5 scenarios as expected,
  `bench/results/removal-2026-12-27.json`). The verdicts also render as pills - mono, uppercase, a
  dot carrying the colour - where before the `st` classes had no style at all and read as plain
  text; the dot rather than the word carries the colour so it survives both themes.
- A value that says mock is a mock. OmniRevive-OS, the last repository of his that had never been
  cloned or scanned, ships `.env.example` with `RAZORPAY_KEY_SECRET=mock_razorpay_secret_key`,
  `GEMINI_API_KEY=mock_gemini_api_key` and a `rzp_test_mock...` key id: three high findings, none of
  them a secret. `mock` and `demo` join the placeholder words the env-credential rule rejects, and
  the repository scans clean. With it in, the coverage run covers 33 repositories: 8,927 files
  considered, 6,999 read (78.4%), 1,928 skipped, 85,038,718 bytes inspected.
- The coverage run covers every repository he owns, not 31 of 32. Farm_Intellect was left out
  when the line was first measured, and a repository that is missing from the denominator is the
  same silent gap the line exists to close. With it in: 8,295 files considered, 6,438 read (77.6%),
  1,857 skipped (1,831 binary extension, 14 binary content, 12 over the size cap) and 77,097,760
  bytes inspected (`bench/results/coverage-2026-12-27.json`). The public six-repository run is
  unchanged at 86.0%, so the comparison still reads the same way: his trees are heavier in vendored
  binaries, not the scanner weaker on his code.
- A template, an identifier and a build output stop counting as leaks. Scanning a repository
  of his that had never been scanned (Farm_Intellect, 807 files) turned up the four false-positive
  classes at once: `postgresql://user:password@localhost` read as three critical database URLs,
  `.env.example` read as a committed env file, React setting names like `{ key: "enableRegistration" }`
  read as assigned secrets, and three names inside a minified vendor bundle read as tokens. Each
  class is now rejected where the judgement belongs - the password field, the file name, the value
  shape, and the file shape - and the minified-bundle rule only weakens rules below 0.9, so a real
  provider key in a bundle is still reported. Measured on his 32 repositories: 48 findings before
  the change, 24 after, and every one of the 24 dropped was checked by hand and was a template, an
  identifier or a bundle name. The six-repository public corpus is unchanged at 17, so the published
  precision figures still hold.
- A Supabase service-role key is reported as what it is. It is a JWT whose payload names its role,
  and the service_role key bypasses row-level security, so a medium "JSON Web Token" finding
  undersold the one credential in that repository that matters. `supabase-service-role` (78 content
  rules now) decodes the payload and reports it critical; an anon key stays a plain JWT, which is
  what Supabase documents it to be. Found in Farm_Intellect `backend/.env.example:56`.
- `scripts/check_test_runner.py` closes the gap between the two test runners. unittest and pytest
  do not collect the same tests, so a suite can read green locally while CI runs a larger one.
  The guard reads the runner out of `ci.yml`, compares the two collected counts when both are
  installed, and fails if they disagree - or if the runner CI uses is missing here. `check_all.py`
  now prints the count with the runner's name: "87 tests (unittest, the runner ci.yml uses)".
- A returning reader can hold yesterday's markup and run today's script. Pages serves
  `index.html` with `max-age=600` and no header control, so the two halves of the page can come
  from different builds, and the new prove section made that visible: a reader could have a page
  without `#gone` while running the script written for it. `docs/index.html` now carries
  `data-build`, `docs/system.js` declares the same build, and a mismatch puts a line at the foot
  of the page saying it is an older cached copy with a reload button instead of running on. Every
  control skips an element that is not there (the sortable table no longer assumes a `thead`).
  Tested in headless Chrome against the previous page, the one committed before the coverage
  rewrite: zero console errors, notice shown (`tests/test_page_stamp.py`), and
  `scripts/check_page_stamp.py` fails if the two build strings ever drift.
- The coverage line is measured on public code, not only on his own repositories. The same
  scan over six public repositories at one commit each (flask, requests, express, axios, fastapi,
  django) reads 11,468 files considered, 9,867 read (86.0%), 1,601 skipped with the reason named
  (1,309 binary content, 291 binary extension, 1 over the size cap) and 70,321,338 bytes inspected
  (`bench/results/coverage-public-2026-12-27.json`). His thirty-one repositories read 76.9%, so the
  gap is his vendored binaries rather than the scanner's reach. Both figures are on the page and
  `scripts/check_page.py` fails if either drifts from its file.
- `keyhawk prove`: the question after a leak, which no scanner answers. Given an earlier
  report (redacted is fine - values are matched by SHA-256 hash, never by the secret
  itself), it says for each credential whether it is still in HEAD, still in a reachable
  commit, dangling in objects no ref reaches, or gone. Exit 1 while anything is
  recoverable, so it can gate a build. Measured with `bench/run_removal.py` on repositories
  it builds: delete-and-commit leaves the value in history, amend and reset leave it
  dangling, and only amend + reflog expire + gc --prune=now makes it gone
  (`bench/results/removal-2026-12-27.json`, 4 of 4 scenarios as expected). Eight tests.
- The console loads the engine from its own directory instead of from
  raw.githubusercontent.com at run time. The old path meant a push could take minutes to
  reach the page through a CDN cache, and a visitor could run an engine that was not the
  one the page was built against - which is exactly what happened while testing tonight's
  fix: the page had the new sentence and the browser was still executing the old code.
  `scripts/sync_engine.py` copies `keyhawk/*.py` to `docs/engine/`, and
  `scripts/check_console.py` now fails if any shipped module differs from the package.
- A vendor's documented example key is set aside out loud. AWS prints
  `AKIAIOSFODNN7EXAMPLE` with its matching secret, and that pair is the first thing many
  people paste into a secret scanner; suppressing it is right, but a silent "0 findings"
  over a file that visibly holds an AWS key reads as a broken tool. The scan now counts
  the distinct values it recognised as published examples and names the rules, on the same
  coverage line: "1 file considered, 1 read, 0 skipped, 102 bytes inspected. 2 published
  example values recognised and not reported (aws-access-key-id, aws-secret-access-key)."
  The console says the same thing beside the input box, and `scripts/check_console.py`
  fails if that sentence disappears.
- Every report says what it read. A scan that reported "no findings" over files it never
  opened read exactly like a clean scan; the report now ends with a coverage line and the
  JSON carries the same block: files considered, read, skipped with the reason (binary
  extension, over the size cap, binary content, excluded by glob), and bytes inspected.
  UTF-16 files are decoded rather than mistaken for binary. Measured on the 31 repositories
  in `bench/results/coverage-2026-12-27.json`: 7,488 files considered, 5,755 read (76.9%),
  1,733 skipped, 69,071,462 bytes inspected. The page states those four figures and
  `scripts/check_page.py` fails if any of them drifts from the committed run.
- The generic-secret-assignment rule stops firing on dictionary keys, slugs and prose.
  A quoted literal after the word "key" is usually `{ key: 'published' }`, `'lunar_timing'`
  or `'av-feedback-hidden-until'`, and on his 31 repos that was 95 of 111 findings with no
  secret among them. Slugs, single words and anything containing a space are now rejected
  before the confidence score is computed; a random literal and a hardcoded password in
  code still fire. Measured on the same 31 repos, same command: 130 findings before, 30
  after. The two that matter in what remains are `password: 'DoctorSafe@2026'` and
  `password: 'CitizenSafe@2026'`, hardcoded demo passwords in AyuSwar and Ayuswar-Ai.
- AWS detection works on the shape a .env file actually has. An env file with a full key
  pair reported the key id and nothing else, because the secret-access-key rule required
  quotes around the value and an env assignment has none; the pair that can actually sign
  a request is now found bare, quoted, or as a JSON/TOML key. The key-id rule gained the
  STS and legacy prefixes it was missing (ASCA, A3T0), and the prefilter that gates every
  line before the rules run knew only AKIA and ASIA, so the other prefixes never reached a
  rule at all. New `env-credential-assignment` rule: a whole-line UPPER_SNAKE assignment
  whose name names a credential, so `DB_PASSWORD=...` is a HIGH finding while an identifier
  in code (has_pending, Cardiology) cannot reach it, and placeholder values are rejected by
  word. 77 content rules. Measured on his 31 repos: 129 findings before, 129 after, none
  new, none lost.
- The page's terminal block is now a run a reader can repeat, and a guard repeats it.
  It used to be a capture from a tree that was not in the repository, which made its six
  figures and its 3-file/6-finding bar uncheckable; `scripts/make_sample_tree.py` builds
  that tree from parts (so the checkout still carries no credential-shaped literal) and
  `scripts/check_page.py` re-runs the scan and fails the build on a one-character drift in
  any line, on a moved bar count, or on the block being called a real run.
- The browser console scans the visitor's own input. It had two fixed sample trees and
  nothing else, so its report was the same six lines for every visitor; now a pasted file,
  a file picker and drag-and-drop all feed the same engine, and the run path calls the
  package's own CLI on the directory it just wrote. Proven in headless Chrome: a file with
  a Stripe key and a GitHub token gives 2 findings in 1 file, the same file with the values
  read from the environment gives `No findings.`, and an empty box gives no report at all.
- Fixed a live bug the new guard found: the console declared eight package modules and
  `cli.py` imports nine, so `verify.py` was never written into the browser filesystem and
  the scan raised `ModuleNotFoundError`. `scripts/check_console.py` now compares the
  declared module list with the package and fails on any drift.
- `scripts/check_console.py` and `tests/test_console.py` (8 tests) hold the page to that
  claim: a stored verdict, a credential-shaped literal, a missing module, a dropped CDN
  caveat or a landing page that still says "sample files" all fail the build.

## 1.0.0 - 2026-12-24

First release.

- 76 content rules and 10 file rules across cloud, source hosts, payments, messaging,
  AI providers, infrastructure and generic keyword-anchored detection.
- Confidence scoring that combines format specificity, entropy, placeholder detection,
  example wording, documentation paths and code-expression detection.
- Inputs: directory, single file, git history (`--git`), shallow clone of a remote URL,
  stdin.
- Outputs: table, JSON, SARIF 2.1.0, Markdown, CSV. Values redacted unless `--show-secrets`.
- Baseline suppression, glob excludes, confidence floor, severity filter, CI exit codes.
- Inline suppression markers shared with gitleaks, noseyparker and detect-secrets.
- Measured on 1,500 files from six real repositories: 8 findings, all real, against
  gitleaks 4 real of 11 and trufflehog 1 real of a 16-finding sample. Method in
  `bench/RESULTS.md`.
