# The guards: one command, or two where a command is capped

`python3 scripts/check_all.py` is the gate. It enumerates every `scripts/check_*.py` and every
`scripts/render_*.py` or `scripts/build_*.py` that knows a `--check` mode, runs each one, runs the
test suite, and fails if any guard fails, if a guard examines nothing without declaring that it
does, or if fewer guards ran than the floor in `scripts/check_all.json`.

FLEET-GATE-REFERENCE: docs/check-all-timings.md - the fleet reference for what a gate costs, what a green is worth, and the three outcomes (red, cannot-decide, green). Canonical copy: https://github.com/Samrudh2006/soc-suite/blob/main/docs/check-all-timings.md. This repository carries a pointer, not a copy.

## A long test night that dies with "Too many links"

A test run that fails with `cannot create directory '/tmp/...': Too many links`, or any `mkdtemp`
error in that shape, is /tmp exhaustion and not the change under test: enough directories were
created and never removed that the next command cannot start at all. The suite avoids it by making
one temporary root per run (`tests/temp_root.py`, `_RUN_ROOT`) and one numbered directory per case
under it, removed once when the process exits - so a case that calls `tempfile.mkdtemp()` directly
is the thing to fix, not the machine.

The rules every guard here follows - what a planted fault proves, what a sentinel has to be
absent from, and what a floor may be - are in `docs/GUARD-RULES.md`.

## The sweep takes minutes, and the fleet keeps the measurement

This file does not restate the timings. They are a property of the machine rather than of the code -
a faster box finishes sooner and nothing about the checks changes - so the measurement lives in one
place for the whole fleet, at the reference named above, which times every repository's full gate on
the fleet box with the command, the outcome and the call window that produced it. Two things follow
from that document and not from a local stopwatch: the gate is run as a background job writing to
its own log and read afterwards, and the claim is "the gate ran, rc and log here" rather than a local
green.

What belongs in this file is the shape. The sweep is one command anywhere commands are not capped -
a person's terminal, and CI - and that is the form to use when you can.

Where a single command is capped at two minutes, the same gate is two commands, in this order:

```bash
python3 scripts/check_all.py --guards   # 50 guards, the floor, and the declared skips
python3 scripts/check_all.py --suite    # the test suite
```

Neither half is a pass on its own, and each one says so in its last line. Running only the half
that is convenient is the failure this section exists to name: the guards check the claims, the
suite checks the code, and a green half tells you about half.

`python3 scripts/check_all.py --list` prints every guard the sweep would run, with its arguments,
so the list here cannot go stale: this file names the command that enumerates them rather than
copying the list.

## What a push runs, and the one guard a push cannot

Until 2026-12-30 the guards job in `ci.yml` named seven checks by hand and never ran this file,
so every guard outside that list existed only on a machine where somebody typed the
runner. The green tick on a pull request covered a fifth of the suite, and
nothing in the output said which fifth.

The job now runs one command, `python3 scripts/check_all.py --profile ci`, and the profile lives in
`scripts/check_all.json` beside the floor:

- a guard the profile does not list runs in CI, because the profile is a filter on the enumeration
  rather than a list of its own;
- an excluded guard is printed by name on every run, with its reason and its route, and counted in
  the verdict line ("50 guards ran, 1 excluded by profile ci, floor 50");
- an exclusion that names a guard this repository does not have fails the run, and so does one
  with no reason or no route. A typo in a path is a guard that stopped running quietly;
- a route names one of nightly, post-deploy or a fetched dependency, and
  `scripts/check_ci_parity.py` checks that the workflow it names exists and really runs that
  guard. The one exclusion today is `scripts/check_live.py`, which compares the page GitHub Pages
  is serving with the copy in the checkout: on a push the deploy has not happened yet, so it runs
  nightly from `.github/workflows/live.yml` instead.

`scripts/check_ci_parity.py` also fails the other way, when a workflow runs a check the runner does
not enumerate, and it prints the two numbers side by side: CI invokes 49 of 50, local runs 50.

### The build record step is red in the middle of a landing, and that is the step working

`docs/build.json` is generated from the tree it describes, so it cannot be part of the commits
that change the tree: the stamp is regenerated last, at the head that will be pushed.

