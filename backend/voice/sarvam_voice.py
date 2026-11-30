"""Sarvam AI client for Bulbul TTS and Saaras STT across Indian languages."""

import base64
from typing import Optional

import httpx


class SarvamVoiceError(RuntimeError):
    """Raised when a Sarvam Bulbul/Saaras voice request fails."""


class SarvamVoiceClient:
    """Async REST client for Sarvam Bulbul TTS and Saaras STT."""

    def __init__(self, base_url: str = "https://api.sarvam.ai") -> None:
        self.base_url = base_url.rstrip("/")

    async def synthesize_speech(
        self,
        text: str,
        language_code: str,
        speed: float,
        api_key: str,
        speaker: Optional[str] = None,
    ) -> tuple[bytes, str]:
        """Generate WAV speech audio using Sarvam Bulbul TTS."""
        if not api_key:
            raise SarvamVoiceError("No Sarvam API key configured.")

        payload: dict[str, object] = {
            "text": text,
            "language_code": language_code,
            "model": "bulbul:v3",
            "pace": round(max(0.5, min(2.0, speed)), 2),
            "speech_sample_rate": 22050,
            "output_audio_codec": "wav",
        }
        if speaker:
            payload["speaker"] = speaker

        headers = {
            "Content-Type": "application/json",
            "api-subscription-key": api_key,
        }

        async with httpx.AsyncClient(timeout=18.0) as client:
            resp = await client.post(
                f"{self.base_url}/text-to-speech",
                json=payload,
                headers=headers,
            )

        if resp.status_code >= 400:
            raise SarvamVoiceError(
                f"Sarvam TTS error ({resp.status_code}): {resp.text[:240]}"
            )

        body = resp.json()
        audios = body.get("audios") or []
        if not audios:
            raise SarvamVoiceError("Sarvam TTS response returned no audio clips.")
        return base64.b64decode(audios[0]), "audio/wav"

    async def transcribe_audio(
        self,
        audio_bytes: bytes,
        filename: str,
        content_type: str,
        language_code: str,
        api_key: str,
    ) -> dict[str, str]:
        """Transcribe voice command using Sarvam Speech-to-Text."""
        if not api_key:
            raise SarvamVoiceError("No Sarvam API key configured.")

        headers = {"api-subscription-key": api_key}
        files = {
            "file": (
                filename or "command.webm",
                audio_bytes,
                content_type or "audio/webm",
            )
        }
        data: dict[str, str] = {}
        if language_code and language_code != "indic-auto":
            data["language_code"] = language_code

        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.post(
                f"{self.base_url}/speech-to-text",
                headers=headers,
                files=files,
                data=data,
            )

        if resp.status_code >= 400:
            raise SarvamVoiceError(
                f"Sarvam STT error ({resp.status_code}): {resp.text[:240]}"
            )

        body = resp.json()
        return {
            "transcript": str(body.get("transcript", "")).strip(),
            "detected_language_code": str(body.get("language_code", language_code)),
            "provider": "sarvam_saaras",
        }
