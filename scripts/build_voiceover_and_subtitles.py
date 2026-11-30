import json
import math
import os
import struct
import wave

PROD_DIR = os.path.join(os.getcwd(), "video_production")
SAMPLE_RATE = 44100

TIMELINE = [
    # (kind, earcon, filename, pre_s, post_s, sub_text)
    ("narrator", None, "s1_problem.wav", 0.5, 0.5, "For millions of blind and low-vision pedestrians, getting to a clinic isn't just about GPS. Maps stop at the street—leaving the hardest part unsolved: the last few metres."),
    ("narrator", None, "s2_solution.wav", 0.3, 0.8, "Meet Dhwani. Using a lightweight clip-on camera, an open-ear earpiece, and the smartphone they already own, Dhwani gives every path a voice—keeping added hardware under ₹4,000 while working alongside a white cane."),
    ("narrator", None, "s3_api_hindi_intro.wav", 0.4, 0.4, "Built for everyday India, Dhwani integrates Gnani & Sarvam APIs while keeping core hazard safety offline. Switching spoken directions to Hindi."),
    ("app", "cue", "app_50m_hi.wav", 0.25, 0.6, "Dhwani [Gnani Hindi]: 'क्लीनिक का प्रवेश द्वार लगभग 50 मीटर दूरी पे है। सीधे रास्ते पे चलते रहें।' (Clinic entrance ~50m ahead)"),
    ("narrator", None, "s4_autowalk_intro.wav", 0.3, 0.4, "In this first-person 3D simulation, Dhwani tracks the route down the tactile footpath and transitions seamlessly from map distance to visual camera lock."),
    ("app", "cue", "app_20m_hi.wav", 0.25, 0.6, "Dhwani [Gnani Hindi]: 'लगभग 20 मीटर दूरी पे है।' (About 20 metres to go)"),
    ("app", "cue", "app_10m_hi.wav", 0.3, 0.6, "Dhwani [Gnani Hindi]: 'दरवाज़ा लगभग 10 मीटर दूरी पे है, हल्का बाईं ओर।' (Door ~10m slightly left)"),
    ("narrator", None, "s5_sarvam_intro.wav", 0.3, 0.4, "Using Sarvam Vision AI, Dhwani inspects the entrance signboard and bilingual surroundings aloud, and answers hands-free voice queries on demand."),
    ("app", "cue", "app_sarvam_hi.wav", 0.25, 0.6, "Sarvam Vision + Gnani Hindi: 'सामने आशा क्लिनिक का प्रवेश द्वार है। लगभग 10 मीटर और बाकी है, सीधे आगे।'"),
    ("narrator", None, "s6_hazard_intro.wav", 0.3, 0.4, "Safety always takes top priority. When an open drain or parked scooter suddenly appears ahead, critical P0 alerts immediately interrupt routine speech."),
    ("app", "hazard", "app_drain_hi.wav", 0.2, 0.5, "Dhwani [P0 HAZARD]: 'रुकिए! खुली नाली सीधे आगे है।' (Stop. Open drain ahead)"),
    ("app", "hazard", "app_scooter_hi.wav", 0.3, 0.6, "Dhwani [P0 HAZARD · Left]: 'रुकिए! स्कूटर आपकी बाईं ओर है।' (Stop. Parked scooter to your left)"),
    ("narrator", None, "s7_lost_intro.wav", 0.3, 0.4, "If the user looks away and loses camera sight of the door, Dhwani immediately pauses distance updates—and resumes as soon as it returns."),
    ("app", "lost", "app_lost_hi.wav", 0.25, 0.5, "Dhwani [P1 PAUSED]: 'दरवाज़ा कैमरे से ओझल हो गया है। दोबारा दिखने तक दूरी बताना रोक रहा हूँ।' (Lost sight)"),
    ("app", "cue", "app_resumed_hi.wav", 0.3, 0.6, "Dhwani [P1 RESUMED]: 'दरवाज़ा फिर से दिख रहा है। लगभग 3 मीटर दूरी पे है।' (Door back in view)"),
    ("narrator", None, "s8_last_metre_intro.wav", 0.3, 0.4, "At the final metre, Dhwani announces the handle side and height, guides the reaching hand right onto the brass handle, and opens the door cleanly."),
    ("app", "cue", "app_1m_hi.wav", 0.25, 0.4, "Dhwani [P2]: 'आप लगभग एक मीटर दूरी पे हैं। हैंडल दरवाज़े के दाएँ तरफ, कमर की ऊँचाई पे है।'"),
    ("app", "cue", "app_hand_right_hi.wav", 0.25, 0.4, "Dhwani [P2]: 'अपना हाथ थोड़ा दाईं ओर ले जाएँ।' (Move hand right)"),
    ("app", "aligned", "app_hand_aligned_hi.wav", 0.25, 0.4, "Dhwani [P2 ALIGNED]: 'आपका हाथ हैंडल पे है। दरवाज़ा खोलने के लिए आगे धकेलें।' (Hand on handle)"),
    ("app", "aligned", "app_door_open_hi.wav", 0.25, 0.7, "Dhwani [DOOR OPEN]: 'दरवाज़ा खुल गया है। क्लीनिक के अंदर रास्ता आगे साफ़ है।' (Door opened wide)"),
    ("narrator", None, "s9_closing.wav", 0.4, 2.0, "Even with zero internet, Dhwani's offline OpenCV analyzer detects doorways, handles, hands, and open drains in milliseconds. Dhwani — Every Path Has a Voice."),
]

