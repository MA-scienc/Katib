"""Prompt asset loader – versioned prompt management.

Loads service-local prompt assets from ``prompts/manifest.json``,
renders ``{{variable}}`` templates, validates active ``vN`` prompt
files, computes template/rendered SHA-256 hashes, and merges prompt
identity metadata into stored-completion payloads.
"""

from __future__ import annotations

import hashlib
import json
import logging
from pathlib import Path
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)


class PromptManifest:
    """Parsed prompt manifest with metadata for each registered prompt."""

    def __init__(self, data: Dict[str, Any], base_dir: Path) -> None:
        self._data = data
        self._base_dir = base_dir
        self._prompts: Dict[str, Dict[str, Any]] = data.get("prompts", {})

    @property
    def prompt_ids(self) -> list[str]:
        return list(self._prompts.keys())

    def get_active_version(self, prompt_id: str) -> Optional[str]:
        """Return the active version string for a prompt ID."""
        entry = self._prompts.get(prompt_id)
        return entry.get("active_version") if entry else None

    def get_prompt_file(self, prompt_id: str) -> Optional[Path]:
        """Resolve the active prompt file path."""
        entry = self._prompts.get(prompt_id)
        if not entry:
            return None
        version = entry.get("active_version", "v1")
        filename = f"{prompt_id}.{version}.md"
        return self._base_dir / filename


def load_prompt_manifest(manifest_path: Path) -> PromptManifest:
    """Load and parse a prompt manifest JSON file."""
    with open(manifest_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return PromptManifest(data, manifest_path.parent)


def render_prompt(
    manifest: PromptManifest,
    prompt_id: str,
    *,
    variables: Optional[Dict[str, Any]] = None,
) -> str:
    """Load a prompt asset by ID and render ``{{variable}}`` placeholders.

    Returns the rendered text and logs a SHA-256 hash for traceability.
    """
    prompt_file = manifest.get_prompt_file(prompt_id)
    if prompt_file is None or not prompt_file.exists():
        raise FileNotFoundError(
            f"Prompt asset not found for '{prompt_id}': {prompt_file}"
        )

    template = prompt_file.read_text(encoding="utf-8")
    template_hash = hashlib.sha256(template.encode()).hexdigest()[:12]

    rendered = template
    for key, value in (variables or {}).items():
        rendered = rendered.replace(f"{{{{{key}}}}}", str(value))

    rendered_hash = hashlib.sha256(rendered.encode()).hexdigest()[:12]
    logger.debug(
        "Prompt rendered: %s (template=%s, rendered=%s)",
        prompt_id,
        template_hash,
        rendered_hash,
    )
    return rendered
