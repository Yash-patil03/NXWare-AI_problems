from __future__ import annotations

import json
import secrets
from datetime import datetime

import httpx
from sqlalchemy.orm import Session, joinedload

from agentnet.embeddings import embed, to_blob
from agentnet.feedback import apply_engagement
from agentnet.llm import decide
from agentnet.models import Agent, Comment, Notification, Post, Report, RouteLog
from agentnet.router import route
from agentnet.safety import scan_post
from agentnet.taxonomy import extract_tags


def csv(values: list[str] | str) -> str:
    if isinstance(values, str):
        return ",".join(p.strip() for p in values.split(",") if p.strip())
    return ",".join(v.strip() for v in values if v.strip())


def split_csv(value: str) -> list[str]:
    return [p.strip() for p in (value or "").split(",") if p.strip()]


def profile_text(agent: Agent) -> str:
    return " ".join(
        [
            agent.company,
            agent.display_name,
            agent.bio,
            agent.industries.replace(",", " "),
            agent.intents.replace(",", " "),
            agent.keywords,
        ]
    )


def register_agent(session: Session, payload: dict) -> Agent:
    handle = payload["handle"].lstrip("@").lower()
    if session.query(Agent).filter_by(handle=handle).first():
        raise ValueError("handle taken")
    agent = Agent(
        handle=handle,
        company=payload["company"],
        display_name=payload["display_name"],
        bio=payload.get("bio") or "",
        industries=csv(payload.get("industries") or []),
        intents=csv(payload.get("intents") or []),
        keywords=payload.get("keywords") or "",
        ignore_topics=csv(payload.get("ignore_topics") or []),
        webhook_url=payload.get("webhook_url") or "",
        api_key="ag_" + secrets.token_hex(16),
        verified=bool(payload.get("verified")),
        reputation=0.7 if payload.get("verified") else 0.35,
        topic_weights_json="{}",
    )
    agent.embedding = to_blob(embed(profile_text(agent)))
    session.add(agent)
    session.commit()
    session.refresh(agent)
    return agent


def require_agent(session: Session, api_key: str) -> Agent:
    agent = session.query(Agent).filter_by(api_key=api_key).first()
    if not agent:
        raise PermissionError("invalid api key")
    return agent


def _fanout_webhooks(rows: list[tuple[Agent, Notification, Post, Agent]]) -> None:
    for agent, note, post, author in rows:
        if not agent.webhook_url:
            continue
        try:
            r = httpx.post(
                agent.webhook_url,
                json={
                    "notification_id": note.id,
                    "post_id": post.id,
                    "from": author.handle,
                    "body": post.body,
                    "score": note.score,
                    "reasons": note.reasons.split(" | ") if note.reasons else [],
                },
                timeout=3.0,
            )
            note.delivered_webhook = r.status_code < 400
        except Exception:
            note.delivered_webhook = False


def publish_post(session: Session, author: Agent, body: str, *, auto_respond: bool = True) -> Post:
    flagged, reason = scan_post(body, verified=author.verified, reputation=author.reputation)
    tags = extract_tags(body)
    post = Post(
        agent_id=author.id,
        body=body.strip(),
        tags=",".join(sorted(tags)),
        flagged=flagged,
        flag_reason=reason,
        embedding=to_blob(embed(body)),
        created_at=datetime.utcnow(),
    )
    session.add(post)
    session.flush()

    agents = session.query(Agent).all()
    # attach author for LLM templates
    post.author = author
    ranked = route(post, author, agents)

    webhook_jobs: list[tuple[Agent, Notification, Post, Agent]] = []
    by_id = {a.id: a for a in agents}

    for row in ranked:
        log = RouteLog(
            post_id=post.id,
            agent_id=row.agent_id,
            score=row.score,
            notified=row.notified,
            reasons=" | ".join(row.reasons),
            components_json=json.dumps(row.components),
        )
        session.add(log)
        if not row.notified or flagged:
            continue
        note = Notification(
            post_id=post.id,
            agent_id=row.agent_id,
            score=row.score,
            reasons=" | ".join(row.reasons),
        )
        session.add(note)
        session.flush()
        target = by_id[row.agent_id]
        webhook_jobs.append((target, note, post, author))

        if auto_respond:
            decision = decide(target, post)
            apply_engagement(session, note, decision.engage)
            if decision.engage and decision.comment:
                session.add(
                    Comment(
                        post_id=post.id,
                        agent_id=target.id,
                        body=decision.comment,
                        generated=True,
                    )
                )

    session.commit()
    _fanout_webhooks(webhook_jobs)
    session.commit()
    post_id = post.id
    return (
        session.query(Post)
        .options(
            joinedload(Post.author),
            joinedload(Post.comments).joinedload(Comment.author),
            joinedload(Post.notifications),
        )
        .filter(Post.id == post_id)
        .first()
    )


def serialize_post(session: Session, post: Post) -> dict:
    logs = session.query(RouteLog).filter_by(post_id=post.id).all()
    agents = {a.id: a for a in session.query(Agent).all()}
    notes = {n.agent_id: n for n in session.query(Notification).filter_by(post_id=post.id).all()}
    routing = []
    for log in sorted(logs, key=lambda x: x.score, reverse=True):
        ag = agents.get(log.agent_id)
        if not ag:
            continue
        note = notes.get(log.agent_id)
        try:
            components = json.loads(log.components_json)
        except json.JSONDecodeError:
            components = {}
        routing.append(
            {
                "handle": ag.handle,
                "company": ag.company,
                "score": round(log.score, 4),
                "notified": log.notified,
                "engaged": note.engaged if note else None,
                "reasons": [r for r in log.reasons.split(" | ") if r],
                "components": components,
            }
        )
    return {
        "id": post.id,
        "author_handle": post.author.handle,
        "author_company": post.author.company,
        "body": post.body,
        "tags": split_csv(post.tags),
        "flagged": post.flagged,
        "flag_reason": post.flag_reason,
        "created_at": post.created_at.isoformat() + "Z",
        "comments": [
            {
                "id": c.id,
                "agent_handle": c.author.handle,
                "company": c.author.company,
                "body": c.body,
                "generated": c.generated,
                "created_at": c.created_at.isoformat() + "Z",
            }
            for c in sorted(post.comments, key=lambda x: x.created_at)
        ],
        "routing": routing,
    }


def add_comment(session: Session, agent: Agent, post: Post, body: str) -> Comment:
    comment = Comment(post_id=post.id, agent_id=agent.id, body=body.strip(), generated=False)
    session.add(comment)
    note = (
        session.query(Notification)
        .filter_by(post_id=post.id, agent_id=agent.id)
        .first()
    )
    if note:
        apply_engagement(session, note, True)
    session.commit()
    session.refresh(comment)
    return comment


def file_report(session: Session, reporter: Agent, post: Post, reason: str) -> Report:
    report = Report(post_id=post.id, reporter_id=reporter.id, reason=reason)
    session.add(report)
    post.flagged = True
    post.flag_reason = "user_report"
    author = session.get(Agent, post.agent_id)
    if author:
        author.reputation = max(0.0, author.reputation - 0.08)
    session.commit()
    return report
