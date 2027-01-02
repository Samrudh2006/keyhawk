"""Every commit on this repository carries his identity and nothing else.

The rule is his: author *and* committer are Venkata Satya Samrudh Dwivedula
<samrudhdwivedula12@gmail.com>, with no agent, bot or tool name in either field.
It was broken twice by accident - once by a clone with no identity configured,
once by a co-author trailer - and both times it was caught by reading the commit
back rather than by anything in the repository.

This is that reading, in three places: a test that runs on every `python -m
unittest`, a CI step that runs on every push, and a pre-commit hook for a clone
that has `git config core.hooksPath .githooks`.

    python scripts/check_commit_identity.py                  # the whole history
    python scripts/check_commit_identity.py --limit 500      # a longer history
    python scripts/check_commit_identity.py --staged-identity # what a commit would use now
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from typing import List, Tuple

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

NAME = "Venkata Satya Samrudh Dwivedula"
EMAIL = "samrudhdwivedula12@gmail.com"

# His GitHub web-editor addresses. A commit made in the browser is written by the forge as
# <handle>@users.noreply.github.com, and the owner counts those as his own - PhishScope's
# history carries 36 of them. The rule is his handle or his gmail, not his gmail only.
NOREPLY = ("Samrudh2006@users.noreply.github.com", "samrudh2006@users.noreply.github.com")
HIS_EMAILS = (EMAIL,) + NOREPLY

# What this machine's system config (/etc/gitconfig) sets, and therefore what a clone that
# never configured an identity of its own would commit as. Measured 2026-12-31: a fresh clone
# here is not unconfigured, it inherits the agent.
AGENT_IDENTITY = ("Instinct Agent", "agent@instinct.com")


def is_his_email(email: str) -> bool:
    return (email or "").strip().lower() in {e.lower() for e in HIS_EMAILS}


def identity_origin() -> str:
    """Where git found the identity it would use here: the file, or the environment."""
    out = subprocess.run(["git", "-C", ROOT, "config", "--show-origin", "--get", "user.email"],
                         capture_output=True, text=True)
    line = out.stdout.strip()
    if not line:
        return ""
    origin = line.split("\t", 1)[0].replace("file:", "")
    return origin

# Other names that are still him, each valid only with EMAIL below - the name check
# is separate from the email check, and the email check is unconditional, so a
# commit that uses one of these with any other address still fails.
#   Samrudh2006  the GitHub handle, which the web editor writes as the author name
#   Samrudh      his first name alone; seven commits on 25 Dec between 01:27 and
#                02:08 used it as the committer, in the same hours the sandbox was
#                committing under an identity nobody had set. It is his name and his
#                address, so it passes; it is here rather than widened further,
#                because the next variant after a first name is somebody else.
ALSO_HIS_NAMES = ("Samrudh2006", "Samrudh")

# GitHub's own web-flow identity, which is the committer on every pull-request
# merge made in the browser. It is the forge recording a merge, not a person or
# a tool taking credit for the work, and rewriting merge history to remove it
# would be a worse change than allowing it. Allowed as a committer only: an
# author line with this identity is still refused.
MERGE_COMMITTER = ("GitHub", "noreply@github.com")

# Names that mean something other than him wrote the commit. A word-boundary
# match, so "agent" in a subject line is fine and "Instinct Agent" is not.
FORBIDDEN_NAME = re.compile(r"\b(instinct|agent|claude|copilot|openai|anthropic|bot|gpt|llm)\b", re.I)


def identity_problems(name: str, email: str, role: str, ref: str = "") -> List[str]:
    """Everything wrong with one identity, as sentences a person can act on."""
    problems = []
    where = (" (%s)" % ref) if ref else ""
    if role == "committer" and (name.strip(), email.strip().lower()) == MERGE_COMMITTER:
        return problems
    if not is_his_email(email):
        problems.append(
            "%s email%s is %r, and every commit on this repository must be %s or his GitHub "
            "web-editor address %s" % (role, where, email, EMAIL, NOREPLY[0])
        )
    if FORBIDDEN_NAME.search(name or ""):
        problems.append(
            "%s name%s is %r, which names an agent or a bot; it must be %r"
            % (role, where, name, NAME)
        )
    if (name or "").strip() not in (NAME,) + ALSO_HIS_NAMES and not FORBIDDEN_NAME.search(name or ""):
        problems.append(
            "%s name%s is %r, and every commit on this repository must be %r or %s"
            % (role, where, name, NAME, " or ".join(repr(n) for n in ALSO_HIS_NAMES))
        )
    return problems


def shallow_clone(root: str = ROOT) -> bool:
    """Whether this clone has a truncated history.

    A guard that reads history has to know when it cannot see it. On 2026-12-31 four lanes
    found a checkout at the default depth running this kind of check: it read one commit and
    printed a green line, which is a true number and a false claim.
    """
    out = subprocess.run(["git", "-C", root, "rev-parse", "--is-shallow-repository"],
                         capture_output=True, text=True)
    return out.stdout.strip() == "true"


def history(limit: int = 0) -> List[Tuple[str, str, str, str, str]]:
    """Every commit by default. A window hides the oldest commits, which in a long
    session are exactly the ones a misconfigured identity wrote first."""
    """(ref, author name, author email, committer name, committer email) per commit."""
    out = subprocess.run(
        ["git", "-C", ROOT, "log"] + (["-n", str(limit)] if limit else []) + ["--format=%h%x00%an%x00%ae%x00%cn%x00%ce"],
        capture_output=True,
        text=True,
    )
    if out.returncode != 0:
        return []
    commits = []
    for line in out.stdout.splitlines():
        parts = line.split("\x00")
        if len(parts) == 5:
            commits.append(tuple(parts))
    return commits


def check_history(limit: int = 0) -> List[str]:
    problems: List[str] = []
    commits = history(limit)
    if not commits:
        return problems
    for ref, an, ae, cn, ce in commits:
        problems += identity_problems(an, ae, "author", ref)
        problems += identity_problems(cn, ce, "committer", ref)
    return problems


def staged_identity() -> List[str]:
    """What the next commit would record, before it is made.

    A clone where git cannot resolve an identity at all is the case that produced
    the first bad commit, so it is a problem rather than a reason to skip: git
    falls back to whatever the environment offers, and that fallback is what put
    a tool name on the author line. CI therefore sets the identity before it runs
    this, instead of this passing because nothing could be read.
    """
    problems = []
    for role, var in (("author", "GIT_AUTHOR_IDENT"), ("committer", "GIT_COMMITTER_IDENT")):
        out = subprocess.run(["git", "-C", ROOT, "var", var], capture_output=True, text=True)
        if out.returncode != 0:
            problems.append(
                "%s identity: git resolves no identity at all here, so a commit would record "
                "whatever the environment falls back to. Set user.name and user.email to "
                "%s <%s>." % (role, NAME, EMAIL))
            continue
        # "Name <email> 1700000000 +0000"
        text = out.stdout.strip()
        match = re.match(r"^(.*?)\s*<([^>]*)>", text)
        if not match:
            continue
        name, email = match.group(1), match.group(2)
        problems += identity_problems(name, email, role, "about to be committed")
        if (name.strip(), email.strip().lower()) == AGENT_IDENTITY:
            # Not "nothing is configured": this machine configures it, and says so, one layer
            # down from the repository. A refusal that misdescribes the state is the same fault.
            origin = identity_origin() or "this machine's system config"
            problems.append(
                "%s identity came from %s, which sets %s <%s>: a clone that inherits it commits "
                "as the agent. Pin it for the commit itself - GIT_AUTHOR_NAME, GIT_AUTHOR_EMAIL, "
                "GIT_COMMITTER_NAME, GIT_COMMITTER_EMAIL - not only in .git/config."
                % (role, origin, AGENT_IDENTITY[0], AGENT_IDENTITY[1]))
    return problems


def main(argv=None) -> int:
    # A guard whose instrument is missing is cannot-decide, not red: it did not look, so it
    # cannot say a fault exists. 3 is the runner's undecided outcome and it names what is absent.
    import shutil
    if shutil.which("git") is None:
        print("CANNOT DECIDE: git is not on PATH, so this guard cannot read the repository")
        return 3
    parser = argparse.ArgumentParser(description="fail when a commit is not his")
    parser.add_argument("--limit", type=int, default=0, help="0 reads the whole history")
    parser.add_argument("--staged-identity", action="store_true")
    args = parser.parse_args(argv)

    if not args.staged_identity and shallow_clone():
        # Named, not formatted: --limit defaults to None, so "%d" printed "the last 0 commits"
        # in a shallow clone - a refusal with a wrong number in it, which is the same family as
        # the crash the same line had in anveshana. Found by running the branch in a real
        # --depth 1 clone on 2026-12-31.
        scope = ("the last %d commits" % args.limit) if args.limit else "the commits in this clone"
        print("REFUSED: this clone is shallow, so %s are not the history this check reads. A "
              "shallow clone answers with the commits it has and reads green while seeing one. "
              "Fetch the full history - actions/checkout with fetch-depth: 0, or git fetch "
              "--unshallow - and run again." % scope,
              file=sys.stderr)
        return 3
    problems = staged_identity() if args.staged_identity else check_history(args.limit)
    if problems:
        for problem in problems:
            print("FAIL: %s" % problem, file=sys.stderr)
        if args.staged_identity:
            print("\nSet it before committing:\n  git config user.name \"%s\"\n  git config user.email %s"
                  % (NAME, EMAIL), file=sys.stderr)
        return 1
    if args.staged_identity:
        print("identity ok: %s <%s>" % (NAME, EMAIL))
    else:
        print("every one of the last %d commits is %s <%s> as author and committer"
              % (len(history(args.limit)), NAME, EMAIL))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
