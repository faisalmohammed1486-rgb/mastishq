"""Modular Speech-to-Text (STT) and Text-to-Speech (TTS) provider abstractions."""

import base64
import logging
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Protocol

from fastapi import status
from groq import Groq

from app.core.config import Settings
from app.core.exceptions import AppError

logger = logging.getLogger(__name__)

ALLOWED_AUDIO_MIME_TYPES = {
    "audio/webm",
    "video/webm",
    "audio/wav",
    "audio/x-wav",
    "audio/wave",
    "audio/mpeg",
    "audio/mp3",
    "audio/mp4",
    "audio/m4a",
    "audio/x-m4a",
    "audio/ogg",
    "audio/flac",
}


@dataclass(slots=True)
class SpeechTranscriptionResult:
    """Normalized result returned by an STT provider."""

    text: str
    provider: str
    language: str | None = None


@dataclass(slots=True)
class SpeechSynthesisResult:
    """Normalized result returned by a TTS provider."""

    mode: Literal["audio_bytes", "browser_speech_synthesis", "unavailable"]
    provider: str
    audio_bytes: bytes | None = None
    mime_type: str | None = None
    message: str | None = None

    def to_base64(self) -> str | None:
        """Encode audio bytes as UTF-8 base64 for API transport."""
        if not self.audio_bytes:
            return None
        return base64.b64encode(self.audio_bytes).decode("ascii")


class STTProvider(Protocol):
    """Protocol for modular Speech-to-Text engines."""

    def transcribe(
        self,
        *,
        audio_bytes: bytes,
        filename: str,
        mime_type: str,
        language: str | None = None,
    ) -> SpeechTranscriptionResult:
        """Transcribe uploaded audio bytes into plain text."""
        ...


class TTSProvider(Protocol):
    """Protocol for modular Text-to-Speech engines."""

    def synthesize(self, *, text: str, language: str = "en") -> SpeechSynthesisResult:
        """Convert plain text into spoken audio or client synthesis directive."""
        ...


class GroqWhisperSTTProvider:
    """Official Groq Whisper Speech-to-Text adapter."""

    def __init__(self, *, api_key: str, model: str = "whisper-large-v3-turbo") -> None:
        self._client = Groq(api_key=api_key, timeout=20.0)
        self._model = model

    def transcribe(
        self,
        *,
        audio_bytes: bytes,
        filename: str,
        mime_type: str,
        language: str | None = None,
    ) -> SpeechTranscriptionResult:
        kwargs: dict[str, object] = {
            "file": (filename or "voice.webm", audio_bytes),
            "model": self._model,
        }
        if language:
            kwargs["language"] = language[:2].lower()

        transcription = self._client.audio.transcriptions.create(**kwargs)  # type: ignore[arg-type]
        text = (getattr(transcription, "text", None) or "").strip()
        if not text:
            raise AppError(
                message="No speech could be recognized in the audio recording.",
                code="empty_transcription",
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )
        return SpeechTranscriptionResult(
            text=text,
            provider=f"groq:{self._model}",
            language=language,
        )


class UnavailableSTTProvider:
    """Explicit placeholder STT provider when no backend STT engine is configured."""

    def __init__(self, reason: str = "Speech-to-text provider is not configured.") -> None:
        self._reason = reason

    def transcribe(
        self,
        *,
        audio_bytes: bytes,
        filename: str,
        mime_type: str,
        language: str | None = None,
    ) -> SpeechTranscriptionResult:
        raise AppError(
            message=self._reason,
            code="stt_unavailable",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        )


class BrowserFallbackTTSProvider:
    """Signals the frontend to render gentle Web Speech API playback locally."""

    def synthesize(self, *, text: str, language: str = "en") -> SpeechSynthesisResult:
        return SpeechSynthesisResult(
            mode="browser_speech_synthesis",
            provider="web_speech_api",
            audio_bytes=None,
            mime_type=None,
            message="Client browser speech synthesis directive generated.",
        )


class MacOSLocalSayTTSProvider:
    """Local offline macOS `say` TTS adapter producing AIFF audio bytes."""

    def synthesize(self, *, text: str, language: str = "en") -> SpeechSynthesisResult:
        try:
            with tempfile.NamedTemporaryFile(suffix=".aiff", delete=False) as tmp:
                tmp_path = Path(tmp.name)
            try:
                subprocess.run(
                    ["say", "-r", "165", "-o", str(tmp_path), text],
                    check=True,
                    capture_output=True,
                    timeout=15,
                )
                audio_bytes = tmp_path.read_bytes()
                return SpeechSynthesisResult(
                    mode="audio_bytes",
                    provider="macos_say",
                    audio_bytes=audio_bytes,
                    mime_type="audio/aiff",
                )
            finally:
                tmp_path.unlink(missing_ok=True)
        except Exception as exc:
            logger.warning("Local macOS TTS failed, falling back to browser TTS: %s", exc)
            return BrowserFallbackTTSProvider().synthesize(text=text, language=language)


class UnavailableTTSProvider:
    """Returns a non-audio status when backend TTS is disabled."""

    def synthesize(self, *, text: str, language: str = "en") -> SpeechSynthesisResult:
        return SpeechSynthesisResult(
            mode="unavailable",
            provider="disabled",
            message="Text-to-speech is disabled.",
        )


def validate_audio_upload(*, audio_bytes: bytes, mime_type: str, max_bytes: int) -> str:
    """Validate uploaded audio payload size and media type."""
    normalized_mime = (mime_type or "").split(";")[0].strip().lower()
    if not audio_bytes:
        raise AppError(
            message="Uploaded audio file is empty.",
            code="empty_audio",
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    if len(audio_bytes) > max_bytes:
        raise AppError(
            message="Uploaded audio exceeds the maximum allowed size.",
            code="audio_too_large",
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
        )
    if normalized_mime and normalized_mime not in ALLOWED_AUDIO_MIME_TYPES:
        raise AppError(
            message=f"Unsupported audio format '{normalized_mime}'.",
            code="unsupported_audio_type",
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    return normalized_mime or "audio/webm"


def create_stt_provider(settings: Settings) -> STTProvider:
    """Instantiate configured STT provider."""
    if settings.stt_provider == "groq_whisper" and settings.is_groq_configured:
        return GroqWhisperSTTProvider(
            api_key=settings.groq_api_key,
            model=settings.groq_whisper_model,
        )
    return UnavailableSTTProvider(
        reason=(
            "Voice transcription requires GROQ_API_KEY when STT_PROVIDER=groq_whisper, "
            "or you can use browser speech recognition / text input."
        )
    )


def create_tts_provider(settings: Settings) -> TTSProvider:
    """Instantiate configured TTS provider."""
    if settings.tts_provider == "local_say":
        return MacOSLocalSayTTSProvider()
    if settings.tts_provider == "none":
        return UnavailableTTSProvider()
    return BrowserFallbackTTSProvider()
