# Dhwani — Every Path Has a Voice

Dhwani is a smartphone-powered wearable navigation prototype built to guide blind and low-vision pedestrians across the full journey—including the critical **last few metres** to a door, its handle, and hand alignment—while working alongside a white cane.

## Key Capabilities

1. **Walk to Clinic Simulator (50 m → Door → Handle → Hand Reach)**
   - First-person 2.5D simulation modelling route guidance (`50m → 20m`), visual door approach (`10m slightly to your left`), close-range handle location (`right/left side, waist height`), and interactive hand-to-handle guidance (`Move your hand a little to the right`).
   - **Priority Hazard Preemption (`P0`)**: Sudden hazards (`Stop. Open drain ahead.`, `Parked scooter`) immediately interrupt routine speech, trigger directional stereo earcons, and vibrate on supported phones.
   - **Lost-Sight Pause (`P1`)**: Turning the head-mounted camera away pauses distance updates until the door comes back into view.

2. **Live Camera AI (Offline OpenCV + Optional Sarvam Vision)**
   - Real-time local CPU OpenCV detector (`backend/vision/offline_detector.py`) estimates doorway bounding box, monocular distance, handle side, reaching hand alignment, and ground drain/obstacle hazards with **zero API keys or internet**.
   - Includes built-in sample camera frames (`door`, `handle`, `drain`) and photo upload for testing without physical hardware.
   - Optional **Sarvam Vision** (`sarvam-vision`) button reads bilingual Indian clinic signboards and complex scenes when a free-credit or paid Sarvam key is provided.

3. **Regional Indian Voice Support (Offline + Gnani + Sarvam)**
   - Supports **10 Indian languages + English**: `en-IN`, `hi-IN`, `ta-IN`, `te-IN`, `kn-IN`, `ml-IN`, `mr-IN`, `bn-IN`, `gu-IN`, `pa-IN` with adjustable speaking speed (`0.70x`–`1.75x`).
   - Pluggable voice routing:
     - **Offline Browser Speech** (`speechSynthesis` + `SpeechRecognition`) out of the box with zero keys.
     - **Gnani AI (`api.vachana.ai`)** Timbre TTS + Prisma STT (`X-API-Key-ID`).
     - **Sarvam AI (`api.sarvam.ai`)** Bulbul TTS + Saaras STT (`api-subscription-key`).
   - Seamless automatic fallback to offline browser speech if disconnected or when no key is set.

## Running Locally

```powershell
python -m pip install -r requirements.txt
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Then open `http://127.0.0.1:8000` in Chrome or Edge (or install as a PWA on Android over HTTPS / localhost).

### Optional Cloud Keys (`.env` or In-App Settings Drawer)

Copy `.env.example` to `.env` if you want server-side keys:

```env
GNANI_API_KEY=your_gnani_vachana_key
SARVAM_API_KEY=your_sarvam_api_key
```

You can also paste keys temporarily inside the **Language & APIs** drawer in the UI (stored in `sessionStorage` only for the browser session).

## Running Tests

```powershell
python -m pytest -v
```
