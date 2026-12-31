"""Server-side speech: Whisper transcription and TTS synthesis.

Uses the OpenAI-compatible audio endpoints (works with OpenAI and Groq-style
endpoints). Both are optional: when no key is configured the service reports
``is_configured=False`` and callers fall back to the browser's
SpeechRecognition / SpeechSynthesis (see the frontend copilot).
"""

from __future__ import annotations

import base64
import logging
from collections.abc import Sequence

from app.core.config import Settings, settings
from app.services.llm_service import LLMService

logger = logging.getLogger(__name__)


class SpeechService:
    def __init__(self, config: Settings = settings, llm: LLMService | None = None) -> None:
        self.config = config
        self.llm = llm or LLMService(config)

    @property
    def is_configured(self) -> bool:
        return bool(self.llm._openai_compatible_key())

    async def transcribe(self, audio_bytes: bytes, filename: str = "audio.webm") -> str:
        if not self.is_configured:
            raise RuntimeError("Whisper transcription is not configured")

        client = self.llm._client()
        try:
            transcription = await client.audio.transcriptions.create(
                model=self.config.whisper_model,
                file=(filename, audio_bytes),
            )
        except Exception as error:  # pragma: no cover - provider transport errors
            raise RuntimeError(f"Whisper transcription failed: {error}") from error

        return getattr(transcription, "text", "") or ""

    async def synthesize(self, text: str, voice: str = "alloy") -> bytes:
        """Return synthesized audio bytes (MP3) for the given text."""

        if not self.is_configured:
            raise RuntimeError("TTS synthesis is not configured")

        client = self.llm._client()
        try:
            response = await client.audio.speech.create(
                model=self.config.tts_model,
                voice=voice,
                input=text,
                response_format="mp3",
            )
        except Exception as error:  # pragma: no cover - provider transport errors
            raise RuntimeError(f"TTS synthesis failed: {error}") from error

        return response.content

    @staticmethod
    def to_data_url(audio_bytes: bytes) -> str:
        """Encode audio bytes as a data URL usable directly in the browser."""

        return f"data:audio/mpeg;base64,{base64.b64encode(audio_bytes).decode('ascii')}"


def default_speech_service() -> SpeechService:
    return SpeechService()
