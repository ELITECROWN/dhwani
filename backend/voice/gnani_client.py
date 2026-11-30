"""Gnani.ai Vachana API client for Timbre TTS and Prisma STT across Indian languages."""

import base64
from typing import Optional

import httpx


# Gnani Timbre regional language defaults
GNANI_SUPPORTED_LANGUAGES: list[dict[str, str]] = [
    {"code": "en-IN", "name": "English (India)", "native": "English", "gnani_voice": "Nalini"},
    {"code": "hi-IN", "name": "Hindi", "native": "हिन्दी", "gnani_voice": "Nalini"},
    {"code": "ta-IN", "name": "Tamil", "native": "தமிழ்", "gnani_voice": "Kaveri"},
    {"code": "te-IN", "name": "Telugu", "native": "తెలుగు", "gnani_voice": "Pranav"},
    {"code": "kn-IN", "name": "Kannada", "native": "ಕನ್ನಡ", "gnani_voice": "Kaveri"},
    {"code": "ml-IN", "name": "Malayalam", "native": "മലയാളം", "gnani_voice": "Nalini"},
    {"code": "mr-IN", "name": "Marathi", "native": "मराठी", "gnani_voice": "Nalini"},
    {"code": "bn-IN", "name": "Bengali", "native": "বাংলা", "gnani_voice": "Nalini"},
    {"code": "gu-IN", "name": "Gujarati", "native": "ગુજરાતી", "gnani_voice": "Nalini"},
    {"code": "pa-IN", "name": "Punjabi", "native": "ਪੰਜਾਬੀ", "gnani_voice": "Pranav"},
]

_DEFAULT_VOICE_BY_LANG = {
    item["code"]: item["gnani_voice"] for item in GNANI_SUPPORTED_LANGUAGES
}


class GnaniVoiceError(RuntimeError):
    """Raised when a Gnani Vachana TTS/STT request fails."""


class GnaniVoiceClient:
    """Async REST client for Gnani Vachana Timbre TTS and Prisma STT."""

    def __init__(self, base_url: str = "https://api.vachana.ai") -> None:
        self.base_url = base_url.rstrip("/")

    async def synthesize_speech(
        self,
        text: str,
        language_code: str,
        speed: float,
        api_key: str,
        voice: Optional[str] = None,
    ) -> tuple[bytes, str]:
        """Generate WAV speech audio using Gnani Timbre TTS."""
        if not api_key:
            raise GnaniVoiceError("No Gnani API key configured.")

        selected_voice = voice or _DEFAULT_VOICE_BY_LANG.get(language_code, "Nalini")
        payload = {
            "text": text,
            "voice": selected_voice,
            "model": "timbre-v2.5",
            "language": language_code,
            "speed": round(max(0.5, min(2.0, speed)), 2),
            "audio_config": {
                "encoding": "linear_pcm",
                "container": "wav",
                "num_channels": 1,
                "sample_rate": 24000,
                "sample_width": 2,
            },
        }
        headers = {
            "Content-Type": "application/json",
            "X-API-Key-ID": api_key,
        }

        async with httpx.AsyncClient(timeout=18.0) as client:
            resp = await client.post(
                f"{self.base_url}/api/v1/tts/inference",
                json=payload,
                headers=headers,
            )

        if resp.status_code >= 400:
            raise GnaniVoiceError(
                f"Gnani TTS error ({resp.status_code}): {resp.text[:240]}"
            )

        content_type = resp.headers.get("content-type", "").lower()
        if "application/json" in content_type:
            body = resp.json()
            audio_b64 = (
                body.get("audio")
                or body.get("audio_base64")
                or body.get("data", {}).get("audio")
            )
            if not audio_b64:
                raise GnaniVoiceError("Gnani TTS JSON response did not contain audio.")
            return base64.b64decode(audio_b64), "audio/wav"

        mime = "audio/mpeg" if "mpeg" in content_type or "mp3" in content_type else "audio/wav"
        return resp.content, mime

    async def transcribe_audio(
        self,
        audio_bytes: bytes,
        filename: str,
        content_type: str,
        language_code: str,
        api_key: str,
    ) -> dict[str, str]:
        """Transcribe voice command using Gnani Prisma STT."""
        if not api_key:
            raise GnaniVoiceError("No Gnani API key configured.")

        headers = {"X-API-Key-ID": api_key}
        files = {
            "audio_file": (
                filename or "command.webm",
                audio_bytes,
                content_type or "audio/webm",
            )
        }
        data = {
            "model": "prisma-v3.0",
            "language_code": language_code or "indic-auto",
            "format": "transcribe",
        }

        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.post(
                f"{self.base_url}/stt/v3",
                headers=headers,
                files=files,
                data=data,
            )

        if resp.status_code >= 400:
            raise GnaniVoiceError(
                f"Gnani STT error ({resp.status_code}): {resp.text[:240]}"
            )

        body = resp.json()
        return {
            "transcript": str(body.get("transcript", "")).strip(),
            "detected_language_code": str(
                body.get("detected_language_code", language_code)
            ),
            "provider": "gnani_prisma",
        }
