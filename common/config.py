"""Base service configuration – Pydantic settings inherited by each agent."""

from __future__ import annotations

import os
from pathlib import Path
from typing import List, Optional

from pydantic_settings import BaseSettings

def read_secret_file(secret_name: str) -> Optional[str]:
    """Read a secret from the CSI mount or the LocalDev fallback."""
    if not secret_name:
        return None

    # 1. Production CSI mount
    prod_path = Path(f"/mnt/secrets/{secret_name}")
    if prod_path.exists():
        return prod_path.read_text(encoding="utf-8").strip()

    # 2. LocalDev simulation
    # Walk up from this file (common/config.py) to find the repo root
    current_dir = Path(__file__).resolve().parent
    repo_root = current_dir.parent
    local_path = repo_root / "LocalDev" / "secrets" / secret_name
    
    if local_path.exists():
        return local_path.read_text(encoding="utf-8").strip()

    return None


class ServiceSettings(BaseSettings):
    """Shared base settings for all agent services.

    Each agent subclasses this and adds its own ``env_prefix`` and
    service-specific fields.
    """

    service_name: str = "unknown"
    service_port: int = 8000
    debug: bool = False
    log_level: str = "INFO"
    cors_origins: List[str] = ["*"]

    # Azure / cloud settings
    azure_tenant_id: Optional[str] = None
    azure_client_id: Optional[str] = None
    app_insights_connection_string: Optional[str] = None

    class Config:
        env_file = ".env"
        extra = "ignore"
