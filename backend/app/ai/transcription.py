"""Speech-to-text adapters (English and Hindi)."""

import httpx

from app.core.config import settings


class TranscriptionError(RuntimeError):
    pass


class TranscriptionUnavailable(TranscriptionError):
    pass


def transcribe(audio: bytes, mime_type: str, language: str) -> str:
    """Return the transcript text. Raises TranscriptionError on failure."""
    if settings.transcription_provider == "disabled":
        raise TranscriptionUnavailable(
            "Voice transcription is not configured on this server. Your recording has been kept "
            "so you can try again later."
        )
    ext = {
        "audio/webm": "webm",
        "audio/ogg": "ogg",
        "audio/mpeg": "mp3",
        "audio/mp4": "m4a",
        "audio/x-m4a": "m4a",
        "audio/wav": "wav",
        "audio/x-wav": "wav",
    }.get(mime_type.split(";")[0], "webm")
    headers = {"Authorization": f"Bearer {settings.transcription_api_key}"} if settings.transcription_api_key else {}
    try:
        resp = httpx.post(
            f"{settings.transcription_base_url.rstrip('/')}/audio/transcriptions",
            headers=headers,
            data={"model": settings.transcription_model, "language": language, "response_format": "json"},
            files={"file": (f"recording.{ext}", audio, mime_type.split(";")[0])},
            timeout=settings.ai_timeout_seconds * 2,
        )
        resp.raise_for_status()
        text = resp.json().get("text", "").strip()
    except (httpx.HTTPError, ValueError) as exc:
        raise TranscriptionError("Transcription failed. Your recording has been kept; please retry.") from exc
    if not text:
        raise TranscriptionError("No speech was detected. Your recording has been kept; please retry.")
    return text
