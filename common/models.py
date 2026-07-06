"""Shared Pydantic models for request/response hand-offs between services."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class RequestMetadata(BaseModel):
    """Metadata attached to every inter-service request."""

    correlation_id: Optional[str] = None
    conversation_id: Optional[str] = None
    source_service: Optional[str] = None
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    extra: Dict[str, Any] = Field(default_factory=dict)


class InteractionRequest(BaseModel):
    """Canonical request envelope sent between orchestrator and specialists."""

    message: str
    metadata: RequestMetadata = Field(default_factory=RequestMetadata)
    context: Dict[str, Any] = Field(default_factory=dict)
    parameters: Dict[str, Any] = Field(default_factory=dict)


class InteractionChunk(BaseModel):
    """Streaming chunk emitted during a specialist interaction."""

    content: str = ""
    chunk_type: str = "text"
    is_final: bool = False
    metadata: Dict[str, Any] = Field(default_factory=dict)
