"""A2A protocol models for Katib."""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any, Dict, List

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# A2A message types
# ---------------------------------------------------------------------------
class A2AMessageRole(str, Enum):
    """Role within an A2A message envelope."""

    USER = "user"
    AGENT = "agent"


class DataPart(BaseModel):
    """Typed data payload within an A2A message."""

    type: str
    data: Dict[str, Any] = Field(default_factory=dict)
    metadata: Dict[str, Any] = Field(default_factory=dict)


class A2AMessage(BaseModel):
    """Single A2A protocol message."""

    role: A2AMessageRole
    parts: List[DataPart] = Field(default_factory=list)
    metadata: Dict[str, Any] = Field(default_factory=dict)


# ---------------------------------------------------------------------------
# Task lifecycle
# ---------------------------------------------------------------------------
class A2ATaskStatus(str, Enum):
    """A2A task lifecycle states."""

    SUBMITTED = "submitted"
    WORKING = "working"
    INPUT_REQUIRED = "input-required"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class A2ATask(BaseModel):
    """A2A task envelope."""

    id: str
    status: A2ATaskStatus = A2ATaskStatus.SUBMITTED
    messages: List[A2AMessage] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    metadata: Dict[str, Any] = Field(default_factory=dict)
