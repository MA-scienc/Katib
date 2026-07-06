from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from katib.core.gemini_client import (
    SPANS_RESPONSE_SCHEMA,
    SpansEnvelope,
    TranscriptionError,
    transcribe_to_spans,
)


class FakeFiles:
    def __init__(self) -> None:
        self.deleted: list[str] = []

    async def upload(self, **_: object):
        return SimpleNamespace(name="files/test", state="ACTIVE")

    async def get(self, **_: object):
        raise AssertionError("ACTIVE files should not be polled")

    async def delete(self, *, name: str):
        self.deleted.append(name)


class FakeModels:
    def __init__(self, response: object):
        self.response = response
        self.request: dict[str, object] | None = None

    async def generate_content(self, **kwargs: object):
        self.request = kwargs
        if isinstance(self.response, Exception):
            raise self.response
        return self.response


class FakeGemini:
    def __init__(self, response: object):
        self.files = FakeFiles()
        self.aio = SimpleNamespace(files=self.files, models=FakeModels(response))


async def test_transcribe_to_spans_validates_and_deletes_remote_file(tmp_path: Path) -> None:
    audio = tmp_path / "lesson.mp3"
    audio.write_bytes(b"audio")
    gemini = FakeGemini(
        SimpleNamespace(
            parsed=SpansEnvelope.model_validate(
                {
                    "spans": [
                        {
                            "type": "ayah_quote",
                            "text": "wala takoonoo",
                            "spoken_ayah_number": None,
                        }
                    ]
                }
            )
        )
    )
    spans = await transcribe_to_spans(str(audio), gemini, "prompt")
    assert spans[0].text == "wala takoonoo"
    assert gemini.files.deleted == ["files/test"]
    assert gemini.aio.models.request is not None
    config = gemini.aio.models.request["config"]
    assert config.response_schema == SPANS_RESPONSE_SCHEMA
    assert "additionalProperties" not in str(config.response_schema)


async def test_transcribe_to_spans_wraps_malformed_output_and_still_deletes(
    tmp_path: Path,
) -> None:
    audio = tmp_path / "lesson.mp3"
    audio.write_bytes(b"audio")
    gemini = FakeGemini(SimpleNamespace(parsed={"spans": [{"bad": "shape"}]}))
    with pytest.raises(TranscriptionError):
        await transcribe_to_spans(str(audio), gemini, "prompt")
    assert gemini.files.deleted == ["files/test"]
