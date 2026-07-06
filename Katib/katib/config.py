"""Katib service configuration – Pydantic settings."""

from __future__ import annotations

from pathlib import Path
from typing import List

from common.config import ServiceSettings
from pydantic import AliasChoices, Field, field_validator
from pydantic_settings import SettingsConfigDict

_REPO_ROOT = Path(__file__).resolve().parents[2]


class KatibSettings(ServiceSettings):
    """Katib-specific settings layered on top of the shared base."""

    model_config = SettingsConfigDict(
        env_prefix="KATIB_",
        env_file=(
            str(_REPO_ROOT / "LocalDev" / "local-dev.env"),
            ".env",
        ),
        extra="ignore",
    )

    service_name: str = "katib"
    service_port: int = 8000
    debug: bool = False
    cors_origins: List[str] = ["*"]

    # Gemini configuration
    gemini_api_key_name: str = "gemini-api-key"

    # Notes pipeline configuration. Defaults deliberately keep the feature gated.
    notes_enabled: bool = False
    notes_allow_uncalibrated: bool = False
    qdrant_endpoint_url: str | None = Field(
        default=None,
        validation_alias=AliasChoices(
            "KATIB_QDRANT_ENDPOINT_URL",
            "QDRANT_ENDPOINT_URL",
        ),
    )
    qdrant_api_key_name: str | None = Field(
        default="qdrant_api_key",
        validation_alias=AliasChoices(
            "KATIB_QDRANT_API_KEY_NAME",
            "QDRANT_API_KEY_NAME",
        ),
    )
    qdrant_collection: str = "quran_hybrid"
    anchor_sparse_accept: float = 0.0
    anchor_sparse_margin: float = 0.0
    anchor_hybrid_accept: float = 0.0
    anchor_hybrid_margin: float = 0.0
    anchor_use_dense_fallback: bool = False

    @field_validator("qdrant_endpoint_url", mode="before")
    @classmethod
    def clean_qdrant_url(cls, value: object) -> object:
        if not isinstance(value, str):
            return value
        return value.strip().strip('"').strip("'").strip()

settings = KatibSettings()
