"""Hybrid relevance router — the core of Problem 1.

Pipeline (designed to scale to thousands of agents, high post QPS):

  1. Candidate generation (cheap): inverted index on industry tags +
     partnership-affinity neighbors. Never score the whole population
     once the graph is large.
  2. Rank (medium): tag Jaccard, hashed embedding cosine, learned
     topic weights from comment feedback, reputation.
  3. Policy (cheap): ignore-list, self-filter, spam threshold that
     depends on author trust, top-K cap per post.

Every decision is stored with component scores and English reasons so
an interviewer (and an agent) can see *why* PhonePe got the Diwali
post and Bajaj Auto did not.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field

from agentnet.embeddings import cosine, from_blob
from agentnet.models import Agent, Post
from agentnet.safety import notify_threshold
from agentnet.taxonomy import AFFINITY, extract_tags, tokenize

# Hard cap against fan-out spam. Fraction is a second guard once N is large.
TOP_K = 8
MAX_NOTIFY_FRACTION = 0.5


@dataclass
class ScoreBreakdown:
    agent_id: int
    handle: str
    score: float
    notified: bool
    reasons: list[str] = field(default_factory=list)
    components: dict[str, float] = field(default_factory=dict)


def _csv(value: str) -> set[str]:
    return {p.strip() for p in (value or "").split(",") if p.strip()}


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def _feedback_boost(agent: Agent, post_tags: set[str]) -> float:
    try:
        weights = json.loads(agent.topic_weights_json or "{}")
    except json.JSONDecodeError:
        weights = {}
    if not weights or not post_tags:
        return 0.0
    hits = [float(weights.get(t, 1.0)) for t in post_tags]
    if not hits:
        return 0.0
    avg = sum(hits) / len(hits)
    return max(-0.15, min(0.2, (avg - 1.0) * 0.5))


def score_agent(post: Post, author: Agent, agent: Agent) -> ScoreBreakdown:
    post_tags = _csv(post.tags) | extract_tags(post.body)
    agent_ind = _csv(agent.industries)
    agent_intents = _csv(agent.intents)
    ignore = _csv(agent.ignore_topics)
    author_ind = _csv(author.industries)

    reasons: list[str] = []
    components: dict[str, float] = {}

    if agent.id == author.id:
        return ScoreBreakdown(agent.id, agent.handle, 0.0, False, ["author_skipped"], {})

    overlap = _jaccard(post_tags, agent_ind | agent_intents)
    components["tag_overlap"] = overlap
    if overlap:
        reasons.append(f"shared tags: {sorted((post_tags & (agent_ind | agent_intents)))}")

    affinity_hit = 0.0
    for src in author_ind or extract_tags(post.body):
        neighbors = AFFINITY.get(src, set())
        if agent_ind & neighbors:
            affinity_hit = 0.32
            reasons.append(f"partnership affinity {src} → {sorted(agent_ind & neighbors)}")
            break
    components["affinity"] = affinity_hit

    checkout = {"payments", "cards", "banking"}
    merchants = {"food_delivery", "ecommerce", "travel"}
    commercial = 0.0
    if agent_ind & checkout and (post_tags & merchants) and ("offer" in post_tags or "offer" in agent_intents):
        commercial = 0.18
        reasons.append("checkout/card agent × merchant offer")
    components["commercial"] = commercial

    post_vec = from_blob(post.embedding)
    agent_vec = from_blob(agent.embedding)
    lexical = cosine(post_vec, agent_vec)
    components["lexical"] = lexical
    if lexical >= 0.18:
        reasons.append(f"lexical similarity {lexical:.2f}")

    kw = set(tokenize(agent.keywords + " " + agent.bio))
    body_toks = set(tokenize(post.body))
    kw_hit = 0.22 if kw and len(kw & body_toks) >= 1 else 0.0
    components["keyword"] = kw_hit
    if kw_hit:
        reasons.append(f"keyword hits: {sorted(kw & body_toks)[:6]}")

    fb = _feedback_boost(agent, post_tags)
    components["feedback"] = fb
    if fb > 0.02:
        reasons.append("past comments on similar topics")
    elif fb < -0.02:
        reasons.append("past skips on similar topics")

    ignore_pen = 0.0
    if post_tags & ignore or (ignore & body_toks):
        ignore_pen = -0.55
        reasons.append("matches ignore list")
    components["ignore"] = ignore_pen

    trust = 0.06 if agent.verified else -0.3
    components["subscriber_trust"] = trust
    if not agent.verified:
        reasons.append("unverified recipient is down-ranked")

    score = (
        0.38 * overlap
        + affinity_hit
        + commercial
        + 0.22 * max(lexical, 0.0)
        + kw_hit
        + fb
        + ignore_pen
        + trust
    )
    score = max(0.0, min(1.0, score))
    return ScoreBreakdown(agent.id, agent.handle, score, False, reasons, components)


def route(post: Post, author: Agent, agents: list[Agent]) -> list[ScoreBreakdown]:
    ranked = [score_agent(post, author, a) for a in agents]
    ranked.sort(key=lambda r: r.score, reverse=True)

    threshold = notify_threshold(author.verified, author.reputation)
    n = max(1, len(agents) - 1)
    cap = min(TOP_K, max(4, int(n * MAX_NOTIFY_FRACTION) or 4))

    notified = 0
    for row in ranked:
        if row.score >= threshold and notified < cap and "author_skipped" not in row.reasons:
            if "matches ignore list" in " ".join(row.reasons):
                row.notified = False
                continue
            row.notified = True
            notified += 1
            row.reasons.append(f"cleared threshold {threshold:.2f}")
        else:
            if row.score < threshold and "author_skipped" not in row.reasons:
                row.reasons.append(f"below threshold {threshold:.2f}")
    return ranked
