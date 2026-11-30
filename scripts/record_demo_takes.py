import asyncio
import os
import shutil
import time
from playwright.async_api import async_playwright

PROD_DIR = os.path.join(os.getcwd(), "video_production")
RECS_DIR = os.path.join(PROD_DIR, "raw_takes")
os.makedirs(RECS_DIR, exist_ok=True)


async def wait_until(start_ts: float, target_sec: float):
    now = time.monotonic()
    rem = (start_ts + target_sec) - now
    if rem > 0.05:
        await asyncio.sleep(rem)


async def record_intro():
    print("[1/3] Recording Intro Cards (0.0s - 30.1s)...")
    take_dir = os.path.join(RECS_DIR, "intro")
    shutil.rmtree(take_dir, ignore_errors=True)
    os.makedirs(take_dir, exist_ok=True)

    intro_url = "file:///" + os.path.abspath(os.path.join(PROD_DIR, "intro_cards.html")).replace("\\", "/")

    async with async_playwright() as p:
        browser = await p.chromium.launch(channel="msedge", headless=True)
        ctx = await browser.new_context(
            viewport={"width": 1920, "height": 1080},
            record_video_dir=take_dir,
            record_video_size={"width": 1920, "height": 1080},
        )
        page = await ctx.new_page()
        await page.goto(intro_url)
        t0 = time.monotonic()

        await wait_until(t0, 12.8)
        await page.evaluate("window.showSlide(2)")
        await wait_until(t0, 30.1)

        await ctx.close()
        await browser.close()

    files = [os.path.join(take_dir, f) for f in os.listdir(take_dir) if f.endswith(".webm")]
    out_intro = os.path.join(PROD_DIR, "take_intro.webm")
    if files:
        shutil.copyfile(files[0], out_intro)
        print(f"Intro recording saved to {out_intro} (elapsed {time.monotonic() - t0:.2f}s)")


