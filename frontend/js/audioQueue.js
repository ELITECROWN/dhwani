/**
 * Priority speech & spatial stereo earcon manager for Dhwani's open-ear earpiece.
 * Priorities: P0 Critical Hazard (interrupts immediately) > P1 Query/Lost > P2 Handle > P3 Route.
 */

import { formatCueText } from "./i18n.js";

export class AudioQueue {
  constructor(onStatusChange = () => {}) {
    this.onStatusChange = onStatusChange;
    this.languageCode = "en-IN";
    this.speed = 1.0;
    this.provider = "offline"; // "offline" | "gnani" | "sarvam" | "auto"
    this.muted = false;
    this.gnaniKey = "";
    this.sarvamKey = "";

    this._audioCtx = null;
    this._currentAudio = null;
    this._abortController = null;
    this._offlineTimer = null;
    this._generation = 0;
    this._queue = [];
    this._isSpeaking = false;
    this._currentPriority = 99;
    this._lastSpokenByText = new Map();
  }

  configure({ languageCode, speed, provider, muted, gnaniKey, sarvamKey }) {
    if (languageCode !== undefined) this.languageCode = languageCode;
    if (speed !== undefined) this.speed = Number(speed) || 1.0;
    if (provider !== undefined) this.provider = provider;
    if (muted !== undefined) this.muted = Boolean(muted);
    if (gnaniKey !== undefined) this.gnaniKey = gnaniKey.trim();
    if (sarvamKey !== undefined) this.sarvamKey = sarvamKey.trim();
  }

  _ensureAudioCtx() {
    if (!this._audioCtx && typeof window !== "undefined") {
      const Ctx = window.AudioContext || window.webkitAudioContext;
      if (Ctx) this._audioCtx = new Ctx();
    }
    if (this._audioCtx && this._audioCtx.state === "suspended") {
      this._audioCtx.resume().catch(() => {});
    }
    return this._audioCtx;
  }

  playEarcon(kind = "cue", pan = 0) {
    if (this.muted) return;
    const ctx = this._ensureAudioCtx();
    if (!ctx) return;

    const now = ctx.currentTime;
    const panner = ctx.createStereoPanner ? ctx.createStereoPanner() : null;
    if (panner) {
      panner.pan.value = Math.max(-1, Math.min(1, pan));
      panner.connect(ctx.destination);
    }
    const target = panner || ctx.destination;

    const beep = (freq, startOffset, duration, gainVal, type = "sine") => {
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = type;
      osc.frequency.setValueAtTime(freq, now + startOffset);
      gain.gain.setValueAtTime(0.0001, now + startOffset);
      gain.gain.exponentialRampToValueAtTime(gainVal, now + startOffset + 0.015);
      gain.gain.exponentialRampToValueAtTime(0.0001, now + startOffset + duration);
      osc.connect(gain);
      gain.connect(target);
      osc.start(now + startOffset);
      osc.stop(now + startOffset + duration + 0.02);
    };

    if (kind === "hazard") {
      beep(880, 0.0, 0.11, 0.18, "triangle");
      beep(660, 0.13, 0.14, 0.2, "triangle");
    } else if (kind === "aligned") {
      beep(587.33, 0.0, 0.09, 0.12, "sine");
      beep(880.0, 0.1, 0.14, 0.14, "sine");
    } else if (kind === "lost") {
      beep(440, 0.0, 0.12, 0.1, "sine");
      beep(349.23, 0.14, 0.14, 0.1, "sine");
    } else {
      beep(523.25, 0.0, 0.07, 0.08, "sine");
    }
  }

  stopAll() {
    this._generation += 1;
    this._queue = [];
    if (this._abortController) {
      this._abortController.abort();
      this._abortController = null;
    }
    if (this._offlineTimer) {
      clearTimeout(this._offlineTimer);
      this._offlineTimer = null;
    }
    if (this._currentAudio) {
      this._currentAudio.onended = null;
      this._currentAudio.onerror = null;
      this._currentAudio.pause();
      this._currentAudio.src = "";
      this._currentAudio = null;
    }
    if (typeof window !== "undefined" && "speechSynthesis" in window) {
      window.speechSynthesis.cancel();
    }
    this._isSpeaking = false;
    this._currentPriority = 99;
  }

  enqueueCue(cue) {
    const text = formatCueText(cue, this.languageCode);
    const now = performance.now();
    const lastTs = this._lastSpokenByText.get(text) || 0;
    if (!cue.interrupt && now - lastTs < 2500) {
      return text;
    }
    this._lastSpokenByText.set(text, now);

    const item = {
      text,
      priority: Number(cue.priority ?? 3),
      pan: Number(cue.pan ?? 0),
      interrupt: Boolean(cue.interrupt),
      cueType: cue.cue_type || "cue",
    };

    if (item.interrupt || (this._isSpeaking && item.priority < this._currentPriority)) {
      this.stopAll();
      if (item.priority === 0 && navigator.vibrate) {
        navigator.vibrate([180, 70, 180]);
      }
      this._queue.unshift(item);
      this._pump();
    } else {
      // Replace stale queued route updates (P3) or hand nudges (P2) so speech never lags behind
      if (item.priority === 3) {
        this._queue = this._queue.filter((q) => q.priority !== 3);
      } else if (item.cueType === "move_hand") {
        this._queue = this._queue.filter((q) => q.cueType !== "move_hand");
      }
      this._queue.push(item);
      this._queue.sort((a, b) => a.priority - b.priority);
      if (!this._isSpeaking) {
        this._pump();
      }
    }
    return text;
  }

