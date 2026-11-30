"""Sarvam Vision (`doc-ai/v1`) client for reading Indian signs and entrance scenes."""

import asyncio
import base64
from typing import Any

import httpx


class SarvamVisionError(RuntimeError):
    """Raised when Sarvam Vision request fails or returns unusable output."""


class SarvamVisionClient:
    """Async client using Sarvam Document AI (`sarvam-vision`)."""

    def __init__(self, base_url: str = "https://api.sarvam.ai") -> None:
        self.base_url = base_url.rstrip("/")

    async def analyze_scene(
        self,
        image_base64: str,
        api_key: str,
        language_code: str = "en-IN",
        question: str | None = None,
    ) -> dict[str, Any]:
        """Extract signboard text & entrance scene description via Sarvam Doc-AI."""
        if not api_key:
            raise SarvamVisionError("No Sarvam API key configured.")

        image_bytes, mime_type = self._decode_image_base64(image_base64)
        headers = {"api-subscription-key": api_key}

        async with httpx.AsyncClient(timeout=25.0) as client:
            job_id = await self._submit_parse_job(
                client, headers, image_bytes, mime_type, language_code
            )
            await self._poll_job(client, headers, job_id)
            blocks = await self._fetch_blocks(client, headers, job_id)
            sign_text, raw_text = self._extract_text_from_blocks(blocks)

            spoken_summary = self._build_spoken_summary(
                sign_text=sign_text,
                raw_text=raw_text,
            )

        return {
            "provider": "sarvam_vision",
            "language_code": language_code,
            "sign_text": sign_text,
            "spoken_summary": spoken_summary,
            "door_hint": self._infer_door_hint(raw_text),
            "raw": raw_text,
        }

    @staticmethod
    def _decode_image_base64(image_base64: str) -> tuple[bytes, str]:
        mime_type = "image/jpeg"
        raw_b64 = image_base64.strip()
        if raw_b64.startswith("data:"):
            header, _, raw_b64 = raw_b64.partition(",")
            if "image/png" in header:
                mime_type = "image/png"
        try:
            return base64.b64decode(raw_b64), mime_type
        except Exception as exc:
            raise SarvamVisionError(f"Invalid base64 image: {exc}") from exc

    async def _submit_parse_job(
        self,
        client: httpx.AsyncClient,
        headers: dict[str, str],
        image_bytes: bytes,
        mime_type: str,
        language_code: str,
    ) -> str:
        ext = "png" if mime_type == "image/png" else "jpg"
        for lang in (language_code, "en-IN"):
            resp = await client.post(
                f"{self.base_url}/doc-ai/v1/job/parse",
                headers=headers,
                files={"file": (f"frame.{ext}", image_bytes, mime_type)},
                data={"language": lang, "output_format": "json"},
            )
            if resp.status_code < 400:
                job_id = resp.json().get("job_id")
                if job_id:
                    return str(job_id)
            elif resp.status_code == 400 and lang != "en-IN":
                continue
            raise SarvamVisionError(
                f"Sarvam Vision submit error ({resp.status_code}): {resp.text[:240]}"
            )
        raise SarvamVisionError("Sarvam Vision failed to create parse job.")

    async def _poll_job(
        self,
        client: httpx.AsyncClient,
        headers: dict[str, str],
        job_id: str,
    ) -> None:
        for _ in range(20):
            resp = await client.get(
                f"{self.base_url}/doc-ai/v1/job/{job_id}/status",
                headers=headers,
            )
            if resp.status_code >= 400:
                raise SarvamVisionError(
                    f"Sarvam Vision status error ({resp.status_code}): {resp.text[:200]}"
                )
            status = resp.json().get("status", "")
            if status in ("completed", "partially_completed"):
                return
            if status in ("failed", "rejected"):
                raise SarvamVisionError(f"Sarvam Vision job {status}.")
            await asyncio.sleep(0.9)
        raise SarvamVisionError("Sarvam Vision job timed out.")

    async def _fetch_blocks(
        self,
        client: httpx.AsyncClient,
        headers: dict[str, str],
        job_id: str,
    ) -> list[dict[str, Any]]:
        resp = await client.get(
            f"{self.base_url}/doc-ai/v1/job/{job_id}/results",
            headers=headers,
        )
        if resp.status_code >= 400:
            raise SarvamVisionError(
                f"Sarvam Vision results error ({resp.status_code}): {resp.text[:200]}"
            )
        data = resp.json()
        blocks: list[dict[str, Any]] = []
        for doc in data.get("documents", []):
            for page in doc.get("pages", []):
                blocks.extend(page.get("blocks", []))
        blocks.sort(key=lambda b: int(b.get("reading_order", 999)))
        return blocks

    @staticmethod
    def _extract_text_from_blocks(blocks: list[dict[str, Any]]) -> tuple[str, str]:
        texts = [str(b.get("text", "")).strip() for b in blocks if str(b.get("text", "")).strip()]
        if not texts:
            return "", ""
        short_signs = [t for t in texts if len(t) <= 80]
        sign_text = " | ".join(short_signs[:3])
        return sign_text, "\n".join(texts)

    @staticmethod
    def _build_spoken_summary(sign_text: str, raw_text: str) -> str:
        """Build a concise, already-localized audio summary from Doc-AI blocks."""
        if not raw_text:
            return "No readable sign or text found ahead."
        lines = [ln.strip() for ln in raw_text.splitlines() if ln.strip()]
        desc_lines = [ln for ln in lines if ln not in sign_text]
        first_desc = ""
        if desc_lines:
            joined = " ".join(desc_lines)
            for sep in ("।", "."):
                if sep in joined:
                    first_desc = joined.split(sep, 1)[0].strip() + sep
                    break
            if not first_desc:
                first_desc = joined[:140]
        if sign_text and first_desc:
            return f"{sign_text}. {first_desc}"
        return sign_text or first_desc or lines[0][:160]

    @staticmethod
    def _infer_door_hint(raw_text: str) -> str:
        lower = raw_text.lower()
        if "left" in lower and "right" not in lower:
            return "left"
        if "right" in lower and "left" not in lower:
            return "right"
        if "door" in lower:
            return "center"
        return "none"
