"""Shared specialist provenance contract.

Defines ``ProvenanceRecord``, ``ProvenanceSource``, ``ProvenanceExecution``,
``ProvenanceEnvelope``, and ``GapEntry`` with camelCase serialization,
optional display-safe ``sourceItems``, and closed enums for source-call
type and result status.
"""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------
class SourceCallType(str, Enum):
    """Type of external source call."""

    API = "api"
    DATABASE = "database"
    MCP = "mcp"
    WEB_SEARCH = "webSearch"
    FILE = "file"


class ResultStatus(str, Enum):
    """Outcome status of a source call."""

    SUCCESS = "success"
    PARTIAL = "partial"
    EMPTY = "empty"
    ERROR = "error"
    TIMEOUT = "timeout"


# ---------------------------------------------------------------------------
# Models (camelCase serialized)
# ---------------------------------------------------------------------------
class ProvenanceSource(BaseModel):
    """Single external data source invoked during execution."""

    source_name: str = Field(alias="sourceName")
    call_type: SourceCallType = Field(alias="callType")
    result_status: ResultStatus = Field(alias="resultStatus")
    record_count: Optional[int] = Field(default=None, alias="recordCount")
    source_items: Optional[List[Dict[str, Any]]] = Field(
        default=None, alias="sourceItems"
    )

    class Config:
        populate_by_name = True


class ProvenanceExecution(BaseModel):
    """Execution context for a provenance record."""

    service_name: str = Field(alias="serviceName")
    elapsed_ms: Optional[float] = Field(default=None, alias="elapsedMs")
    timestamp: datetime = Field(default_factory=datetime.utcnow)

    class Config:
        populate_by_name = True


class GapEntry(BaseModel):
    """A declared gap in the provenance chain."""

    reason: str
    source_name: Optional[str] = Field(default=None, alias="sourceName")

    class Config:
        populate_by_name = True


class ProvenanceRecord(BaseModel):
    """Complete provenance record for a specialist response."""

    sources: List[ProvenanceSource] = Field(default_factory=list)
    execution: Optional[ProvenanceExecution] = None
    gaps: List[GapEntry] = Field(default_factory=list)


class ProvenanceEnvelope(BaseModel):
    """Top-level envelope wrapping provenance for a response."""

    provenance: ProvenanceRecord = Field(default_factory=ProvenanceRecord)
    metadata: Dict[str, Any] = Field(default_factory=dict)
