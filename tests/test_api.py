"""FastAPI endpoint, schema, and mocked Gnani/Sarvam integration tests."""

import base64
from io import BytesIO
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import HTTPException
from starlette.datastructures import UploadFile

from backend.config import Settings
from backend.main import (
    analyze_vision_base64,
    analyze_vision_frame,
    analyze_with_sarvam_vision,
    app,
    generate_sample_camera_frame,
    health_check,
    provider_status,
    serve_index,
    serve_manifest,
    serve_service_worker,
    synthesize_voice,
)
from backend.models import SarvamVisionRequest, TTSRequest


def _run_coro_sync(coro):
    """Step an async coroutine without creating OS loopback socketpairs."""
    try:
        coro.send(None)
    except StopIteration as stop:
        return stop.value
    raise RuntimeError("Coroutine yielded unexpectedly without mocked awaits.")


def test_registered_routes_and_openapi():
    paths = {route.path for route in app.routes}
    expected = {
        "/api/health",
        "/api/providers/status",
        "/api/guidance/step",
        "/api/guidance/reset",
        "/api/vision/analyze",
        "/api/vision/analyze-b64",
        "/api/vision/sarvam",
        "/api/vision/sample/{kind}",
        "/api/voice/tts",
        "/api/voice/stt",
        "/",
        "/manifest.json",
        "/sw.js",
    }
    assert expected.issubset(paths)
    schema = app.openapi()
    assert schema["info"]["title"].startswith("Dhwani")


def test_health_and_provider_status():
    assert health_check()["status"] == "ok"
    status = provider_status()
    assert status.offline_vision_ready is True
    assert status.offline_guidance_ready is True
    codes = {lang["code"] for lang in status.supported_languages}
    assert {"en-IN", "hi-IN", "ta-IN", "bn-IN", "mr-IN"}.issubset(codes)


def test_sample_frames_and_offline_vision_endpoint():
    for kind in ("door", "handle", "drain"):
        sample_resp = generate_sample_camera_frame(kind)
        assert sample_resp.media_type == "image/jpeg"

        upload = UploadFile(file=BytesIO(sample_resp.body), filename=f"{kind}.jpg")
        upload.read = AsyncMock(return_value=sample_resp.body)  # type: ignore[method-assign]
        result = _run_coro_sync(analyze_vision_frame(file=upload))

        b64_payload = base64.b64encode(sample_resp.body).decode("ascii")
        b64_result = analyze_vision_base64({"image_base64": f"data:image/jpeg;base64,{b64_payload}"})
        assert b64_result.door.visible == result.door.visible

        if kind == "door":
            assert result.door.visible is True
        elif kind == "handle":
            assert result.door.visible is True
            assert result.hand.visible is True
        elif kind == "drain":
            assert any(h.kind == "open_drain" for h in result.hazards)


def test_tts_requires_key_or_signals_fallback():
    req = TTSRequest(text="नमस्ते", language_code="hi-IN", speed=1.0, provider="gnani")
    empty_settings = Settings(gnani_api_key="", sarvam_api_key="", _env_file=None)
    with patch("backend.main.get_settings", return_value=empty_settings):
        with pytest.raises(HTTPException) as exc:
            _run_coro_sync(synthesize_voice(req=req, x_gnani_key="", x_sarvam_key=""))
        assert exc.value.status_code == 424


def test_tts_gnani_proxy_with_mocked_upstream():
    fake_wav = b"RIFF0000WAVEfmt "
    req = TTSRequest(
        text="रुकिए। आगे खुली नाली है।",
        language_code="hi-IN",
        speed=1.1,
        provider="gnani",
    )
    with patch(
        "backend.main.gnani_client.synthesize_speech",
        new=AsyncMock(return_value=(fake_wav, "audio/wav")),
    ) as mock_tts:
        resp = _run_coro_sync(
            synthesize_voice(req=req, x_gnani_key="test-gnani-key", x_sarvam_key=None)
        )
        assert resp.body == fake_wav
        assert resp.headers["x-dhwani-tts-provider"] == "gnani"
        mock_tts.assert_awaited_once()


def test_sarvam_vision_proxy_with_mocked_upstream():
    sample_b64 = base64.b64encode(b"fakejpeg").decode("ascii")
    req = SarvamVisionRequest(image_base64=sample_b64, language_code="hi-IN")
    with patch(
        "backend.main.sarvam_vision_client.analyze_scene",
        new=AsyncMock(
            return_value={
                "provider": "sarvam_vision",
                "language_code": "hi-IN",
                "sign_text": "आशा क्लिनिक",
                "spoken_summary": "सामने आशा क्लिनिक का बोर्ड है।",
                "door_hint": "center",
                "raw": "{}",
            }
        ),
    ) as mock_vis:
        res = _run_coro_sync(
            analyze_with_sarvam_vision(req=req, x_sarvam_key="test-sarvam-key")
        )
        assert res["sign_text"] == "आशा क्लिनिक"
        mock_vis.assert_awaited_once()


def test_frontend_and_pwa_files_served():
    assert serve_index().path.exists()
    assert serve_manifest().path.exists()
    assert serve_service_worker().path.exists()


def test_sarvam_vision_summary_builder():
    from backend.vision.sarvam_vision import SarvamVisionClient

    summary = SarvamVisionClient._build_spoken_summary(
        "ASHA CLINIC",
        "ASHA CLINIC\nयह चित्र एक बंद दरवाजे का है। आगे सीधा रास्ता है।",
    )
    assert summary == "ASHA CLINIC. यह चित्र एक बंद दरवाजे का है।"
