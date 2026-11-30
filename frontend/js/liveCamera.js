/**
 * Live Camera & Image Testbed Controller for Dhwani.
 * Streams webcam / rear phone camera or test scenes to offline OpenCV vision
 * (with browser-side luminance/obstacle fallback) + optional Sarvam Vision sign reader.
 */

import { LocalGuidanceEngine } from "./guidanceClient.js";

export class LiveCameraController {
  constructor({ videoEl, overlayCanvas, onUpdate }) {
    this.videoEl = videoEl;
    this.canvas = overlayCanvas;
    this.ctx = overlayCanvas.getContext("2d");
    this.onUpdate = onUpdate;
    this.engine = new LocalGuidanceEngine();

    this.stream = null;
    this.active = false;
    this.sampleImage = null;
    this._loopTimer = null;
    this._busy = false;
    this._captureCanvas = document.createElement("canvas");
    this._captureCanvas.width = 480;
    this._captureCanvas.height = 360;
    this._lastVision = null;
  }

  async startCamera() {
    this.stop();
    this.sampleImage = null;
    this.engine.reset("clinic entrance");
    try {
      this.stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: { ideal: "environment" }, width: { ideal: 640 }, height: { ideal: 480 } },
        audio: false,
      });
      this.videoEl.srcObject = this.stream;
      await this.videoEl.play();
      this.active = true;
      this._scheduleAnalysis();
      return { ok: true };
    } catch (err) {
      return { ok: false, error: err?.message || "Camera access denied or unavailable." };
    }
  }

  async loadSample(kind) {
    this.stop();
    this.engine.reset("clinic entrance");
    const img = new Image();
    img.crossOrigin = "anonymous";
    await new Promise((resolve, reject) => {
      img.onload = resolve;
      img.onerror = reject;
      img.src = `/api/vision/sample/${kind}?t=${Date.now()}`;
    });
    this.sampleImage = img;
    this.active = true;
    await this.analyzeCurrentFrame();
  }

  async loadUploadedFile(file) {
    this.stop();
    this.engine.reset("clinic entrance");
    const url = URL.createObjectURL(file);
    const img = new Image();
    await new Promise((resolve, reject) => {
      img.onload = resolve;
      img.onerror = reject;
      img.src = url;
    });
    URL.revokeObjectURL(url);
    this.sampleImage = img;
    this.active = true;
    await this.analyzeCurrentFrame();
  }

  stop() {
    this.active = false;
    if (this._loopTimer) {
      clearInterval(this._loopTimer);
      this._loopTimer = null;
    }
    if (this.stream) {
      this.stream.getTracks().forEach((t) => t.stop());
      this.stream = null;
    }
    this.videoEl.srcObject = null;
  }

  _scheduleAnalysis() {
    if (this._loopTimer) clearInterval(this._loopTimer);
    this._loopTimer = setInterval(() => {
      if (this.active && !this._busy) {
        this.analyzeCurrentFrame();
      }
    }, 550);
  }

  getCurrentDataUrl() {
    const capCtx = this._captureCanvas.getContext("2d");
    const w = this._captureCanvas.width;
    const h = this._captureCanvas.height;

    if (this.sampleImage) {
      capCtx.drawImage(this.sampleImage, 0, 0, w, h);
    } else if (this.videoEl.readyState >= 2) {
      capCtx.drawImage(this.videoEl, 0, 0, w, h);
    } else {
      return null;
    }
    return this._captureCanvas.toDataURL("image/jpeg", 0.82);
  }

  async analyzeCurrentFrame(userQuery = null) {
    const dataUrl = this.getCurrentDataUrl();
    if (!dataUrl) return null;

    this._busy = true;
    let vision = null;
    try {
      const resp = await fetch("/api/vision/analyze-b64", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ image_base64: dataUrl }),
      });
      if (resp.ok) {
        vision = await resp.json();
      }
    } catch {
      vision = this._browserOfflineFallbackAnalyze();
    } finally {
      this._busy = false;
    }

    if (!vision) {
      vision = this._browserOfflineFallbackAnalyze();
    }

    this._lastVision = vision;
    this._renderOverlay(vision);

    const guidanceFrame = {
      session_id: "live_camera",
      destination_name: "clinic entrance",
      route_distance_m: vision.door?.visible ? vision.door.distance_m : null,
      door: vision.door,
      hand: vision.hand,
      hazards: vision.hazards,
      user_query: userQuery,
      timestamp_s: performance.now() / 1000,
    };
    const response = this.engine.processFrame(guidanceFrame);
    this.onUpdate({ vision, response });
    return { vision, response };
  }

  _browserOfflineFallbackAnalyze() {
    // Pure browser fallback when backend server is offline in installed PWA mode
    const ctx = this._captureCanvas.getContext("2d");
    const { width, height } = this._captureCanvas;
    const imgData = ctx.getImageData(0, 0, width, height).data;
    let totalLuma = 0;
    for (let i = 0; i < imgData.length; i += 16) {
      totalLuma += 0.299 * imgData[i] + 0.587 * imgData[i + 1] + 0.114 * imgData[i + 2];
    }
    const meanLuma = totalLuma / (imgData.length / 16);
    const hazards =
      meanLuma < 22
        ? [{ kind: "low_light", label: "Low lighting", distance_m: 1.0, direction: "ahead", severity: "caution" }]
        : [];
    return {
      frame_width: width,
      frame_height: height,
      mean_luminance: Number(meanLuma.toFixed(1)),
      door: { visible: false, confidence: 0, direction: "ahead" },
      hand: { visible: false, confidence: 0 },
      hazards,
      zone_occupancy: { left: 0, center: 0, right: 0 },
      processing_ms: 4.0,
      source: "browser_fallback",
    };
  }

  _renderOverlay(vision) {
    const { ctx, canvas } = this;
    const W = canvas.width;
    const H = canvas.height;
    ctx.clearRect(0, 0, W, H);

    if (this.sampleImage) {
      ctx.drawImage(this.sampleImage, 0, 0, W, H);
    } else if (this.videoEl.readyState >= 2) {
      ctx.drawImage(this.videoEl, 0, 0, W, H);
    }

    // Draw Door Bounding Box & Handle Target
    if (vision.door?.visible && vision.door.bbox) {
      const b = vision.door.bbox;
      ctx.strokeStyle = "#2dd4bf";
      ctx.lineWidth = 3;
      ctx.strokeRect(b.x * W, b.y * H, b.w * W, b.h * H);

      ctx.fillStyle = "rgba(15, 17, 21, 0.85)";
      ctx.fillRect(b.x * W, Math.max(4, b.y * H - 24), 165, 22);
      ctx.fillStyle = "#2dd4bf";
      ctx.font = "bold 12px monospace";
      ctx.fillText(
        `DOOR · ${vision.door.distance_m}m (${vision.door.direction})`,
        b.x * W + 6,
        Math.max(19, b.y * H - 8)
      );

      if (vision.door.handle_point) {
        const [hx, hy] = vision.door.handle_point;
        ctx.fillStyle = "#fbbf24";
        ctx.beginPath();
        ctx.arc(hx * W, hy * H, 8, 0, Math.PI * 2);
        ctx.fill();
        ctx.strokeStyle = "#ffffff";
        ctx.lineWidth = 2;
        ctx.stroke();
      }
    }

    // Draw Hand Box
    if (vision.hand?.visible && vision.hand.bbox) {
      const hb = vision.hand.bbox;
      ctx.strokeStyle = "#f59e0b";
      ctx.lineWidth = 2.5;
      ctx.strokeRect(hb.x * W, hb.y * H, hb.w * W, hb.h * H);
      ctx.fillStyle = "#f59e0b";
      ctx.font = "bold 12px monospace";
      ctx.fillText("HAND", hb.x * W + 4, Math.max(16, hb.y * H - 6));
    }

    // Draw Hazards
    for (const hz of vision.hazards || []) {
      if (hz.bbox) {
        ctx.strokeStyle = "#ef4444";
        ctx.lineWidth = 3.5;
        ctx.strokeRect(hz.bbox.x * W, hz.bbox.y * H, hz.bbox.w * W, hz.bbox.h * H);
        ctx.fillStyle = "#ef4444";
        ctx.font = "bold 13px sans-serif";
        ctx.fillText(`${hz.label.toUpperCase()} · ${hz.distance_m}m`, hz.bbox.x * W + 4, hz.bbox.y * H - 8);
      }
    }
  }
}
