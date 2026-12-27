"""Opt-in verification against a canary endpoint the caller controls.

A discovered secret is never sent to a provider. The only secret this module will
put on the wire is the canary value the caller created for the purpose, and the
only endpoint it will call is the one the caller names. Everything else is
reported as unverified, with the reason written next to it, because a credential
found in a repository is evidence of a leak and not permission to use it.
"""

from __future__ import annotations

import urllib.error
import urllib.request
from typing import Dict, List, Optional

UNVERIFIED_NO_ENDPOINT = "no canary endpoint given; nothing was sent anywhere"
UNVERIFIED_NOT_CANARY = "not the canary; a discovered secret is never sent to a provider"


def state(state: str, reason: str, endpoint: str = "", status: Optional[int] = None) -> Dict:
    out = {"state": state, "reason": reason, "endpoint": endpoint}
    if status is not None:
        out["status"] = status
    return out


def verify_canary(secret: str, endpoint: str, timeout: float = 5.0) -> Dict:
    """One GET to the canary endpoint, with the canary in an Authorization header.

    200 means the canary is live, 401/403 means it is dead, and anything else is
    reported as unknown rather than guessed at.
    """
    request = urllib.request.Request(endpoint, headers={"Authorization": "Bearer %s" % secret})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return state("live", "the canary endpoint accepted the canary", endpoint, response.status)
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403):
            return state("dead", "the canary endpoint rejected the canary", endpoint, exc.code)
        return state("unknown", "the canary endpoint answered %d" % exc.code, endpoint, exc.code)
    except (urllib.error.URLError, OSError) as exc:
        return state("unknown", "the canary endpoint could not be reached: %s" % exc, endpoint)


def annotate(findings: List, endpoint: Optional[str], canary: Optional[str]) -> List:
    """Put a verification state on every finding, and only call the canary."""
    for finding in findings:
        if not endpoint or not canary:
            finding.verification = state("unverified", UNVERIFIED_NO_ENDPOINT)
        elif finding.secret != canary:
            finding.verification = state("unverified", UNVERIFIED_NOT_CANARY)
        else:
            finding.verification = verify_canary(finding.secret, endpoint)
    return findings