  speakDirect(text, priority = 1, pan = 0, interrupt = false) {
    return this.enqueueCue({
      priority,
      pan,
      interrupt,
      cue_type: "direct",
      text_en: text,
      params: {},
    });
  }

  async _pump() {
    if (this._isSpeaking || this._queue.length === 0) return;
    const next = this._queue.shift();
    if (!next) return;

    const gen = this._generation;
    this._isSpeaking = true;
    this._currentPriority = next.priority;

    if (next.priority === 0) {
      this.playEarcon("hazard", next.pan);
    } else if (next.cueType === "hand_aligned" || next.cueType === "door_opened") {
      this.playEarcon("aligned", next.pan);
    } else if (next.cueType === "lost_sight") {
      this.playEarcon("lost", next.pan);
    } else {
      this.playEarcon("cue", next.pan);
    }

    this.onStatusChange({ speaking: true, text: next.text, priority: next.priority });

    if (this.muted) {
      this._finishItem(gen);
      return;
    }

    const useCloud = this.provider !== "offline";
    if (useCloud && navigator.onLine) {
      const ok = await this._tryCloudTTS(next.text, gen);
      if (gen !== this._generation) return;
      if (ok) {
        this._finishItem(gen);
        return;
      }
    }

    if (gen !== this._generation) return;
    await this._speakOfflineBrowser(next.text, gen);
    if (gen !== this._generation) return;
    this._finishItem(gen);
  }

  _finishItem(gen) {
    if (gen !== this._generation) return;
    this._isSpeaking = false;
    this._currentPriority = 99;
    this.onStatusChange({ speaking: false });
    if (this._queue.length > 0) {
      this._pump();
    }
  }

  async _tryCloudTTS(text, gen) {
    try {
      const headers = { "Content-Type": "application/json" };
      if (this.gnaniKey) headers["X-Gnani-Key"] = this.gnaniKey;
      if (this.sarvamKey) headers["X-Sarvam-Key"] = this.sarvamKey;

      const controller = new AbortController();
      this._abortController = controller;

      const resp = await fetch("/api/voice/tts", {
        method: "POST",
        headers,
        signal: controller.signal,
        body: JSON.stringify({
          text,
          language_code: this.languageCode,
          speed: this.speed,
          provider: this.provider,
        }),
      });
      if (this._abortController === controller) this._abortController = null;
      if (gen !== this._generation) return false;
      if (!resp.ok) {
        const providerUsed = "offline_fallback";
        this.onStatusChange({ activeTtsEngine: providerUsed });
        return false;
      }

      const used = resp.headers.get("X-Dhwani-TTS-Provider") || this.provider;
      this.onStatusChange({ activeTtsEngine: used });
      const blob = await resp.blob();
      if (gen !== this._generation) return false;
      const url = URL.createObjectURL(blob);

      return await new Promise((resolve) => {
        if (gen !== this._generation) {
          URL.revokeObjectURL(url);
          resolve(false);
          return;
        }
        const audio = new Audio(url);
        this._currentAudio = audio;
        audio.playbackRate = 1.0;
        const cleanup = (success) => {
          audio.onended = null;
          audio.onerror = null;
          URL.revokeObjectURL(url);
          if (this._currentAudio === audio) this._currentAudio = null;
          resolve(success);
        };
        audio.onended = () => cleanup(true);
        audio.onerror = () => cleanup(false);
        audio.play().catch(() => cleanup(false));
      });
    } catch {
      this._abortController = null;
      if (gen !== this._generation) return false;
      this.onStatusChange({ activeTtsEngine: "offline_fallback" });
      return false;
    }
  }

  _speakOfflineBrowser(text, gen) {
    if (gen !== this._generation) return Promise.resolve();
    this.onStatusChange({ activeTtsEngine: "offline_browser" });
    if (typeof window === "undefined" || !("speechSynthesis" in window)) {
      return Promise.resolve();
    }

    return new Promise((resolve) => {
      const synth = window.speechSynthesis;
      synth.cancel();
      const utter = new SpeechSynthesisUtterance(text);
      utter.lang = this.languageCode;
      utter.rate = Math.max(0.6, Math.min(1.9, this.speed));

      const voices = synth.getVoices();
      const langBase = this.languageCode.split("-")[0];
      const match =
        voices.find((v) => v.lang.toLowerCase() === this.languageCode.toLowerCase()) ||
        voices.find((v) => v.lang.toLowerCase().startsWith(langBase));
      if (match) utter.voice = match;

      let settled = false;
      const done = () => {
        if (!settled) {
          settled = true;
          if (this._offlineTimer) {
            clearTimeout(this._offlineTimer);
            this._offlineTimer = null;
          }
          resolve();
        }
      };
      utter.onend = done;
      utter.onerror = done;
      // Safety timeout in case headless/mobile browser stalls speech end event
      this._offlineTimer = setTimeout(done, Math.min(12000, Math.max(4000, text.length * 140)));
      synth.speak(utter);
    });
  }
}
