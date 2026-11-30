/**
 * Hands-free voice command capture supporting:
 * 1) Cloud regional STT via Gnani Prisma or Sarvam Saaras (when configured)
 * 2) Offline browser Web Speech Recognition fallback
 */

export class VoiceCommandController {
  constructor({ onTranscript, onStateChange }) {
    this.onTranscript = onTranscript;
    this.onStateChange = onStateChange;
    this.languageCode = "en-IN";
    this.provider = "offline";
    this.gnaniKey = "";
    this.sarvamKey = "";

    this._listening = false;
    this._recognition = null;
    this._mediaRecorder = null;
    this._mediaStream = null;
  }

  configure({ languageCode, provider, gnaniKey, sarvamKey }) {
    if (languageCode !== undefined) this.languageCode = languageCode;
    if (provider !== undefined) this.provider = provider;
    if (gnaniKey !== undefined) this.gnaniKey = gnaniKey.trim();
    if (sarvamKey !== undefined) this.sarvamKey = sarvamKey.trim();
  }

  get isListening() {
    return this._listening;
  }

  async toggleListening() {
    if (this._listening) {
      this.stop();
      return;
    }

    const canUseCloud =
      this.provider !== "offline" &&
      navigator.onLine &&
      (this.provider === "auto" ||
        (this.provider === "gnani" && this.gnaniKey) ||
        (this.provider === "sarvam" && this.sarvamKey));

    if (canUseCloud && navigator.mediaDevices?.getUserMedia) {
      const started = await this._startCloudRecording();
      if (started) return;
    }
    this._startBrowserSpeechRecognition();
  }

  stop() {
    this._listening = false;
    this.onStateChange({ listening: false });

    if (this._recognition) {
      try {
        this._recognition.stop();
      } catch {}
      this._recognition = null;
    }
    if (this._mediaRecorder && this._mediaRecorder.state !== "inactive") {
      try {
        this._mediaRecorder.stop();
      } catch {}
    }
    if (this._mediaStream) {
      this._mediaStream.getTracks().forEach((t) => t.stop());
      this._mediaStream = null;
    }
  }

  async _startCloudRecording() {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      this._mediaStream = stream;
      const chunks = [];
      const recorder = new MediaRecorder(stream);
      this._mediaRecorder = recorder;
      this._listening = true;
      this.onStateChange({ listening: true, mode: "cloud_stt" });

      recorder.ondataavailable = (ev) => {
        if (ev.data.size > 0) chunks.push(ev.data);
      };
      recorder.onstop = async () => {
        this._listening = false;
        this.onStateChange({ listening: false });
        stream.getTracks().forEach((t) => t.stop());

        const blob = new Blob(chunks, { type: recorder.mimeType || "audio/webm" });
        if (blob.size < 400) return;
        await this._sendToCloudSTT(blob);
      };

      recorder.start();
      // Auto-stop command snippet after 4.5s for hands-free ergonomics
      setTimeout(() => {
        if (recorder.state === "recording") recorder.stop();
      }, 4500);
      return true;
    } catch {
      return false;
    }
  }

  async _sendToCloudSTT(blob) {
    try {
      const form = new FormData();
      form.append("audio_file", blob, "command.webm");
      form.append("language_code", this.languageCode || "indic-auto");
      form.append("provider", this.provider);

      const headers = {};
      if (this.gnaniKey) headers["X-Gnani-Key"] = this.gnaniKey;
      if (this.sarvamKey) headers["X-Sarvam-Key"] = this.sarvamKey;

      const resp = await fetch("/api/voice/stt", {
        method: "POST",
        headers,
        body: form,
      });
      if (!resp.ok) {
        this.onStateChange({ error: "Cloud STT unavailable; try browser voice or quick buttons." });
        return;
      }
      const data = await resp.json();
      if (data.transcript) {
        this.onTranscript(data.transcript, data.provider);
      }
    } catch {
      this.onStateChange({ error: "Voice transcription failed offline." });
    }
  }

  _startBrowserSpeechRecognition() {
    const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SR) {
      this.onStateChange({
        listening: false,
        error: "Browser speech recognition is unavailable here. Use Gnani/Sarvam STT or quick voice command buttons.",
      });
      return;
    }

    const rec = new SR();
    rec.lang = this.languageCode || "en-IN";
    rec.interimResults = false;
    rec.maxAlternatives = 1;
    this._recognition = rec;
    this._listening = true;
    this.onStateChange({ listening: true, mode: "browser_stt" });

    rec.onresult = (ev) => {
      const transcript = ev.results?.[0]?.[0]?.transcript?.trim();
      if (transcript) {
        this.onTranscript(transcript, "browser_speech");
      }
    };
    rec.onerror = (ev) => {
      this.onStateChange({ listening: false, error: `Mic note: ${ev.error}` });
    };
    rec.onend = () => {
      this._listening = false;
      this.onStateChange({ listening: false });
    };
    rec.start();
  }
}
