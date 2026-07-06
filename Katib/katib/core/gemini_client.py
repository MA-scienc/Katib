import asyncio
import json
import logging
from pathlib import Path
from typing import AsyncGenerator

from common.config import read_secret_file
from google import genai
from google.genai import types
from pydantic import BaseModel

from katib.anchoring.config import MAX_AYAH_GLOBAL
from katib.anchoring.models import Span, parse_spans
from katib.config import settings

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

# Setup file logging to Katib/storage/gemini.log
storage_dir = Path(__file__).resolve().parent.parent.parent / "storage"
storage_dir.mkdir(parents=True, exist_ok=True)
file_handler = logging.FileHandler(storage_dir / "gemini.log")
file_handler.setFormatter(logging.Formatter('%(asctime)s - %(levelname)s - %(message)s'))
logger.addHandler(file_handler)

# Initialize client globally
_api_key = read_secret_file(settings.gemini_api_key_name)
if not _api_key:
    logger.warning("Gemini API key not found. Client will not be initialized.")
    client = None
else:
    client = genai.Client(api_key=_api_key)


class TranscriptionError(RuntimeError):
    """A typed failure from the structured transcription path."""


class SpansEnvelope(BaseModel):
    spans: list[Span]


SPANS_RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "spans": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "type": {
                        "type": "string",
                        "enum": ["ayah_quote", "commentary"],
                    },
                    "text": {"type": "string"},
                    "spoken_ayah_number": {
                        "type": "integer",
                        "minimum": 1,
                        "maximum": MAX_AYAH_GLOBAL,
                        "nullable": True,
                    },
                },
                "required": ["type", "text", "spoken_ayah_number"],
            },
        }
    },
    "required": ["spans"],
}


def _mime_type(path: Path) -> str:
    import mimetypes

    mime_type, _ = mimetypes.guess_type(path.name)
    if path.suffix.lower() == ".mpeg":
        return "audio/mpeg"
    return mime_type or "audio/mpeg"


def _recover_truncated_spans(text: str) -> list[dict]:
    import json
    last_brace = text.rfind('}')
    if last_brace == -1:
        return []
    
    truncated = text[:last_brace + 1]
    
    try:
        parsed = json.loads(truncated + "]}")
        return parsed.get("spans", [])
    except json.JSONDecodeError:
        pass
    
    cleaned = truncated
    while len(cleaned) > 15:
        try:
            parsed = json.loads(cleaned + "]}")
            return parsed.get("spans", [])
        except json.JSONDecodeError:
            idx = cleaned.rfind('}')
            if idx == -1:
                break
            cleaned = cleaned[:idx]
    return []


async def transcribe_to_spans(
    file_path: str,
    gemini: object,
    prompt: str,
    *,
    model: str = "gemini-3.5-flash",
) -> list[Span]:
    """Upload audio, request structured spans, validate, and delete the remote file."""

    path = Path(file_path)
    if not path.exists():
        raise TranscriptionError(f"audio file not found: {path}")

    uploaded_file = None
    try:
        uploaded_file = await gemini.aio.files.upload(
            file=str(path),
            config=types.UploadFileConfig(
                display_name=path.name,
                mime_type=_mime_type(path),
            ),
        )
        while uploaded_file.state == types.FileState.PROCESSING:
            await asyncio.sleep(2)
            uploaded_file = await gemini.aio.files.get(name=uploaded_file.name)
        if uploaded_file.state == types.FileState.FAILED:
            raise TranscriptionError("Gemini could not process the uploaded audio")

        all_spans = []
        current_prompt = prompt
        
        while True:
            response = await gemini.aio.models.generate_content(
                model=model,
                contents=[uploaded_file, current_prompt],
                config=types.GenerateContentConfig(
                    temperature=0.0,
                    response_mime_type="application/json",
                    response_schema=SPANS_RESPONSE_SCHEMA,
                ),
            )
            
            chunk_spans = []
            parsed = getattr(response, "parsed", None)
            
            try:
                if isinstance(parsed, SpansEnvelope):
                    chunk_spans = parse_spans(parsed.spans)
                elif parsed is not None:
                    chunk_spans = parse_spans(SpansEnvelope.model_validate(parsed).spans)
                elif response.text:
                    try:
                        chunk_spans = parse_spans(SpansEnvelope.model_validate_json(response.text).spans)
                    except Exception:
                        recovered = _recover_truncated_spans(response.text)
                        if recovered:
                            chunk_spans = parse_spans(recovered)
                        else:
                            raise
            except Exception as e:
                raise TranscriptionError(f"structured transcription failed: {e}") from e

            if not chunk_spans:
                if not all_spans:
                    raise TranscriptionError("Gemini returned an empty spans response")
                break
                
            all_spans.extend(chunk_spans)
            
            finish_reason = None
            if hasattr(response, "candidates") and response.candidates:
                candidate = response.candidates[0]
                if hasattr(candidate, "finish_reason") and candidate.finish_reason:
                    finish_reason = getattr(candidate.finish_reason, "name", str(candidate.finish_reason))
                
            if finish_reason == "MAX_TOKENS":
                last_text = all_spans[-1].text
                current_prompt = (
                    f"{prompt}\n\n"
                    f"IMPORTANT CONTINUATION: You previously transcribed up to this text: \"{last_text[-150:]}\".\n"
                    f"Please CONTINUE transcribing the audio starting IMMEDIATELY AFTER that text. "
                    f"Do NOT repeat the text you already transcribed. "
                    f"Only return the remaining audio as a JSON array of spans."
                )
                logger.info("Hit MAX_TOKENS, continuing transcription...")
            else:
                break
                
        return all_spans
    except TranscriptionError:
        raise
    except Exception as exc:
        raise TranscriptionError(f"structured transcription failed: {exc}") from exc
    finally:
        if uploaded_file is not None and getattr(uploaded_file, "name", None):
            try:
                await gemini.aio.files.delete(name=uploaded_file.name)
            except Exception:
                logger.exception("Failed to delete remote Gemini file %s", uploaded_file.name)


