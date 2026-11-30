/**
 * Main Dhwani application orchestrator.
 */

import { AudioQueue } from "./audioQueue.js";
import { LANGUAGES, formatCueText } from "./i18n.js";
import { LiveCameraController } from "./liveCamera.js";
import { WalkToClinicSimulator } from "./simulator.js";
import { VoiceCommandController } from "./voiceInput.js";

const STAGE_LABELS = {
  idle: "Ready",
  route_guidance: "Route Guidance (Map + Audio)",
  visual_approach: "Visual Door Lock (Camera + Depth)",
  door_reached: "Last-Metre Door & Handle",
  handle_alignment: "Hand-to-Handle Alignment",
  arrived: "Handle Reached",
  door_opened: "Door Open — Entrance Clear",
  paused_lost_sight: "Door Out of Sight — Distance Paused",
};

class DhwaniApp {
  constructor() {
    this.mode = "simulator"; // "simulator" | "camera"
    this.settings = {
      languageCode: "en-IN",
      speed: 1.0,
      voiceProvider: "offline",
      visionMode: "offline",
      gnaniKey: sessionStorage.getItem("dhwani_gnani_key") || "",
      sarvamKey: sessionStorage.getItem("dhwani_sarvam_key") || "",
      muted: false,
      highContrast: false,
    };

    this._cacheElements();
    this._populateLanguages();

    this.audio = new AudioQueue((status) => this._onAudioStatus(status));
    this.voice = new VoiceCommandController({
      onTranscript: (text, src) => this._handleVoiceCommand(text, src),
      onStateChange: (st) => this._onMicState(st),
    });

    this.simulator = new WalkToClinicSimulator(
      this.el.simWebGL,
      this.el.simOverlay,
      (payload) => this._onSimulatorUpdate(payload)
    );
    this.camera = new LiveCameraController({
      videoEl: this.el.camVideo,
      overlayCanvas: this.el.camCanvas,
      onUpdate: (payload) => this._onCameraUpdate(payload),
    });

    this._bindUI();
    this._syncSettingsToEngines();
    this._registerServiceWorker();
    this._init();
  }

  async _init() {
    await this._fetchProviderStatus();
    if (this.mode === "simulator") {
      this.simulator.start();
    }
  }

  _cacheElements() {
    const q = (id) => document.getElementById(id);
    this.el = {
      tabSim: q("tabSim"),
      tabCam: q("tabCam"),
      simView: q("simView"),
      camView: q("camView"),
      simWebGL: q("simWebGL"),
      simOverlay: q("simOverlay"),
      camVideo: q("camVideo"),
      camCanvas: q("camCanvas"),
      // HUD
      hudBanner: q("hudBanner"),
      hudPriority: q("hudPriority"),
      hudSpokenText: q("hudSpokenText"),
      hudPanLeft: q("hudPanLeft"),
      hudPanCenter: q("hudPanCenter"),
      hudPanRight: q("hudPanRight"),
      hudEngineBadge: q("hudEngineBadge"),
      hudStage: q("hudStage"),
      hudDistance: q("hudDistance"),
      hudLatency: q("hudLatency"),
      transcriptLog: q("transcriptLog"),
      // Simulator controls
      btnAutoWalk: q("btnAutoWalk"),
      btnResetWalk: q("btnResetWalk"),
      btnOpenDrain: q("btnOpenDrain"),
      btnScooter: q("btnScooter"),
      btnFlipHandle: q("btnFlipHandle"),
      btnReadSignSim: q("btnReadSignSim"),
      btnOpenDoor: q("btnOpenDoor"),
      headYawSlider: q("headYawSlider"),
      headYawVal: q("headYawVal"),
      // Camera controls
      btnStartCam: q("btnStartCam"),
      btnStopCam: q("btnStopCam"),
      btnReadSignCam: q("btnReadSignCam"),
      camFileInput: q("camFileInput"),
      camStatusMsg: q("camStatusMsg"),
      // Voice controls
      btnMic: q("btnMic"),
      btnMute: q("btnMute"),
      btnContrast: q("btnContrast"),
      // Settings drawer
      btnSettings: q("btnSettings"),
      btnCloseSettings: q("btnCloseSettings"),
      settingsDrawer: q("settingsDrawer"),
      languageSelect: q("languageSelect"),
      speedSlider: q("speedSlider"),
      speedLabel: q("speedLabel"),
      voiceProviderSelect: q("voiceProviderSelect"),
      visionModeSelect: q("visionModeSelect"),
      gnaniKeyInput: q("gnaniKeyInput"),
      sarvamKeyInput: q("sarvamKeyInput"),
      envStatusNote: q("envStatusNote"),
      btnSaveKeys: q("btnSaveKeys"),
      btnClearKeys: q("btnClearKeys"),
    };
  }

