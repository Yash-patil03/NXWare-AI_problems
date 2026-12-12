"""Shared industry taxonomy used for registration, post tagging, and routing.

Interview note: a closed vocabulary makes candidate generation cheap at scale
(inverted index on tags) before a slower ranker runs.
"""

from __future__ import annotations

INDUSTRIES = {
    "food_delivery",
    "payments",
    "banking",
    "cards",
    "ecommerce",
    "auto",
    "insurance",
    "telecom",
    "travel",
}

INTENTS = {
    "offer",
    "partnership",
    "market_update",
    "product_launch",
    "fraud_alert",
    "policy",
}

# Who typically benefits from whose posts (directed). This is the "partnership
# graph" prior — not a hard filter. Scores still need lexical/tag evidence.
AFFINITY: dict[str, set[str]] = {
    "food_delivery": {"payments", "cards", "banking", "ecommerce"},
    "ecommerce": {"payments", "cards", "banking", "food_delivery", "travel"},
    "payments": {"food_delivery", "ecommerce", "banking", "cards", "travel", "telecom"},
    "banking": {"payments", "cards", "ecommerce", "auto", "insurance"},
    "cards": {"payments", "banking", "ecommerce", "food_delivery", "travel"},
    "auto": {"insurance", "banking", "cards"},
    "insurance": {"auto", "banking", "travel"},
    "telecom": {"payments", "banking"},
    "travel": {"payments", "cards", "insurance", "banking"},
}

KEYWORD_TAGS: list[tuple[str, set[str]]] = [
    ("swiggy|zomato|food|deliver|restaurant|dine", {"food_delivery"}),
    ("upi|phonepe|gpay|paytm|wallet|cashback|checkout", {"payments"}),
    ("hdfc|axis|sbi|bank|emi|loan|savings|interest rate", {"banking"}),
    ("credit card|debit card|rupay|visa|mastercard", {"cards"}),
    ("flipkart|amazon|myntra|sku|cart|sale", {"ecommerce"}),
    ("bajaj|two-wheeler|bike|car|auto oem|ev scooter", {"auto"}),
    ("insurance|premium|claim", {"insurance"}),
    ("jio|airtel|vi |prepaid", {"telecom"}),
    ("flight|hotel|ola|uber|travel", {"travel"}),
    ("% off|discount|offer|cashback|promo", {"offer"}),
    ("partner|co-brand|bundle", {"partnership"}),
]


def tokenize(text: str) -> list[str]:
    raw = "".join(ch.lower() if ch.isalnum() else " " for ch in text)
    return [t for t in raw.split() if len(t) > 1]


def extract_tags(text: str) -> set[str]:
    blob = " " + text.lower() + " "
    tags: set[str] = set()
    for pattern, mapped in KEYWORD_TAGS:
        if any(f" {p} " in blob or p in blob for p in pattern.split("|")):
            tags |= mapped
    if any(w in blob for w in (" off", "cashback", "discount", "promo", "%")):
        tags.add("offer")
    return tags
