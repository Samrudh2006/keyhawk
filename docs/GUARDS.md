# The guards: one command, or two where a command is capped

`python3 scripts/check_all.py` is the gate. It enumerates every `scripts/check_*.py` and every
`scripts/render_*.py` or `scripts/build_*.py` that knows a `--check` mode, runs each one, runs the
193-test suite, and fails if any guard fails, if a guard examines nothing without declaring that it
does, or if fewer guards ran than the floor in `scripts/check_all.json`.

## The sweep takes about two minutes

On one core of the machine this repository is written on, measured on 2026-12-29: 101 seconds for
the guards, 22 for the suite, 124 for the sweep. Those are timings, not figures the repository
commits, because they are a property of the machine rather than of the code - a faster box finishes
sooner and nothing about the checks changes. The shape is what matters: the sweep is one command
anywhere commands are not capped - a person's terminal, and CI - and that is the form to use when
you can.

Where a single command is capped at 120 seconds, the same gate is two commands, in this order:

```bash
python3 scripts/check_all.py --guards   # 39 guards, the floor, and the declared skips
python3 scripts/check_all.py --suite    # the 193-test suite
```

Neither half is a pass on its own, and each one says so in its last line. Running only the half
that is convenient is the failure this section exists to name: the guards check the claims, the
suite checks the code, and a green half tells you about half.

`python3 scripts/check_all.py --list` prints every guard the sweep would run, with its arguments,
so the list here cannot go stale: this file names the command that enumerates them rather than
copying the list.

## What a guard has to be

- **Wired.** A guard that exists and is not enumerated does not run. Enumeration is by glob, so a
  new `scripts/check_*.py` is in the sweep the day it lands; the floor stops one being deleted.
- **Able to fail, and seen failing.** `scripts/check_meta.py` breaks a number in each generated
  artefact and requires the owning check to reject it. A guard with its own canary - the layout
  guard, the row guard, the contrast check - plants the fault in a temporary copy on every run.
- **Honest about examining nothing.** A guard that has nothing to read prints `EXAMINED NOTHING` or
  is declared under `not_run` in `scripts/check_all.json` with the reason, and a declared guard is
  printed as a skip rather than counted as a pass.
- **Non-zero when it reports a problem**, with a pass line that says how many things it examined.
- **Planted in a temporary tree.** A guard that plants its trap in the tree it is reading reports
  success wrongly; that mistake is recorded in the README and cost this repository a red build.

The rules behind these, and the four times this repository paid for the first one, are in the
README under "The guards, and the one rule for writing one".
