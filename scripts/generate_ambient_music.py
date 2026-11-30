import numpy as np
import wave
import os

OUT_PATH = os.path.join(os.getcwd(), "video_production", "ambient_music.wav")
SAMPLE_RATE = 44100
DURATION = 185.0 # seconds

def generate_ambient():
    t = np.linspace(0, DURATION, int(SAMPLE_RATE * DURATION), endpoint=False)
    
    # Warm chords progression: Cmaj9 -> Am9 -> Fmaj7 -> Gsus4
    # Frequencies in Hz
    chords = [
        [130.81, 164.81, 196.00, 246.94, 293.66], # C, E, G, B, D
        [110.00, 130.81, 164.81, 196.00, 246.94], # A, C, E, G, B
        [87.31, 130.81, 174.61, 220.00, 261.63],  # F, C, F, A, C
        [98.00, 146.83, 196.00, 220.00, 293.66],  # G, D, G, A, D
    ]
    
    chord_len = 16.0 # seconds per chord
    n_chords = len(chords)
    
    left = np.zeros_like(t)
    right = np.zeros_like(t)
    
    for i, chord in enumerate(chords):
        # find intervals where this chord repeats
        period = n_chords * chord_len
        for cycle in range(int(DURATION / period) + 2):
            t_start = cycle * period + i * chord_len
            t_end = t_start + chord_len
            mask = (t >= t_start) & (t < t_end)
            if not np.any(mask):
                continue
            
            t_rel = t[mask] - t_start
            # Smooth envelope: cosine swell
            env = np.sin(np.pi * t_rel / chord_len) ** 2
            
            # Sub bass root
            root = chord[0]
            left[mask] += 0.25 * env * np.sin(2 * np.pi * root * t[mask])
            right[mask] += 0.25 * env * np.sin(2 * np.pi * root * t[mask])
            
            # Harmonic layers with subtle detune for stereo width
            for note in chord[1:]:
                # Gentle warm sine with subtle 2nd harmonic
                wave_l = np.sin(2 * np.pi * (note * 0.999) * t[mask]) + 0.15 * np.sin(4 * np.pi * note * t[mask])
                wave_r = np.sin(2 * np.pi * (note * 1.001) * t[mask]) + 0.15 * np.sin(4 * np.pi * note * t[mask])
                left[mask] += 0.08 * env * wave_l
                right[mask] += 0.08 * env * wave_r
    
    # Add gentle high shimmer (air)
    shimmer = np.sin(2 * np.pi * 587.33 * t) * 0.015 * (1 + 0.3 * np.sin(2 * np.pi * 0.25 * t))
    left += shimmer
    right += shimmer * 0.8
    
    # Normalize peak to -12 dB (amplitude ~ 0.25)
    max_amp = max(np.max(np.abs(left)), np.max(np.abs(right)), 1e-5)
    target_peak = 0.20
    left = (left / max_amp) * target_peak
    right = (right / max_amp) * target_peak
    
    # Fade in 3s, fade out 4s
    fade_in = np.minimum(1.0, t / 3.0)
    fade_out = np.minimum(1.0, (DURATION - t) / 4.0)
    fade_env = np.maximum(0.0, fade_in * fade_out)
    
    left = (left * fade_env * 32767).astype(np.int16)
    right = (right * fade_env * 32767).astype(np.int16)
    
    stereo = np.empty((left.size * 2,), dtype=np.int16)
    stereo[0::2] = left
    stereo[1::2] = right
    
    with wave.open(OUT_PATH, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(stereo.tobytes())
    
    print(f"Ambient soundtrack generated: {OUT_PATH} (Duration {DURATION}s)")

if __name__ == "__main__":
    generate_ambient()
