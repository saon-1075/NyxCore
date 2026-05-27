"""Pydantic schemas for the /chat endpoints."""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class ChatMessage(BaseModel):
    role: str = Field(..., pattern="^(user|assistant)$")
    content: str


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=4000)
    history: list[ChatMessage] = Field(default_factory=list)


class PendingAction(BaseModel):
    action: str
    params: dict[str, Any] = Field(default_factory=dict)
    confirmation_summary: str


class ChatResponse(BaseModel):
    reply: str
    action_taken: str | None = None
    result_data: Any = None
    requires_confirmation: bool = False
    pending_action: PendingAction | None = None


class ConfirmRequest(BaseModel):
    pending_action: PendingAction
