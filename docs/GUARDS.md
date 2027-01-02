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

## The sweep takes about two minutes

On one core of the machine this repository is written on, measured on 2026-12-29: 101 seconds for
the guards, 22 for the suite, 124 for the sweep; measured again on 2026-12-31 after the mutation
harnesses landed, about 130 seconds for the guards - check_meta copies the tree and check_guards_fail
copies it once per case - and 20 for the suite; the same tree took about 100 seconds later the
same day, which is the argument for the two-command form in one number - anything built on "it fits
inside a command cap" would fail intermittently and read as a flaky guard rather than as a limit.
Those are timings, not figures the repository
commits, because they are a property of the machine rather than of the code - a faster box finishes
sooner and nothing about the checks changes. The shape is what matters: the sweep is one command
anywhere commands are not capped - a person's terminal, and CI - and that is the form to use when
you can.

Where a single command is capped at 120 seconds, the same gate is two commands, in this order:

```bash
python3 scripts/check_all.py --guards   # 49 guards, the floor, and the declared skips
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
  the verdict line ("49 guards ran, 1 excluded by profile ci, floor 49");
- an exclusion that names a guard this repository does not have fails the run, and so does one
  with no reason or no route. A typo in a path is a guard that stopped running quietly;
- a route names one of nightly, post-deploy or a fetched dependency, and
  `scripts/check_ci_parity.py` checks that the workflow it names exists and really runs that
  guard. The one exclusion today is `scripts/check_live.py`, which compares the page GitHub Pages
  is serving with the copy in the checkout: on a push the deploy has not happened yet, so it runs
  nightly from `.github/workflows/live.yml` instead.

`scripts/check_ci_parity.py` also fails the other way, when a workflow runs a check the runner does
not enumerate, and it prints the two numbers side by side: CI invokes 48 of 49, local runs 49.

### The build record step is red in the middle of a landing, and that is the step working

`docs/build.json` is generated from the tree it describes, so it cannot be part of the commits
that change the tree: the stamp is regenerated last, at the head that will be pushed. A push of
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

## What a guard has to be

- **Wired.** A guard that exists and is not enumerated does not run. Enumeration is by glob, so a
  new `scripts/check_*.py` is in the sweep the day it lands; the floor stops one being deleted.
- **Able to fail, and seen failing.** `scripts/check_meta.py` breaks a number in each generated
  artefact and requires the owning check to reject it. A guard with its own canary - the layout
  guard, the row guard, the contrast check - plants the fault in a temporary copy on every run.
- **Honest about examining nothing.** A guard that has nothing to read prints `EXAMINED NOTHING` or
  is declared under `not_run` in `scripts/check_all.json` with the reason, and a declared guard is
  printed as a skip rather than counted as a pass.
- **Able to say what it examined.** Not "PASS" but the count and the subject: "417 rules, 39
  classes with a layout display, 0 conflicts", "236 tracked files, each identical to its index
  blob". A guard that passes because it looked at nothing is indistinguishable from a guard that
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
