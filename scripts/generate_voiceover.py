import asyncio
import os
import subprocess
import sys
import wave
import imageio_ffmpeg
import edge_tts

sys.path.insert(0, os.getcwd())

from backend.config import get_settings
from backend.voice.gnani_client import GnaniVoiceClient

FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
OUT_DIR = os.path.join(os.getcwd(), "video_production")
os.makedirs(OUT_DIR, exist_ok=True)

VOICE_NARRATOR = "en-IN-NeerjaExpressiveNeural"

SEGMENTS = [
    # Phase 1: Problem & Architecture (0:00 - 0:30)
    {
        "id": "s1_problem",
        "engine": "edge",
        "voice": VOICE_NARRATOR,
        "rate": "+0%",
        "text": "For millions of blind and low-vision pedestrians, getting to a clinic isn't just about GPS. Maps stop at the street—leaving the hardest part unsolved: the last few metres.",
        "sub": "For millions of blind and low-vision pedestrians, getting to a clinic isn't just about GPS. Maps stop at the street—leaving the hardest part unsolved: the last few metres."
    },
    {
        "id": "s2_solution",
        "engine": "edge",
        "voice": VOICE_NARRATOR,
        "rate": "+0%",
        "text": "Meet Dhwani. Using a lightweight clip-on camera, an open-ear earpiece, and the smartphone they already own, Dhwani gives every path a voice—keeping added hardware under four thousand rupees while working alongside a white cane.",
        "sub": "Meet Dhwani. Using a lightweight clip-on camera, an open-ear earpiece, and the smartphone they already own, Dhwani gives every path a voice—keeping added hardware under ₹4,000 while working alongside a white cane."
    },
    # API Config & Hindi Regional Switch
    {
        "id": "s3_api_hindi_intro",
        "engine": "edge",
        "voice": VOICE_NARRATOR,
        "rate": "+2%",
        "text": "Built for everyday India, Dhwani integrates live Gnani and Sarvam voice and vision APIs—while keeping core hazard safety offline. Let's switch spoken directions into Hindi for this walk to Asha Clinic.",
        "sub": "Built for everyday India, Dhwani integrates Gnani & Sarvam APIs while keeping hazard safety offline. Switching directions to Hindi."
    },
    {
        "id": "app_50m_hi",
        "engine": "gnani",
        "lang": "hi-IN",
        "speed": 1.0,
        "text": "क्लीनिक का प्रवेश द्वार लगभग पचास मीटर दूरी पे है। सीधे रास्ते पे चलते रहें।",
        "sub": "Dhwani (Gnani Hindi): 'क्लीनिक का प्रवेश द्वार लगभग 50 मीटर दूरी पे है। सीधे रास्ते पे चलते रहें।' (50m ahead)"
    },
    # Shot 1: Auto-Walk
    {
        "id": "s4_autowalk_intro",
        "engine": "edge",
        "voice": VOICE_NARRATOR,
        "rate": "+2%",
        "text": "In this first-person 3D simulation, Dhwani tracks the route down the tactile footpath and transitions seamlessly from map distance to visual camera lock as the entrance nears.",
        "sub": "First-person 3D simulation tracking the tactile path from 50m GPS route to visual camera door lock."
    },
    {
        "id": "app_20m_hi",
        "engine": "gnani",
        "lang": "hi-IN",
        "speed": 1.0,
        "text": "लगभग बीस मीटर दूरी पे है।",
        "sub": "Dhwani (Gnani Hindi): 'लगभग 20 मीटर दूरी पे है।' (About 20m to go)"
    },
    {
        "id": "app_10m_hi",
        "engine": "gnani",
        "lang": "hi-IN",
        "speed": 1.0,
        "text": "दरवाज़ा लगभग दस मीटर दूरी पे है, हल्का बाईं ओर।",
        "sub": "Dhwani (Gnani Hindi): 'दरवाज़ा लगभग 10 मीटर दूरी पे है, हल्का बाईं ओर।' (Door ~10m slightly left)"
    },
    # Shot 2: Sarvam Vision & Query
    {
        "id": "s5_sarvam_intro",
        "engine": "edge",
        "voice": VOICE_NARRATOR,
        "rate": "+2%",
        "text": "Using Sarvam Vision AI, Dhwani inspects the entrance signboard and bilingual surroundings aloud, and answers hands-free voice queries whenever the traveler asks.",
        "sub": "Live Sarvam Vision API reads bilingual Indian signboards and responds to hands-free queries."
    },
    {
        "id": "app_sarvam_hi",
        "engine": "gnani",
        "lang": "hi-IN",
        "speed": 1.0,
        "text": "सामने आशा क्लिनिक का प्रवेश द्वार है। लगभग दस मीटर और बाकी है, सीधे आगे।",
        "sub": "Sarvam Vision + Gnani Hindi: 'सामने आशा क्लिनिक का प्रवेश द्वार है। लगभग 10 मीटर और बाकी है।'"
    },
    # Shot 3: Hazard Preemption (Drain + Scooter)
    {
        "id": "s6_hazard_intro",
        "engine": "edge",
        "voice": VOICE_NARRATOR,
        "rate": "+2%",
        "text": "Safety always takes top priority. When an open drain or parked scooter suddenly appears ahead, critical alerts preempt routine speech with stereo directional cues.",
        "sub": "P0 Critical Hazard Preemption: Open drain & parked scooter alerts override routine directions."
    },
    {
        "id": "app_drain_hi",
        "engine": "gnani",
        "lang": "hi-IN",
        "speed": 1.05,
        "text": "रुकिए! खुली नाली सीधे आगे है।",
        "sub": "Dhwani [P0 HAZARD]: 'रुकिए! खुली नाली सीधे आगे है।' (Stop. Open drain ahead)"
    },
    {
        "id": "app_scooter_hi",
        "engine": "gnani",
        "lang": "hi-IN",
        "speed": 1.05,
        "text": "रुकिए! स्कूटर आपकी बाईं ओर है।",
        "sub": "Dhwani [P0 HAZARD]: 'रुकिए! स्कूटर आपकी बाईं ओर है।' (Stop. Parked scooter to your left)"
    },
    # Shot 4: Lost-Sight Pause & Recovery
    {
        "id": "s7_lost_intro",
        "engine": "edge",
        "voice": VOICE_NARRATOR,
        "rate": "+2%",
        "text": "If the user looks away and loses camera sight of the door, Dhwani immediately pauses distance updates—and resumes as soon as it returns.",
        "sub": "Lost-Sight Protection: Distance updates pause immediately when the door leaves camera view."
    },
    {
        "id": "app_lost_hi",
        "engine": "gnani",
        "lang": "hi-IN",
        "speed": 1.0,
        "text": "दरवाज़ा कैमरे से ओझल हो गया है। दोबारा दिखने तक दूरी बताना रोक रहा हूँ।",
        "sub": "Dhwani [P1 PAUSED]: 'दरवाज़ा कैमरे से ओझल हो गया है। दोबारा दिखने तक दूरी बताना रोक रहा हूँ।'"
    },
    {
        "id": "app_resumed_hi",
        "engine": "gnani",
        "lang": "hi-IN",
        "speed": 1.0,
        "text": "दरवाज़ा फिर से दिख रहा है। लगभग तीन मीटर दूरी पे है।",
        "sub": "Dhwani: 'दरवाज़ा फिर से दिख रहा है। लगभग 3 मीटर दूरी पे है।' (Door back in view)"
    },
    # Shot 5: Last Metre — Handle, Hand Alignment, Open Door Wide
    {
        "id": "s8_last_metre_intro",
        "engine": "edge",
        "voice": VOICE_NARRATOR,
        "rate": "+2%",
        "text": "At the final metre, Dhwani announces the handle side and waist height, guides the user's reaching hand right onto the brass handle, and opens the door cleanly.",
        "sub": "Last-Metre Precision: Handle side, waist height, reaching-hand vectors, and full door opening."
    },
    {
        "id": "app_1m_hi",
        "engine": "gnani",
        "lang": "hi-IN",
        "speed": 1.0,
        "text": "आप लगभग एक मीटर दूरी पे हैं। हैंडल दरवाज़े के दाएँ तरफ, कमर की ऊँचाई पे है।",
        "sub": "Dhwani: 'आप लगभग एक मीटर दूरी पे हैं। हैंडल दरवाज़े के दाएँ तरफ, कमर की ऊँचाई पे है।'"
    },
    {
        "id": "app_hand_right_hi",
        "engine": "gnani",
        "lang": "hi-IN",
        "speed": 1.0,
        "text": "अपना हाथ थोड़ा दाईं ओर ले जाएँ।",
        "sub": "Dhwani: 'अपना हाथ थोड़ा दाईं ओर ले जाएँ।' (Move hand right)"
    },
    {
        "id": "app_hand_aligned_hi",
        "engine": "gnani",
        "lang": "hi-IN",
        "speed": 1.0,
        "text": "आपका हाथ हैंडल पे है। दरवाज़ा खोलने के लिए आगे धकेलें।",
        "sub": "Dhwani: 'आपका हाथ हैंडल पे है। दरवाज़ा खोलने के लिए आगे धकेलें।' (Hand on handle)"
    },
    {
        "id": "app_door_open_hi",
        "engine": "gnani",
        "lang": "hi-IN",
        "speed": 1.0,
        "text": "दरवाज़ा खुल गया है। क्लीनिक के अंदर रास्ता आगे साफ़ है।",
        "sub": "Dhwani: 'दरवाज़ा खुल गया है। क्लीनिक के अंदर रास्ता आगे साफ़ है।' (Door open! Entrance clear)"
    },
    # Shot 6: Live Camera OpenCV + Closing
    {
        "id": "s9_closing",
        "engine": "edge",
        "voice": VOICE_NARRATOR,
        "rate": "+0%",
        "text": "Even with zero internet, Dhwani's offline OpenCV analyzer detects doorways, handles, hands, and ground drains on-device in milliseconds. Dhwani — Every Path Has a Voice.",
        "sub": "Offline OpenCV detects doors, handles, hands & drains on-device in milliseconds. Dhwani — Every Path Has a Voice."
    },
]

