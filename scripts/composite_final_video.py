import os
import re
import subprocess
import imageio_ffmpeg

FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
PROD_DIR = os.path.join(os.getcwd(), "video_production")

INTRO_WEBM = os.path.join(PROD_DIR, "take_intro.webm")
APP_WEBM = os.path.join(PROD_DIR, "take_app.webm")
OUTRO_WEBM = os.path.join(PROD_DIR, "take_outro.webm")
VOICEOVER_WAV = os.path.join(os.getcwd(), "dhwani_voiceover.wav")
BGM_WAV = os.path.join(PROD_DIR, "ambient_music.wav")
SRT_PATH = "dhwani_subtitles.srt"
FINAL_MP4 = os.path.join(os.getcwd(), "dhwani_demo_final.mp4")


def probe_duration(path: str) -> float:
    res = subprocess.run([FFMPEG, "-i", path], stderr=subprocess.PIPE, text=True)
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", res.stderr)
    if not m:
        raise RuntimeError(f"Could not determine duration of {path}")
    return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))


def composite():
    d_intro = probe_duration(INTRO_WEBM)
    d_app = probe_duration(APP_WEBM)
    d_outro = probe_duration(OUTRO_WEBM)
    d_audio = probe_duration(VOICEOVER_WAV)

    # Piecewise time-locked segments ensuring zero drift between voiceover & UI actions
    # Segments inside take_app.webm -> target duration in master timeline (d_audio = 176.30s)
    segments = [
        # (src_start, src_end, target_dur, label)
        (0.0, 21.5, 21.42, "API_HINDI"),       # 30.13 -> 51.55
        (21.5, 42.3, 19.75, "AUTOWALK"),       # 51.55 -> 71.30
        (42.3, 63.0, 17.89, "SARVAM_QUERY"),   # 71.30 -> 89.19
        (63.0, 81.0, 19.03, "HAZARDS"),        # 89.19 -> 108.22
        (81.0, 104.0, 20.92, "LOSTSIGHT"),     # 108.22 -> 129.14
        (104.0, 126.4, 25.06, "LAST_METRE"),   # 129.14 -> 154.20
        (126.4, 131.5, 5.14, "OPEN_DOOR"),     # 154.20 -> 159.34
        (131.5, d_app, 9.46, "OPENCV_CAM"),    # 159.34 -> 168.80
    ]

    t_intro = 30.13
    s_intro = t_intro / d_intro
    t_outro = max(7.0, d_audio - 168.80)
    s_outro = t_outro / d_outro

    filter_parts = [
        f"[0:v]fps=30,setpts={s_intro:.6f}*(PTS-STARTPTS),scale=1920:1080,trim=0:{t_intro:.3f},setpts=PTS-STARTPTS[v_intro]"
    ]

    app_labels = []
    for idx, (s0, s1, tdur, _) in enumerate(segments):
        s_end = min(s1, d_app)
        src_len = max(0.2, s_end - s0)
        scale_f = tdur / src_len
        lbl = f"[va{idx}]"
        filter_parts.append(
            f"[1:v]trim=start={s0:.3f}:end={s_end:.3f},setpts=PTS-STARTPTS,fps=30,setpts={scale_f:.6f}*PTS,scale=1920:1080,trim=0:{tdur:.3f},setpts=PTS-STARTPTS{lbl}"
        )
        app_labels.append(lbl)

    filter_parts.append(
        f"[2:v]fps=30,setpts={s_outro:.6f}*(PTS-STARTPTS),scale=1920:1080,trim=0:{t_outro:.3f},setpts=PTS-STARTPTS[v_outro]"
    )

    all_v = "[v_intro]" + "".join(app_labels) + "[v_outro]"
    total_clips = 2 + len(app_labels)
    filter_parts.append(f"{all_v}concat=n={total_clips}:v=1:a=0[vconcat]")

    # Top-center sleek chapter banner (zero overlap with HUD badges or controls)
    filter_parts.append(
        "[vconcat]"
        "drawbox=x=580:y=12:w=760:h=40:color=black@0.78:t=fill,"
        "drawbox=x=580:y=12:w=6:h=40:color=#38bdf8:t=fill,"
        "drawtext=text='Problem Statement - The Last-Metre GPS Gap':fontcolor=white:fontsize=18:x=602:y=22:enable='between(t,0,12.7)',"
        "drawtext=text='Architecture - Under Rs.4,000 Hardware + White Cane':fontcolor=white:fontsize=18:x=602:y=22:enable='between(t,12.7,30.1)',"
        "drawtext=text='Gnani & Sarvam APIs - Hindi Directions Selected':fontcolor=#38bdf8:fontsize=18:x=602:y=22:enable='between(t,30.1,51.55)',"
        "drawtext=text='Shot 1 - 3D Auto-Walk (50m -> 20m -> 10m in Hindi)':fontcolor=white:fontsize=18:x=602:y=22:enable='between(t,51.55,71.3)',"
        "drawtext=text='Shot 2 - Live Sarvam Vision OCR + Voice Query':fontcolor=#2dd4bf:fontsize=18:x=602:y=22:enable='between(t,71.3,89.19)',"
        "drawtext=text='Shot 3 - P0 Hazard Preemption (Open Drain & Scooter)':fontcolor=#f87171:fontsize=18:x=602:y=22:enable='between(t,89.19,108.22)',"
        "drawtext=text='Shot 4 - Visual Lock Lost-Sight Pause & Resume':fontcolor=#fbbf24:fontsize=18:x=602:y=22:enable='between(t,108.22,129.14)',"
        "drawtext=text='Shot 5 - Handle Alignment & Opening Door Wide':fontcolor=#4ade80:fontsize=18:x=602:y=22:enable='between(t,129.14,159.34)',"
        "drawtext=text='Shot 6 - Offline OpenCV Detector & Summary':fontcolor=white:fontsize=18:x=602:y=22:enable='between(t,159.34,178.0)',"
        f"subtitles={SRT_PATH}:force_style='FontName=Arial,FontSize=12,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,BackColour=&H96000000,BorderStyle=4,Outline=1,Shadow=0,MarginV=18'[vfinal]"
    )

    filter_parts.append("[3:a]volume=1.0[voice]")
    filter_parts.append("[4:a]volume=0.055[bgm]")
    filter_parts.append("[voice][bgm]amix=inputs=2:duration=first:dropout_transition=2[mixed]")
    filter_parts.append("[mixed]loudnorm=I=-14:TP=-1.5:LRA=11[afinal]")

    filter_complex = "; ".join(filter_parts)

    cmd = [
        FFMPEG,
        "-y",
        "-i", INTRO_WEBM,
        "-i", APP_WEBM,
        "-i", OUTRO_WEBM,
        "-i", VOICEOVER_WAV,
        "-i", BGM_WAV,
        "-filter_complex", filter_complex,
        "-map", "[vfinal]",
        "-map", "[afinal]",
        "-c:v", "libx264",
        "-preset", "medium",
        "-crf", "19",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-b:a", "192k",
        "-ar", "44100",
        "-t", f"{d_audio:.3f}",
        FINAL_MP4,
    ]

    print(f"Compositing {FINAL_MP4} ({d_audio:.2f}s) with exact piecewise visual sync...")
    p = subprocess.run(cmd, stderr=subprocess.PIPE, text=True)
    if p.returncode != 0:
        print("FFmpeg error:\n", p.stderr[-2500:])
        raise RuntimeError("FFmpeg encoding failed.")

    print(f"Master demo video built cleanly: {FINAL_MP4}")
    probe = subprocess.run([FFMPEG, "-i", FINAL_MP4], stderr=subprocess.PIPE, text=True)
    for line in probe.stderr.splitlines():
        if "Duration:" in line or "Stream #" in line:
            print("  ", line.strip())


if __name__ == "__main__":
    composite()