async def record_app():
    print("[2/3] Recording Full Live Web App Feature Tour (~138s)...")
    take_dir = os.path.join(RECS_DIR, "app")
    shutil.rmtree(take_dir, ignore_errors=True)
    os.makedirs(take_dir, exist_ok=True)

    async with async_playwright() as p:
        browser = await p.chromium.launch(channel="msedge", headless=True)
        ctx = await browser.new_context(
            viewport={"width": 1920, "height": 1080},
            record_video_dir=take_dir,
            record_video_size={"width": 1920, "height": 1080},
        )
        page = await ctx.new_page()
        await page.goto("http://127.0.0.1:8000")
        await page.wait_for_selector("#btnAutoWalk")
        # Clear any old SW cache & start fresh audio-muted capture
        await page.click("#btnMute")
        t0 = time.monotonic()

        # Section: Open Language & APIs drawer, show Gnani + Sarvam keys & select Hindi (t_app 3.0 -> 15.0)
        await wait_until(t0, 3.0)
        print("  [3s] Opening Language & APIs drawer (Gnani + Sarvam)...")
        await page.click("#btnSettings")

        await wait_until(t0, 7.5)
        print("  [7.5s] Selecting Hindi regional voice (hi-IN)...")
        await page.select_option("#languageSelect", "hi-IN")

        await wait_until(t0, 12.5)
        await page.click("#btnCloseSettings")

        # Reset 50m walk cleanly so 50m Hindi route cue displays on HUD during gnani app_50m_hi (t_app ~16s-21s)
        await wait_until(t0, 15.0)
        await page.click("#btnResetWalk")

        # Shot 1: Auto-Walk 50m -> 20m -> 10m (t_app 21.5 -> 41.0)
        await wait_until(t0, 21.5)
        print("  [21.5s] Starting Auto-Walk (50m -> 20m -> 10m in Hindi)...")
        await page.click("#btnAutoWalk")

        # Adjust walk speed timing: wait until distance reaches ~8m or t_app=40.5s
        while time.monotonic() - t0 < 40.5:
            dist = await page.evaluate("window.dhwaniApp.simulator.state.distanceM")
            if dist <= 7.5:
                break
            await asyncio.sleep(0.35)
        # Pause Auto-Walk in front of clinic signboard (~7m)
        is_walking = await page.evaluate("window.dhwaniApp.simulator.state.autoWalking")
        if is_walking:
            await page.click("#btnAutoWalk")

        # Shot 2: Live Sarvam Vision Signboard Reading + Voice Query (t_app 41.5 -> 59.5)
        await wait_until(t0, 42.0)
        print("  [42s] Calling Live Sarvam Vision API on Clinic Signboard...")
        await page.click("#btnReadSignSim")

        await wait_until(t0, 52.5)
        print("  [52.5s] Triggering Hands-Free Voice Query ('How far away is it now?')...")
        await page.locator('[data-query="How far away is it now?"]').click()

        # Shot 3: P0 Critical Hazards - Open Drain & Parked Scooter (t_app 60.0 -> 78.5)
        await wait_until(t0, 62.0)
        print("  [62s] Triggering Open Drain P0 Hazard...")
        await page.click("#btnOpenDrain")

        await wait_until(t0, 74.0)
        print("  [74s] Clearing Drain & triggering Parked Scooter P0 Hazard...")
        await page.click("#btnOpenDrain")
        await page.click("#btnScooter")

        await wait_until(t0, 78.0)
        await page.click("#btnScooter")

        # Shot 4: Lost-Sight Pause & Instant Recovery (t_app 79.0 -> 99.0)
        await wait_until(t0, 79.5)
        await page.locator('[data-jump="3"]').click()

        await wait_until(t0, 88.0)
        print("  [88s] Look Away Left (-35 deg) -> Lost Sight Pause...")
        await page.locator('[data-yaw="-35"]').click()

        await wait_until(t0, 94.0)
        print("  [94s] Center (0 deg) -> Door Back in View...")
        await page.locator('[data-yaw="0"]').click()

        # Shot 5: The Last Metre - 1m Door Handle, Hand Alignment, Flip Handle & FULL DOOR OPENING (t_app 100.0 -> 129.0)
        await wait_until(t0, 102.0)
        print("  [102s] Jumping to 1m Last-Metre view...")
        await page.locator('[data-jump="1"]').click()

        # Briefly demonstrate left/right handle adaptability at 1m before aligning right handle
        await wait_until(t0, 108.0)
        print("  [108s] Demonstrating Flip Handle L/R...")
        await page.click("#btnFlipHandle")
        await wait_until(t0, 111.0)
        await page.click("#btnFlipHandle")

        await wait_until(t0, 116.5)
        print("  [116.5s] Nudging reaching hand right -> right -> up onto handle...")
        await page.locator('[data-hand="right"]').click()
        await wait_until(t0, 118.2)
        await page.locator('[data-hand="right"]').click()
        await wait_until(t0, 119.8)
        await page.locator('[data-hand="up"]').click()

        await wait_until(t0, 124.2)
        print("  [124.2s] Clicking Open Door -> Swinging door wide open (79 deg) into Clinic!")
        await page.click("#btnOpenDoor")
        await wait_until(t0, 129.0)

        # Shot 6: Live Camera & Offline OpenCV Mode (t_app 129.2 -> 138.0)
        print("  [129.2s] Switching to Live Camera & Offline OpenCV mode...")
        await page.click("#tabCam")
        await wait_until(t0, 130.5)
        await page.locator('[data-sample="door"]').click()
        await wait_until(t0, 134.2)
        await page.locator('[data-sample="drain"]').click()
        await wait_until(t0, 138.0)

        await ctx.close()
        await browser.close()

    files = [os.path.join(take_dir, f) for f in os.listdir(take_dir) if f.endswith(".webm")]
    out_app = os.path.join(PROD_DIR, "take_app.webm")
    if files:
        shutil.copyfile(files[0], out_app)
        print(f"App recording saved to {out_app} (elapsed {time.monotonic() - t0:.2f}s)")


async def record_outro():
    print("[3/3] Recording Outro Card (168.1s - 176.5s)...")
    take_dir = os.path.join(RECS_DIR, "outro")
    shutil.rmtree(take_dir, ignore_errors=True)
    os.makedirs(take_dir, exist_ok=True)

    outro_url = "file:///" + os.path.abspath(os.path.join(PROD_DIR, "outro_cards.html")).replace("\\", "/")

    async with async_playwright() as p:
        browser = await p.chromium.launch(channel="msedge", headless=True)
        ctx = await browser.new_context(
            viewport={"width": 1920, "height": 1080},
            record_video_dir=take_dir,
            record_video_size={"width": 1920, "height": 1080},
        )
        page = await ctx.new_page()
        await page.goto(outro_url)
        t0 = time.monotonic()
        await wait_until(t0, 10.0)
        await ctx.close()
        await browser.close()

    files = [os.path.join(take_dir, f) for f in os.listdir(take_dir) if f.endswith(".webm")]
    out_outro = os.path.join(PROD_DIR, "take_outro.webm")
    if files:
        shutil.copyfile(files[0], out_outro)
        print(f"Outro recording saved to {out_outro}")


async def main():
    await record_intro()
    await record_app()
    await record_outro()
    print("All 3 upgraded takes recorded cleanly!")


if __name__ == "__main__":
    asyncio.run(main())