def probe_duration(wav_path):
    with wave.open(wav_path, "rb") as wf:
        return wf.getnframes() / float(wf.getframerate())

async def generate_segment(seg, gnani_client, gnani_key):
    wav_path = os.path.join(OUT_DIR, f"{seg['id']}.wav")
    if seg["engine"] == "edge":
        raw_mp3 = os.path.join(OUT_DIR, f"{seg['id']}.mp3")
        comm = edge_tts.Communicate(seg["text"], seg["voice"], rate=seg["rate"])
        await comm.save(raw_mp3)
        cmd = [FFMPEG, "-y", "-i", raw_mp3, "-ac", "2", "-ar", "44100", "-sample_fmt", "s16", wav_path]
        subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
    else:
        audio_bytes, mime = await gnani_client.synthesize_speech(
            text=seg["text"],
            language_code=seg["lang"],
            speed=seg["speed"],
            api_key=gnani_key,
        )
        raw_gnani = os.path.join(OUT_DIR, f"{seg['id']}_raw.wav")
        with open(raw_gnani, "wb") as f:
            f.write(audio_bytes)
        cmd = [FFMPEG, "-y", "-i", raw_gnani, "-ac", "2", "-ar", "44100", "-sample_fmt", "s16", wav_path]
        subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)

    dur = probe_duration(wav_path)
    print(f"[{seg['engine'].upper()}] {seg['id']}: {dur:.2f}s")
    return wav_path, dur

async def main():
    settings = get_settings()
    if not settings.gnani_api_key:
        raise RuntimeError("GNANI_API_KEY not found in environment!")
    gnani_client = GnaniVoiceClient()
    total = 0.0
    for seg in SEGMENTS:
        _, d = await generate_segment(seg, gnani_client, settings.gnani_api_key)
        total += d
    print(f"Pure speech duration: {total:.2f}s")

if __name__ == "__main__":
    asyncio.run(main())
