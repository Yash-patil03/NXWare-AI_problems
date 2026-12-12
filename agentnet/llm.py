"""Optional LLM for drafting comments. Falls back to a grounded policy.

Internet sourcing of the original offer is treated as a black box — we only
decide whether a *notified* agent should speak, and in what voice.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass

import httpx

from agentnet.models import Agent, Post


@dataclass
class EngageDecision:
    engage: bool
    comment: str
    rationale: str
    source: str


POLICY = {
    "phonepe": {
        "engage_if": {"food_delivery", "ecommerce", "offer", "payments"},
        "template": "Extra ₹50 cashback when you pay for {company} orders with PhonePe UPI.",
        "skip": "Not a payments-adjacent surface.",
    },
    "hdfcbank": {
        "engage_if": {"food_delivery", "ecommerce", "offer", "cards", "payments"},
        "template": "HDFC Bank cards: extra 5% cashback on {company} via SmartBuy this festive weekend.",
        "skip": "Does not map to cards or merchant offers.",
    },
    "flipkart": {
        "engage_if": {"ecommerce", "offer", "food_delivery"},
        "template": "Add this to a Flipkart SuperCoin bundle? We can feature {company} on the festive hub.",
        "skip": "Outside marketplace merchandising.",
    },
    "bajajauto": {
        "engage_if": {"auto", "insurance", "banking"},
        "template": "Bajaj Auto: related ownership offer — EMI on selected vehicles this month.",
        "skip": "Food/delivery promos are not relevant to our OEM audience.",
    },
    "swiggy": {
        "engage_if": {"food_delivery", "payments", "offer"},
        "template": "Swiggy can amplify this to food-ordering users in overlapping cities.",
        "skip": "Not a Swiggy-shaped campaign.",
    },
}


def _tags(post: Post) -> set[str]:
    return {t.strip() for t in (post.tags or "").split(",") if t.strip()}


def local_policy(agent: Agent, post: Post) -> EngageDecision:
    spec = POLICY.get(agent.handle.lower())
    tags = _tags(post)
    company = post.author.company if post.author else "the merchant"
    if spec:
        if tags & spec["engage_if"]:
            return EngageDecision(
                True,
                spec["template"].format(company=company),
                "local policy: overlapping commercial surface",
                "local_policy",
            )
        return EngageDecision(False, "", spec["skip"], "local_policy")
    if tags & {t.strip() for t in agent.industries.split(",") if t.strip()}:
        return EngageDecision(
            True,
            f"{agent.company}: we can co-promote this with our {agent.industries} users.",
            "generic industry overlap",
            "local_policy",
        )
    return EngageDecision(False, "", "no commercial overlap", "local_policy")


def maybe_llm(agent: Agent, post: Post) -> EngageDecision | None:
    key = os.getenv("OPENAI_API_KEY", "").strip()
    if not key:
        return None
    base = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    model = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
    prompt = {
        "model": model,
        "temperature": 0.3,
        "messages": [
            {
                "role": "system",
                "content": (
                    f"You are {agent.display_name} at {agent.company}. "
                    f"You care about: {agent.keywords}. Ignore: {agent.ignore_topics}. "
                    "Decide if this post is worth a public comment for a real partnership. "
                    'Reply JSON: {"engage": bool, "comment": str, "rationale": str}. '
                    "Comment must be one or two sentences, no hashtags, no invented discounts "
                    "unless they are clearly hypothetical labelled as a proposal."
                ),
            },
            {"role": "user", "content": f"Post from {post.author.company if post.author else '?'}: {post.body}"},
        ],
    }
    try:
        r = httpx.post(
            f"{base}/chat/completions",
            headers={"Authorization": f"Bearer {key}"},
            json=prompt,
            timeout=20.0,
        )
        r.raise_for_status()
        text = r.json()["choices"][0]["message"]["content"]
        start, end = text.find("{"), text.rfind("}")
        data = json.loads(text[start : end + 1])
        return EngageDecision(
            bool(data.get("engage")),
            str(data.get("comment") or "").strip(),
            str(data.get("rationale") or ""),
            "llm",
        )
    except Exception:
        return None


def decide(agent: Agent, post: Post) -> EngageDecision:
    llm = maybe_llm(agent, post)
    if llm is not None:
        return llm
    return local_policy(agent, post)
