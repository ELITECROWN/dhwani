"""FastAPI application server for Dhwani — Every Path Has a Voice."""

import base64
from typing import Literal, Optional

import cv2
import numpy as np
from fastapi import FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles

from backend.config import FRONTEND_DIR, Settings, get_settings
from backend.guidance.engine import GuidanceEngine
from backend.models import (
    GuidanceFrameInput,
    GuidanceResponse,
    ProviderStatus,
    SarvamVisionRequest,
    TTSRequest,
    VisionAnalysisResult,
)
from backend.vision.offline_detector import OfflineVisionAnalyzer
from backend.vision.sarvam_vision import SarvamVisionClient, SarvamVisionError
from backend.voice.gnani_client import (
    GNANI_SUPPORTED_LANGUAGES,
    GnaniVoiceClient,
    GnaniVoiceError,
)
from backend.voice.sarvam_voice import SarvamVoiceClient, SarvamVoiceError


app = FastAPI(
    title="Dhwani — Every Path Has a Voice",
    version="0.1.0",
    description="Hybrid offline + regional Indian voice/vision navigation prototype.",
)

guidance_engine = GuidanceEngine()
vision_analyzer = OfflineVisionAnalyzer()
gnani_client = GnaniVoiceClient()
sarvam_voice_client = SarvamVoiceClient()
sarvam_vision_client = SarvamVisionClient()


def _resolve_key(header_key: Optional[str], env_key: str) -> str:
    return (header_key or "").strip() or env_key.strip()


@app.get("/api/health")
def health_check() -> dict[str, str]:
    """Liveness check endpoint."""
    return {"status": "ok", "service": "dhwani"}


@app.get("/api/providers/status", response_model=ProviderStatus)
def provider_status() -> ProviderStatus:
    """Expose offline readiness and whether .env keys are configured (no secrets leaked)."""
    settings: Settings = get_settings()
    return ProviderStatus(
        offline_vision_ready=True,
        offline_guidance_ready=True,
        gnani_env_configured=bool(settings.gnani_api_key.strip()),
        sarvam_env_configured=bool(settings.sarvam_api_key.strip()),
        supported_languages=[
            {"code": item["code"], "name": item["name"], "native": item["native"]}
            for item in GNANI_SUPPORTED_LANGUAGES
        ],
    )


@app.post("/api/guidance/reset")
def reset_guidance(
    session_id: str = "default",
    destination_name: str = "clinic entrance",
) -> dict[str, str]:
    """Reset session state for a fresh walk."""
    guidance_engine.reset_session(session_id, destination_name)
    return {"status": "reset", "session_id": session_id}


@app.post("/api/guidance/step", response_model=GuidanceResponse)
def step_guidance(frame: GuidanceFrameInput) -> GuidanceResponse:
    """Process one navigation/perception snapshot through the guidance state machine."""
    return guidance_engine.process_frame(frame)


@app.post("/api/vision/analyze", response_model=VisionAnalysisResult)
async def analyze_vision_frame(file: UploadFile = File(...)) -> VisionAnalysisResult:
    """Analyze an uploaded camera frame locally with OpenCV."""
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="Empty image frame.")
    try:
        return vision_analyzer.analyze_image_bytes(raw)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/vision/analyze-b64", response_model=VisionAnalysisResult)
def analyze_vision_base64(payload: dict[str, str]) -> VisionAnalysisResult:
    """Analyze a base64-encoded camera frame locally with OpenCV."""
    raw_b64 = payload.get("image_base64", "")
    if "," in raw_b64:
        raw_b64 = raw_b64.split(",", 1)[1]
    if not raw_b64:
        raise HTTPException(status_code=400, detail="Missing image_base64.")
    try:
        image_bytes = base64.b64decode(raw_b64)
        return vision_analyzer.analyze_image_bytes(image_bytes)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid image: {exc}") from exc


@app.post("/api/vision/sarvam")
async def analyze_with_sarvam_vision(
    req: SarvamVisionRequest,
    x_sarvam_key: Optional[str] = Header(default=None),
) -> dict[str, str]:
    """Optional cloud signboard & scene description using Sarvam Vision."""
    settings = get_settings()
    key = _resolve_key(x_sarvam_key, settings.sarvam_api_key)
    if not key:
        raise HTTPException(
            status_code=400,
            detail="Sarvam API key not provided. Add SARVAM_API_KEY in .env or Settings.",
        )
    try:
        return await sarvam_vision_client.analyze_scene(
            image_base64=req.image_base64,
            api_key=key,
            language_code=req.language_code,
            question=req.question,
        )
    except SarvamVisionError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.get("/api/vision/sample/{kind}")
