"""Katib prompt utilities – facade over versioned prompt assets."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Dict, Optional

from common.prompt_assets import load_prompt_manifest, render_prompt

logger = logging.getLogger(__name__)

# Resolve the prompts directory relative to the service package.
_PROMPTS_DIR = Path(__file__).resolve().parent.parent / "prompts"


def get_prompt(
    prompt_id: str,
    *,
    variables: Optional[Dict[str, Any]] = None,
) -> str:
    """Load and render a versioned prompt asset by its stable ID.

    Parameters
    ----------
    prompt_id:
        Stable identifier declared in ``prompts/manifest.json``.
    variables:
        Template variables to substitute (``{{key}}`` placeholders).

    Returns
    -------
    str
        Rendered prompt text.
    """
    manifest = load_prompt_manifest(_PROMPTS_DIR / "manifest.json")
    return render_prompt(manifest, prompt_id, variables=variables or {})