async def upload_and_transcribe_audio(file_path: str, prompt: str) -> AsyncGenerator[str, None]:
    """Uploads an audio file and streams the transcription back."""
    if not client:
        yield "Error: Gemini API key is missing or invalid.\n"
        return

    path = Path(file_path)
    if not path.exists():
        yield f"Error: File {file_path} not found.\n"
        return

    try:
        # 1. Upload the file
        yield json.dumps({"type": "status", "text": "Uploading audio file to Gemini..."})

        import mimetypes
        mime_type, _ = mimetypes.guess_type(path.name)

        # If it's an .mpeg file, explicitly force audio/mpeg
        if path.suffix.lower() == '.mpeg':
            mime_type = 'audio/mpeg'
        elif not mime_type:
            mime_type = 'audio/mp3'

        # Using asyncio.to_thread for synchronous file upload
        uploaded_file = await asyncio.to_thread(
            client.files.upload,
            file=str(path),
            config={'display_name': path.name, 'mime_type': mime_type}
        )
        yield json.dumps(
            {
                "type": "status",
                "text": f"File uploaded successfully. URI: {uploaded_file.uri}",
            }
        )

        # 2. Wait for processing (ACTIVE state)
        yield json.dumps(
            {
                "type": "status",
                "text": (
                    "Waiting for audio processing to complete "
                    "(this may take a few minutes for large files)..."
                ),
            }
        )
        while uploaded_file.state.name == "PROCESSING":
            yield json.dumps({"type": "status", "text": "Still processing..."})
            await asyncio.sleep(10)
            uploaded_file = await asyncio.to_thread(client.files.get, name=uploaded_file.name)

        if uploaded_file.state.name == "FAILED":
            error_details = getattr(uploaded_file, "error", "No error details available")
            logger.error(f"File {uploaded_file.uri} processing failed. Details: {error_details}")
            yield json.dumps(
                {
                    "type": "status",
                    "text": (
                        "Error: File processing failed on Gemini's side. "
                        "See Katib/storage/gemini.log for details."
                    ),
                }
            )
            return

        yield json.dumps(
            {
                "type": "status",
                "text": "File processing complete! Starting transcription...",
            }
        )

        # 3. Generate Content (Streaming)
        # Using Gemini 3.5 Flash as requested by user
        # Low temperature reduces hallucination; permissive safety filters avoid malformed blocks.
        response_stream = await client.aio.models.generate_content_stream(
            model="gemini-3.5-flash",
            contents=[uploaded_file, prompt],
            config=types.GenerateContentConfig(
                temperature=0.1,
                safety_settings=[
                    types.SafetySetting(
                        category=types.HarmCategory.HARM_CATEGORY_HATE_SPEECH,
                        threshold=types.HarmBlockThreshold.BLOCK_NONE,
                    ),
                    types.SafetySetting(
                        category=types.HarmCategory.HARM_CATEGORY_HARASSMENT,
                        threshold=types.HarmBlockThreshold.BLOCK_NONE,
                    ),
                    types.SafetySetting(
                        category=types.HarmCategory.HARM_CATEGORY_SEXUALLY_EXPLICIT,
                        threshold=types.HarmBlockThreshold.BLOCK_NONE,
                    ),
                    types.SafetySetting(
                        category=types.HarmCategory.HARM_CATEGORY_DANGEROUS_CONTENT,
                        threshold=types.HarmBlockThreshold.BLOCK_NONE,
                    ),
                ]
            )
        )

        async for chunk in response_stream:
            if chunk.text:
                yield json.dumps({"type": "transcript", "text": chunk.text})

        yield json.dumps({"type": "status", "text": "Transcription finished."})

    except Exception as e:
        logger.error(f"Error in gemini transcription: {e}")
        yield json.dumps({"type": "status", "text": f"An error occurred: {str(e)}"})
