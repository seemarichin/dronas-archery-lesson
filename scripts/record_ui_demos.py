"""Record 3 crisp 1280x720 Playwright UI demo clips of Shot Pipeline Studio.

Targets the running Vite frontend (http://localhost:5173) + FastAPI backend
(http://localhost:8000) and saves H.264 MP4 clips into `portfolio_clips/`:
  1. clip_take_swap.mp4         (~6-8s): Take History preview -> Approve Take -> Active badge
  2. clip_inspect_json.mp4      (~6-8s): Inspect JSON tab -> smooth scroll -> back to Shot Inspector
  3. clip_dry_run_complete.mp4  (~8-10s): Omni Worker Runner -> Run Dry-Run -> DRY-RUN | EXIT 0

Safety:
  - Never triggers any `--live` Gemini Omni API calls.
  - Restores the original active take on the demo shot after recording `clip_take_swap.mp4`.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from playwright.sync_api import Browser, BrowserContext, Page, sync_playwright

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_FRONTEND_URL = "http://localhost:5173"
DEFAULT_BACKEND_URL = "http://localhost:8000"
DEFAULT_OUTPUT_DIR = ROOT / "portfolio_clips"
VIEWPORT = {"width": 1280, "height": 720}


def http_json(url: str, *, method: str = "GET", payload: dict[str, Any] | None = None) -> Any:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Accept": "application/json"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=10) as resp:
        return json.loads(resp.read().decode("utf-8"))


def check_servers(frontend_url: str, backend_url: str) -> None:
    try:
        with urllib.request.urlopen(frontend_url, timeout=5) as resp:
            if resp.status >= 400:
                raise RuntimeError(f"Frontend returned HTTP {resp.status}")
    except Exception as exc:
        raise RuntimeError(
            f"Frontend not reachable at {frontend_url}: {exc}. Start Vite first."
        ) from exc

    try:
        http_json(f"{backend_url.rstrip('/')}/api/manifest")
    except Exception as exc:
        raise RuntimeError(
            f"FastAPI backend not reachable at {backend_url}: {exc}. Start FastAPI first."
        ) from exc


def pick_demo_shot(backend_url: str, preferred_shot: str = "sh011") -> tuple[str, str, str]:
    """Return (shot_id, active_take_label, alternate_take_label) for a shot with >= 2 takes."""
    base = backend_url.rstrip("/")
    manifest = http_json(f"{base}/api/manifest")
    shots = manifest if isinstance(manifest, list) else manifest.get("shots", [])
    shot_ids = [s["shot_id"] for s in shots if isinstance(s, dict) and s.get("shot_id")]

    candidates = [preferred_shot] + [sid for sid in shot_ids if sid != preferred_shot]
    for sid in candidates:
        try:
            takes_data = http_json(f"{base}/api/shots/{sid}/takes")
        except Exception:
            continue
        takes = takes_data.get("takes") or []
        if len(takes) < 2:
            continue
        active = next((t["take"] for t in takes if t.get("is_active")), takes[0]["take"])
        alternate = next((t["take"] for t in takes if t["take"] != active), takes[1]["take"])
        return sid, active, alternate

    raise RuntimeError("No shot with at least 2 takes found in Take History.")


def launch_browser(p, *, slow_mo: int = 180) -> Browser:
    """Launch system Chrome (for native H.264 <video> playback) with Chromium fallback."""
    for channel in ("chrome", "msedge", None):
        try:
            kwargs: dict[str, Any] = {"headless": True, "slow_mo": slow_mo}
            if channel is not None:
                kwargs["channel"] = channel
            browser = p.chromium.launch(**kwargs)
            print(f"[INFO] Launched browser (channel={channel or 'chromium'}, slow_mo={slow_mo}ms)")
            return browser
        except Exception:
            continue
    raise RuntimeError("Failed to launch Chrome, Edge, or Playwright Chromium.")


def new_recorded_context(browser: Browser, raw_dir: Path) -> tuple[BrowserContext, Page, float]:
    """Create a 1280x720 recorded browser context and return (context, page, t0_monotonic)."""
    context = browser.new_context(
        viewport=VIEWPORT,
        record_video_dir=str(raw_dir),
        record_video_size=VIEWPORT,
        device_scale_factor=1,
    )
    page = context.new_page()
    t0 = time.monotonic()
    return context, page, t0


def open_shot_inspector(page: Page, frontend_url: str, shot_id: str) -> None:
    """Navigate to Studio UI, wait for shot grid, and open the Shot Inspector drawer for shot_id."""
    page.goto(frontend_url, wait_until="networkidle")
    card = page.locator("article", has=page.locator("span", has_text=shot_id)).first
    card.wait_for(state="visible", timeout=15000)
    card.scroll_into_view_if_needed()
    card.locator("button").first.click()

    drawer = page.locator("aside").first
    drawer.wait_for(state="visible", timeout=10000)
    # Wait until takes finish loading (either video player or "No rendered take")
    page.wait_for_timeout(700)


def smooth_scroll_drawer(page: Page, target_y: int, *, steps: int = 16, step_ms: int = 65) -> None:
    """Smoothly animate scrollTop on the Shot Inspector drawer container."""
    drawer_scroller = page.locator("aside div.overflow-y-auto").first
    current_y = drawer_scroller.evaluate("el => el.scrollTop")
    max_y = drawer_scroller.evaluate("el => Math.max(0, el.scrollHeight - el.clientHeight)")
    clamped = max(0, min(int(target_y), int(max_y)))
    for i in range(1, steps + 1):
        # Ease-in-out cubic interpolation
        t = i / steps
        eased = 4 * t * t * t if t < 0.5 else 1 - pow(-2 * t + 2, 3) / 2
        val = int(round(current_y + (clamped - current_y) * eased))
        drawer_scroller.evaluate("(el, y) => { el.scrollTop = y; }", val)
        page.wait_for_timeout(step_ms)


def scroll_drawer_to_locator(page: Page, locator, *, offset: int = 24, steps: int = 14) -> None:
    """Smoothly scroll the Shot Inspector drawer so `locator` sits near the top of the drawer."""
    drawer_scroller = page.locator("aside div.overflow-y-auto").first
    scroller_box = drawer_scroller.bounding_box()
    target_box = locator.bounding_box()
    if not scroller_box or not target_box:
        locator.scroll_into_view_if_needed()
        return
    current_scroll = drawer_scroller.evaluate("el => el.scrollTop")
    desired = current_scroll + (target_box["y"] - scroller_box["y"]) - offset
    smooth_scroll_drawer(page, int(desired), steps=steps, step_ms=55)


def finalize_video(
    context: BrowserContext,
    page: Page,
    *,
    dest_mp4: Path,
    trim_start_sec: float = 0.0,
) -> Path:
    """Close Playwright context to flush WebM, then convert & trim to crisp H.264 MP4 via ffmpeg."""
    video = page.video
    context.close()
    if video is None:
        raise RuntimeError(f"Playwright did not record video for {dest_mp4.name}")
    raw_webm = Path(video.path())
    if not raw_webm.exists():
        raise FileNotFoundError(f"Recorded WebM missing: {raw_webm}")

    dest_mp4.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        fallback = dest_mp4.with_suffix(".webm")
        shutil.copy2(raw_webm, fallback)
        print(f"[WARN] ffmpeg not found; saved raw WebM -> {fallback}")
        return fallback

    trim_val = max(0.0, round(trim_start_sec, 3))
    cmd = [
        ffmpeg_bin,
        "-y",
        "-ss",
        f"{trim_val:.3f}",
        "-i",
        str(raw_webm),
        "-vf",
        "scale=1280:720:force_original_aspect_ratio=decrease,pad=1280:720:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=30",
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-crf",
        "18",
        "-pix_fmt",
        "yuv420p",
        "-an",
        "-movflags",
        "+faststart",
        str(dest_mp4),
    ]
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if proc.returncode != 0 or not dest_mp4.exists():
        tail = "\n".join((proc.stderr or "").splitlines()[-10:])
        raise RuntimeError(f"ffmpeg failed converting {dest_mp4.name}:\n{tail}")
    return dest_mp4


def probe_duration_sec(video_path: Path) -> float | None:
    ffprobe_bin = shutil.which("ffprobe")
    if not ffprobe_bin:
        return None
    proc = subprocess.run(
        [
            ffprobe_bin,
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(video_path),
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    if proc.returncode != 0:
        return None
    try:
        return round(float(proc.stdout.strip()), 2)
    except ValueError:
        return None


def record_clip_take_swap(
    browser: Browser,
    *,
    frontend_url: str,
    backend_url: str,
    shot_id: str,
    active_take: str,
    alternate_take: str,
    raw_dir: Path,
    out_dir: Path,
) -> Path:
    """Clip 1 (~6-8s): Pause on active take -> click alternate take -> Approve Take -> hold 2s."""
    print(f"[CLIP 1] Recording clip_take_swap.mp4 ({shot_id}: {active_take} -> {alternate_take})...")
    context, page, t0 = new_recorded_context(browser, raw_dir)
    try:
        open_shot_inspector(page, frontend_url, shot_id)
        preview_section = page.locator("aside section", has_text="Rendered Take Preview").first
        preview_section.wait_for(state="visible", timeout=10000)
        # Wait for the take rows and video metadata to render (target rounded-md take row, not header)
        alt_row = preview_section.locator(
            "div.rounded-md",
            has=page.locator("span.font-mono", has_text=alternate_take),
        ).first
        alt_row.wait_for(state="visible", timeout=10000)
        scroll_drawer_to_locator(page, preview_section, offset=16, steps=8)
        page.wait_for_timeout(450)

        # Start clip right on the cleanly framed Take Preview + Take History
        trim_start = time.monotonic() - t0

        # 1. Pause briefly on the currently active take
        page.wait_for_timeout(1400)

        # 2. Click the alternate take to preview it in the video player
        alt_row.locator("button").first.click()
        page.wait_for_timeout(1700)

        # 3. Click "Approve Take" on the alternate take
        approve_btn = alt_row.locator("button", has_text="Approve Take").first
        approve_btn.wait_for(state="visible", timeout=5000)
        approve_btn.click()

        # Wait until the alternate row shows the green "Active" badge
        alt_row.locator("span", has_text="Active").first.wait_for(state="visible", timeout=10000)

        # 4. Hold for 2+ seconds so updated Active badge & preview video clearly show
        page.wait_for_timeout(2400)

        dest = finalize_video(
            context,
            page,
            dest_mp4=out_dir / "clip_take_swap.mp4",
            trim_start_sec=trim_start,
        )
    finally:
        # Always restore the original active take so the user's production state is unchanged
        try:
            http_json(
                f"{backend_url.rstrip('/')}/api/shots/{shot_id}/takes/{active_take}/approve",
                method="POST",
            )
            print(f"[INFO] Restored {shot_id} active take back to {active_take}")
        except Exception as exc:
            print(f"[WARN] Could not restore {shot_id} active take to {active_take}: {exc}", file=sys.stderr)

    dur = probe_duration_sec(dest)
    print(f"[DONE] {dest} ({dur}s)")
    return dest


def record_clip_inspect_json(
    browser: Browser,
    *,
    frontend_url: str,
    shot_id: str,
    raw_dir: Path,
    out_dir: Path,
) -> Path:
    """Clip 2 (~6-8s): Click Inspect JSON -> smoothly scroll payload -> pause -> back to Shot Inspector."""
    print(f"[CLIP 2] Recording clip_inspect_json.mp4 ({shot_id})...")
    context, page, t0 = new_recorded_context(browser, raw_dir)
    open_shot_inspector(page, frontend_url, shot_id)
    page.wait_for_timeout(400)

    trim_start = time.monotonic() - t0

    # 1. Brief pause on Shot Inspector header & tabs
    page.wait_for_timeout(900)

    # 2. Click "Inspect JSON" tab
    json_tab = page.locator("aside button", has_text="Inspect JSON").first
    json_tab.click()
    page.wait_for_timeout(900)

    # 3. Smoothly scroll down through the manifest.json payload
    drawer_scroller = page.locator("aside div.overflow-y-auto").first
    max_y = int(drawer_scroller.evaluate("el => Math.max(0, el.scrollHeight - el.clientHeight)"))
    mid_y = max(180, int(max_y * 0.55))
    smooth_scroll_drawer(page, mid_y, steps=18, step_ms=65)
    # Pause on prompt / audio / notes fields
    page.wait_for_timeout(1300)

    if max_y > mid_y + 40:
        smooth_scroll_drawer(page, max_y, steps=12, step_ms=60)
        page.wait_for_timeout(900)

    # 4. Switch back to "Shot Inspector" tab and hold briefly
    inspector_tab = page.locator("aside button", has_text="Shot Inspector").first
    inspector_tab.click()
    page.wait_for_timeout(1300)

    dest = finalize_video(
        context,
        page,
        dest_mp4=out_dir / "clip_inspect_json.mp4",
        trim_start_sec=trim_start,
    )
    dur = probe_duration_sec(dest)
    print(f"[DONE] {dest} ({dur}s)")
    return dest


def record_clip_dry_run_complete(
    browser: Browser,
    *,
    frontend_url: str,
    shot_id: str,
    raw_dir: Path,
    out_dir: Path,
) -> Path:
    """Clip 3 (~8-10s): Scroll to Omni Worker Runner -> click Run Dry-Run -> wait for DRY-RUN | EXIT 0 -> hold 2s."""
    print(f"[CLIP 3] Recording clip_dry_run_complete.mp4 ({shot_id})...")
    context, page, t0 = new_recorded_context(browser, raw_dir)
    open_shot_inspector(page, frontend_url, shot_id)
    page.wait_for_timeout(350)

    runner_section = page.locator("aside section", has_text="Omni Worker Runner").first
    runner_section.wait_for(state="visible", timeout=10000)

    # Start right before scrolling down to the Omni Worker Runner so viewer sees context -> scroll -> run
    trim_start = time.monotonic() - t0
    page.wait_for_timeout(600)

    # 1. Smoothly scroll down to the Omni Worker Runner panel at bottom of drawer
    drawer_scroller = page.locator("aside div.overflow-y-auto").first
    max_y = int(drawer_scroller.evaluate("el => Math.max(0, el.scrollHeight - el.clientHeight)"))
    smooth_scroll_drawer(page, max_y, steps=20, step_ms=65)
    page.wait_for_timeout(900)

    # 2. Click "Run Dry-Run" (NEVER click Live Run!)
    dry_run_btn = runner_section.locator("button", has_text="Run Dry-Run").first
    dry_run_btn.click()

    # 3. Wait until terminal finishes and renders DRY-RUN and EXIT 0 badges
    runner_section.locator("span", has_text="DRY-RUN").first.wait_for(state="visible", timeout=30000)
    runner_section.locator("span", has_text="EXIT 0").first.wait_for(state="visible", timeout=30000)

    # Keep the bottom terminal output cleanly framed
    new_max_y = int(drawer_scroller.evaluate("el => Math.max(0, el.scrollHeight - el.clientHeight)"))
    if new_max_y > max_y:
        smooth_scroll_drawer(page, new_max_y, steps=10, step_ms=55)

    # 4. Hold 2.5 seconds on the completed DRY-RUN | EXIT 0 output
    page.wait_for_timeout(2600)

    dest = finalize_video(
        context,
        page,
        dest_mp4=out_dir / "clip_dry_run_complete.mp4",
        trim_start_sec=trim_start,
    )
    dur = probe_duration_sec(dest)
    print(f"[DONE] {dest} ({dur}s)")
    return dest


def main() -> int:
    parser = argparse.ArgumentParser(description="Record 3 Playwright UI demo clips (1280x720 MP4).")
    parser.add_argument("--frontend", default=DEFAULT_FRONTEND_URL, help="Vite frontend URL")
    parser.add_argument("--backend", default=DEFAULT_BACKEND_URL, help="FastAPI backend URL")
    parser.add_argument("--shot", default="sh011", help="Preferred shot_id with multiple takes (default: sh011)")
    parser.add_argument("--output-dir", default=str(DEFAULT_OUTPUT_DIR), help="Output directory (default: portfolio_clips/)")
    parser.add_argument("--slow-mo", type=int, default=180, help="Playwright slow_mo in ms (default: 180)")
    args = parser.parse_args()

    check_servers(args.frontend, args.backend)
    shot_id, active_take, alternate_take = pick_demo_shot(args.backend, args.shot)
    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    print(
        f"=== Recording UI Demos | frontend={args.frontend} | shot={shot_id} "
        f"(active={active_take}, alt={alternate_take}) ==="
    )

    with tempfile.TemporaryDirectory(prefix="pw_demos_") as tmp_dir:
        raw_dir = Path(tmp_dir)
        with sync_playwright() as p:
            browser = launch_browser(p, slow_mo=args.slow_mo)
            try:
                record_clip_take_swap(
                    browser,
                    frontend_url=args.frontend,
                    backend_url=args.backend,
                    shot_id=shot_id,
                    active_take=active_take,
                    alternate_take=alternate_take,
                    raw_dir=raw_dir,
                    out_dir=out_dir,
                )
                record_clip_inspect_json(
                    browser,
                    frontend_url=args.frontend,
                    shot_id=shot_id,
                    raw_dir=raw_dir,
                    out_dir=out_dir,
                )
                record_clip_dry_run_complete(
                    browser,
                    frontend_url=args.frontend,
                    shot_id=shot_id,
                    raw_dir=raw_dir,
                    out_dir=out_dir,
                )
            finally:
                browser.close()

    print(f"=== All 3 demo clips saved to {out_dir} ===")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
