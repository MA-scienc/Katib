"""A2A mappers – translate between A2A protocol and internal models."""

from __future__ import annotations

from katib.a2a.models import A2AMessage, A2AMessageRole, DataPart
from katib.core.models import AnalyseRequest, AnalyseResponse


def a2a_message_to_analyse_request(message: A2AMessage) -> AnalyseRequest:
    """Convert an inbound A2A message to an internal AnalyseRequest."""
    text_parts = [
        p.data.get("text", "") for p in message.parts if p.type == "text"
    ]
    return AnalyseRequest(
        message=" ".join(text_parts),
        metadata=message.metadata,
    )


def analyse_response_to_a2a_message(response: AnalyseResponse) -> A2AMessage:
    """Convert an internal AnalyseResponse to an outbound A2A message."""
    return A2AMessage(
        role=A2AMessageRole.AGENT,
        parts=[
            DataPart(type="text", data={"text": response.response}),
        ],
        metadata=response.metadata,
    )
