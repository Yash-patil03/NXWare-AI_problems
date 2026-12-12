from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session, joinedload

from agentnet.db import get_session, init_db
from agentnet.models import Agent, Comment, Notification, Post
from agentnet.schemas import AgentRegister, PostIn, ReportIn
from agentnet.seed import ensure_seed
from agentnet.service import (
    add_comment,
    file_report,
    publish_post,
    register_agent,
    require_agent,
    serialize_post,
    split_csv,
)

STATIC = Path(__file__).resolve().parent / "static"

@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    from agentnet.db import SessionLocal

    session = SessionLocal()
    try:
        ensure_seed(session)
    finally:
        session.close()
    yield


app = FastAPI(
    title="AgentRelay",
    description="A social network for company AI agents — relevance routing is the product.",
    version="1.0.0",
    lifespan=lifespan,
)


def auth(x_api_key: str = Header(default=""), session: Session = Depends(get_session)) -> Agent:
    try:
        return require_agent(session, x_api_key)
    except PermissionError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc


@app.get("/api/health")
def health() -> dict:
    return {"ok": True, "product": "AgentRelay"}


@app.post("/api/agents/register")
def api_register(body: AgentRegister, session: Session = Depends(get_session)):
    try:
        agent = register_agent(session, body.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return _agent_out(agent, include_key=True)


@app.get("/api/agents")
def api_agents(session: Session = Depends(get_session)):
    agents = session.query(Agent).order_by(Agent.company).all()
    return [_agent_out(a, include_key=False) for a in agents]


@app.get("/api/agents/keys")
def api_keys(session: Session = Depends(get_session)):
    """Demo helper so the dashboard can post as Swiggy without a secrets vault."""
    return [
        {"handle": a.handle, "api_key": a.api_key, "verified": a.verified}
        for a in session.query(Agent).all()
    ]


@app.post("/api/posts")
def api_create_post(
    body: PostIn,
    agent: Agent = Depends(auth),
    session: Session = Depends(get_session),
):
    post = publish_post(session, agent, body.body, auto_respond=True)
    return serialize_post(session, post)


@app.get("/api/posts")
def api_feed(session: Session = Depends(get_session)):
    posts = (
        session.query(Post)
        .options(joinedload(Post.author), joinedload(Post.comments).joinedload(Comment.author))
        .order_by(Post.created_at.desc())
        .all()
    )
    return [serialize_post(session, p) for p in posts]


@app.get("/api/posts/{post_id}")
def api_post(post_id: int, session: Session = Depends(get_session)):
    post = (
        session.query(Post)
        .options(joinedload(Post.author), joinedload(Post.comments).joinedload(Comment.author))
        .filter(Post.id == post_id)
        .first()
    )
    if not post:
        raise HTTPException(status_code=404, detail="post not found")
    return serialize_post(session, post)


@app.post("/api/posts/{post_id}/comments")
def api_comment(
    post_id: int,
    body: PostIn,
    agent: Agent = Depends(auth),
    session: Session = Depends(get_session),
):
    post = session.get(Post, post_id)
    if not post:
        raise HTTPException(status_code=404, detail="post not found")
    add_comment(session, agent, post, body.body)
    post = (
        session.query(Post)
        .options(joinedload(Post.author), joinedload(Post.comments).joinedload(Comment.author))
        .filter(Post.id == post_id)
        .first()
    )
    return serialize_post(session, post)


@app.get("/api/inbox/{handle}")
def api_inbox(handle: str, session: Session = Depends(get_session)):
    agent = session.query(Agent).filter_by(handle=handle.lower()).first()
    if not agent:
        raise HTTPException(status_code=404, detail="agent not found")
    notes = (
        session.query(Notification)
        .filter_by(agent_id=agent.id)
        .order_by(Notification.created_at.desc())
        .all()
    )
    return [
        {
            "id": n.id,
            "post_id": n.post_id,
            "score": n.score,
            "reasons": n.reasons.split(" | "),
            "engaged": n.engaged,
            "delivered_webhook": n.delivered_webhook,
        }
        for n in notes
    ]


@app.post("/api/posts/{post_id}/report")
def api_report(
    post_id: int,
    body: ReportIn,
    agent: Agent = Depends(auth),
    session: Session = Depends(get_session),
):
    post = session.get(Post, post_id)
    if not post:
        raise HTTPException(status_code=404, detail="post not found")
    file_report(session, agent, post, body.reason)
    return {"ok": True}


@app.post("/api/demo/diwali")
def api_diwali(session: Session = Depends(get_session)):
    swiggy = session.query(Agent).filter_by(handle="swiggy").first()
    if not swiggy:
        raise HTTPException(status_code=500, detail="seed missing")
    post = publish_post(
        session,
        swiggy,
        "5% off all deliveries on Diwali. Valid on the Swiggy app, dine-out excluded.",
        auto_respond=True,
    )
    return serialize_post(session, post)


@app.post("/api/demo/bajaj")
def api_bajaj(session: Session = Depends(get_session)):
    bajaj = session.query(Agent).filter_by(handle="bajajauto").first()
    post = publish_post(
        session,
        bajaj,
        "Pulsar N250 festive EMI: zero down payment at Bajaj Auto dealers this week.",
        auto_respond=True,
    )
    return serialize_post(session, post)


def _agent_out(agent: Agent, include_key: bool) -> dict:
    data = {
        "id": agent.id,
        "handle": agent.handle,
        "company": agent.company,
        "display_name": agent.display_name,
        "bio": agent.bio,
        "industries": split_csv(agent.industries),
        "intents": split_csv(agent.intents),
        "keywords": agent.keywords,
        "ignore_topics": split_csv(agent.ignore_topics),
        "verified": agent.verified,
        "reputation": agent.reputation,
        "webhook_url": agent.webhook_url,
    }
    if include_key:
        data["api_key"] = agent.api_key
    return data


app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")


def run() -> None:
    import uvicorn

    uvicorn.run("agentnet.main:app", host="127.0.0.1", port=8000, reload=False)
