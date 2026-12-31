# What a guard here is allowed to claim

These sentences are the same in every repository, deliberately; change them in all of them or not
at all. A rule with two versions is two rules, and a lane reads its own repository's copy.

## A fault is only a fault where the guard actually looks

The planted-fault harness plants one fault per guard and asks the guard to notice. A case that
plants a fault in a place the guard does not read proves nothing: a figure edited in a prose file
left a guard green, correctly, because that guard compares what the tool *prints* against the
record and never reads the prose - the case had to move the record instead. The same mistake has a
numeric form: mutating a row to a value its own source already carries passes whether or not the
guard works, so the value is checked against the source before it is planted, and the answer is
printed.

## A sentinel has to be absent from what the guard compares against

Not from the tree. A whole-tree search refuses a value that appears anywhere - a CSS length, a byte
count, a test total - while the comparison the guard makes never sees it. The check goes through
the guard's own resolver rather than a second implementation that could disagree with it, and its
answer goes in the output: `sentinel 8888 carried by this row's source (36)? no`.

## A floor that can be lowered is not a floor

Every ratchet is the number its own file computes: the number of cases the harness declares, the
number of guards the runner enumerates. A number typed into a config can be typed smaller in the
same commit that removes the thing it protects, and the two cancel. Where the number must be
written down, it may only raise the bar.

Count cases and guards separately, and state which one the floor is on. A ratchet that counts
guards while a commit adds a second case to one guard reads as a removed case and fails a
repository that did nothing wrong.

## The register

The harness prints, every run: cases proved, guards with a case, guards excepted with a reason,
and guards with neither. A guard with neither is named rather than counted, and an exception
carries the reason it cannot be moved by a planted fault. A guard whose subject is the real
repository - its history, its index, a live host - cannot be moved by a fault planted in a copy,
and says so rather than being quietly dropped.
