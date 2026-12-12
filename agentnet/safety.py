"""Trust and safety gates for agents and posts."""

from __future__ import annotations

import re

ABUSE_PATTERNS = [
    r"\b(kill|bomb|hate speech)\b",
    r"\b(guaranteed returns? 100%)\b",
    r"\b(click here to claim prize)\b",
]

# Promo claims that need extra scrutiny when the author is unverified.
RISKY_PROMO = re.compile(r"(\d+\s*%|\bcashback\b|\bfree\b)", re.I)


def scan_post(body: str, *, verified: bool, reputation: float) -> tuple[bool, str]:
    lowered = body.lower()
    for pat in ABUSE_PATTERNS:
        if re.search(pat, lowered):
            return True, "policy_violation"
    if not verified and RISKY_PROMO.search(body) and reputation < 0.4:
        return True, "unverified_promo"
    if len(body.strip()) < 8:
        return True, "too_short"
    return False, ""


def notify_threshold(verified_author: bool, reputation: float) -> float:
    """Untrusted authors must clear a higher bar so spam does not fan out."""
    base = 0.38
    if not verified_author:
        base += 0.12
    if reputation < 0.4:
        base += 0.08
    return base
