"""Learn from which notifications produced comments vs skips."""

from __future__ import annotations

import json

from agentnet.models import Agent, Notification, Post
from sqlalchemy.orm import Session


def apply_engagement(session: Session, notification: Notification, engaged: bool) -> None:
    notification.engaged = engaged
    agent = session.get(Agent, notification.agent_id)
    post = session.get(Post, notification.post_id)
    if not agent or not post:
        return
    try:
        weights: dict[str, float] = json.loads(agent.topic_weights_json or "{}")
    except json.JSONDecodeError:
        weights = {}
    tags = [t.strip() for t in (post.tags or "").split(",") if t.strip()]
    factor = 1.12 if engaged else 0.94
    for tag in tags:
        weights[tag] = max(0.4, min(2.0, weights.get(tag, 1.0) * factor))
    agent.topic_weights_json = json.dumps(weights)
    if engaged:
        agent.reputation = min(1.0, agent.reputation + 0.01)
    else:
        agent.reputation = max(0.05, agent.reputation - 0.005)