  _populateLanguages() {
    this.el.languageSelect.innerHTML = "";
    for (const lang of LANGUAGES) {
      const opt = document.createElement("option");
      opt.value = lang.code;
      opt.textContent = `${lang.native} — ${lang.label}`;
      this.el.languageSelect.appendChild(opt);
    }
    this.el.languageSelect.value = this.settings.languageCode;
    this.el.gnaniKeyInput.value = this.settings.gnaniKey;
    this.el.sarvamKeyInput.value = this.settings.sarvamKey;
  }

  _bindUI() {
    this.el.tabSim.addEventListener("click", () => this._switchMode("simulator"));
    this.el.tabCam.addEventListener("click", () => this._switchMode("camera"));

    this.el.btnAutoWalk.addEventListener("click", () => {
      this.simulator.toggleAutoWalk();
      this.el.btnAutoWalk.textContent = this.simulator.state.autoWalking
        ? "Pause Walk"
        : "Auto-Walk";
    });
    this.el.btnResetWalk.addEventListener("click", () => {
      this.audio.stopAll();
      this.simulator.resetWalk();
      this.el.headYawSlider.value = "0";
      this.el.headYawVal.textContent = "0°";
      this.el.btnAutoWalk.textContent = "Auto-Walk";
    });
    this.el.btnOpenDrain.addEventListener("click", () =>
      this.simulator.triggerHazard("open_drain")
    );
    this.el.btnScooter.addEventListener("click", () =>
      this.simulator.triggerHazard("scooter")
    );
    this.el.btnFlipHandle.addEventListener("click", () =>
      this.simulator.toggleHandleSide()
    );
    this.el.btnReadSignSim.addEventListener("click", () =>
      this._readSignboard(this.simulator.getSignboardSnapshotDataUrl(), "Asha Clinic — आशा क्लिनिक entrance signboard ahead.")
    );

    this.el.headYawSlider.addEventListener("input", (e) => {
      const val = Number(e.target.value);
      this.el.headYawVal.textContent = `${val}°`;
      this.simulator.setHeadYaw(val);
    });

    document.querySelectorAll("[data-jump]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const m = Number(btn.getAttribute("data-jump"));
        this.audio.stopAll();
        this.el.headYawSlider.value = "0";
        this.el.headYawVal.textContent = "0°";
        this.simulator.jumpToDistance(m);
      });
    });

    document.querySelectorAll("[data-yaw]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const yaw = Number(btn.getAttribute("data-yaw"));
        this.el.headYawSlider.value = String(yaw);
        this.el.headYawVal.textContent = `${yaw}°`;
        this.simulator.setHeadYaw(yaw);
      });
    });

    document.querySelectorAll("[data-hand]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const dir = btn.getAttribute("data-hand");
        const delta = {
          left: [-0.08, 0],
          right: [0.08, 0],
          up: [0, -0.07],
          down: [0, 0.07],
        }[dir];
        if (delta) this.simulator.nudgeHand(delta[0], delta[1]);
      });
    });
    this.el.btnOpenDoor?.addEventListener("click", () => {
      this.simulator.openDoor();
    });

    document.querySelectorAll("[data-query]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const q = btn.getAttribute("data-query");
        this._handleVoiceCommand(q, "quick_button");
      });
    });

    // Camera mode controls
    this.el.btnStartCam.addEventListener("click", async () => {
      this.el.camStatusMsg.textContent = "Starting camera...";
      const res = await this.camera.startCamera();
      this.el.camStatusMsg.textContent = res.ok
        ? "Live camera active (offline OpenCV running)."
        : `Camera unavailable: ${res.error}. Try sample test scenes below.`;
    });
    this.el.btnStopCam.addEventListener("click", () => {
      this.camera.stop();
      this.el.camStatusMsg.textContent = "Camera stopped.";
    });
    this.el.btnReadSignCam.addEventListener("click", () => {
      const url = this.camera.getCurrentDataUrl();
      if (!url) {
        this._logAndSpeak("Start the camera or load a test image first.", 1);
        return;
      }
      this._readSignboard(url, "Signboard reading requires Sarvam Vision API key when live.");
    });

    document.querySelectorAll("[data-sample]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const kind = btn.getAttribute("data-sample");
        this.el.camStatusMsg.textContent = `Running OpenCV on sample '${kind}' frame...`;
        await this.camera.loadSample(kind);
        this.el.camStatusMsg.textContent = `Sample '${kind}' analyzed locally with OpenCV.`;
      });
    });

    this.el.camFileInput.addEventListener("change", async (e) => {
      const file = e.target.files?.[0];
      if (!file) return;
      await this.camera.loadUploadedFile(file);
      this.el.camStatusMsg.textContent = `Analyzed uploaded frame: ${file.name}`;
    });

    // Voice, Audio & Settings
    this.el.btnMic.addEventListener("click", () => this.voice.toggleListening());
    this.el.btnMute.addEventListener("click", () => {
      this.settings.muted = !this.settings.muted;
      if (this.settings.muted) this.audio.stopAll();
      this.el.btnMute.textContent = this.settings.muted ? "Unmute Voice" : "Mute Voice";
      this._syncSettingsToEngines();
    });
    this.el.btnContrast.addEventListener("click", () => {
      this.settings.highContrast = !this.settings.highContrast;
      document.body.classList.toggle("high-contrast", this.settings.highContrast);
    });

    this.el.btnSettings.addEventListener("click", () =>
      this.el.settingsDrawer.classList.add("open")
    );
    this.el.btnCloseSettings.addEventListener("click", () =>
      this.el.settingsDrawer.classList.remove("open")
    );

    this.el.languageSelect.addEventListener("change", (e) => {
      this.settings.languageCode = e.target.value;
      this._syncSettingsToEngines();
      this.simulator.evaluateNow("How far away is it now?");
    });
    this.el.speedSlider.addEventListener("input", (e) => {
      this.settings.speed = Number(e.target.value);
      this.el.speedLabel.textContent = `${this.settings.speed.toFixed(2)}x`;
      this._syncSettingsToEngines();
    });
    this.el.voiceProviderSelect.addEventListener("change", (e) => {
      this.settings.voiceProvider = e.target.value;
      this._syncSettingsToEngines();
    });
    this.el.visionModeSelect.addEventListener("change", (e) => {
      this.settings.visionMode = e.target.value;
    });

    this.el.btnSaveKeys.addEventListener("click", () => {
      this.settings.gnaniKey = this.el.gnaniKeyInput.value.trim();
      this.settings.sarvamKey = this.el.sarvamKeyInput.value.trim();
      sessionStorage.setItem("dhwani_gnani_key", this.settings.gnaniKey);
      sessionStorage.setItem("dhwani_sarvam_key", this.settings.sarvamKey);
      if (this.settings.gnaniKey && this.settings.voiceProvider === "offline") {
        this.settings.voiceProvider = "gnani";
        this.el.voiceProviderSelect.value = "gnani";
      }
      if (this.settings.sarvamKey && this.settings.visionMode === "offline") {
        this.settings.visionMode = "hybrid";
        this.el.visionModeSelect.value = "hybrid";
      }
      this._syncSettingsToEngines();
      this.el.settingsDrawer.classList.remove("open");
    });

    this.el.btnClearKeys.addEventListener("click", () => {
      this.settings.gnaniKey = "";
      this.settings.sarvamKey = "";
      this.el.gnaniKeyInput.value = "";
      this.el.sarvamKeyInput.value = "";
      sessionStorage.removeItem("dhwani_gnani_key");
      sessionStorage.removeItem("dhwani_sarvam_key");
      this._syncSettingsToEngines();
    });

    // Keyboard shortcuts for accessibility
    window.addEventListener("keydown", (e) => {
      if (["INPUT", "SELECT", "TEXTAREA"].includes(document.activeElement?.tagName)) return;
      if (this.mode !== "simulator") return;
      if (e.key === "ArrowUp" || e.key === "w" || e.key === "W") {
        e.preventDefault();
        this.simulator.jumpToDistance(Math.max(0.9, this.simulator.state.distanceM - 1.5));
      } else if (e.key === "ArrowDown" || e.key === "s" || e.key === "S") {
        e.preventDefault();
        this.simulator.jumpToDistance(Math.min(50, this.simulator.state.distanceM + 1.5));
      } else if (e.key === "ArrowLeft" || e.key === "a" || e.key === "A") {
        const next = Math.max(-45, this.simulator.state.headYawDeg - 8);
        this.el.headYawSlider.value = String(next);
        this.el.headYawVal.textContent = `${next}°`;
        this.simulator.setHeadYaw(next);
      } else if (e.key === "ArrowRight" || e.key === "d" || e.key === "D") {
        const next = Math.min(45, this.simulator.state.headYawDeg + 8);
        this.el.headYawSlider.value = String(next);
        this.el.headYawVal.textContent = `${next}°`;
        this.simulator.setHeadYaw(next);
      } else if (e.key === "h" || e.key === "H") {
        this.simulator.triggerHazard("open_drain");
      } else if (e.key === " ") {
        e.preventDefault();
        this.voice.toggleListening();
      }
    });
  }

  _switchMode(mode) {
    this.mode = mode;
    this.audio.stopAll();
    const isSim = mode === "simulator";
    this.el.tabSim.classList.toggle("active", isSim);
    this.el.tabCam.classList.toggle("active", !isSim);
    this.el.simView.classList.toggle("hidden", !isSim);
    this.el.camView.classList.toggle("hidden", isSim);

    if (isSim) {
      this.camera.stop();
      this.simulator.start();
    } else {
      this.simulator.stop();
    }
  }

  _syncSettingsToEngines() {
    this.audio.configure({
      languageCode: this.settings.languageCode,
      speed: this.settings.speed,
      provider: this.settings.voiceProvider,
      muted: this.settings.muted,
      gnaniKey: this.settings.gnaniKey,
      sarvamKey: this.settings.sarvamKey,
    });
    this.voice.configure({
      languageCode: this.settings.languageCode,
      provider: this.settings.voiceProvider,
      gnaniKey: this.settings.gnaniKey,
      sarvamKey: this.settings.sarvamKey,
    });
  }

  async _fetchProviderStatus() {
    try {
      const resp = await fetch("/api/providers/status");
      if (!resp.ok) return;
      const st = await resp.json();
      const notes = ["Offline OpenCV + Browser Speech ready."];
      if (st.gnani_env_configured) notes.push("Gnani .env key detected.");
      if (st.sarvam_env_configured) notes.push("Sarvam .env key detected.");
      this.el.envStatusNote.textContent = notes.join(" ");

      if (this.settings.voiceProvider === "offline") {
        if (st.gnani_env_configured && st.sarvam_env_configured) {
          this.settings.voiceProvider = "auto";
        } else if (st.gnani_env_configured) {
          this.settings.voiceProvider = "gnani";
        } else if (st.sarvam_env_configured) {
          this.settings.voiceProvider = "sarvam";
        }
        this.el.voiceProviderSelect.value = this.settings.voiceProvider;
      }
      if (this.settings.visionMode === "offline" && st.sarvam_env_configured) {
        this.settings.visionMode = "hybrid";
        this.el.visionModeSelect.value = "hybrid";
      }
      this._syncSettingsToEngines();
    } catch {
      this.el.envStatusNote.textContent = "Running in standalone offline PWA mode.";
    }
  }

  _handleVoiceCommand(transcript, source) {
    this._appendLog("USER", `"${transcript}" (${source})`);
    const lower = transcript.toLowerCase();
    if (/open\s*door|push\s*door|खोलो/.test(lower) && this.mode === "simulator") {
      this.simulator.openDoor();
      return;
    }
    if (/sign|board|read|लिखा|बोर्ड/.test(lower)) {
      const imgUrl =
        this.mode === "simulator"
          ? this.simulator.getSignboardSnapshotDataUrl()
          : this.camera.getCurrentDataUrl();
      if (imgUrl) {
        this._readSignboard(imgUrl, "Asha Clinic signboard detected ahead.");
      }
      return;
    }

    if (this.mode === "simulator") {
      this.simulator.evaluateNow(transcript);
    } else {
      this.camera.analyzeCurrentFrame(transcript);
    }
  }

  async _readSignboard(imageDataUrl, offlineFallbackText) {
    if (this.settings.visionMode !== "offline" && navigator.onLine) {
      try {
        const headers = { "Content-Type": "application/json" };
        if (this.settings.sarvamKey) headers["X-Sarvam-Key"] = this.settings.sarvamKey;
        const resp = await fetch("/api/vision/sarvam", {
          method: "POST",
          headers,
          body: JSON.stringify({
            image_base64: imageDataUrl,
            language_code: this.settings.languageCode,
          }),
        });
        if (resp.ok) {
          const data = await resp.json();
          const summary = data.spoken_summary || data.sign_text || offlineFallbackText;
          this._logAndSpeak(summary, 1, "Sarvam Vision");
          return;
        }
      } catch {}
    }
    this._logAndSpeak(offlineFallbackText, 1, "Local Sign Hint");
  }

  _onSimulatorUpdate({ simState, response }) {
    this._updateHudFromResponse(response);
    this.el.btnAutoWalk.textContent = simState.autoWalking ? "Pause Walk" : "Auto-Walk";
    const yawRounded = Math.round(simState.headYawDeg);
    this.el.headYawSlider.value = String(yawRounded);
    this.el.headYawVal.textContent = `${yawRounded}°`;
    this.el.hudDistance.textContent =
      response.lost_sight_active
        ? "PAUSED"
        : `${simState.distanceM.toFixed(1)} m`;
    this.el.hudLatency.textContent = "3D WebGL + Local CV";
  }

  _onCameraUpdate({ vision, response }) {
    this._updateHudFromResponse(response);
    this.el.hudDistance.textContent = vision.door?.visible
      ? `${vision.door.distance_m} m`
      : "No door lock";
    this.el.hudLatency.textContent = `${vision.processing_ms} ms (${vision.source})`;
  }

  _updateHudFromResponse(response) {
    this.el.hudStage.textContent = STAGE_LABELS[response.stage] || response.stage;
    this.el.hudBanner.classList.toggle("hazard-active", Boolean(response.active_hazard?.severity === "critical"));
    this.el.hudBanner.classList.toggle("lost-active", Boolean(response.lost_sight_active));

    for (const cue of response.cues || []) {
      const spoken = this.audio.enqueueCue(cue);
      this._updateCueDisplay(cue, spoken);
      this._appendLog(`P${cue.priority}`, spoken);
    }
  }

  _logAndSpeak(text, priority = 1, sourceTag = "Dhwani") {
    this.audio.speakDirect(text, priority, 0, priority === 0);
    this._updateCueDisplay({ priority, pan: 0 }, text);
    this._appendLog(sourceTag, text);
  }

  _updateCueDisplay(cue, spokenText) {
    const pLabels = {
      0: "P0 · HAZARD",
      1: "P1 · QUERY / VIEW",
      2: "P2 · LAST METRE",
      3: "P3 · ROUTE",
    };
    this.el.hudPriority.textContent = pLabels[cue.priority] || "CUE";
    this.el.hudPriority.dataset.priority = String(cue.priority ?? 3);
    this.el.hudSpokenText.textContent = spokenText;

    const pan = Number(cue.pan || 0);
    this.el.hudPanLeft.classList.toggle("active", pan < -0.2);
    this.el.hudPanCenter.classList.toggle("active", Math.abs(pan) <= 0.2);
    this.el.hudPanRight.classList.toggle("active", pan > 0.2);
  }

  _onAudioStatus(status) {
    if (status.activeTtsEngine) {
      const labels = {
        gnani: "Voice: Gnani Timbre",
        sarvam: "Voice: Sarvam Bulbul",
        offline_browser: "Voice: Offline Speech",
        offline_fallback: "Voice: Offline Fallback",
      };
      this.el.hudEngineBadge.textContent = labels[status.activeTtsEngine] || status.activeTtsEngine;
    }
  }

  _onMicState(st) {
    this.el.btnMic.classList.toggle("listening", Boolean(st.listening));
    this.el.btnMic.textContent = st.listening ? "Listening..." : "Ask Dhwani (Mic)";
    if (st.error) {
      this._appendLog("MIC", st.error);
    }
  }

  _appendLog(tag, message) {
    const first = this.el.transcriptLog.firstElementChild;
    if (first && first.dataset.msg === `${tag}:${message}`) return;
    const li = document.createElement("li");
    li.dataset.msg = `${tag}:${message}`;
    li.innerHTML = `<span class="log-tag">${tag}</span> <span></span>`;
    li.querySelector("span:last-child").textContent = message;
    this.el.transcriptLog.prepend(li);
    while (this.el.transcriptLog.children.length > 14) {
      this.el.transcriptLog.lastElementChild.remove();
    }
  }

  _registerServiceWorker() {
    if ("serviceWorker" in navigator) {
      navigator.serviceWorker.register("/sw.js").catch(() => {});
    }
  }
}

window.addEventListener("DOMContentLoaded", () => {
  window.dhwaniApp = new DhwaniApp();
});