def get_duration(wav_path):
    with wave.open(wav_path, "rb") as wf:
        return wf.getnframes() / float(wf.getframerate())

def format_srt_time(seconds):
    millis = int((seconds - int(seconds)) * 1000)
    mins, secs = divmod(int(seconds), 60)
    hours, mins = divmod(mins, 60)
    return f"{hours:02d}:{mins:02d}:{secs:02d},{millis:03d}"

def render_earcon_bytes(kind):
    dur = 0.28 if kind in ("hazard", "lost", "aligned") else 0.14
    n_samples = int(dur * SAMPLE_RATE)
    buf = bytearray()

    def tone(t, freq, start, length, amp, tri=False):
        if t < start or t > start + length:
            return 0.0
        rel = (t - start) / length
        env = min(1.0, rel * 8) * min(1.0, (1.0 - rel) * 5)
        phase = (freq * t) % 1.0
        val = (4.0 * abs(phase - 0.5) - 1.0) if tri else math.sin(2.0 * math.pi * freq * t)
        return amp * env * val

    for i in range(n_samples):
        t = i / SAMPLE_RATE
        s = 0.0
        if kind == "hazard":
            s = tone(t, 880.0, 0.0, 0.11, 0.22, True) + tone(t, 660.0, 0.13, 0.14, 0.25, True)
        elif kind == "aligned":
            s = tone(t, 587.33, 0.0, 0.09, 0.16) + tone(t, 880.0, 0.10, 0.15, 0.18)
        elif kind == "lost":
            s = tone(t, 440.0, 0.0, 0.12, 0.14) + tone(t, 349.23, 0.14, 0.13, 0.14)
        else:
            s = tone(t, 523.25, 0.0, 0.09, 0.12)
        val = max(-32767, min(32767, int(s * 32767)))
        buf.extend(struct.pack("<hh", val, val))
    return bytes(buf), dur

def main():
    current_time = 0.0
    srt_entries = []
    audio_segments_info = []

    out_wav_path = os.path.join(os.getcwd(), "dhwani_voiceover.wav")
    with wave.open(out_wav_path, "wb") as out_wf:
        out_wf.setnchannels(2)
        out_wf.setsampwidth(2)
        out_wf.setframerate(SAMPLE_RATE)

        def write_silence(seconds):
            num_frames = int(seconds * SAMPLE_RATE)
            out_wf.writeframes(b"\x00" * (num_frames * 4))

        for i, (kind, earcon, fname, pre, post, sub_text) in enumerate(TIMELINE, 1):
            fpath = os.path.join(PROD_DIR, fname)
            dur = get_duration(fpath)

            write_silence(pre)
            current_time += pre

            if earcon:
                ec_bytes, ec_dur = render_earcon_bytes(earcon)
                out_wf.writeframes(ec_bytes)
                current_time += ec_dur

            start_time = current_time
            with wave.open(fpath, "rb") as in_wf:
                out_wf.writeframes(in_wf.readframes(in_wf.getnframes()))
            end_time = start_time + dur
            current_time = end_time

            write_silence(post)
            current_time += post

            srt_entries.append(
                f"{i}\n{format_srt_time(start_time)} --> {format_srt_time(end_time)}\n{sub_text}\n"
            )
            audio_segments_info.append({
                "index": i,
                "kind": kind,
                "earcon": earcon,
                "filename": fname,
                "start_time": round(start_time, 3),
                "end_time": round(end_time, 3),
                "duration": round(dur, 3),
                "sub_text": sub_text,
            })

    srt_path = os.path.join(os.getcwd(), "dhwani_subtitles.srt")
    with open(srt_path, "w", encoding="utf-8") as f:
        f.write("\n".join(srt_entries))

    manifest_path = os.path.join(PROD_DIR, "audio_timing.json")
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump({"total_duration": round(current_time, 3), "segments": audio_segments_info}, f, indent=2, ensure_ascii=False)

    print(f"Final audio assembled: {out_wav_path} (Duration: {current_time:.2f}s)")
    for s in audio_segments_info:
        print(f"  [{s['start_time']:6.2f}s -> {s['end_time']:6.2f}s] {s['filename']}")

if __name__ == "__main__":
    main()