It also cannot name the commit that contains it. A record that hashes a page, where the page names
the commit the record was written in, is asking a commit to contain its own hash - so the record
names the commit it describes and the page carries that name, and the two are written in one pass:
hash the page after writing the name into it, and stamp last. Measured 2027-01-02 on a tip built
before that ordering: the page said `47a3232` and hashed to `0b6df46`, one commit apart, and the
build-record step failed with exactly that sentence. The fix is one regeneration at the tip, not a
change to the record's design. A push of
those commits without it is red at one step and one step only - "the build record describes the
files the site serves" - and that red means the record is stale, not that the site is wrong. The
fix is to regenerate the record at the head and push that; if the red appears at any other step,
the record is not the cause and the step name says so rather than sending a reader to the wrong
file.

## Before a landing is reported green

Run this, on the tree that will be pushed, and put the command in the report:

```
python3 scripts/check_all.py --profile ci
```

Running the guards the landing touched answers a different question - "is the part I was thinking
about green" - and a report that says green off that list is claiming the repo for a subset. The
2026-01-02 claims landing did exactly that: three stale records (a runner floor one below the
enumeration, a new guard with no planted fault, and a generator that rewrote the page when run
with no arguments) sat behind a green report until the push found them. The note "a subset is not
the repo" was already in this file and did not fire, because a principle is something a person
agrees with and a command is something a person runs.

## What is live is the served bytes, not the stamp

Measured 2027-01-02, minutes after a deploy: for about a minute the CDN served the previous
`index.html` - whose `meta name="build"` named the commit before the one being deployed - while the
new stylesheet was already in place. A page can therefore look half-deployed, and a lane that reads
the stamp and measures will measure the previous deploy and report it as the current one.

The answer to "what is live" is the served bytes against the checkout:

```bash
curl -s https://samrudh2006.github.io/keyhawk/ > /tmp/live.html
git show origin/main:docs/index.html > /tmp/head.html
diff <(sed 's/[[:space:]]\+/ /g' /tmp/live.html) <(sed 's/[[:space:]]\+/ /g' /tmp/head.html) && echo "live is this checkout"
```

`scripts/check_live.py` is the same comparison with a verdict attached, and it retries the
cannot-decide case while the deploy catches up. The stamp is a hint; the bytes are the answer.

## What a guard returns when its instrument is missing

Measured 2027-01-02 by running each guard with `git` off `PATH` and reading its exit code, because
the code said one thing and the run said another. Fourteen of them raised a traceback and exited 1:
a runner reads that as a fault found, and the guard had not looked at anything. They now print
`CANNOT DECIDE: git is not on PATH` and return 3, which the sweep prints as cannot-decide and
counts as neither a pass nor a failure. The measurement is a test - `tests/test_cannot_decide.py`
runs all fourteen with an empty `PATH` and requires 3 from each, and requires one of them to answer
normally when `git` is there, so 3 cannot become a constant.

**Sweep from the runner's own list, not from a glob.** `python3 scripts/check_all.py --list` prints
exactly what the sweep runs, and the first version of this measurement globbed `check_*.py` instead -
the same defect it was hunting, in the sweep itself. A sweep is a guard too, and that one had not
been watched fail:

```
python3 scripts/check_all.py --list | while read -r g; do
  PATH=/tmp/minbin PYTHONPATH=$PWD timeout 60 python3 "$g" >/dev/null 2>&1; echo "$? $g"
done
```
Read the codes: 1 is a fault claimed without looking, 3 is cannot-decide, 0 is an answer. Then run
one of them again with the instrument restored, so 3 cannot become a constant.

The fourteenth, `check_live.py`, was found by the runner rather than by the sweep: it is excluded
from the ci profile, so a sweep driven from `--list` still has to be run with the profile the gate
uses, or the excluded guard is the one nobody measures. Run against an empty `PATH` it exited 1
with a traceback until it was given the same check.

**What the gate returns, and what a landing may say.** 0 is green. 1 refuses: a guard looked and
found a fault. 3 permits the push, with the undecided guards named in the output and in the landing
report, and the word green is never used for a run that returned 3 - a gate that could not look has
not vouched for anything. The ci workflow implements exactly that: it fails on 1, and on 3 it
warns, names the run as undecided and lets the push through. Measured with `git` off `PATH`: every guard that reads the repository cannot decide, nothing
fails, and the runner returns 3.

The first sweep ran `check_*.py` and missed `build_stamp.py`, which the runner also runs with
`--check`: the second sweep covered every `render_*.py` and `build_*.py` that knows the flag and
found it. The sweep was then run against the binary list itself - every literal first argument of a
subprocess call in `scripts/`, `bench/` and `tests/` - and `git` is the only one, so no guard here
shells out to gitleaks, trufflehog, detect-secrets or node. The benchmark runners in `bench/` do
call those three, but they measure rather than gate, and a missing scanner there is a run that
cannot be made rather than a red build.

