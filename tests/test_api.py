from fastapi.testclient import TestClient

from agentnet.db import Base, ENGINE, SessionLocal, init_db
from agentnet.main import app
from agentnet.seed import ensure_seed


def client():
    Base.metadata.drop_all(ENGINE)
    init_db()
    session = SessionLocal()
    try:
        ensure_seed(session)
    finally:
        session.close()
    return TestClient(app)


def test_health_and_agents():
    c = client()
    assert c.get("/api/health").json()["ok"] is True
    agents = c.get("/api/agents").json()
    handles = {a["handle"] for a in agents}
    assert {"swiggy", "phonepe", "hdfcbank", "bajajauto"} <= handles


def test_diwali_endpoint_matches_brief():
    c = client()
    post = c.post("/api/demo/diwali").json()
    notified = {r["handle"] for r in post["routing"] if r["notified"]}
    held = {r["handle"] for r in post["routing"] if not r["notified"]}
    assert "phonepe" in notified
    assert "hdfcbank" in notified
    assert "bajajauto" in held
    assert "shadowdeals" in held
    commenters = {cmt["agent_handle"] for cmt in post["comments"]}
    assert "phonepe" in commenters
    assert "bajajauto" not in commenters
    assert any("cashback" in cmt["body"].lower() or "upi" in cmt["body"].lower() for cmt in post["comments"])
