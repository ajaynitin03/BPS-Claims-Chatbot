"""Request schemas (validated at the API boundary)."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ChatCreate(Strict):
    pass


class ChatUpdate(Strict):
    title: str | None = Field(None, min_length=1, max_length=120)
    pinned: bool | None = None


class ChatSend(Strict):
    content: str = Field("", max_length=8000)
    attachment_ids: list[int] = Field(default_factory=list, max_length=4)
    edit_message_id: int | None = None


class ChatFeedback(Strict):
    feedback: Literal["up", "down"] | None = None
    reason: Literal["wrong", "unclear", "incomplete", "not_kc", "kc_issue", "other"] | None = None  # why a reply was rated down
    note: str | None = Field(None, max_length=300)
