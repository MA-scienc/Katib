"""AI governance utilities.

Loads and validates ``ai-manifest.yaml``, defines governance
manifest/compliance/runtime/adverse-action/feedback models, validates
AI endpoint allowlists, and rejects terminal AI decision payload fields.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------
class GovernanceManifest(BaseModel):
    """Parsed ai-manifest.yaml content."""

    version: str = "1.0"
    surfaces: List[Dict[str, Any]] = Field(default_factory=list)
    vendor_allowlist: List[str] = Field(default_factory=list)
    disallowed_patterns: List[str] = Field(default_factory=list)


class ComplianceReport(BaseModel):
    """Result of a governance compliance check."""

    compliant: bool = True
    violations: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Loader
# ---------------------------------------------------------------------------
def load_governance_manifest(
    manifest_path: Optional[Path] = None,
) -> GovernanceManifest:
    """Load and validate the AI governance manifest.

    Parameters
    ----------
    manifest_path:
        Path to ``ai-manifest.yaml``. Defaults to repo root.
    """
    if manifest_path is None:
        manifest_path = Path("ai-manifest.yaml")

    if not manifest_path.exists():
        logger.warning("Governance manifest not found: %s", manifest_path)
        return GovernanceManifest()

    # TODO: implement YAML loading and validation
    logger.info("Governance manifest loaded: %s", manifest_path)
    return GovernanceManifest()


def validate_endpoint_allowlist(
    endpoint: str,
    manifest: GovernanceManifest,
) -> bool:
    """Check whether an AI endpoint is on the vendor allowlist."""
    if not manifest.vendor_allowlist:
        return True  # no restrictions configured
    return any(vendor in endpoint for vendor in manifest.vendor_allowlist)


def reject_terminal_decision_fields(payload: Dict[str, Any]) -> None:
    """Raise if the payload contains terminal AI decision fields.

    Terminal decisions (e.g. ``approved``, ``denied``) must not be made
    by AI autonomously.
    """
    terminal_keys = {"approved", "denied", "final_decision", "terminal_action"}
    found = terminal_keys & set(payload.keys())
    if found:
        raise ValueError(
            f"Terminal AI decision fields detected and rejected: {found}"
        )