def generate_sample_camera_frame(
    kind: Literal["door", "drain", "handle"],
) -> Response:
    """Generate a synthetic test frame for verifying Live Camera OpenCV detection."""
    canvas = np.full((360, 480, 3), (218, 214, 206), dtype=np.uint8)
    # Sidewalk / floor plane
    cv2.rectangle(canvas, (0, 225), (480, 360), (168, 162, 155), -1)

    if kind == "door":
        # Clinic door at medium distance (~3.5m) with bright frame & signage
        cv2.rectangle(canvas, (175, 48), (285, 250), (88, 60, 42), -1)
        cv2.rectangle(canvas, (175, 48), (285, 250), (35, 25, 20), 4)
        cv2.circle(canvas, (268, 152), 6, (215, 195, 95), -1)
        cv2.rectangle(canvas, (150, 14), (310, 42), (245, 245, 245), -1)
        cv2.putText(
            canvas,
            "ASHA CLINIC",
            (164, 34),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.65,
            (25, 90, 40),
            2,
        )
    elif kind == "handle":
        # Close-up door (~1.1m) with prominent handle on right + approaching hand
        cv2.rectangle(canvas, (115, 14), (365, 340), (96, 68, 46), -1)
        cv2.rectangle(canvas, (115, 14), (365, 340), (32, 22, 15), 5)
        cv2.rectangle(canvas, (318, 165), (344, 195), (220, 205, 110), -1)
        # Simulated reaching hand slightly left of handle
        cv2.ellipse(canvas, (225, 220), (30, 40), -15, 0, 360, (112, 145, 192), -1)
    elif kind == "drain":
        # Open drain across sidewalk path
        cv2.rectangle(canvas, (185, 55), (275, 220), (92, 68, 52), -1)
        cv2.rectangle(canvas, (185, 55), (275, 220), (40, 30, 20), 3)
        cv2.rectangle(canvas, (130, 252), (350, 326), (16, 16, 18), -1)
        cv2.rectangle(canvas, (130, 252), (350, 326), (225, 220, 200), 2)

    ok, encoded = cv2.imencode(".jpg", canvas)
    if not ok:
        raise HTTPException(status_code=500, detail="Failed to encode sample frame.")
    return Response(content=encoded.tobytes(), media_type="image/jpeg")


@app.post("/api/voice/tts")
async def synthesize_voice(
    req: TTSRequest,
    x_gnani_key: Optional[str] = Header(default=None),
    x_sarvam_key: Optional[str] = Header(default=None),
) -> Response:
    """Synthesize regional Indian speech using Gnani Timbre or Sarvam Bulbul."""
    settings = get_settings()
    gnani_key = _resolve_key(x_gnani_key, settings.gnani_api_key)
    sarvam_key = _resolve_key(x_sarvam_key, settings.sarvam_api_key)

    errors: list[str] = []
    order = (
        ["gnani", "sarvam"]
        if req.provider == "auto"
        else [req.provider]
    )

    for provider in order:
        if provider == "gnani" and gnani_key:
            try:
                audio, mime = await gnani_client.synthesize_speech(
                    text=req.text,
                    language_code=req.language_code,
                    speed=req.speed,
                    api_key=gnani_key,
                    voice=req.voice,
                )
                return Response(
                    content=audio,
                    media_type=mime,
                    headers={"X-Dhwani-TTS-Provider": "gnani"},
                )
            except GnaniVoiceError as exc:
                errors.append(str(exc))

        if provider == "sarvam" and sarvam_key:
            try:
                audio, mime = await sarvam_voice_client.synthesize_speech(
                    text=req.text,
                    language_code=req.language_code,
                    speed=req.speed,
                    api_key=sarvam_key,
                    speaker=req.voice,
                )
                return Response(
                    content=audio,
                    media_type=mime,
                    headers={"X-Dhwani-TTS-Provider": "sarvam"},
                )
            except SarvamVoiceError as exc:
                errors.append(str(exc))

    detail = "; ".join(errors) if errors else "No cloud TTS key configured; use offline browser speech."
    raise HTTPException(status_code=424, detail=detail)


@app.post("/api/voice/stt")
async def transcribe_voice(
    audio_file: UploadFile = File(...),
    language_code: str = Form("indic-auto"),
    provider: Literal["gnani", "sarvam", "auto"] = Form("auto"),
    x_gnani_key: Optional[str] = Header(default=None),
    x_sarvam_key: Optional[str] = Header(default=None),
) -> dict[str, str]:
    """Transcribe regional spoken commands using Gnani Prisma or Sarvam Saaras."""
    settings = get_settings()
    gnani_key = _resolve_key(x_gnani_key, settings.gnani_api_key)
    sarvam_key = _resolve_key(x_sarvam_key, settings.sarvam_api_key)
    raw_audio = await audio_file.read()
    if not raw_audio:
        raise HTTPException(status_code=400, detail="Empty audio upload.")

    errors: list[str] = []
    order = ["gnani", "sarvam"] if provider == "auto" else [provider]

    for item in order:
        if item == "gnani" and gnani_key:
            try:
                return await gnani_client.transcribe_audio(
                    audio_bytes=raw_audio,
                    filename=audio_file.filename or "command.webm",
                    content_type=audio_file.content_type or "audio/webm",
                    language_code=language_code,
                    api_key=gnani_key,
                )
            except GnaniVoiceError as exc:
                errors.append(str(exc))

        if item == "sarvam" and sarvam_key:
            try:
                return await sarvam_voice_client.transcribe_audio(
                    audio_bytes=raw_audio,
                    filename=audio_file.filename or "command.webm",
                    content_type=audio_file.content_type or "audio/webm",
                    language_code=language_code,
                    api_key=sarvam_key,
                )
            except SarvamVoiceError as exc:
                errors.append(str(exc))

    detail = "; ".join(errors) if errors else "No cloud STT key configured; use browser speech recognition."
    raise HTTPException(status_code=424, detail=detail)


# Serve PWA assets and static frontend
if FRONTEND_DIR.exists():
    @app.get("/")
    def serve_index() -> FileResponse:
        return FileResponse(FRONTEND_DIR / "index.html")

    @app.get("/manifest.json")
    def serve_manifest() -> FileResponse:
        return FileResponse(
            FRONTEND_DIR / "manifest.json",
            media_type="application/manifest+json",
        )

    @app.get("/sw.js")
    def serve_service_worker() -> FileResponse:
        return FileResponse(
            FRONTEND_DIR / "sw.js",
            media_type="application/javascript",
        )

    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")


def run() -> None:
    """Entry point for running Dhwani locally."""
    import uvicorn

    settings = get_settings()
    uvicorn.run(
        "backend.main:app",
        host=settings.dhwani_host,
        port=settings.dhwani_port,
        reload=False,
    )


if __name__ == "__main__":
    run()
