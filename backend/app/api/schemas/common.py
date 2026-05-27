"""Shared schemas used across the API surface."""
from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel, Field


class ErrorDetail(BaseModel):
    code: str
    message: str
    details: Optional[dict[str, Any]] = None


class ErrorResponse(BaseModel):
    """Wire shape of every error response."""

    error: ErrorDetail = Field(..., description="Structured error envelope")