Two of them degrade instead, and each says so in its own line rather than passing quietly:
`check_assets.py` reads the working tree instead of the tracked set when `git` is absent, and
`check_test_runner.py` counts the unittest half and states that the pytest comparison was not run.
Both are tests now: `tests/test_cannot_decide.py` runs `check_assets` with the tracked set
unavailable and requires 0 **and** the line naming what it read instead, because a fallback nobody
can see is the fault and an exit code cannot show it.
Both still looked at the claim they exist for, which is why they answer rather than abstain.

## An exemption says what, when and who

A guard that lets a figure through has to say why, and an allowlist that grows without a record is
how a guard becomes decoration. Every exemption in `scripts/check_docs_numbers.py` carries three
fields - the reason it exists, the date it was granted, and who decided it stays - and the guard
fails on an entry that is a bare string or that leaves any of the three empty. Adding a fourth is
therefore an act a reader can see in the diff and disagree with, rather than a line nobody reviews.

The two Lighthouse rows from 2026-12-24 are the exemptions today: that run left no result file, so
its figures cannot be derived from the tree and re-running today measures a different page.

## Three open decisions, written down so they are revisited on purpose

Each of these looks like a defect when a lane meets it cold, and each is a trade somebody decided.
They are here rather than in a conversation so that changing one is a deliberate act.

**The console scores 69 for performance, and that is the Python runtime doing its job.** The page
fetches 12.4 MB from a CDN and starts it in the tab, which is why Total Blocking Time is eight
seconds. Making the score higher means not running a scanner in the browser, which is a product
decision rather than a performance fix, and the number is recorded in `docs/SCORES.md` so nobody
chases it as a regression.

**The two 2026-12-24 Lighthouse rows have no record behind them.** That run left no result file, so
its figures cannot be derived from the tree and re-running today measures a different page. They are
exemptions by name in `scripts/check_docs_numbers.py`, each carrying a reason, the date it was granted
and who decided it stays. Deleting the two rows is the fix if anyone wants it, and the guard will not
object.

**trufflehog runs with verification off** in the comparison, so a live credential and a dead one look
the same to it there. Turning verification on makes the run depend on the network and no longer
repeatable offline, and the comparison file records the choice as not-measured rather than hiding it.
That trade needs someone who knows what the comparison is for, not a lane fixing a number.

## What a guard has to be

- **Wired.** A guard that exists and is not enumerated does not run. Enumeration is by glob, so a
  new `scripts/check_*.py` is in the sweep the day it lands; the floor stops one being deleted.
- **Able to fail, and seen failing.** `scripts/check_meta.py` breaks a number in each generated
  artefact and requires the owning check to reject it. A guard with its own canary - the layout
  guard, the row guard, the contrast check - plants the fault in a temporary copy on every run.
- **Honest about examining nothing.** A guard that has nothing to read prints `EXAMINED NOTHING` or
  is declared under `not_run` in `scripts/check_all.json` with the reason, and a declared guard is
  printed as a skip rather than counted as a pass.
- **Able to say what it examined.** Not "PASS" but the count and the subject: how many rules it
  read and how many fired, how many files it compared and against what. A guard that passes
  because it looked at nothing is indistinguishable from a guard that
  passes because everything is fine, unless it prints what it saw - and a guard that examined
  nothing must say that in words the sweep can recognise, so it is counted as a skip rather than a
  pass.
- **Non-zero when it reports a problem**, with that same pass line on the way out.
- **Planted in a temporary tree.** A guard that plants its trap in the tree it is reading reports
  success wrongly; that mistake is recorded in the README and cost this repository a red build.

The rules behind these, and the four times this repository paid for the first one, are in the
README under "The guards, and the one rule for writing one".

## What a number guard cannot see

`check_docs_numbers.py` compares every figure in the README and `bench/RESULTS.md` against the file
that produces it, and every number written as a word against the same produced values. It cannot see
what the number is attached to.

On 2026-12-31 one finding was relabelled from `known-real` to `not-a-secret`. The page, the figures
table and `bench/RESULTS.md` were all corrected to five of six. The README's first line still read
"all six real credentials", and the guard passed it, because "six" is accounted for by the findings
figure: the word was true of one noun in the sentence and false of the one it was written against.

What a person has to do instead: when a judgement changes, read the sentences the figures appear in,
starting with the ones a reader meets first - the opening claim, the summary line, the caption under
a picture. The alternative is teaching the guard which noun a number belongs to, and a guard that
parses English to decide will produce false greens, which are worse than a blind spot that is
written down here.
