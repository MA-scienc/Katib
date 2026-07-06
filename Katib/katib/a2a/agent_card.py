"""A2A agent card definition for Katib."""

from __future__ import annotations

from typing import Any, Dict


def build_agent_card() -> Dict[str, Any]:
    """Return the A2A agent card for Katib.

    The card is served at ``/.well-known/agent.json`` and describes
    the agent's capabilities to other A2A participants.
    """
    return {
        "name": "Katib",
        "description": "Primary orchestrator agent for the Katib platform.",
        "version": "0.1.0",
        "protocol": "a2a",
        "capabilities": [],
        "skills": [],
        "endpoints": {
            "message_send": "/v1/message:send",
            "message_stream": "/v1/message:stream",
        },
    }
