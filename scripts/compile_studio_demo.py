"""Compile the 6-segment 1280x720 30fps UI demo reel `portfolio_clips/pipeline_studio_demo.mp4`.

Combines the 3 OBS Studio recordings and 3 Playwright demo clips using FFmpeg:
  - Strips all audio tracks (-an)
  - Speeds up slow scrolling sections (~1.4x-1.5x) while keeping key clicks & completed states at 1.0x
  - Crops Chrome browser chrome from 1920x1080 OBS recordings and normalizes all segments to 1280x720 @ 30fps
  - Adds minimal bottom-left dark translucent pill lower-third labels (white Segoe UI sans-serif)
  - Joins all 6 segments with smooth 0.4s FFmpeg xfade crossfades into a web-ready H.264 MP4 (<25 MB)
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PORTFOLIO_CLIPS_DIR = ROOT / "portfolio_clips"
UPLOADED_DIR = Path(
    r"C:\Users\seema\.gemini\antigravity\brain\fbdea48f-af57-4bdd-b1c8-c8b95e6503ba\.user_uploaded"
)

OBS_GRID_AND_RUNNER = UPLOADED_DIR / "media_1798614484705_5b84ace1.mp4"   # 2026-12-28 21-32-20.mp4
OBS_MASTER_ASSEMBLY = UPLOADED_DIR / "media_1798614484277_704e23bd.mp4"   # 2026-12-28 21-56-19.mp4
OBS_CONTINUITY_LOCK = UPLOADED_DIR / "media_1798614484417_21d12360.mp4"   # 2026-12-29 16-51-16.mp4

PW_TAKE_SWAP = PORTFOLIO_CLIPS_DIR / "clip_take_swap.mp4"
PW_INSPECT_JSON = PORTFOLIO_CLIPS_DIR / "clip_inspect_json.mp4"
PW_DRY_RUN = PORTFOLIO_CLIPS_DIR / "clip_dry_run_complete.mp4"

DEFAULT_OUTPUT = PORTFOLIO_CLIPS_DIR / "pipeline_studio_demo.mp4"
FONT_CANDIDATES = (
    Path(r"C:\Windows\Fonts\segoeuib.ttf"),
    Path(r"C:\Windows\Fonts\segoeui.ttf"),
    Path(r"C:\Windows\Fonts\arialbd.ttf"),
    Path(r"C:\Windows\Fonts\arial.ttf"),
)

TARGET_W = 1280
TARGET_H = 720
TARGET_FPS = 30
CROSSFADE_SEC = 0.40


@dataclass(frozen=True)
class SubClip:
    source: Path
    start: float
    end: float
    speed: float = 1.0
    crop_browser_bar: bool = False  # Crop top 108px Chrome tabs/bookmarks on 1920x1080 OBS captures


@dataclass(frozen=True)
class SegmentSpec:
    slug: str
    label: str
    subclips: tuple[SubClip, ...]


SEGMENTS: tuple[SegmentSpec, ...] = (
    SegmentSpec(
        slug="01_shot_grid",
        label="Shot Grid & Category Filtering",
        subclips=(
            # Smooth 1.4x scroll across full shot grid & category filter bar
            SubClip(OBS_GRID_AND_RUNNER, 0.0, 5.2, speed=1.40, crop_browser_bar=True),
            # 1x key click opening Bhima card
            SubClip(OBS_GRID_AND_RUNNER, 5.2, 6.6, speed=1.00, crop_browser_bar=True),
            # 1x browsing action shots & opening sh019 Arjuna card
            SubClip(OBS_GRID_AND_RUNNER, 21.2, 25.0, speed=1.00, crop_browser_bar=True),
        ),
    ),
    SegmentSpec(
        slug="02_take_history",
        label="Take History & Active Take Approval",
        subclips=(
            # Full crisp 1x Playwright take-swap & Approve Take demo
            SubClip(PW_TAKE_SWAP, 0.0, 7.20, speed=1.00, crop_browser_bar=False),
        ),
    ),
    SegmentSpec(
        slug="03_manifest_json",
        label="Manifest-Driven JSON Architecture",
        subclips=(
            # Full crisp 1x Playwright Inspect JSON tab & smooth scroll demo
            SubClip(PW_INSPECT_JSON, 0.0, 7.26, speed=1.00, crop_browser_bar=False),
        ),
    ),
    SegmentSpec(
        slug="04_continuity_locking",
        label="First / Last Frame Continuity Locking",
        subclips=(
            # 1.5x scrubbing video & scrolling to Clean & Upres preview
            SubClip(OBS_CONTINUITY_LOCK, 0.0, 7.5, speed=1.50, crop_browser_bar=True),
            # 1x key click: Save as Last Frame + green manifest-updated confirmation
            SubClip(OBS_CONTINUITY_LOCK, 7.5, 13.5, speed=1.00, crop_browser_bar=True),
            # 1x completed side-by-side first_frame -> last_frame continuity view
            SubClip(OBS_CONTINUITY_LOCK, 19.8, 24.5, speed=1.00, crop_browser_bar=True),
        ),
    ),
    SegmentSpec(
        slug="05_dry_run_and_live",
        label="Dry-Run Validation & Live Runner",
        subclips=(
            # 1.4x scroll down to Omni Worker Runner
            SubClip(PW_DRY_RUN, 0.0, 2.5, speed=1.40, crop_browser_bar=False),
            # 1x click Run Dry-Run + completed DRY-RUN | EXIT 0 hold
            SubClip(PW_DRY_RUN, 2.5, 8.76, speed=1.00, crop_browser_bar=False),
            # 1.4x scroll to Live Run button on sh019
            SubClip(OBS_GRID_AND_RUNNER, 28.5, 30.5, speed=1.40, crop_browser_bar=True),
            # 1x Live Run confirmation dialog & Running Live state
            SubClip(OBS_GRID_AND_RUNNER, 30.5, 36.5, speed=1.00, crop_browser_bar=True),
        ),
    ),
    SegmentSpec(
        slug="06_master_assembly",
        label="Master Cut Assembly (sh001–sh021)",
        subclips=(
            # 1x Assemble Movie header & inline master player
            SubClip(OBS_MASTER_ASSEMBLY, 0.0, 4.5, speed=1.00, crop_browser_bar=True),
            # 1.45x scrolling through sequenced shot breakdown
            SubClip(OBS_MASTER_ASSEMBLY, 4.5, 12.0, speed=1.45, crop_browser_bar=True),
            # 1x final completed hold on assembled cut
            SubClip(OBS_MASTER_ASSEMBLY, 12.0, 15.4, speed=1.00, crop_browser_bar=True),
        ),
    ),
)


def resolve_font_path() -> Path:
    for cand in FONT_CANDIDATES:
        if cand.exists():
            return cand
    raise FileNotFoundError("No sans-serif TrueType font found under C:\\Windows\\Fonts.")


def escape_ff_filter_path(path: Path) -> str:
    """Escape a Windows path for FFmpeg filter options (fontfile / textfile)."""
    posix = path.resolve().as_posix()
    return posix.replace(":", r"\:").replace("'", r"\'")


def probe_duration(video_path: Path) -> float:
    ffprobe_bin = shutil.which("ffprobe")
    if not ffprobe_bin:
        raise RuntimeError("ffprobe not found in PATH.")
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
        raise RuntimeError(f"ffprobe failed for {video_path}: {proc.stderr}")
    return float(proc.stdout.strip())


def build_segment_video(
    segment: SegmentSpec,
    *,
    tmp_dir: Path,
    font_path: Path,
    ffmpeg_bin: str,
) -> tuple[Path, float]:
    """Render one labeled, normalized 1280x720 30fps silent segment clip."""
    out_path = tmp_dir / f"{segment.slug}.mp4"
    label_txt = tmp_dir / f"{segment.slug}_label.txt"
    label_txt.write_text(segment.label, encoding="utf-8")

    cmd: list[str] = [ffmpeg_bin, "-y"]
    filter_parts: list[str] = []
    concat_inputs: list[str] = []

    for idx, sc in enumerate(segment.subclips):
        if not sc.source.exists():
            raise FileNotFoundError(f"Missing source clip: {sc.source}")
        cmd.extend(["-ss", f"{sc.start:.3f}", "-to", f"{sc.end:.3f}", "-i", str(sc.source)])

        chain: list[str] = []
        if sc.crop_browser_bar:
            # Remove top 108px Chrome tabs/bookmarks bar & left 36px light sidebar strip on OBS captures
            chain.append("crop=iw-36:ih-108:36:108")
        chain.append(
            f"scale={TARGET_W}:{TARGET_H}:force_original_aspect_ratio=decrease,"
            f"pad={TARGET_W}:{TARGET_H}:(ow-iw)/2:(oh-ih)/2:color=#0E1015,"
            "setsar=1"
        )
        if abs(sc.speed - 1.0) > 1e-3:
            pts_factor = 1.0 / sc.speed
            chain.append(f"setpts={pts_factor:.6f}*(PTS-STARTPTS)")
        else:
            chain.append("setpts=PTS-STARTPTS")
        chain.append(f"fps={TARGET_FPS},format=yuv420p")

        filter_parts.append(f"[{idx}:v]" + ",".join(chain) + f"[s{idx}]")
        concat_inputs.append(f"[s{idx}]")

    if len(concat_inputs) > 1:
        filter_parts.append(
            "".join(concat_inputs) + f"concat=n={len(concat_inputs)}:v=1:a=0[seg_joined]"
        )
        joined_label = "[seg_joined]"
    else:
        joined_label = concat_inputs[0]

    # Clean, minimal bottom-left dark translucent pill lower-third (white sans-serif text)
    font_esc = escape_ff_filter_path(font_path)
    text_esc = escape_ff_filter_path(label_txt)
    drawtext = (
        f"drawtext=fontfile='{font_esc}':textfile='{text_esc}':"
        "fontsize=21:fontcolor=0xF5F6FA:"
        "box=1:boxcolor=0x0E1015@0.84:boxborderw=14:"
        "x=36:y=h-th-34"
    )
    filter_parts.append(f"{joined_label}{drawtext},format=yuv420p[vout]")

    cmd.extend(
        [
            "-filter_complex",
            ";".join(filter_parts),
            "-map",
            "[vout]",
            "-an",
            "-c:v",
            "libx264",
            "-preset",
            "fast",
            "-crf",
            "16",
            "-pix_fmt",
            "yuv420p",
            "-r",
            str(TARGET_FPS),
            str(out_path),
        ]
    )

    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if proc.returncode != 0 or not out_path.exists():
        tail = "\n".join((proc.stderr or "").splitlines()[-12:])
        raise RuntimeError(f"Failed rendering segment '{segment.slug}':\n{tail}")

    dur = probe_duration(out_path)
    print(f"[SEG ] {segment.slug:<22} | {dur:5.2f}s | {segment.label}")
    return out_path, dur


def compile_demo(output_path: Path = DEFAULT_OUTPUT, crossfade_sec: float = CROSSFADE_SEC) -> Path:
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        raise RuntimeError("ffmpeg not found in PATH.")
    font_path = resolve_font_path()

    print(f"=== Compiling Pipeline Studio Demo -> {output_path} ===")
    print(f"    Font: {font_path} | Target: {TARGET_W}x{TARGET_H} @ {TARGET_FPS}fps | xfade={crossfade_sec}s")

    with tempfile.TemporaryDirectory(prefix="studio_demo_") as tmp_str:
        tmp_dir = Path(tmp_str)
        built: list[tuple[Path, float]] = []
        for seg in SEGMENTS:
            built.append(
                build_segment_video(
                    seg,
                    tmp_dir=tmp_dir,
                    font_path=font_path,
                    ffmpeg_bin=ffmpeg_bin,
                )
            )

        # Chain 0.4s xfade crossfades across all 6 segments
        cmd: list[str] = [ffmpeg_bin, "-y"]
        for seg_path, _ in built:
            cmd.extend(["-i", str(seg_path)])

        filter_parts: list[str] = []
        for idx in range(len(built)):
            filter_parts.append(
                f"[{idx}:v]fps={TARGET_FPS},settb=1/15360,setpts=PTS-STARTPTS,format=yuv420p[v{idx}]"
            )

        running_dur = built[0][1]
        prev_label = "[v0]"
        for idx in range(1, len(built)):
            offset = max(0.0, round(running_dur - crossfade_sec, 4))
            out_label = f"[xf{idx}]"
            filter_parts.append(
                f"{prev_label}[v{idx}]xfade=transition=fade:duration={crossfade_sec:.3f}:offset={offset:.4f}{out_label}"
            )
            running_dur = offset + built[idx][1]
            prev_label = out_label

        filter_parts.append(f"{prev_label}format=yuv420p[vfinal]")

        output_path.parent.mkdir(parents=True, exist_ok=True)
        tmp_out = output_path.with_name(f".{output_path.stem}.tmp{output_path.suffix}")
        cmd.extend(
            [
                "-filter_complex",
                ";".join(filter_parts),
                "-map",
                "[vfinal]",
                "-an",
                "-c:v",
                "libx264",
                "-preset",
                "medium",
                "-crf",
                "21",
                "-pix_fmt",
                "yuv420p",
                "-r",
                str(TARGET_FPS),
                "-movflags",
                "+faststart",
                str(tmp_out),
            ]
        )

        print(f"[JOIN] Applying {len(built) - 1} x {crossfade_sec}s crossfades (expected ~{running_dur:.2f}s)...")
        proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        if proc.returncode != 0 or not tmp_out.exists():
            tail = "\n".join((proc.stderr or "").splitlines()[-15:])
            raise RuntimeError(f"FFmpeg final xfade compile failed:\n{tail}")
        os.replace(tmp_out, output_path)

    final_dur = probe_duration(output_path)
    size_mb = output_path.stat().st_size / (1024 * 1024)
    print(f"=== DONE: {output_path} | {final_dur:.2f}s | {size_mb:.2f} MB ===")
    return output_path


def main() -> int:
    parser = argparse.ArgumentParser(description="Compile 6-segment 1280x720 30fps Pipeline Studio demo MP4.")
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT), help=f"Output MP4 path (default: {DEFAULT_OUTPUT})")
    parser.add_argument("--crossfade", type=float, default=CROSSFADE_SEC, help="Crossfade duration in seconds")
    args = parser.parse_args()
    compile_demo(Path(args.output), crossfade_sec=args.crossfade)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
