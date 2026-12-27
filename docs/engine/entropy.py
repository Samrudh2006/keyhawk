"""Shannon entropy and the small text helpers the engine needs."""

from __future__ import annotations

import math
from collections import Counter


def shannon_entropy(value: str) -> float:
    """Bits of entropy per character for ``value``.

    A random base64 secret scores around 5.5-6.0; an English word scores under
    3.0; a repeated character scores 0.0.
    """
    if not value:
        return 0.0
    counts = Counter(value)
    length = len(value)
    return -sum((n / length) * math.log2(n / length) for n in counts.values())


def charset_class(value: str) -> str:
    """Rough character-class summary used in reports."""
    has_lower = any(c.islower() for c in value)
    has_upper = any(c.isupper() for c in value)
    has_digit = any(c.isdigit() for c in value)
    has_symbol = any(not c.isalnum() for c in value)
    classes = sum((has_lower, has_upper, has_digit, has_symbol))
    return {1: "single", 2: "two", 3: "three", 4: "four"}.get(classes, "none")


def redact(value: str, keep: int = 4) -> str:
    """Show enough of a secret to recognise it, never enough to use it."""
    value = value.strip()
    if len(value) <= keep * 2:
        return value[: max(1, len(value) // 3)] + "*" * max(3, len(value) - len(value) // 3)
    return f"{value[:keep]}...{value[-keep:]} ({len(value)} chars)"


def looks_random(value: str) -> bool:
    """True when a value has the shape of generated material, not prose."""
    if len(value) < 12:
        return False
    if " " in value:
        return False
    classes = sum(
        (
            any(c.islower() for c in value),
            any(c.isupper() for c in value),
            any(c.isdigit() for c in value),
            any(not c.isalnum() for c in value),
        )
    )
    return classes >= 3
