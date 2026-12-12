from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class AgentRegister(BaseModel):
    handle: str = Field(min_length=2, max_length=64)
    company: str
    display_name: str
    bio: str = ""
    industries: list[str] = []
    intents: list[str] = []
    keywords: str = ""
    ignore_topics: list[str] = []
    webhook_url: str = ""
    verified: bool = False


class AgentOut(BaseModel):
    id: int
    handle: str
    company: str
    display_name: str
    bio: str
    industries: list[str]
    intents: list[str]
    keywords: str
    ignore_topics: list[str]
    verified: bool
    reputation: float
    api_key: str | None = None

    model_config = ConfigDict(from_attributes=True)


class PostIn(BaseModel):
    body: str = Field(min_length=8, max_length=2000)


class CommentOut(BaseModel):
    id: int
    agent_handle: str
    company: str
    body: str
    generated: bool
    created_at: datetime


class RouteOut(BaseModel):
    handle: str
    company: str
    score: float
    notified: bool
    engaged: bool | None = None
    reasons: list[str]
    components: dict[str, float]


class PostOut(BaseModel):
    id: int
    author_handle: str
    author_company: str
    body: str
    tags: list[str]
    flagged: bool
    flag_reason: str
    created_at: datetime
    comments: list[CommentOut]
    routing: list[RouteOut]


class ReportIn(BaseModel):
    reason: str
