"""Build a self-contained, read-only static portfolio showcase in dist_portfolio/.

Reads pipeline/manifest.json, canonical active take sidecars, refs/ turnarounds,
and outputs/final/hastinapur_master_1280x720.mp4 to export:
  - dist_portfolio/index.html          (read-only showcase + @media print PDF lookbook)
  - dist_portfolio/styles.css          (dark studio showcase + landscape print lookbook)
  - dist_portfolio/app.js              (zero-API static client UI)
  - dist_portfolio/data/portfolio.json (sanitized shots, active takes, turnarounds, pipeline info)
  - dist_portfolio/data/portfolio.js   (offline file:// fallback matching portfolio.json)
  - dist_portfolio/assets/...          (WebP/JPEG optimized frames, turnarounds, and master cut)

Does NOT modify server/app.py, web/, pipeline/, or tests/.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parent
MANIFEST_PATH = ROOT / "pipeline" / "manifest.json"
REFS_DIR = ROOT / "refs"
OUTPUTS_DIR = ROOT / "outputs"
TESTS_DIR = ROOT / "tests"
DEFAULT_OUTPUT_DIR = ROOT / "dist_portfolio"
DEFAULT_FINAL_VIDEO = OUTPUTS_DIR / "final" / "hastinapur_master_1280x720.mp4"
DEFAULT_STUDIO_DEMO_VIDEO = ROOT / "portfolio_clips" / "pipeline_studio_demo.mp4"
DEFAULT_GITHUB_REPO_URL = "https://github.com/seemarichin/dronas-archery-lesson"

GITHUB_SAFE_MAX_MB = 95.0
DEFAULT_MAX_IMAGE_WIDTH = 1280
DEFAULT_IMAGE_QUALITY = 82
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}

CHANDAMAMA_EXPLORATION_SPECS: list[dict[str, str]] = [
    {
        "id": "chandama_style_v001",
        "rel_source": "exploration/styles/chandama_style_v001.jpeg",
        "label": "Concept Cover v001 — October 1983 Edition",
        "edition": "OCT 1983",
    },
    {
        "id": "chandama_style_v002",
        "rel_source": "exploration/styles/chandama_style_v002.jpeg",
        "label": "Concept Cover v002 — November 1985 Edition",
        "edition": "NOV 1985",
    },
]


def probe_video_metadata(video_path: Path) -> dict[str, Any]:
    """Read duration, resolution, and fps from an MP4 via ffprobe (best-effort)."""
    ffprobe_bin = shutil.which("ffprobe")
    if not ffprobe_bin or not video_path.exists():
        return {}
    cmd = [
        ffprobe_bin,
        "-v",
        "error",
        "-select_streams",
        "v:0",
        "-show_entries",
        "stream=width,height,r_frame_rate:format=duration",
        "-of",
        "json",
        str(video_path),
    ]
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if proc.returncode != 0:
        return {}
    try:
        parsed = json.loads(proc.stdout)
    except json.JSONDecodeError:
        return {}

    meta: dict[str, Any] = {}
    streams = parsed.get("streams") or []
    if streams and isinstance(streams[0], dict):
        w = streams[0].get("width")
        h = streams[0].get("height")
        if w and h:
            meta["resolution"] = f"{int(w)}x{int(h)}"
        rfr = str(streams[0].get("r_frame_rate") or "")
        if "/" in rfr:
            num, den = rfr.split("/", 1)
            try:
                den_f = float(den)
                if den_f > 0:
                    fps_val = float(num) / den_f
                    meta["fps"] = int(round(fps_val)) if abs(fps_val - round(fps_val)) < 0.05 else round(fps_val, 2)
            except ValueError:
                pass
    fmt = parsed.get("format") or {}
    if fmt.get("duration") is not None:
        try:
            meta["duration_sec"] = round(float(fmt["duration"]), 2)
        except (TypeError, ValueError):
            pass
    return meta


def extract_video_poster(
    video_path: Path,
    dest_webp: Path,
    *,
    timestamp_sec: float = 0.5,
    quality: int = DEFAULT_IMAGE_QUALITY,
) -> bool:
    """Extract a crisp poster frame from video_path via ffmpeg and save as WebP."""
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin or not video_path.exists():
        return False
    dest_webp.parent.mkdir(parents=True, exist_ok=True)
    tmp_png = dest_webp.with_name(f".{dest_webp.stem}.tmp.png")
    try:
        cmd = [
            ffmpeg_bin,
            "-y",
            "-ss",
            f"{max(0.0, timestamp_sec):.2f}",
            "-i",
            str(video_path),
            "-frames:v",
            "1",
            "-q:v",
            "2",
            str(tmp_png),
        ]
        proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        if proc.returncode != 0 or not tmp_png.exists() or tmp_png.stat().st_size == 0:
            return False
        with Image.open(tmp_png) as img:
            if img.mode != "RGB":
                img = img.convert("RGB")
            img.save(dest_webp, format="WEBP", quality=quality, method=4)
        return dest_webp.exists()
    finally:
        if tmp_png.exists():
            tmp_png.unlink(missing_ok=True)


def prepare_web_video(
    src_video: Path,
    dest_video: Path,
    *,
    max_video_mb: float,
) -> tuple[bool, float, str | None]:
    """Copy/faststart-remux or web-transcode MP4 so it stays under GitHub's 100 MB limit."""
    dest_video.parent.mkdir(parents=True, exist_ok=True)
    src_mb = src_video.stat().st_size / (1024 * 1024)
    if (
        dest_video.exists()
        and dest_video.is_file()
        and dest_video.stat().st_size > 0
        and dest_video.stat().st_mtime >= src_video.stat().st_mtime
    ):
        existing_mb = round(dest_video.stat().st_size / (1024 * 1024), 2)
        if existing_mb <= max_video_mb:
            print(f"[VIDEO] Reusing up-to-date web video {dest_video.name} ({existing_mb} MB)")
            return True, existing_mb, None

    ffmpeg_bin = shutil.which("ffmpeg")

    if src_mb <= max_video_mb:
        if ffmpeg_bin:
            cmd = [
                ffmpeg_bin,
                "-y",
                "-i",
                str(src_video),
                "-c",
                "copy",
                "-movflags",
                "+faststart",
                str(dest_video),
            ]
            proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            if proc.returncode == 0 and dest_video.exists():
                out_mb = round(dest_video.stat().st_size / (1024 * 1024), 2)
                return True, out_mb, None
        shutil.copy2(src_video, dest_video)
        return True, round(src_mb, 2), None

    if not ffmpeg_bin:
        return (
            False,
            round(src_mb, 2),
            f"{src_video.name} is {src_mb:.1f} MB (exceeds GitHub's {max_video_mb:g} MB limit) and ffmpeg is not installed.",
        )

    # Transcode a crisp web-optimized H.264 MP4 with +faststart for GitHub Pages streaming
    for crf in (20, 23, 26):
        cmd = [
            ffmpeg_bin,
            "-y",
            "-i",
            str(src_video),
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            str(crf),
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            str(dest_video),
        ]
        print(f"[VIDEO] Optimizing {src_video.name} ({src_mb:.1f} MB) for GitHub Pages (H.264 CRF {crf}, +faststart)...")
        proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        if proc.returncode == 0 and dest_video.exists():
            out_mb = round(dest_video.stat().st_size / (1024 * 1024), 2)
            if out_mb <= max_video_mb:
                return True, out_mb, None

    final_mb = round(dest_video.stat().st_size / (1024 * 1024), 2) if dest_video.exists() else round(src_mb, 2)
    if dest_video.exists():
        dest_video.unlink(missing_ok=True)
    return (
        False,
        final_mb,
        f"{src_video.name} remains {final_mb:.1f} MB after compression (exceeds {max_video_mb:g} MB limit).",
    )


def resolve_manifest_voice(shot: dict[str, Any], voices_map: dict[str, str]) -> str:
    """Resolve shot voice direction from shot.audio.voice_direction or manifest.voices[speaker]."""
    audio_cfg = shot.get("audio") if isinstance(shot.get("audio"), dict) else {}
    explicit = str(audio_cfg.get("voice_direction") or "").strip()
    if explicit:
        return explicit
    speaker = str(shot.get("speaker") or shot.get("character") or "").strip()
    if not speaker or speaker.lower() == "none" or not voices_map:
        return ""
    lookup = {str(k).strip().lower(): str(v).strip() for k, v in voices_map.items() if k and v}
    direct = lookup.get(speaker.lower())
    if direct:
        return direct
    base_speaker = speaker.split("(", 1)[0].strip().lower()
    return lookup.get(base_speaker, "")


def collect_style_exploration(
    refs_dir: Path,
    optimizer: AssetOptimizer,
) -> list[dict[str, Any]]:
    """Optimize Vintage Chandamama style exploration concept covers."""
    items: list[dict[str, Any]] = []
    for spec in CHANDAMAMA_EXPLORATION_SPECS:
        src_path = refs_dir / spec["rel_source"]
        if not src_path.exists():
            print(f"[WARN] Missing style exploration asset skipped: {src_path}")
            continue
        rel = optimizer.optimize_image(src_path, subdir="exploration/styles")
        if not rel:
            continue
        items.append(
            {
                "id": spec["id"],
                "label": spec["label"],
                "edition": spec["edition"],
                "path": rel,
            }
        )
    return items


def read_json_safe(path: Path) -> dict[str, Any] | list[Any] | None:
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def sort_shots(raw_manifest: dict[str, Any] | list[dict[str, Any]]) -> list[dict[str, Any]]:
    shots = raw_manifest if isinstance(raw_manifest, list) else raw_manifest.get("shots", [])
    if not isinstance(shots, list):
        return []

    def _key(item: tuple[int, Any]) -> tuple[int, int]:
        idx, shot = item
        seq = shot.get("sequence_order") if isinstance(shot, dict) else None
        if isinstance(seq, int) and not isinstance(seq, bool):
            return (seq, idx)
        return (10**9, idx)

    return [s for _, s in sorted(enumerate(shots), key=_key) if isinstance(s, dict)]


def categorize_shot(shot: dict[str, Any]) -> str:
    explicit = str(shot.get("category") or shot.get("type") or "").lower().strip()
    if "title" in explicit:
        return "title_cards"
    if "character" in explicit or "turnaround" in explicit:
        return "character_cards"
    if "action" in explicit:
        return "action"
    if "dialog" in explicit:
        return "dialogue"

    title = str(shot.get("title") or "").lower()
    video = shot.get("video") if isinstance(shot.get("video"), dict) else {}
    first_frame = str(video.get("first_frame") or "").lower()
    last_frame = str(video.get("last_frame") or "").lower()

    if any(k in title for k in ("title", "intro", "outro", "end card", "credits")) and "character card" not in title:
        return "title_cards"
    if "motion_graphics" in first_frame or "motion_graphics" in last_frame:
        return "title_cards"
    if any(k in title for k in ("character card", "turnaround", "meet ")) or "refs/characters/" in first_frame:
        return "character_cards"
    if str(shot.get("dialogue") or "").strip():
        return "dialogue"
    return "action"


def humanize_stem(stem: str) -> str:
    cleaned = re.sub(r"[_\-]+", " ", stem).strip()
    return " ".join(word.capitalize() for word in cleaned.split())


def count_pytest_functions(tests_dir: Path) -> int:
    if not tests_dir.exists():
        return 0
    total = 0
    pattern = re.compile(r"^\s*def\s+test_", re.MULTILINE)
    for py_file in tests_dir.glob("test_*.py"):
        try:
            total += len(pattern.findall(py_file.read_text(encoding="utf-8")))
        except OSError:
            continue
    return total


class AssetOptimizer:
    """Optimizes and copies source PNG/JPEG/WebP files into dist_portfolio/assets/ with deduplication."""

    def __init__(
        self,
        *,
        dist_dir: Path,
        repo_root: Path = ROOT,
        image_format: str = "webp",
        max_width: int = DEFAULT_MAX_IMAGE_WIDTH,
        quality: int = DEFAULT_IMAGE_QUALITY,
    ) -> None:
        self.dist_dir = dist_dir
        self.assets_dir = dist_dir / "assets"
        self.repo_root = repo_root
        self.image_format = image_format.lower()
        if self.image_format not in ("webp", "jpeg"):
            raise ValueError(f"Unsupported image format '{image_format}'. Choose 'webp' or 'jpeg'.")
        self.ext = ".webp" if self.image_format == "webp" else ".jpg"
        self.max_width = max(320, int(max_width))
        self.quality = max(40, min(95, int(quality)))
        self._cache: dict[Path, str] = {}
        self.raw_bytes_total = 0
        self.out_bytes_total = 0

    def _resolve_source(self, ref: str | Path) -> Path:
        p = Path(ref)
        if p.is_absolute():
            return p.resolve()
        return (self.repo_root / p).resolve()

    def optimize_image(self, source_ref: str | Path, subdir: str) -> str | None:
        """Convert/resize source image to compressed WebP/JPEG and return relative path (assets/...)."""
        if not source_ref or not str(source_ref).strip():
            return None
        src = self._resolve_source(source_ref)
        if not src.exists() or not src.is_file():
            print(f"[WARN] Missing image asset skipped: {source_ref}")
            return None

        if src in self._cache:
            return self._cache[src]

        dest_dir = self.assets_dir / subdir
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest_name = f"{src.stem}{self.ext}"
        dest = dest_dir / dest_name
        # Avoid collisions if two different folders share the same stem
        if dest.exists() and dest not in self._cache.values():
            dest = dest_dir / f"{src.parent.name}_{src.stem}{self.ext}"

        raw_size = src.stat().st_size
        with Image.open(src) as img:
            img = ImageOps.exif_transpose(img)
            if img.mode in ("RGBA", "LA", "P") and self.image_format == "jpeg":
                bg = Image.new("RGB", img.size, (14, 16, 21))
                rgba = img.convert("RGBA")
                bg.paste(rgba, mask=rgba.split()[-1])
                img = bg
            elif img.mode not in ("RGB", "RGBA"):
                img = img.convert("RGB")
            elif self.image_format == "jpeg" and img.mode != "RGB":
                img = img.convert("RGB")

            if img.width > self.max_width:
                new_h = max(1, int(round(img.height * (self.max_width / img.width))))
                img = img.resize((self.max_width, new_h), Image.Resampling.LANCZOS)

            if self.image_format == "webp":
                img.save(dest, format="WEBP", quality=self.quality, method=4)
            else:
                img.save(dest, format="JPEG", quality=self.quality, optimize=True, progressive=True)

        out_size = dest.stat().st_size
        self.raw_bytes_total += raw_size
        self.out_bytes_total += out_size

        rel = dest.relative_to(self.dist_dir).as_posix()
        self._cache[src] = rel
        return rel


def collect_turnarounds(
    refs_dir: Path,
    optimizer: AssetOptimizer,
) -> dict[str, list[dict[str, Any]]]:
    """Optimize and group character, prop, environment, and motion-graphics reference sheets."""
    groups = [
        ("characters", "Characters"),
        ("props", "Props"),
        ("environments", "Environments"),
        ("motion_graphics", "Motion Graphics"),
    ]
    result: dict[str, list[dict[str, Any]]] = {}
    for folder, group_label in groups:
        folder_path = refs_dir / folder
        items: list[dict[str, Any]] = []
        if folder_path.exists():
            for img_file in sorted(folder_path.iterdir()):
                if not img_file.is_file() or img_file.suffix.lower() not in IMAGE_EXTENSIONS:
                    continue
                rel = optimizer.optimize_image(img_file, subdir=f"refs/{folder}")
                if not rel:
                    continue
                items.append(
                    {
                        "id": img_file.stem,
                        "label": humanize_stem(img_file.stem),
                        "group": group_label,
                        "path": rel,
                    }
                )
        result[folder] = items
    return result


def build_portfolio_data(
    *,
    manifest_path: Path,
    refs_dir: Path,
    outputs_dir: Path,
    final_video_path: Path,
    studio_demo_video_path: Path | None,
    dist_dir: Path,
    optimizer: AssetOptimizer,
    max_video_mb: float = GITHUB_SAFE_MAX_MB,
    video_embed_url: str | None = None,
    repo_url: str = DEFAULT_GITHUB_REPO_URL,
) -> dict[str, Any]:
    """Assemble static portfolio.json payload and copy/optimize all referenced media."""
    raw_manifest = read_json_safe(manifest_path)
    if not raw_manifest:
        raise FileNotFoundError(f"Manifest not found or unreadable: {manifest_path}")

    project_name = (
        raw_manifest.get("project")
        if isinstance(raw_manifest, dict) and raw_manifest.get("project")
        else "Chronicles of Hastinapur"
    )
    global_suffix = (
        str(raw_manifest.get("global_prompt_suffix") or "").strip()
        if isinstance(raw_manifest, dict)
        else ""
    )
    voices_map = (
        raw_manifest.get("voices")
        if isinstance(raw_manifest, dict) and isinstance(raw_manifest.get("voices"), dict)
        else {}
    )

    # 1. Optimize reference turnarounds & Vintage Chandamama style exploration covers
    turnarounds = collect_turnarounds(refs_dir, optimizer)
    style_exploration = {
        "title": "Visual Development: Vintage Chandamama Style Exploration",
        "caption": (
            "These editorial cover explorations helped establish the golden-hour color palette, "
            "character silhouettes, and dramatic forest staging before transitioning to the "
            "stylized 3D volumetric look."
        ),
        "items": collect_style_exploration(refs_dir, optimizer),
    }

    # 2. Build sanitized shots list + optimize start/end keyframes
    shots_out: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    active_take_count = 0

    for shot in sort_shots(raw_manifest):
        shot_id = str(shot.get("shot_id") or "").strip()
        if not shot_id or shot_id in seen_ids:
            continue
        seen_ids.add(shot_id)

        video_cfg = shot.get("video") if isinstance(shot.get("video"), dict) else {}
        audio_cfg = shot.get("audio") if isinstance(shot.get("audio"), dict) else {}

        raw_first = str(video_cfg.get("first_frame") or "").strip()
        raw_last = str(video_cfg.get("last_frame") or "").strip()
        first_rel = optimizer.optimize_image(raw_first, subdir="shots") if raw_first else None
        last_rel = optimizer.optimize_image(raw_last, subdir="shots") if raw_last else None

        # Read active canonical take sidecar (sanitized: no local filesystem paths)
        take_meta = read_json_safe(outputs_dir / shot_id / "video" / f"{shot_id}_omni.json")
        active_take: dict[str, Any] | None = None
        if isinstance(take_meta, dict):
            active_take_count += 1
            active_take = {
                "take": str(take_meta.get("take") or "canonical"),
                "approved": bool(take_meta.get("approved", False)),
                "duration_sec": take_meta.get("duration_sec"),
                "resolution": take_meta.get("resolution") or "720p",
                "input_hash": take_meta.get("input_hash"),
                "generated_at": take_meta.get("generated_at"),
            }

        shots_out.append(
            {
                "shot_id": shot_id,
                "sequence_order": shot.get("sequence_order"),
                "title": str(shot.get("title") or f"Shot {shot_id.upper()}").strip(),
                "category": categorize_shot(shot),
                "timecode": str(shot.get("timecode") or "").strip(),
                "speaker": str(shot.get("speaker") or shot.get("character") or "").strip(),
                "dialogue": str(shot.get("dialogue") or "").strip(),
                "prompt": str(video_cfg.get("prompt") or "").strip(),
                "duration_sec": video_cfg.get("duration_sec"),
                "resolution": str(video_cfg.get("resolution") or "720p"),
                "aspect_ratio": str(video_cfg.get("aspect_ratio") or "16:9"),
                "audio_source": str(audio_cfg.get("source") or "omni_native"),
                "voice_direction": resolve_manifest_voice(shot, voices_map),
                "audio_notes": str(audio_cfg.get("notes") or "").strip(),
                "notes": str(shot.get("notes") or "").strip(),
                "first_frame": first_rel,
                "last_frame": last_rel,
                "active_take": active_take,
            }
        )

    # 3. Featured final assembled 720p video (auto-optimized with +faststart for GitHub Pages)
    final_sidecar = read_json_safe(final_video_path.with_suffix(".json"))
    final_meta = final_sidecar if isinstance(final_sidecar, dict) else {}
    probed = probe_video_metadata(final_video_path)

    poster_candidates = [
        refs_dir / "motion_graphics" / "episode_1_title.jpeg",
        refs_dir / "environments" / "hastinapur_sunrise.jpeg",
    ]
    poster_rel: str | None = None
    for cand in poster_candidates:
        if cand.exists():
            poster_rel = optimizer.optimize_image(cand, subdir="refs/motion_graphics")
            if poster_rel:
                break

    featured_video: dict[str, Any] = {
        "included": False,
        "path": None,
        "filename": final_video_path.name,
        "size_mb": None,
        "duration_sec": probed.get("duration_sec") or final_meta.get("total_duration_sec"),
        "resolution": probed.get("resolution") or final_meta.get("resolution") or "1280x720",
        "fps": probed.get("fps") or final_meta.get("fps") or 24,
        "crossfade_sec": final_meta.get("crossfade_sec", 0.12),
        "shot_count": len(shots_out),
        "poster": poster_rel,
        "embed_url": (video_embed_url or "").strip() or None,
        "placeholder_reason": None,
    }

    if final_video_path.exists() and final_video_path.is_file():
        video_dest = dist_dir / "assets" / "video" / final_video_path.name
        ok, out_mb, err_reason = prepare_web_video(
            final_video_path,
            video_dest,
            max_video_mb=max_video_mb,
        )
        featured_video["size_mb"] = out_mb
        if ok:
            featured_video["included"] = True
            featured_video["path"] = video_dest.relative_to(dist_dir).as_posix()
        else:
            featured_video["placeholder_reason"] = err_reason
    else:
        featured_video["placeholder_reason"] = (
            "Final assembled cut not found yet. Run `python pipeline/assemble.py --mode master --res 1280x720` "
            "and re-run `python build_portfolio.py`."
        )

    # 3b. Studio UI Walkthrough Demo Video (embedded under Architecture Diagram)
    studio_demo_video: dict[str, Any] = {
        "included": False,
        "path": None,
        "poster": None,
        "filename": studio_demo_video_path.name if studio_demo_video_path else "pipeline_studio_demo.mp4",
        "size_mb": None,
        "duration_sec": None,
        "resolution": "1280x720",
        "fps": 30,
        "caption": (
            "65-second UI walkthrough of Shot Pipeline Studio: shot grid filtering, take approval, "
            "manifest JSON inspection, continuity locking, dry-run validation, and master cut assembly."
        ),
    }
    if studio_demo_video_path and studio_demo_video_path.exists() and studio_demo_video_path.is_file():
        demo_probed = probe_video_metadata(studio_demo_video_path)
        demo_dest = dist_dir / "assets" / "video" / studio_demo_video_path.name
        ok_demo, demo_mb, _ = prepare_web_video(
            studio_demo_video_path,
            demo_dest,
            max_video_mb=max_video_mb,
        )
        if ok_demo:
            studio_demo_video["included"] = True
            studio_demo_video["path"] = demo_dest.relative_to(dist_dir).as_posix()
            studio_demo_video["size_mb"] = demo_mb
            studio_demo_video["duration_sec"] = demo_probed.get("duration_sec")
            studio_demo_video["resolution"] = demo_probed.get("resolution") or "1280x720"
            studio_demo_video["fps"] = demo_probed.get("fps") or 30
            demo_poster_dest = dist_dir / "assets" / "video" / f"{studio_demo_video_path.stem}_poster.webp"
            if extract_video_poster(demo_dest, demo_poster_dest, timestamp_sec=0.5):
                studio_demo_video["poster"] = demo_poster_dest.relative_to(dist_dir).as_posix()

    # 3c. Multi-Character Model Comparison (sh008_5: v006 Gemini Omni vs v007 Seedance)
    comparison_specs = [
        {
            "take": "v006",
            "model_label": "Gemini Omni 1.2 Flash",
            "status_badge": "TAKE v006 · OMNI",
            "is_active": False,
            "src": outputs_dir / "sh008_5" / "video" / "takes" / "sh008_5_omni_v006.mp4",
            "dest_stem": "sh008_5_v006_omni",
            "notes": (
                "With six small simultaneous faces in a wide frame, Omni shifts toward flatter 2D-like shading "
                "and introduces subtle eye and mouth drift on the seated princes."
            ),
        },
        {
            "take": "v007",
            "model_label": "Seedance (Approved Take)",
            "status_badge": "TAKE v007 · SEEDANCE · ACTIVE",
            "is_active": True,
            "src": outputs_dir / "sh008_5" / "video" / "takes" / "sh008_5_omni_v007.mp4",
            "dest_stem": "sh008_5_v007_seedance",
            "notes": (
                "Seedance preserves consistent 3D volumetric facial proportions, natural eye-lines, and "
                "atmospheric sunbeam depth across all six characters—imported directly as v007 with zero pipeline changes."
            ),
        },
    ]
    comparison_items: list[dict[str, Any]] = []
    comp_dir = dist_dir / "assets" / "video" / "comparisons"
    for spec in comparison_specs:
        src_clip: Path = spec["src"]
        if not src_clip.exists() or not src_clip.is_file():
            continue
        clip_probed = probe_video_metadata(src_clip)
        clip_dest = comp_dir / f"{spec['dest_stem']}.mp4"
        ok_clip, clip_mb, _ = prepare_web_video(src_clip, clip_dest, max_video_mb=max_video_mb)
        if not ok_clip:
            continue
        poster_dest = comp_dir / f"{spec['dest_stem']}_poster.webp"
        poster_rel_clip = (
            poster_dest.relative_to(dist_dir).as_posix()
            if extract_video_poster(clip_dest, poster_dest, timestamp_sec=1.5)
            else None
        )
        comparison_items.append(
            {
                "shot_id": "sh008_5",
                "take": spec["take"],
                "model_label": spec["model_label"],
                "status_badge": spec["status_badge"],
                "is_active": spec["is_active"],
                "path": clip_dest.relative_to(dist_dir).as_posix(),
                "poster": poster_rel_clip,
                "size_mb": clip_mb,
                "duration_sec": clip_probed.get("duration_sec"),
                "resolution": clip_probed.get("resolution") or "1280x720",
                "notes": spec["notes"],
            }
        )

    model_comparison: dict[str, Any] = {
        "shot_id": "sh008_5",
        "title": "Hybrid Model Fallback: 6-Character Ensemble Wide Shot (sh008_5)",
        "caption": (
            f"Gemini Omni 1.2 Flash handled {max(0, len(shots_out) - 1)} of {len(shots_out)} single- and two-character shots "
            "cleanly with fast iteration and native voice/foley, while wide ensemble framing with six small faces "
            "introduced subtle facial drift. Because the pipeline tracks takes as model-agnostic versioned assets, "
            "dropping a Seedance render in as take v007 flowed straight into active approval and FFmpeg assembly with zero code changes."
        ),
        "items": comparison_items,
    }

    # 3d. Surgical Video-to-Video Cleanup (sh011: v024 Before vs v025 After Omni Video Edit)
    video_edit_specs = [
        {
            "shot_id": "sh011",
            "take": "v024",
            "model_label": "Before — Original Take v024",
            "status_badge": "TAKE v024 · BEFORE EDIT",
            "is_active": False,
            "poster_sec": 2.0,
            "src": outputs_dir / "sh011" / "video" / "takes" / "sh011_omni_v024.mp4",
            "dest_stem": "sh011_v024_before_edit",
            "notes": (
                "Guru Drona walks in from off-screen left at 0:01 with a hallucinated forehead tilak, then turns into "
                "side profile by last_frame where his forehead center is hidden—preventing keyframe-based 'Clean & Upres Frame' cleanup."
            ),
        },
        {
            "shot_id": "sh011",
            "take": "v025",
            "model_label": "After — Omni Video Edit v025",
            "status_badge": "TAKE v025 · OMNI EDIT · ACTIVE",
            "is_active": True,
            "poster_sec": 2.0,
            "src": outputs_dir / "sh011" / "video" / "takes" / "sh011_omni_v025.mp4",
            "dest_stem": "sh011_v025_omni_edit",
            "notes": (
                "Turn-by-turn Gemini Omni video edit (via previous_interaction_id) cleanly removes Drona's forehead tilak "
                "across his entire entrance while preserving the exact two-character acting, camera push-in, and lossless v024 audio."
            ),
        },
    ]
    video_edit_items: list[dict[str, Any]] = []
    for spec in video_edit_specs:
        src_clip_ve: Path = spec["src"]
        if not src_clip_ve.exists() or not src_clip_ve.is_file():
            continue
        clip_probed_ve = probe_video_metadata(src_clip_ve)
        clip_dest_ve = comp_dir / f"{spec['dest_stem']}.mp4"
        ok_clip_ve, clip_mb_ve, _ = prepare_web_video(src_clip_ve, clip_dest_ve, max_video_mb=max_video_mb)
        if not ok_clip_ve:
            continue
        poster_dest_ve = comp_dir / f"{spec['dest_stem']}_poster.webp"
        poster_rel_ve = (
            poster_dest_ve.relative_to(dist_dir).as_posix()
            if extract_video_poster(clip_dest_ve, poster_dest_ve, timestamp_sec=float(spec.get("poster_sec", 2.0)))
            else None
        )
        video_edit_items.append(
            {
                "shot_id": spec["shot_id"],
                "take": spec["take"],
                "model_label": spec["model_label"],
                "status_badge": spec["status_badge"],
                "is_active": spec["is_active"],
                "path": clip_dest_ve.relative_to(dist_dir).as_posix(),
                "poster": poster_rel_ve,
                "size_mb": clip_mb_ve,
                "duration_sec": clip_probed_ve.get("duration_sec"),
                "resolution": clip_probed_ve.get("resolution") or "1280x720",
                "notes": spec["notes"],
            }
        )

    video_edit_comparison: dict[str, Any] = {
        "shot_id": "sh011",
        "title": "Surgical Video-to-Video Cleanup: Off-Screen Entrance Artifact Removal (sh011)",
        "caption": (
            "On most shots, 'Clean & Upres Frame' removes unwanted forehead markings on first_frame and last_frame before "
            "generation. On sh011 (take v024), however, Guru Drona is completely off-screen in first_frame and turns into "
            "side profile in last_frame with the center of his forehead hidden from camera—so keyframe cleanup could not "
            "constrain his entrance, and Omni hallucinated a tilak as he walked in. Rather than discarding an approved 8s "
            "two-character performance, we ran a turn-by-turn Gemini Omni video edit (previous_interaction_id, ~$0.56 at 720p) "
            "to remove the forehead marking in-place and losslessly muxed v024's original dialogue audio onto take v025."
        ),
        "items": video_edit_items,
    }

    # 3e. Biomechanics-Driven Motion Prompting (sh019: Live-Action Archery Reference GIF -> Prompt -> Take v023)
    sh019_shot = next((s for s in shots_out if s["shot_id"] == "sh019"), None)
    biomechanics_items: list[dict[str, Any]] = []

    archer_gif_src = refs_dir / "shots" / "archer_ref.gif"
    if archer_gif_src.exists() and archer_gif_src.is_file():
        comp_dir.mkdir(parents=True, exist_ok=True)
        gif_dest = comp_dir / "sh019_archer_ref.gif"
        if (
            not gif_dest.exists()
            or gif_dest.stat().st_size == 0
            or gif_dest.stat().st_mtime < archer_gif_src.stat().st_mtime
        ):
            shutil.copy2(archer_gif_src, gif_dest)
        gif_probed = probe_video_metadata(gif_dest)
        gif_mb = round(gif_dest.stat().st_size / (1024 * 1024), 2)
        gif_poster_dest = comp_dir / "sh019_archer_ref_poster.webp"
        gif_poster_rel = (
            gif_poster_dest.relative_to(dist_dir).as_posix()
            if extract_video_poster(gif_dest, gif_poster_dest, timestamp_sec=1.2)
            else None
        )
        gif_rel = gif_dest.relative_to(dist_dir).as_posix()
        if sh019_shot is not None:
            sh019_shot["reference_gif"] = gif_rel
        biomechanics_items.append(
            {
                "shot_id": "sh019",
                "take": "ref",
                "media_type": "gif",
                "model_label": "Live-Action Archery Reference",
                "status_badge": "LIVE-ACTION REF · BIOMECHANICS STUDY",
                "is_active": False,
                "path": gif_rel,
                "poster": gif_poster_rel,
                "size_mb": gif_mb,
                "duration_sec": gif_probed.get("duration_sec"),
                "resolution": gif_probed.get("resolution") or "426x240",
                "notes": (
                    "Recurve archery reference studied to isolate the physical release mechanics: squinted anchor, "
                    "crisp finger release, locked bow arm, straight-back jawline follow-through, and the face relaxing "
                    "as the arrow clears."
                ),
            }
        )

    sh019_take_src = outputs_dir / "sh019" / "video" / "takes" / "sh019_omni_v023.mp4"
    if not sh019_take_src.exists():
        sh019_take_src = outputs_dir / "sh019" / "video" / "sh019_omni.mp4"
    if sh019_take_src.exists() and sh019_take_src.is_file():
        sh019_probed = probe_video_metadata(sh019_take_src)
        sh019_dest = comp_dir / "sh019_v023_omni.mp4"
        ok_sh019, sh019_mb, _ = prepare_web_video(sh019_take_src, sh019_dest, max_video_mb=max_video_mb)
        if ok_sh019:
            sh019_poster_dest = comp_dir / "sh019_v023_omni_poster.webp"
            sh019_poster_rel = (
                sh019_poster_dest.relative_to(dist_dir).as_posix()
                if extract_video_poster(sh019_dest, sh019_poster_dest, timestamp_sec=0.0)
                else None
            )
            biomechanics_items.append(
                {
                    "shot_id": "sh019",
                    "take": "v023",
                    "media_type": "video",
                    "model_label": "Gemini Omni 1.2 Flash (Approved Take)",
                    "status_badge": "TAKE v023 · OMNI · ACTIVE",
                    "is_active": True,
                    "path": sh019_dest.relative_to(dist_dir).as_posix(),
                    "poster": sh019_poster_rel,
                    "size_mb": sh019_mb,
                    "duration_sec": sh019_probed.get("duration_sec"),
                    "resolution": sh019_probed.get("resolution") or "1280x720",
                    "notes": (
                        "Pinned between sh019_start.png and sh019_end.png, Omni releases straight from the squinted anchor, "
                        "recoils the drawing hand back along the jaw, relaxes the face as the arrow clears, and keeps the bow "
                        "arm locked, with only a slight temple-hair flutter and native bowstring twang foley."
                    ),
                }
            )

    biomechanics_workflow: dict[str, Any] = {
        "shot_id": "sh019",
        "title": "Biomechanics-Driven Motion Prompting: Live-Action Archery Reference (sh019)",
        "caption": (
            "To avoid generic AI motion on Arjuna's arrow release (sh019), I studied live-action archery reference "
            "footage to break down the physical timing—crisp finger release, locked bow arm, straight-back jawline "
            "recoil, and the face relaxing as the arrow clears—and translated those beats directly into the shot prompt. "
            "Take v023 tightens the match to the reference: an immediate release from the anchor and only a subtle "
            "temple-hair flutter instead of an exaggerated hair ripple."
        ),
        "prompt": sh019_shot["prompt"] if sh019_shot else "",
        "beats": [
            {
                "step": "01 · IMMEDIATE RELEASE",
                "title": "Squinted Anchor & Finger Snap",
                "observation": "Release fires straight from the locked, squinted anchor with no extra hold.",
                "prompt_clause": (
                    "“Starting directly from his locked, squinted full-draw pose, Arjuna releases immediately: with a "
                    "sudden, crisp motion, his drawing fingers snap open cleanly…”"
                ),
            },
            {
                "step": "02 · LOCKED BOW ARM",
                "title": "Clean Arrow Exit",
                "observation": "Arrow clears the frame while the bow arm and head stay steady on target.",
                "prompt_clause": (
                    "“The bowstring snaps forward with a brief vibration, and the arrow fires straight off the upper-right "
                    "edge of the frame at full speed… His left arm and empty wooden bow hold completely rock-steady and "
                    "his head remains steady on the target.”"
                ),
            },
            {
                "step": "03 · JAWLINE RECOIL",
                "title": "Follow-Through & Face Release",
                "observation": "Drawing hand tracks straight back along the jaw as the face relaxes into a calm gaze.",
                "prompt_clause": (
                    "“As his right drawing hand recoils naturally straight back along his jawline into a clean follow-through, "
                    "his entire face relaxes right away—his squinted eyes, tense brow, and set jaw smoothly softening into "
                    "a calm, open, steady gaze watching the shot fly.”"
                ),
            },
            {
                "step": "04 · RESTRAINED HAIR",
                "title": "Subtle String-Snap Flutter",
                "observation": "Only fine temple strands react to the string snap; the rest of the hair stays still.",
                "prompt_clause": (
                    "“At the moment of release, only the fine loose strands at his temples and forehead give a very slight, "
                    "brief flutter from the string snap; his topknot and the dark hair behind his ears and neck remain "
                    "almost completely still.”"
                ),
            },
        ],
        "items": biomechanics_items,
    }

    test_func_count = count_pytest_functions(TESTS_DIR)

    pipeline_architecture = [
        {
            "module": "manifest.json",
            "role": "Declarative Shot Ledger",
            "summary": (
                "Single source of truth defining sequence_order, reusable character voice profiles, "
                "dialogue, start/end keyframe continuity, and per-shot video prompts, guarded by Pydantic v2 validation."
            ),
            "highlights": [
                f"{len(shots_out)} sequenced shots",
                "SHA-256 content-addressed caching",
                "Global prompt continuity suffix",
            ],
        },
        {
            "module": "comfy_worker.py",
            "role": "Deterministic ComfyUI Automation",
            "summary": (
                "Headless API worker patching LoadImage, KSampler seeds, and UltraSharp 4x video upscaling "
                "nodes (1920x1080 Lanczos) with idempotent ffprobe resolution checks."
            ),
            "highlights": [
                "Locked deterministic seeds",
                "Idempotent 1080p UltraSharp upres",
                "Atomic file + JSON sidecar writes",
            ],
        },
        {
            "module": "assemble.py",
            "role": "FFmpeg Master Cut & Review Reel",
            "summary": (
                "Normalizes mixed-resolution takes to 1280x720 (setsar=1, yuv420p) with EBU R128 "
                "loudnorm and chains sample-accurate 0.12s xfade + acrossfade transitions across every cut."
            ),
            "highlights": [
                f"{featured_video['resolution']} / {featured_video['fps']}fps / yuv420p normalization",
                "0.12s xfade + acrossfade smoothing",
                "Sample-accurate A/V sync + sidecar",
            ],
        },
        {
            "module": "pytest",
            "role": "Automated Pipeline Verification",
            "summary": (
                "Fast offline test suite locking down duration clamping, cost estimation, take versioning, "
                "manifest schema validation, Comfy node patching, keyframe cleaning, and FFmpeg assembly."
            ),
            "highlights": [
                f"{test_func_count}+ automated tests",
                "Mocked API & real FFmpeg integration checks",
                "Zero paid API calls during CI",
            ],
        },
    ]

    raw_mb = round(optimizer.raw_bytes_total / (1024 * 1024), 2)
    opt_mb = round(optimizer.out_bytes_total / (1024 * 1024), 2)
    savings_pct = (
        round((1.0 - (optimizer.out_bytes_total / optimizer.raw_bytes_total)) * 100, 1)
        if optimizer.raw_bytes_total > 0
        else 0.0
    )

    return {
        "project": "Chronicles of Hastinapur",
        "project_slug": project_name,
        "episode": "Episode 1: The Eye of the Bird",
        "subtitle": "AI-Assisted 3D Animated Short · Production Portfolio & Technical Lookbook",
        "repo_url": (repo_url or DEFAULT_GITHUB_REPO_URL).strip(),
        "global_prompt_suffix": global_suffix,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "stats": {
            "shot_count": len(shots_out),
            "active_takes": active_take_count,
            "runtime_sec": featured_video["duration_sec"],
            "turnaround_count": sum(len(v) for v in turnarounds.values()),
            "style_exploration_count": len(style_exploration["items"]),
            "raw_images_mb": raw_mb,
            "optimized_images_mb": opt_mb,
            "image_savings_pct": savings_pct,
        },
        "featured_video": featured_video,
        "studio_demo_video": studio_demo_video,
        "model_comparison": model_comparison,
        "video_edit_comparison": video_edit_comparison,
        "biomechanics_workflow": biomechanics_workflow,
        "pipeline_architecture": pipeline_architecture,
        "style_exploration": style_exploration,
        "turnarounds": turnarounds,
        "shots": shots_out,
    }


INDEX_HTML = """<!doctype html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>Chronicles of Hastinapur — Ep 1: The Eye of the Bird | Production Portfolio</title>
    <link rel="stylesheet" href="./styles.css" />
  </head>
  <body>
    <header class="site-header">
      <div class="container header-inner">
        <div class="brand">
          <div class="brand-mark" aria-hidden="true">◆</div>
          <div>
            <div class="brand-title-row">
              <h1 id="project-title">Chronicles of Hastinapur</h1>
              <span class="sep">—</span>
              <span id="episode-title" class="episode-accent">Episode 1: The Eye of the Bird</span>
            </div>
            <p id="project-subtitle" class="brand-sub">
              AI-Assisted 3D Animated Short · Read-Only Production Portfolio &amp; Storyboard Lookbook
            </p>
          </div>
        </div>
        <div class="header-actions no-print">
          <span class="badge badge-gold" id="stat-shots">0 SHOTS</span>
          <span class="badge" id="stat-runtime">—</span>
          <a
            id="hero-github-link"
            href="https://github.com/seemarichin/dronas-archery-lesson"
            target="_blank"
            rel="noopener noreferrer"
            class="btn-github"
          >
            <svg class="github-icon" viewBox="0 0 16 16" fill="currentColor" aria-hidden="true">
              <path d="M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27s1.36.09 2 .27c1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.01 8.01 0 0 0 16 8c0-4.42-3.58-8-8-8Z" />
            </svg>
            <span>View Pipeline Source Code on GitHub</span>
          </a>
          <button type="button" id="print-btn" class="btn-gold">Print / Save PDF Lookbook</button>
        </div>
      </div>
    </header>

    <main class="container">
      <!-- Featured Master Cut Hero -->
      <section class="section hero-section" aria-label="Final Assembled Cut">
        <div class="section-head">
          <div>
            <span class="eyebrow">FINAL MASTER CUT</span>
            <h2>Assembled 720p Episode Cut</h2>
          </div>
          <div class="meta-pills" id="video-meta-pills"></div>
        </div>

        <div class="hero-card">
          <div class="video-stage" id="video-stage"></div>
          <div class="print-cover-block" id="print-cover-block"></div>
        </div>
      </section>

      <!-- Pipeline Architecture & Engineering -->
      <section class="section pipeline-engineering-section" id="pipeline-architecture" aria-label="Pipeline Architecture and Engineering">
        <div class="section-head">
          <div>
            <span class="eyebrow">TECHNICAL ARCHITECTURE</span>
            <h2>Pipeline Architecture &amp; Engineering</h2>
          </div>
          <div class="section-actions no-print">
            <a
              id="pipeline-github-link"
              href="https://github.com/seemarichin/dronas-archery-lesson"
              target="_blank"
              rel="noopener noreferrer"
              class="btn-github"
            >
              <svg class="github-icon" viewBox="0 0 16 16" fill="currentColor" aria-hidden="true">
                <path d="M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27s1.36.09 2 .27c1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.01 8.01 0 0 0 16 8c0-4.42-3.58-8-8-8Z" />
              </svg>
              <span>View Pipeline Source Code on GitHub</span>
            </a>
          </div>
        </div>
        <p class="mono-muted pipeline-suffix-line" id="global-suffix-pill"></p>

        <!-- End-to-End Architecture Data Flow Diagram -->
        <div class="arch-flow-panel" aria-label="Pipeline Data Flow Architecture Diagram">
          <div class="subsection-head">
            <span class="subsection-eyebrow">SYSTEM DATA FLOW</span>
            <span class="mono-muted">Declarative Manifest → Studio UI → FastAPI → Gemini Omni → Versioned Media</span>
          </div>
          <div class="arch-flow" role="list">
            <div class="arch-node" role="listitem">
              <div class="arch-node-top">
                <span class="arch-step">01</span>
                <span class="arch-tag">LEDGER</span>
              </div>
              <h3 class="arch-node-title"><code>manifest.json</code></h3>
              <p class="arch-node-desc">
                Single source of truth: prompts, locked voice directions, and shot timing.
              </p>
            </div>

            <div class="arch-arrow" aria-hidden="true">
              <svg viewBox="0 0 28 24" fill="none">
                <path d="M2 12H24M24 12L17 5M24 12L17 19" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" />
              </svg>
            </div>

            <div class="arch-node" role="listitem">
              <div class="arch-node-top">
                <span class="arch-step">02</span>
                <span class="arch-tag">FRONTEND</span>
              </div>
              <h3 class="arch-node-title">Shot Pipeline Studio</h3>
              <p class="arch-node-desc">
                React + Vite UI on <code>localhost:5173</code> for prompt inspection &amp; take selection.
              </p>
            </div>

            <div class="arch-arrow" aria-hidden="true">
              <svg viewBox="0 0 28 24" fill="none">
                <path d="M2 12H24M24 12L17 5M24 12L17 19" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" />
              </svg>
            </div>

            <div class="arch-node" role="listitem">
              <div class="arch-node-top">
                <span class="arch-step">03</span>
                <span class="arch-tag">API LAYER</span>
              </div>
              <h3 class="arch-node-title">Hastinapur API</h3>
              <p class="arch-node-desc">
                FastAPI + Uvicorn backend on <code>localhost:8000</code> orchestrating validation &amp; runs.
              </p>
            </div>

            <div class="arch-arrow" aria-hidden="true">
              <svg viewBox="0 0 28 24" fill="none">
                <path d="M2 12H24M24 12L17 5M24 12L17 19" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" />
              </svg>
            </div>

            <div class="arch-node" role="listitem">
              <div class="arch-node-top">
                <span class="arch-step">04</span>
                <span class="arch-tag">WORKER</span>
              </div>
              <h3 class="arch-node-title"><code>omni_worker.py</code></h3>
              <p class="arch-node-desc">
                CLI/API worker with <code>--dry-run</code> vs <code>--live</code> modes calling Gemini Omni.
              </p>
            </div>

            <div class="arch-arrow" aria-hidden="true">
              <svg viewBox="0 0 28 24" fill="none">
                <path d="M2 12H24M24 12L17 5M24 12L17 19" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" />
              </svg>
            </div>

            <div class="arch-node" role="listitem">
              <div class="arch-node-top">
                <span class="arch-step">05</span>
                <span class="arch-tag">MEDIA</span>
              </div>
              <h3 class="arch-node-title">Take Versioning &amp; Media Serving</h3>
              <p class="arch-node-desc">
                HTTP 206 byte-range video streaming, <code>v001+</code> versioned take history, and active take approval.
              </p>
            </div>
          </div>
        </div>

        <!-- Studio UI Walkthrough Demo Video -->
        <div class="studio-demo-panel" id="studio-demo-panel">
          <div class="subsection-head">
            <div>
              <span class="subsection-eyebrow">INTERACTIVE STUDIO WALKTHROUGH</span>
              <h3 class="subsection-title">Shot Pipeline Studio UI Demo</h3>
            </div>
            <div class="meta-pills" id="studio-demo-pills"></div>
          </div>
          <div class="studio-demo-card">
            <div class="studio-demo-stage" id="studio-demo-stage"></div>
            <div class="studio-demo-print-block" id="studio-demo-print-block"></div>
            <p class="studio-demo-caption" id="studio-demo-caption">
              65-second UI walkthrough of Shot Pipeline Studio: shot grid filtering, take approval,
              manifest JSON inspection, continuity locking, dry-run validation, and master cut assembly.
            </p>
          </div>
        </div>

        <!-- Core Pipeline Modules -->
        <div class="pipeline-grid" id="pipeline-grid"></div>

        <!-- Hybrid Model Fallback: sh008_5 v006 (Omni) vs v007 (Seedance) -->
        <div class="eng-subsection model-compare-panel" id="model-compare-panel">
          <div class="subsection-head">
            <span class="subsection-eyebrow">HYBRID MODEL FALLBACK · MULTI-CHARACTER CASE STUDY</span>
            <h3 class="subsection-title" id="model-compare-title">
              Hybrid Model Fallback: 6-Character Ensemble Wide Shot (sh008_5)
            </h3>
            <p class="section-caption" id="model-compare-caption"></p>
          </div>
          <div class="model-compare-grid" id="model-compare-grid"></div>
        </div>

        <!-- Surgical Video-to-Video Cleanup: sh011 v024 (Before) vs v025 (After Omni Edit) -->
        <div class="eng-subsection model-compare-panel" id="video-edit-compare-panel">
          <div class="subsection-head">
            <span class="subsection-eyebrow">VIDEO-TO-VIDEO ARTIFACT CLEANUP · OFF-SCREEN ENTRANCE CASE STUDY</span>
            <h3 class="subsection-title" id="video-edit-compare-title">
              Surgical Video-to-Video Cleanup: Off-Screen Entrance Artifact Removal (sh011)
            </h3>
            <p class="section-caption" id="video-edit-compare-caption"></p>
          </div>
          <div class="model-compare-grid" id="video-edit-compare-grid"></div>
        </div>

        <!-- Biomechanics-Driven Motion Prompting: sh019 Live-Action Archery Reference -> Prompt -> Take v023 -->
        <div class="eng-subsection model-compare-panel" id="biomechanics-compare-panel">
          <div class="subsection-head">
            <span class="subsection-eyebrow">BIOMECHANICS-DRIVEN MOTION PROMPTING · REFERENCE-TO-PROMPT WORKFLOW</span>
            <h3 class="subsection-title" id="biomechanics-compare-title">
              Biomechanics-Driven Motion Prompting: Live-Action Archery Reference (sh019)
            </h3>
            <p class="section-caption" id="biomechanics-compare-caption"></p>
          </div>
          <div class="model-compare-grid" id="biomechanics-compare-grid"></div>
          <div class="biomech-prompt-panel" id="biomechanics-prompt-panel"></div>
        </div>

        <!-- Production Engineering Takeaways (4-Card Grid) -->
        <div class="eng-subsection">
          <div class="subsection-head">
            <span class="subsection-eyebrow">LESSONS FROM PRODUCTION</span>
            <h3 class="subsection-title">Production Engineering Takeaways</h3>
          </div>
          <div class="takeaways-grid">
            <article class="takeaway-card">
              <span class="takeaway-num">01 · FRAMING</span>
              <h4>Spatial Prompt Control</h4>
              <p>
                Replaced vague camera verbs (“zoom in”, “scale by 20%”) with explicit framing rules
                (“crop top and left side, maintain aspect ratio”) for reliable start-to-end keyframe transitions.
              </p>
            </article>
            <article class="takeaway-card">
              <span class="takeaway-num">02 · ACTING TIMING</span>
              <h4>Timing Reactions Around Dialogue</h4>
              <p>
                Added explicit hold clauses so listening characters hold their expression until a spoken
                line finishes instead of reacting early.
              </p>
            </article>
            <article class="takeaway-card">
              <span class="takeaway-num">03 · RELIABILITY</span>
              <h4>Preventing Silent UI Hangs</h4>
              <p>
                Because live video calls take 1–4 minutes, running the worker synchronously inside one
                HTTP request left the UI waiting with no progress output. Added <code>[UPLOAD]</code> /
                <code>[API]</code> / <code>[DOWN]</code> stage timing logs and strict timeouts so stalled
                requests fail fast and report exactly where they stopped.
              </p>
            </article>
            <article class="takeaway-card">
              <span class="takeaway-num">04 · LOOKDEV</span>
              <h4>Clean Look-Dev Prompting</h4>
              <p>
                Replaced studio-name shorthand with direct lighting and material cues—volumetric sunbeams,
                soft skin shading, and golden-hour rim light.
              </p>
            </article>
          </div>
        </div>

        <!-- What I'd Build Next -->
        <div class="roadmap-panel">
          <div class="subsection-head">
            <span class="subsection-eyebrow">NEXT ITERATION</span>
            <h3 class="subsection-title">What I’d Build Next</h3>
          </div>
          <ul class="roadmap-list">
            <li>
              <strong>Background jobs &amp; live terminal streaming:</strong> Run generations in the
              background instead of holding open one HTTP request, streaming terminal lines live to
              the UI so you can switch shots or refresh the page mid-render.
            </li>
            <li>
              <strong>Automatic retries &amp; take recovery:</strong> Automatically retry temporary
              API timeouts (waiting progressively longer between attempts) and recover already-finished
              renders using their saved <code>interaction_id</code> if a connection drops, avoiding
              wasted credits.
            </li>
            <li>
              <strong>Automatic cut-point lighting match:</strong> Compare the last frame of one shot
              against the first frame of the next inside <code>assemble.py</code> to smooth out small
              brightness or warmth shifts across cuts without spending extra generation credits.
            </li>
            <li>
              <strong>Final 1080p production master pass:</strong> The current master cut is rendered
              at <code>1280×720</code> for rapid iteration and fast GitHub Pages streaming, with an
              optional generative upres / ComfyUI <code>1080p</code> UltraSharp pass
              (<code>comfy_worker.py</code>) reserved as the final finishing stage after picture lock.
            </li>
          </ul>
        </div>
      </section>

      <!-- Visual Development: Vintage Chandamama Style Exploration -->
      <section class="section style-exploration-section" id="style-exploration-section" aria-label="Vintage Chandamama Style Exploration">
        <div class="section-head style-exploration-head">
          <div>
            <span class="eyebrow">VISUAL DEVELOPMENT · EARLY STYLE EXPLORATION</span>
            <h2 id="style-exploration-title">Visual Development: Vintage Chandamama Style Exploration</h2>
            <p id="style-exploration-caption" class="section-caption">
              These editorial cover explorations helped establish the golden-hour color palette,
              character silhouettes, and dramatic forest staging before transitioning to the stylized 3D volumetric look.
            </p>
          </div>
        </div>
        <div class="style-exploration-grid" id="style-exploration-grid"></div>
      </section>

      <!-- Character, Prop & Environment Lookbook -->
      <section class="section" aria-label="Visual Development Lookbook">
        <div class="section-head">
          <div>
            <span class="eyebrow">VISUAL DEVELOPMENT</span>
            <h2>Character Turnarounds, Props &amp; Environments</h2>
          </div>
          <div class="tab-bar no-print" id="turnaround-tabs" role="tablist"></div>
        </div>
        <div class="turnaround-grid" id="turnaround-grid"></div>
      </section>

      <!-- Shot-by-Shot Storyboard -->
      <section class="section storyboard-section" aria-label="Shot-by-Shot Storyboard">
        <div class="section-head storyboard-head">
          <div>
            <span class="eyebrow">STORYBOARD BREAKDOWN</span>
            <h2>Shot-by-Shot Keyframes, Prompts &amp; Audio Direction</h2>
          </div>
          <div class="storyboard-controls no-print">
            <div class="filter-bar" id="shot-filters"></div>
            <input
              type="search"
              id="shot-search"
              class="search-input"
              placeholder="Search shot ID, character, line, prompt..."
              aria-label="Search shots"
            />
          </div>
        </div>
        <div class="shot-grid" id="shot-grid"></div>
      </section>

      <!-- About / Dedication Note -->
      <section class="dedication-section" aria-label="About and Dedication">
        <p class="dedication-note">
          Dedicated to my late father, who worked at Chandamama and brought home a new issue every Sunday—where I first fell in love with illustrated storytelling. Built as an exploration of how modern generative tools can carry those timeless stories forward.
        </p>
      </section>
    </main>

    <footer class="site-footer">
      <div class="container footer-inner">
        <span>Chronicles of Hastinapur · Architected &amp; Directed with Google Antigravity + Gemini Omni</span>
        <span class="mono-muted" id="footer-meta"></span>
      </div>
    </footer>

    <!-- Lightbox Modal for Full Prompt & High-Res Frame Inspection -->
    <div id="lightbox" class="lightbox hidden no-print" role="dialog" aria-modal="true" aria-label="Detail view">
      <div class="lightbox-backdrop" id="lightbox-backdrop"></div>
      <div class="lightbox-dialog">
        <div class="lightbox-header">
          <div id="lightbox-title" class="lightbox-title"></div>
          <button type="button" id="lightbox-close" class="lightbox-close" aria-label="Close">&times;</button>
        </div>
        <div id="lightbox-body" class="lightbox-body"></div>
      </div>
    </div>

    <script src="./data/portfolio.js"></script>
    <script src="./app.js"></script>
  </body>
</html>
"""

STYLES_CSS = """:root {
  --bg: #0e1015;
  --surface: #151821;
  --surface-2: #191d28;
  --border: #232836;
  --border-hi: rgba(212, 163, 81, 0.5);
  --gold: #d4a351;
  --gold-soft: #f3d496;
  --text: #e6e8ee;
  --text-strong: #f5f6fa;
  --muted: #8f98ae;
  --muted-2: #667089;
  --emerald: #34d399;
  --radius: 12px;
  --mono: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", monospace;
  --sans: system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
}

* {
  box-sizing: border-box;
}

html,
body {
  margin: 0;
  padding: 0;
  background: var(--bg);
  color: var(--text);
  font-family: var(--sans);
  line-height: 1.5;
  -webkit-font-smoothing: antialiased;
}

.container {
  max-width: 1440px;
  margin: 0 auto;
  padding: 0 24px;
}

/* Header */
.site-header {
  position: sticky;
  top: 0;
  z-index: 20;
  border-bottom: 1px solid var(--border);
  background: rgba(14, 16, 21, 0.94);
  backdrop-filter: blur(10px);
}

.header-inner {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  padding-top: 14px;
  padding-bottom: 14px;
}

.brand {
  display: flex;
  align-items: center;
  gap: 12px;
}

.brand-mark {
  width: 36px;
  height: 36px;
  display: grid;
  place-items: center;
  border-radius: 9px;
  border: 1px solid rgba(212, 163, 81, 0.4);
  background: rgba(212, 163, 81, 0.12);
  color: var(--gold);
  font-size: 16px;
}

.brand-title-row {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 8px;
}

.brand-title-row h1 {
  margin: 0;
  font-size: 16px;
  font-weight: 700;
  color: var(--text-strong);
  letter-spacing: -0.01em;
}

.sep {
  color: #3f475c;
}

.episode-accent {
  font-size: 14px;
  font-weight: 600;
  color: var(--gold);
}

.brand-sub {
  margin: 2px 0 0;
  font-family: var(--mono);
  font-size: 11px;
  color: var(--muted);
}

.header-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}

.badge {
  display: inline-flex;
  align-items: center;
  padding: 4px 10px;
  border-radius: 999px;
  border: 1px solid var(--border);
  background: var(--surface);
  font-family: var(--mono);
  font-size: 11px;
  color: var(--text);
}

.badge-gold {
  border-color: rgba(212, 163, 81, 0.45);
  background: rgba(212, 163, 81, 0.12);
  color: var(--gold-soft);
}

.btn-gold {
  cursor: pointer;
  padding: 7px 13px;
  border-radius: 8px;
  border: 1px solid var(--gold);
  background: var(--gold);
  color: #0e1015;
  font-family: var(--sans);
  font-size: 12px;
  font-weight: 700;
  transition: background 0.15s ease;
}

.btn-gold:hover {
  background: #e2b464;
}

.btn-github {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  padding: 7px 13px;
  border-radius: 8px;
  border: 1px solid rgba(212, 163, 81, 0.55);
  background: rgba(212, 163, 81, 0.12);
  color: var(--gold-soft);
  font-family: var(--sans);
  font-size: 12px;
  font-weight: 700;
  text-decoration: none;
  transition: background 0.15s ease, border-color 0.15s ease, color 0.15s ease;
}

.btn-github:hover {
  border-color: var(--gold);
  background: rgba(212, 163, 81, 0.22);
  color: #fff3d6;
}

.github-icon {
  width: 14px;
  height: 14px;
  flex-shrink: 0;
}

.section-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}

.pipeline-suffix-line {
  margin: -4px 0 14px;
}

/* Architecture Data Flow Diagram */
.arch-flow-panel {
  margin-bottom: 16px;
  padding: 16px;
  border-radius: var(--radius);
  border: 1px solid var(--border);
  background: linear-gradient(180deg, rgba(25, 29, 40, 0.92), rgba(18, 21, 29, 0.96));
}

.subsection-head {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 12px;
}

.subsection-eyebrow {
  font-family: var(--mono);
  font-size: 10px;
  font-weight: 700;
  letter-spacing: 0.1em;
  text-transform: uppercase;
  color: var(--gold);
}

.subsection-title {
  margin: 0;
  font-size: 15px;
  font-weight: 700;
  color: var(--text-strong);
}

.arch-flow {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 24px minmax(0, 1fr) 24px minmax(0, 1fr) 24px minmax(0, 1fr) 24px minmax(0, 1fr);
  align-items: stretch;
  gap: 8px;
}

.arch-node {
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding: 13px 12px;
  border-radius: 10px;
  border: 1px solid var(--border);
  background: var(--bg);
  transition: border-color 0.15s ease;
}

.arch-node:hover {
  border-color: var(--border-hi);
}

.arch-node-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
}

.arch-step {
  font-family: var(--mono);
  font-size: 10px;
  font-weight: 700;
  color: var(--gold);
}

.arch-tag {
  padding: 1px 6px;
  border-radius: 4px;
  border: 1px solid rgba(212, 163, 81, 0.35);
  background: rgba(212, 163, 81, 0.1);
  font-family: var(--mono);
  font-size: 9px;
  font-weight: 700;
  letter-spacing: 0.06em;
  color: var(--gold-soft);
}

.arch-node-title {
  margin: 0;
  font-size: 13px;
  font-weight: 700;
  color: var(--text-strong);
  line-height: 1.3;
}

.arch-node-title code,
.arch-node-desc code,
.roadmap-list code {
  font-family: var(--mono);
  font-size: 0.92em;
  padding: 1px 5px;
  border-radius: 4px;
  background: rgba(212, 163, 81, 0.1);
  color: var(--gold-soft);
}

.arch-node-desc {
  margin: 0;
  font-size: 11.5px;
  line-height: 1.48;
  color: var(--muted);
}

.arch-arrow {
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--gold);
  opacity: 0.85;
}

.arch-arrow svg {
  width: 20px;
  height: 18px;
}

/* Studio UI Walkthrough Video */
.studio-demo-panel {
  margin-bottom: 18px;
}

.studio-demo-card {
  overflow: hidden;
  border-radius: var(--radius);
  border: 1px solid var(--border);
  background: var(--surface);
  box-shadow: 0 12px 32px rgba(0, 0, 0, 0.38);
}

.studio-demo-stage {
  background: #06070a;
}

.studio-demo-video {
  display: block;
  width: 100%;
  aspect-ratio: 16 / 9;
  max-height: 580px;
  background: #090b0f;
}

.studio-demo-caption {
  margin: 0;
  padding: 10px 14px;
  border-top: 1px solid var(--border);
  background: var(--surface-2);
  font-size: 12.5px;
  line-height: 1.5;
  color: var(--muted);
}

.studio-demo-print-block {
  display: none;
}

/* Production Engineering Takeaways */
.eng-subsection {
  margin-top: 20px;
}

/* Hybrid Model Comparison (v006 Omni vs v007 Seedance) */
.model-compare-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 16px;
  margin-top: 12px;
}

.compare-card {
  overflow: hidden;
  border-radius: var(--radius);
  border: 1px solid var(--border);
  background: var(--surface);
  display: flex;
  flex-direction: column;
}

.compare-card.is-active {
  border-color: rgba(52, 211, 153, 0.45);
  box-shadow: 0 10px 28px rgba(0, 0, 0, 0.35);
}

.compare-card-head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 10px 13px;
  border-bottom: 1px solid var(--border);
  background: var(--surface-2);
}

.compare-card-title {
  margin: 0;
  font-size: 13px;
  font-weight: 700;
  color: var(--text-strong);
}

.compare-badge {
  padding: 2px 8px;
  border-radius: 5px;
  border: 1px solid rgba(212, 163, 81, 0.4);
  background: rgba(212, 163, 81, 0.1);
  font-family: var(--mono);
  font-size: 10px;
  font-weight: 700;
  color: var(--gold-soft);
}

.compare-badge.active {
  border-color: rgba(52, 211, 153, 0.45);
  background: rgba(52, 211, 153, 0.12);
  color: #6ee7b7;
}

.compare-video {
  display: block;
  width: 100%;
  aspect-ratio: 16 / 9;
  background: #06070a;
}

.compare-gif {
  display: block;
  width: 100%;
  aspect-ratio: 16 / 9;
  object-fit: contain;
  background: #06070a;
}

.compare-print-img {
  display: none;
}

/* Biomechanics Reference-to-Prompt Breakdown (sh019) */
.biomech-prompt-panel {
  margin-top: 14px;
  display: grid;
  gap: 12px;
}

.biomech-beats-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 12px;
}

.biomech-beat-card {
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding: 13px;
  border-radius: var(--radius);
  border: 1px solid var(--border);
  background: var(--surface);
}

.biomech-beat-step {
  font-family: var(--mono);
  font-size: 10px;
  font-weight: 700;
  letter-spacing: 0.06em;
  color: var(--gold);
}

.biomech-beat-title {
  margin: 0;
  font-size: 13px;
  font-weight: 700;
  color: var(--text-strong);
}

.biomech-beat-obs {
  margin: 0;
  font-size: 11.5px;
  line-height: 1.5;
  color: var(--muted);
}

.biomech-beat-clause {
  margin: 2px 0 0;
  padding: 7px 9px;
  border-left: 2px solid rgba(212, 163, 81, 0.65);
  border-radius: 0 6px 6px 0;
  background: rgba(212, 163, 81, 0.06);
  font-size: 11.5px;
  line-height: 1.5;
  color: #d7deee;
}

.biomech-full-prompt {
  padding: 13px 15px;
  border-radius: var(--radius);
  border: 1px solid rgba(212, 163, 81, 0.32);
  background: linear-gradient(180deg, rgba(25, 29, 40, 0.92), rgba(18, 21, 29, 0.96));
}

.biomech-full-prompt-head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 6px;
}

.biomech-full-prompt-text {
  margin: 0;
  font-size: 12.5px;
  line-height: 1.6;
  color: var(--text);
}

.tag-ref {
  border-color: rgba(212, 163, 81, 0.45);
  background: rgba(212, 163, 81, 0.12);
  color: var(--gold-soft);
}

.lightbox-ref-block {
  margin-top: 12px;
  padding: 12px;
  border-radius: 10px;
  border: 1px solid rgba(212, 163, 81, 0.35);
  background: rgba(21, 24, 33, 0.9);
}

.lightbox-ref-gif {
  display: block;
  width: 100%;
  max-height: 300px;
  object-fit: contain;
  border-radius: 6px;
  background: #06070a;
  margin-top: 6px;
}

.compare-notes {
  margin: 0;
  padding: 11px 13px 13px;
  font-size: 12px;
  line-height: 1.55;
  color: var(--muted);
}

.eng-subsection .subsection-head,
.roadmap-panel .subsection-head {
  flex-direction: column;
  align-items: flex-start;
  gap: 2px;
}

.takeaways-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 14px;
}

.takeaway-card {
  display: flex;
  flex-direction: column;
  gap: 7px;
  padding: 15px;
  border-radius: var(--radius);
  border: 1px solid var(--border);
  background: var(--surface);
}

.takeaway-num {
  font-family: var(--mono);
  font-size: 10px;
  font-weight: 700;
  letter-spacing: 0.06em;
  color: var(--gold);
}

.takeaway-card h4 {
  margin: 0;
  font-size: 14px;
  font-weight: 700;
  color: var(--text-strong);
}

.takeaway-card p {
  margin: 0;
  font-size: 12px;
  line-height: 1.55;
  color: var(--muted);
}

/* What I'd Build Next */
.roadmap-panel {
  margin-top: 16px;
  padding: 16px 18px;
  border-radius: var(--radius);
  border: 1px solid rgba(212, 163, 81, 0.3);
  background: linear-gradient(135deg, rgba(212, 163, 81, 0.07), rgba(21, 24, 33, 0.96) 45%);
}

.roadmap-list {
  margin: 0;
  padding-left: 18px;
  display: grid;
  gap: 7px;
  font-size: 12.5px;
  line-height: 1.55;
  color: var(--text);
}

.roadmap-list li::marker {
  color: var(--gold);
}

.roadmap-list strong {
  color: var(--text-strong);
}

.section-caption {
  margin: 6px 0 0;
  max-width: 760px;
  font-size: 13px;
  line-height: 1.55;
  color: var(--muted);
}

/* Vintage Chandamama Style Exploration Gallery */
.style-exploration-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 16px;
  max-width: 860px;
}

.style-card {
  cursor: pointer;
  overflow: hidden;
  border-radius: var(--radius);
  border: 1px solid var(--border);
  background: var(--surface);
  transition: border-color 0.15s ease, transform 0.15s ease, box-shadow 0.15s ease;
}

.style-card:hover {
  border-color: var(--border-hi);
  transform: translateY(-2px);
  box-shadow: 0 14px 32px rgba(0, 0, 0, 0.45);
}

.style-card-media {
  position: relative;
  background: radial-gradient(circle at 50% 35%, rgba(212, 163, 81, 0.1), #080a0f 72%);
  padding: 14px;
  display: flex;
  align-items: center;
  justify-content: center;
  border-bottom: 1px solid var(--border);
}

.style-card-media img {
  display: block;
  width: 100%;
  max-height: 440px;
  aspect-ratio: 3 / 4;
  object-fit: contain;
  border-radius: 6px;
}

.style-card-caption {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 11px 14px;
}

.style-card-title {
  font-size: 13px;
  font-weight: 700;
  color: var(--text-strong);
}

.style-card-edition {
  flex-shrink: 0;
  padding: 2px 7px;
  border-radius: 5px;
  border: 1px solid rgba(212, 163, 81, 0.4);
  background: rgba(212, 163, 81, 0.1);
  font-family: var(--mono);
  font-size: 10px;
  font-weight: 700;
  color: var(--gold-soft);
}

/* Sections */
.section {
  padding: 28px 0 12px;
}

.section-head {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 14px;
}

.eyebrow {
  display: block;
  font-family: var(--mono);
  font-size: 10px;
  font-weight: 700;
  letter-spacing: 0.1em;
  color: var(--gold);
  margin-bottom: 3px;
}

.section-head h2 {
  margin: 0;
  font-size: 19px;
  font-weight: 700;
  color: var(--text-strong);
}

.mono-muted {
  font-family: var(--mono);
  font-size: 11px;
  color: var(--muted);
}

.meta-pills {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

/* Featured Video Hero */
.hero-card {
  overflow: hidden;
  border-radius: var(--radius);
  border: 1px solid var(--border);
  background: var(--surface);
  box-shadow: 0 16px 40px rgba(0, 0, 0, 0.45);
}

.video-stage {
  background: #06070a;
}

.hero-video {
  display: block;
  width: 100%;
  max-height: 620px;
  aspect-ratio: 16 / 9;
  background: #000;
}

.video-placeholder {
  position: relative;
  aspect-ratio: 16 / 9;
  max-height: 520px;
  width: 100%;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  text-align: center;
  padding: 32px;
  background-size: cover;
  background-position: center;
}

.video-placeholder::before {
  content: "";
  position: absolute;
  inset: 0;
  background: rgba(10, 12, 18, 0.78);
}

.video-placeholder-inner {
  position: relative;
  z-index: 1;
  max-width: 560px;
}

.video-placeholder h3 {
  margin: 0 0 8px;
  color: var(--gold-soft);
  font-size: 18px;
}

.video-placeholder p {
  margin: 0 0 14px;
  font-size: 13px;
  color: var(--text);
}

.print-cover-block {
  display: none;
}

/* Pipeline Architecture */
.pipeline-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 14px;
}

.pipeline-card {
  border-radius: var(--radius);
  border: 1px solid var(--border);
  background: var(--surface);
  padding: 16px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.pipeline-module {
  display: inline-block;
  align-self: flex-start;
  padding: 2px 8px;
  border-radius: 6px;
  border: 1px solid rgba(212, 163, 81, 0.4);
  background: rgba(212, 163, 81, 0.1);
  color: var(--gold-soft);
  font-family: var(--mono);
  font-size: 11px;
  font-weight: 700;
}

.pipeline-role {
  margin: 0;
  font-size: 14px;
  font-weight: 700;
  color: var(--text-strong);
}

.pipeline-summary {
  margin: 0;
  font-size: 12px;
  color: var(--muted);
  line-height: 1.55;
}

.pipeline-list {
  margin: 4px 0 0;
  padding-left: 16px;
  font-family: var(--mono);
  font-size: 11px;
  color: #b7c0d6;
}

.pipeline-list li {
  margin-bottom: 3px;
}

/* Turnaround Gallery */
.tab-bar,
.filter-bar {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.pill-btn {
  cursor: pointer;
  padding: 5px 11px;
  border-radius: 7px;
  border: 1px solid var(--border);
  background: var(--surface);
  color: var(--muted);
  font-size: 12px;
  font-weight: 600;
  transition: all 0.14s ease;
}

.pill-btn:hover {
  border-color: #364059;
  color: var(--text-strong);
}

.pill-btn.active {
  border-color: var(--gold);
  background: rgba(212, 163, 81, 0.16);
  color: var(--gold-soft);
}

.turnaround-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 12px;
}

.turnaround-card {
  cursor: pointer;
  overflow: hidden;
  border-radius: 10px;
  border: 1px solid var(--border);
  background: var(--surface);
  transition: border-color 0.15s ease, transform 0.15s ease;
}

.turnaround-card:hover {
  border-color: var(--border-hi);
  transform: translateY(-2px);
}

.turnaround-card img {
  display: block;
  width: 100%;
  aspect-ratio: 16 / 9;
  object-fit: cover;
  background: #0a0c10;
}

.turnaround-caption {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 8px 10px;
  font-size: 12px;
  font-weight: 600;
  color: var(--text-strong);
}

.turnaround-group {
  font-family: var(--mono);
  font-size: 10px;
  color: var(--gold);
}

/* Storyboard Controls */
.storyboard-controls {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
}

.search-input {
  width: 260px;
  padding: 6px 11px;
  border-radius: 7px;
  border: 1px solid var(--border);
  background: var(--surface);
  color: var(--text);
  font-size: 12px;
}

.search-input:focus {
  outline: none;
  border-color: var(--gold);
}

/* Storyboard Cards */
.shot-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 16px;
}

.shot-card {
  border-radius: var(--radius);
  border: 1px solid var(--border);
  background: var(--surface);
  overflow: hidden;
  display: flex;
  flex-direction: column;
}

.shot-card-header {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 11px 14px;
  border-bottom: 1px solid var(--border);
  background: var(--surface-2);
}

.shot-id-group {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}

.shot-id-pill {
  padding: 2px 8px;
  border-radius: 5px;
  border: 1px solid rgba(212, 163, 81, 0.55);
  background: rgba(212, 163, 81, 0.14);
  color: var(--gold-soft);
  font-family: var(--mono);
  font-size: 11px;
  font-weight: 700;
}

.shot-title {
  margin: 0;
  font-size: 13px;
  font-weight: 700;
  color: var(--text-strong);
}

.shot-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  font-family: var(--mono);
  font-size: 10px;
}

.tag {
  padding: 2px 7px;
  border-radius: 4px;
  border: 1px solid var(--border);
  background: var(--bg);
  color: var(--muted);
}

.tag-take {
  border-color: rgba(52, 211, 153, 0.35);
  background: rgba(52, 211, 153, 0.1);
  color: #6ee7b7;
}

.shot-frames {
  display: grid;
  gap: 1px;
  background: var(--border);
  border-bottom: 1px solid var(--border);
}

.shot-frames.two-frames {
  grid-template-columns: repeat(2, minmax(0, 1fr));
}

.shot-frames.one-frame {
  grid-template-columns: 1fr;
}

.frame-figure {
  position: relative;
  margin: 0;
  background: #090b0f;
  cursor: pointer;
}

.frame-figure img {
  display: block;
  width: 100%;
  aspect-ratio: 16 / 9;
  object-fit: cover;
}

.frame-label {
  position: absolute;
  left: 8px;
  bottom: 8px;
  padding: 2px 7px;
  border-radius: 4px;
  background: rgba(14, 16, 21, 0.85);
  border: 1px solid rgba(255, 255, 255, 0.12);
  font-family: var(--mono);
  font-size: 10px;
  color: var(--gold-soft);
}

.shot-body {
  padding: 13px 14px 14px;
  display: flex;
  flex-direction: column;
  gap: 10px;
  flex: 1;
}

.shot-dialogue {
  margin: 0;
  padding: 8px 10px;
  border-left: 2px solid var(--gold);
  background: rgba(212, 163, 81, 0.06);
  border-radius: 0 6px 6px 0;
  font-size: 12.5px;
  color: var(--text-strong);
}

.shot-speaker {
  display: block;
  font-family: var(--mono);
  font-size: 10px;
  text-transform: uppercase;
  color: var(--gold);
  margin-bottom: 2px;
}

.detail-block {
  font-size: 12px;
  color: #c1c8da;
}

.detail-label {
  display: block;
  font-family: var(--mono);
  font-size: 10px;
  font-weight: 700;
  letter-spacing: 0.05em;
  text-transform: uppercase;
  color: var(--muted);
  margin-bottom: 3px;
}

.prompt-text {
  margin: 0;
  display: -webkit-box;
  -webkit-line-clamp: 4;
  -webkit-box-orient: vertical;
  overflow: hidden;
  line-height: 1.5;
}

.shot-footer {
  margin-top: auto;
  padding-top: 8px;
  border-top: 1px solid #1e2330;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  font-family: var(--mono);
  font-size: 10px;
  color: var(--muted-2);
}

.link-btn {
  cursor: pointer;
  background: none;
  border: none;
  padding: 0;
  font-family: var(--mono);
  font-size: 11px;
  font-weight: 600;
  color: var(--gold);
}

.link-btn:hover {
  color: var(--gold-soft);
  text-decoration: underline;
}

/* Dedication Note */
.dedication-section {
  margin: 28px auto 4px;
  padding: 20px 16px 4px;
  max-width: 640px;
  text-align: center;
}

.dedication-section::before {
  content: "";
  display: block;
  width: 44px;
  height: 1px;
  margin: 0 auto 14px;
  background: rgba(212, 163, 81, 0.32);
}

.dedication-note {
  margin: 0;
  font-size: 12.5px;
  line-height: 1.7;
  color: var(--muted);
  letter-spacing: 0.01em;
}

/* Footer */
.site-footer {
  margin-top: 36px;
  border-top: 1px solid var(--border);
  padding: 18px 0 28px;
  font-size: 12px;
  color: var(--muted);
}

.footer-inner {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  gap: 8px;
}

/* Lightbox */
.lightbox {
  position: fixed;
  inset: 0;
  z-index: 60;
  display: grid;
  place-items: center;
  padding: 20px;
}

.lightbox.hidden {
  display: none;
}

.lightbox-backdrop {
  position: fixed;
  inset: 0;
  background: rgba(5, 7, 10, 0.84);
  backdrop-filter: blur(4px);
}

.lightbox-dialog {
  position: relative;
  z-index: 1;
  width: min(980px, 100%);
  max-height: 90vh;
  overflow: auto;
  border-radius: 14px;
  border: 1px solid var(--border);
  background: var(--surface);
  box-shadow: 0 24px 64px rgba(0, 0, 0, 0.65);
}

.lightbox-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 12px 16px;
  border-bottom: 1px solid var(--border);
  background: var(--surface-2);
}

.lightbox-title {
  font-size: 14px;
  font-weight: 700;
  color: var(--text-strong);
}

.lightbox-close {
  cursor: pointer;
  width: 30px;
  height: 30px;
  border-radius: 7px;
  border: 1px solid var(--border);
  background: var(--bg);
  color: var(--text);
  font-size: 20px;
  line-height: 1;
}

.lightbox-body {
  padding: 16px;
}

.lightbox-img {
  display: block;
  width: 100%;
  max-height: 68vh;
  object-fit: contain;
  border-radius: 8px;
  background: #06070a;
}

.lightbox-meta {
  margin-top: 14px;
  display: grid;
  gap: 10px;
  font-size: 13px;
  color: var(--text);
}

/* Responsive */
@media (max-width: 1100px) {
  .pipeline-grid,
  .takeaways-grid,
  .biomech-beats-grid,
  .turnaround-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 980px) {
  .arch-flow {
    grid-template-columns: 1fr;
    gap: 6px;
  }
  .arch-arrow {
    padding: 2px 0;
  }
  .arch-arrow svg {
    transform: rotate(90deg);
  }
}

@media (max-width: 820px) {
  .shot-grid,
  .model-compare-grid {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 680px) {
  .style-exploration-grid {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 560px) {
  .pipeline-grid,
  .takeaways-grid,
  .biomech-beats-grid,
  .turnaround-grid {
    grid-template-columns: 1fr;
  }
  .search-input {
    width: 100%;
  }
}

/* =====================================================================
   Landscape PDF Lookbook Print Stylesheet (@media print)
   ===================================================================== */
@page {
  size: landscape;
  margin: 10mm;
}

@media print {
  * {
    -webkit-print-color-adjust: exact !important;
    print-color-adjust: exact !important;
  }

  html,
  body {
    background: #ffffff !important;
    color: #14171f !important;
    font-size: 10pt;
  }

  .no-print {
    display: none !important;
  }

  .container {
    max-width: none !important;
    padding: 0 !important;
  }

  .site-header {
    position: static !important;
    background: #ffffff !important;
    border-bottom: 2px solid #b8842e !important;
    margin-bottom: 10px;
  }

  .header-inner {
    padding: 4px 0 8px !important;
  }

  .brand-title-row h1,
  .section-head h2,
  .shot-title,
  .pipeline-role,
  .turnaround-caption {
    color: #11131a !important;
  }

  .episode-accent,
  .eyebrow {
    color: #9a6b1d !important;
  }

  .brand-sub,
  .mono-muted,
  .pipeline-summary,
  .detail-label,
  .shot-footer {
    color: #4b5568 !important;
  }

  .section {
    padding: 10px 0 !important;
  }

  /* Replace interactive video player with a clean cover poster + cut specs */
  .video-stage,
  .studio-demo-stage,
  .compare-video,
  .compare-gif {
    display: none !important;
  }

  .compare-print-img {
    display: block !important;
    width: 100%;
    aspect-ratio: 16 / 9;
    object-fit: cover;
  }

  .compare-card {
    background: #ffffff !important;
    border: 1px solid #d4d8e2 !important;
    box-shadow: none !important;
    break-inside: avoid !important;
    page-break-inside: avoid !important;
  }

  .compare-card-head {
    background: #f5f6f9 !important;
    border-bottom: 1px solid #d4d8e2 !important;
  }

  .compare-card-title {
    color: #11131a !important;
  }

  .compare-notes {
    color: #364056 !important;
  }

  .studio-demo-print-block {
    display: block !important;
    padding: 10px;
    background: #faf8f4 !important;
  }

  .studio-demo-print-block img {
    display: block;
    width: 100%;
    max-height: 300px;
    object-fit: contain;
    border-radius: 6px;
    border: 1px solid #d9d0be;
  }

  .studio-demo-card {
    background: #ffffff !important;
    border: 1px solid #d4d8e2 !important;
    box-shadow: none !important;
    break-inside: avoid !important;
    page-break-inside: avoid !important;
  }

  .studio-demo-caption {
    background: #f5f6f9 !important;
    color: #364056 !important;
    border-top: 1px solid #d4d8e2 !important;
  }

  .print-cover-block {
    display: grid !important;
    grid-template-columns: 1.4fr 1fr;
    gap: 16px;
    align-items: center;
    padding: 12px;
    background: #faf8f4 !important;
    border: 1px solid #d9d0be !important;
  }

  .print-cover-block img {
    width: 100%;
    aspect-ratio: 16 / 9;
    object-fit: cover;
    border-radius: 6px;
    border: 1px solid #d9d0be;
  }

  .hero-card,
  .arch-flow-panel,
  .arch-node,
  .pipeline-card,
  .takeaway-card,
  .biomech-beat-card,
  .biomech-full-prompt,
  .roadmap-panel,
  .style-card,
  .turnaround-card,
  .shot-card {
    background: #ffffff !important;
    border: 1px solid #d4d8e2 !important;
    box-shadow: none !important;
    break-inside: avoid !important;
    page-break-inside: avoid !important;
  }

  .biomech-beats-grid {
    grid-template-columns: repeat(4, minmax(0, 1fr)) !important;
    gap: 8px !important;
  }

  .biomech-beat-title {
    color: #11131a !important;
  }

  .biomech-beat-step {
    color: #9a6b1d !important;
  }

  .biomech-beat-obs,
  .biomech-full-prompt-text {
    color: #364056 !important;
  }

  .biomech-beat-clause {
    background: #fdf9f0 !important;
    color: #14171f !important;
    border-left-color: #b8842e !important;
  }

  .arch-node-title,
  .takeaway-card h4,
  .subsection-title,
  .roadmap-list strong {
    color: #11131a !important;
  }

  .arch-node-desc,
  .takeaway-card p,
  .roadmap-list {
    color: #364056 !important;
  }

  .arch-step,
  .takeaway-num,
  .subsection-eyebrow,
  .arch-arrow {
    color: #9a6b1d !important;
  }

  .arch-tag,
  .arch-node-title code,
  .arch-node-desc code,
  .roadmap-list code {
    background: #fbf3e2 !important;
    border-color: #c8953d !important;
    color: #7d530e !important;
  }

  .takeaways-grid {
    grid-template-columns: repeat(4, minmax(0, 1fr)) !important;
    gap: 8px !important;
  }

  .style-card-media {
    background: #faf8f4 !important;
    border-bottom: 1px solid #d9d0be !important;
  }

  .style-card-title {
    color: #11131a !important;
  }

  .style-card-edition {
    background: #fbf3e2 !important;
    border-color: #c8953d !important;
    color: #7d530e !important;
  }

  .pipeline-grid {
    grid-template-columns: repeat(4, minmax(0, 1fr)) !important;
    gap: 8px !important;
  }

  .pipeline-module,
  .shot-id-pill {
    background: #fbf3e2 !important;
    border-color: #c8953d !important;
    color: #7d530e !important;
  }

  .pipeline-list {
    color: #2b3242 !important;
  }

  .turnaround-grid {
    grid-template-columns: repeat(4, minmax(0, 1fr)) !important;
    gap: 8px !important;
  }

  .storyboard-section {
    break-before: page;
    page-break-before: always;
  }

  .shot-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr)) !important;
    gap: 10px !important;
  }

  .shot-card-header {
    background: #f5f6f9 !important;
    border-bottom: 1px solid #d4d8e2 !important;
    padding: 7px 10px !important;
  }

  .tag {
    background: #f1f3f8 !important;
    border-color: #cfd5e3 !important;
    color: #364056 !important;
  }

  .tag-take {
    background: #e9f9f1 !important;
    border-color: #8fd4b2 !important;
    color: #146c43 !important;
  }

  .shot-dialogue {
    background: #fdf9f0 !important;
    color: #14171f !important;
    border-left-color: #b8842e !important;
  }

  .shot-speaker {
    color: #8c5d12 !important;
  }

  .detail-block {
    color: #222834 !important;
  }

  .prompt-text {
    display: block !important;
    -webkit-line-clamp: unset !important;
    overflow: visible !important;
    font-size: 9pt !important;
  }

  .dedication-note {
    color: #555e72 !important;
  }

  .site-footer {
    border-top: 1px solid #d4d8e2 !important;
    color: #555e72 !important;
  }
}
"""

APP_JS = r"""(function () {
  "use strict";

  const CATEGORY_LABELS = {
    all: "All",
    title_cards: "Title Cards",
    character_cards: "Character Cards",
    dialogue: "Dialogue",
    action: "Action",
  };

  const TURNAROUND_GROUPS = [
    { id: "all", label: "All Assets" },
    { id: "characters", label: "Characters" },
    { id: "props", label: "Props" },
    { id: "environments", label: "Environments" },
    { id: "motion_graphics", label: "Motion Graphics" },
  ];

  let state = {
    data: null,
    turnaroundTab: "all",
    shotFilter: "all",
    search: "",
  };

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = String(text);
    return node;
  }

  function formatRuntime(sec) {
    if (typeof sec !== "number" || !Number.isFinite(sec)) return "—";
    const mins = Math.floor(sec / 60);
    const rem = (sec - mins * 60).toFixed(1).padStart(4, "0");
    return mins > 0 ? `${mins}m ${rem}s` : `${sec.toFixed(1)}s`;
  }

  async function loadPortfolioData() {
    try {
      const res = await fetch("./data/portfolio.json", {
        cache: "no-cache",
        headers: { Accept: "application/json" },
      });
      if (res.ok) {
        return await res.json();
      }
    } catch (_) {
      // Offline file:// fallback below
    }
    if (window.__PORTFOLIO_DATA__) {
      return window.__PORTFOLIO_DATA__;
    }
    throw new Error("Unable to load data/portfolio.json");
  }

  function openLightbox(title, bodyBuilder) {
    const modal = document.getElementById("lightbox");
    const titleEl = document.getElementById("lightbox-title");
    const bodyEl = document.getElementById("lightbox-body");
    titleEl.textContent = title;
    bodyEl.innerHTML = "";
    bodyBuilder(bodyEl);
    modal.classList.remove("hidden");
  }

  function closeLightbox() {
    document.getElementById("lightbox").classList.add("hidden");
  }

  function renderHeader(data) {
    document.getElementById("project-title").textContent = data.project;
    document.getElementById("episode-title").textContent = data.episode;
    document.getElementById("project-subtitle").textContent = data.subtitle;
    document.getElementById("stat-shots").textContent = `${data.stats.shot_count} SHOTS`;
    document.getElementById("stat-runtime").textContent =
      data.stats.runtime_sec ? `RUNTIME ${formatRuntime(data.stats.runtime_sec)}` : "STORYBOARD";

    if (data.repo_url) {
      const heroGh = document.getElementById("hero-github-link");
      const pipeGh = document.getElementById("pipeline-github-link");
      if (heroGh) heroGh.href = data.repo_url;
      if (pipeGh) pipeGh.href = data.repo_url;
    }

    if (data.global_prompt_suffix) {
      document.getElementById("global-suffix-pill").textContent =
        `Global continuity suffix: "${data.global_prompt_suffix}"`;
    }

    const footerMeta = document.getElementById("footer-meta");
    footerMeta.textContent =
      `${data.stats.shot_count} shots · ${data.stats.turnaround_count} dev assets · ` +
      `images optimized ${data.stats.raw_images_mb} MB → ${data.stats.optimized_images_mb} MB (-${data.stats.image_savings_pct}%)`;
  }

  function renderStyleExploration(data) {
    const section = document.getElementById("style-exploration-section");
    const grid = document.getElementById("style-exploration-grid");
    const se = data.style_exploration;
    if (!section || !grid) return;
    if (!se || !Array.isArray(se.items) || se.items.length === 0) {
      section.style.display = "none";
      return;
    }
    section.style.display = "";
    const titleEl = document.getElementById("style-exploration-title");
    const capEl = document.getElementById("style-exploration-caption");
    if (titleEl && se.title) titleEl.textContent = se.title;
    if (capEl && se.caption) capEl.textContent = se.caption;

    grid.innerHTML = "";
    for (const item of se.items) {
      const card = el("article", "style-card");

      const media = el("div", "style-card-media");
      const img = document.createElement("img");
      img.src = `./${item.path}`;
      img.alt = item.label;
      img.loading = "lazy";
      media.appendChild(img);
      card.appendChild(media);

      const cap = el("div", "style-card-caption");
      cap.appendChild(el("span", "style-card-title", item.label));
      if (item.edition) {
        cap.appendChild(el("span", "style-card-edition", item.edition));
      }
      card.appendChild(cap);

      card.addEventListener("click", () => {
        openLightbox(item.label, (body) => {
          const full = document.createElement("img");
          full.className = "lightbox-img";
          full.src = `./${item.path}`;
          full.alt = item.label;
          body.appendChild(full);
        });
      });

      grid.appendChild(card);
    }
  }

  function renderHeroVideo(data) {
    const fv = data.featured_video;
    const pills = document.getElementById("video-meta-pills");
    pills.innerHTML = "";
    const metaItems = [
      fv.resolution,
      `${fv.fps} fps`,
      `${fv.crossfade_sec}s xfade`,
      fv.duration_sec ? formatRuntime(fv.duration_sec) : null,
      fv.size_mb ? `${fv.size_mb} MB` : null,
    ].filter(Boolean);
    for (const m of metaItems) {
      pills.appendChild(el("span", "badge", m));
    }

    const stage = document.getElementById("video-stage");
    stage.innerHTML = "";
    const vTag = data.generated_at ? `?v=${encodeURIComponent(data.generated_at)}` : "";
    if (fv.included && fv.path) {
      const video = document.createElement("video");
      video.className = "hero-video";
      video.src = `./${fv.path}${vTag}`;
      if (fv.poster) video.poster = `./${fv.poster}${vTag}`;
      video.controls = true;
      video.playsInline = true;
      video.preload = "metadata";
      stage.appendChild(video);
    } else if (fv.embed_url) {
      const iframe = document.createElement("iframe");
      iframe.className = "hero-video";
      iframe.src = fv.embed_url;
      iframe.allowFullscreen = true;
      iframe.title = `${data.project} — ${data.episode}`;
      iframe.style.border = "0";
      stage.appendChild(iframe);
    } else {
      const box = el("div", "video-placeholder");
      if (fv.poster) {
        box.style.backgroundImage = `url('./${fv.poster}')`;
      }
      const inner = el("div", "video-placeholder-inner");
      inner.appendChild(el("h3", "", `${data.episode} — Master Cut (${fv.resolution})`));
      inner.appendChild(
        el(
          "p",
          "",
          fv.placeholder_reason ||
            "Master cut omitted to stay within GitHub's 100 MB static file limit."
        )
      );
      box.appendChild(inner);
      stage.appendChild(box);
    }

    // Print-only cover block for clean landscape PDF lookbook
    const printBlock = document.getElementById("print-cover-block");
    printBlock.innerHTML = "";
    if (fv.poster) {
      const posterImg = document.createElement("img");
      posterImg.src = `./${fv.poster}`;
      posterImg.alt = data.episode;
      printBlock.appendChild(posterImg);
    }
    const printInfo = el("div");
    printInfo.appendChild(el("div", "eyebrow", "MASTER CUT SPECIFICATIONS"));
    printInfo.appendChild(el("h3", "", `${data.project} — ${data.episode}`));
    printInfo.appendChild(
      el(
        "p",
        "pipeline-summary",
        `${fv.shot_count} sequenced shots · ${formatRuntime(fv.duration_sec)} · ${fv.resolution} @ ${fv.fps} fps · ` +
          `${fv.crossfade_sec}s FFmpeg xfade + acrossfade · EBU R128 loudnorm`
      )
    );
    printBlock.appendChild(printInfo);
  }

  function renderStudioDemo(data) {
    const panel = document.getElementById("studio-demo-panel");
    const stage = document.getElementById("studio-demo-stage");
    const pills = document.getElementById("studio-demo-pills");
    const cap = document.getElementById("studio-demo-caption");
    const printBlock = document.getElementById("studio-demo-print-block");
    const demo = data.studio_demo_video;

    if (!panel || !stage) return;
    if (!demo || !demo.included || !demo.path) {
      panel.style.display = "none";
      return;
    }

    panel.style.display = "";
    if (pills) {
      pills.innerHTML = "";
      const items = [
        demo.resolution,
        demo.fps ? `${demo.fps} fps` : null,
        demo.duration_sec ? formatRuntime(demo.duration_sec) : null,
        demo.size_mb ? `${demo.size_mb} MB` : null,
      ].filter(Boolean);
      for (const m of items) {
        pills.appendChild(el("span", "badge", m));
      }
    }

    stage.innerHTML = "";
    const video = document.createElement("video");
    video.className = "studio-demo-video";
    video.src = `./${demo.path}`;
    if (demo.poster) video.poster = `./${demo.poster}`;
    video.controls = true;
    video.playsInline = true;
    video.preload = "metadata";
    video.autoplay = false;
    stage.appendChild(video);

    if (cap && demo.caption) {
      cap.textContent = demo.caption;
    }

    if (printBlock) {
      printBlock.innerHTML = "";
      if (demo.poster) {
        const img = document.createElement("img");
        img.src = `./${demo.poster}`;
        img.alt = "Shot Pipeline Studio UI Demo";
        printBlock.appendChild(img);
      }
    }
  }

  function renderComparisonBlock(mc, ids) {
    const panel = document.getElementById(ids.panel);
    const grid = document.getElementById(ids.grid);
    const titleEl = document.getElementById(ids.title);
    const capEl = document.getElementById(ids.caption);

    if (!panel || !grid) return;
    if (!mc || !Array.isArray(mc.items) || mc.items.length === 0) {
      panel.style.display = "none";
      return;
    }

    panel.style.display = "";
    if (titleEl && mc.title) titleEl.textContent = mc.title;
    if (capEl && mc.caption) capEl.textContent = mc.caption;

    grid.innerHTML = "";
    for (const item of mc.items) {
      const card = el("article", `compare-card${item.is_active ? " is-active" : ""}`);

      const head = el("div", "compare-card-head");
      head.appendChild(
        el(
          "h4",
          "compare-card-title",
          `${item.shot_id} · ${item.model_label}${item.duration_sec ? ` (${item.duration_sec}s)` : ""}`
        )
      );
      head.appendChild(
        el(
          "span",
          `compare-badge${item.is_active ? " active" : ""}`,
          item.status_badge || `TAKE ${item.take}`
        )
      );
      card.appendChild(head);

      if (item.media_type === "gif" || (item.path && item.path.toLowerCase().endsWith(".gif"))) {
        const gifImg = document.createElement("img");
        gifImg.className = "compare-gif";
        gifImg.src = `./${item.path}`;
        gifImg.alt = `${item.shot_id} ${item.model_label}`;
        gifImg.loading = "lazy";
        card.appendChild(gifImg);
      } else {
        const video = document.createElement("video");
        video.className = "compare-video";
        video.src = `./${item.path}`;
        if (item.poster) video.poster = `./${item.poster}`;
        video.controls = true;
        video.playsInline = true;
        video.preload = "metadata";
        video.autoplay = false;
        card.appendChild(video);
      }

      if (item.poster) {
        const pImg = document.createElement("img");
        pImg.className = "compare-print-img";
        pImg.src = `./${item.poster}`;
        pImg.alt = `${item.shot_id} ${item.take}`;
        card.appendChild(pImg);
      }

      if (item.notes) {
        card.appendChild(el("p", "compare-notes", item.notes));
      }

      grid.appendChild(card);
    }
  }

  function renderModelComparison(data) {
    renderComparisonBlock(data.model_comparison, {
      panel: "model-compare-panel",
      grid: "model-compare-grid",
      title: "model-compare-title",
      caption: "model-compare-caption",
    });
    renderComparisonBlock(data.video_edit_comparison, {
      panel: "video-edit-compare-panel",
      grid: "video-edit-compare-grid",
      title: "video-edit-compare-title",
      caption: "video-edit-compare-caption",
    });
    renderComparisonBlock(data.biomechanics_workflow, {
      panel: "biomechanics-compare-panel",
      grid: "biomechanics-compare-grid",
      title: "biomechanics-compare-title",
      caption: "biomechanics-compare-caption",
    });

    const promptPanel = document.getElementById("biomechanics-prompt-panel");
    const bw = data.biomechanics_workflow;
    if (promptPanel) {
      promptPanel.innerHTML = "";
      if (bw && Array.isArray(bw.items) && bw.items.length > 0) {
        if (Array.isArray(bw.beats) && bw.beats.length > 0) {
          const beatsGrid = el("div", "biomech-beats-grid");
          for (const beat of bw.beats) {
            const bCard = el("article", "biomech-beat-card");
            bCard.appendChild(el("span", "biomech-beat-step", beat.step));
            if (beat.title) bCard.appendChild(el("h4", "biomech-beat-title", beat.title));
            if (beat.observation) bCard.appendChild(el("p", "biomech-beat-obs", beat.observation));
            if (beat.prompt_clause) bCard.appendChild(el("p", "biomech-beat-clause", beat.prompt_clause));
            beatsGrid.appendChild(bCard);
          }
          promptPanel.appendChild(beatsGrid);
        }
        if (bw.prompt) {
          const fullBox = el("div", "biomech-full-prompt");
          const fullHead = el("div", "biomech-full-prompt-head");
          fullHead.appendChild(
            el("span", "subsection-eyebrow", "TRANSLATED SHOT PROMPT · SH019 (pipeline/manifest.json)")
          );
          fullHead.appendChild(
            el("span", "mono-muted", "Pinned: sh019_start.png → sh019_end.png · 4s · 720p")
          );
          fullBox.appendChild(fullHead);
          fullBox.appendChild(el("p", "biomech-full-prompt-text", bw.prompt));
          promptPanel.appendChild(fullBox);
        }
      }
    }
  }

  function renderPipeline(data) {
    const grid = document.getElementById("pipeline-grid");
    grid.innerHTML = "";
    for (const item of data.pipeline_architecture) {
      const card = el("article", "pipeline-card");
      card.appendChild(el("span", "pipeline-module", item.module));
      card.appendChild(el("h3", "pipeline-role", item.role));
      card.appendChild(el("p", "pipeline-summary", item.summary));
      const ul = el("ul", "pipeline-list");
      for (const h of item.highlights) {
        ul.appendChild(el("li", "", h));
      }
      card.appendChild(ul);
      grid.appendChild(card);
    }
  }

  function renderTurnarounds() {
    const data = state.data;
    const tabsEl = document.getElementById("turnaround-tabs");
    tabsEl.innerHTML = "";

    const allItems = [
      ...(data.turnarounds.characters || []),
      ...(data.turnarounds.props || []),
      ...(data.turnarounds.environments || []),
      ...(data.turnarounds.motion_graphics || []),
    ];

    for (const g of TURNAROUND_GROUPS) {
      const count = g.id === "all" ? allItems.length : (data.turnarounds[g.id] || []).length;
      if (count === 0 && g.id !== "all") continue;
      const btn = el(
        "button",
        `pill-btn${state.turnaroundTab === g.id ? " active" : ""}`,
        `${g.label} (${count})`
      );
      btn.type = "button";
      btn.addEventListener("click", () => {
        state.turnaroundTab = g.id;
        renderTurnarounds();
      });
      tabsEl.appendChild(btn);
    }

    const items =
      state.turnaroundTab === "all"
        ? allItems
        : data.turnarounds[state.turnaroundTab] || [];

    const grid = document.getElementById("turnaround-grid");
    grid.innerHTML = "";
    for (const item of items) {
      const card = el("article", "turnaround-card");
      const img = document.createElement("img");
      img.src = `./${item.path}`;
      img.alt = item.label;
      img.loading = "lazy";
      card.appendChild(img);

      const cap = el("div", "turnaround-caption");
      cap.appendChild(el("span", "", item.label));
      cap.appendChild(el("span", "turnaround-group", item.group));
      card.appendChild(cap);

      card.addEventListener("click", () => {
        openLightbox(`${item.label} · ${item.group}`, (body) => {
          const full = document.createElement("img");
          full.className = "lightbox-img";
          full.src = `./${item.path}`;
          full.alt = item.label;
          body.appendChild(full);
        });
      });

      grid.appendChild(card);
    }
  }

  function renderShotFilters() {
    const shots = state.data.shots;
    const counts = { all: shots.length, title_cards: 0, character_cards: 0, dialogue: 0, action: 0 };
    for (const s of shots) {
      if (counts[s.category] !== undefined) counts[s.category] += 1;
    }

    const bar = document.getElementById("shot-filters");
    bar.innerHTML = "";
    for (const [id, label] of Object.entries(CATEGORY_LABELS)) {
      const btn = el(
        "button",
        `pill-btn${state.shotFilter === id ? " active" : ""}`,
        `${label} (${counts[id] || 0})`
      );
      btn.type = "button";
      btn.addEventListener("click", () => {
        state.shotFilter = id;
        renderShotFilters();
        renderShots();
      });
      bar.appendChild(btn);
    }
  }

  function openShotModal(shot) {
    openLightbox(`${shot.shot_id} — ${shot.title}`, (body) => {
      if (shot.first_frame || shot.last_frame) {
        const pair = el(
          "div",
          `shot-frames ${shot.first_frame && shot.last_frame ? "two-frames" : "one-frame"}`
        );
        if (shot.first_frame) {
          const fig = el("figure", "frame-figure");
          const img = document.createElement("img");
          img.src = `./${shot.first_frame}`;
          img.alt = `${shot.shot_id} start frame`;
          fig.appendChild(img);
          fig.appendChild(el("span", "frame-label", "START FRAME"));
          pair.appendChild(fig);
        }
        if (shot.last_frame) {
          const fig = el("figure", "frame-figure");
          const img = document.createElement("img");
          img.src = `./${shot.last_frame}`;
          img.alt = `${shot.shot_id} end frame`;
          fig.appendChild(img);
          fig.appendChild(el("span", "frame-label", "END FRAME"));
          pair.appendChild(fig);
        }
        body.appendChild(pair);
      }

      if (shot.reference_gif) {
        const refBlock = el("div", "lightbox-ref-block");
        refBlock.appendChild(
          el("span", "detail-label", "Live-Action Biomechanics Reference (Motion Timing Study)")
        );
        const refImg = document.createElement("img");
        refImg.className = "lightbox-ref-gif";
        refImg.src = `./${shot.reference_gif}`;
        refImg.alt = `${shot.shot_id} live-action motion reference`;
        refBlock.appendChild(refImg);
        body.appendChild(refBlock);
      }

      const meta = el("div", "lightbox-meta");
      if (shot.dialogue) {
        const dlg = el("p", "shot-dialogue");
        if (shot.speaker) dlg.appendChild(el("span", "shot-speaker", shot.speaker));
        dlg.appendChild(document.createTextNode(`“${shot.dialogue}”`));
        meta.appendChild(dlg);
      }
      if (shot.prompt) {
        const blk = el("div", "detail-block");
        blk.appendChild(el("span", "detail-label", "Video Prompt"));
        blk.appendChild(el("p", "", shot.prompt));
        meta.appendChild(blk);
      }
      if (shot.voice_direction) {
        const blk = el("div", "detail-block");
        blk.appendChild(el("span", "detail-label", `Audio Direction (${shot.audio_source})`));
        blk.appendChild(el("p", "", shot.voice_direction));
        meta.appendChild(blk);
      }
      if (shot.notes) {
        const blk = el("div", "detail-block");
        blk.appendChild(el("span", "detail-label", "Production Notes"));
        blk.appendChild(el("p", "", shot.notes));
        meta.appendChild(blk);
      }
      body.appendChild(meta);
    });
  }

  function renderShots() {
    const q = state.search.trim().toLowerCase();
    const filtered = state.data.shots.filter((shot) => {
      if (state.shotFilter !== "all" && shot.category !== state.shotFilter) return false;
      if (!q) return true;
      const hay = [
        shot.shot_id,
        shot.title,
        shot.speaker,
        shot.dialogue,
        shot.prompt,
        shot.voice_direction,
        shot.notes,
      ]
        .filter(Boolean)
        .join(" ")
        .toLowerCase();
      return hay.includes(q);
    });

    const grid = document.getElementById("shot-grid");
    grid.innerHTML = "";

    for (const shot of filtered) {
      const card = el("article", "shot-card");

      // Header
      const header = el("div", "shot-card-header");
      const idGroup = el("div", "shot-id-group");
      idGroup.appendChild(el("span", "shot-id-pill", shot.shot_id));
      idGroup.appendChild(el("h3", "shot-title", shot.title));
      header.appendChild(idGroup);

      const tags = el("div", "shot-tags");
      if (shot.timecode) tags.appendChild(el("span", "tag", shot.timecode));
      if (shot.duration_sec) tags.appendChild(el("span", "tag", `${shot.duration_sec}s`));
      if (shot.reference_gif) {
        tags.appendChild(el("span", "tag tag-ref", "Ref Study"));
      }
      if (shot.active_take && shot.active_take.take) {
        tags.appendChild(el("span", "tag tag-take", `Take ${shot.active_take.take}`));
      }
      header.appendChild(tags);
      card.appendChild(header);

      // Start / End Keyframes
      if (shot.first_frame || shot.last_frame) {
        const frames = el(
          "div",
          `shot-frames ${shot.first_frame && shot.last_frame ? "two-frames" : "one-frame"}`
        );
        if (shot.first_frame) {
          const fig = el("figure", "frame-figure");
          const img = document.createElement("img");
          img.src = `./${shot.first_frame}`;
          img.alt = `${shot.shot_id} start frame`;
          img.loading = "lazy";
          fig.appendChild(img);
          fig.appendChild(el("span", "frame-label", "START"));
          fig.addEventListener("click", () => openShotModal(shot));
          frames.appendChild(fig);
        }
        if (shot.last_frame) {
          const fig = el("figure", "frame-figure");
          const img = document.createElement("img");
          img.src = `./${shot.last_frame}`;
          img.alt = `${shot.shot_id} end frame`;
          img.loading = "lazy";
          fig.appendChild(img);
          fig.appendChild(el("span", "frame-label", "END"));
          fig.addEventListener("click", () => openShotModal(shot));
          frames.appendChild(fig);
        }
        card.appendChild(frames);
      }

      // Body
      const body = el("div", "shot-body");
      if (shot.dialogue) {
        const dlg = el("p", "shot-dialogue");
        if (shot.speaker && shot.speaker !== "None") {
          dlg.appendChild(el("span", "shot-speaker", shot.speaker));
        }
        dlg.appendChild(document.createTextNode(`“${shot.dialogue}”`));
        body.appendChild(dlg);
      }

      if (shot.prompt) {
        const blk = el("div", "detail-block");
        blk.appendChild(el("span", "detail-label", "Video Prompt"));
        blk.appendChild(el("p", "prompt-text", shot.prompt));
        body.appendChild(blk);
      }

      if (shot.voice_direction) {
        const blk = el("div", "detail-block");
        blk.appendChild(el("span", "detail-label", `Audio Direction · ${shot.audio_source}`));
        blk.appendChild(el("p", "prompt-text", shot.voice_direction));
        body.appendChild(blk);
      }

      const footer = el("div", "shot-footer");
      footer.appendChild(
        el(
          "span",
          "",
          `#${shot.sequence_order ?? "—"} · ${shot.resolution} · ${shot.aspect_ratio}`
        )
      );
      const expandBtn = el("button", "link-btn no-print", "Full Prompt & Frames →");
      expandBtn.type = "button";
      expandBtn.addEventListener("click", () => openShotModal(shot));
      footer.appendChild(expandBtn);
      body.appendChild(footer);

      card.appendChild(body);
      grid.appendChild(card);
    }
  }

  async function init() {
    document.getElementById("print-btn").addEventListener("click", () => window.print());
    document.getElementById("lightbox-close").addEventListener("click", closeLightbox);
    document.getElementById("lightbox-backdrop").addEventListener("click", closeLightbox);
    window.addEventListener("keydown", (e) => {
      if (e.key === "Escape") closeLightbox();
    });

    document.getElementById("shot-search").addEventListener("input", (e) => {
      state.search = e.target.value;
      renderShots();
    });

    state.data = await loadPortfolioData();
    renderHeader(state.data);
    renderHeroVideo(state.data);
    renderStudioDemo(state.data);
    renderPipeline(state.data);
    renderModelComparison(state.data);
    renderStyleExploration(state.data);
    renderTurnarounds();
    renderShotFilters();
    renderShots();
  }

  init().catch((err) => {
    const grid = document.getElementById("shot-grid");
    if (grid) {
      grid.innerHTML = `<p style="color:#fda4af;font-family:monospace;">Failed to load portfolio data: ${err.message}</p>`;
    }
  });
})();
"""


def build_portfolio(
    *,
    manifest_path: Path = MANIFEST_PATH,
    refs_dir: Path = REFS_DIR,
    outputs_dir: Path = OUTPUTS_DIR,
    final_video_path: Path = DEFAULT_FINAL_VIDEO,
    studio_demo_video_path: Path | None = DEFAULT_STUDIO_DEMO_VIDEO,
    dist_dir: Path = DEFAULT_OUTPUT_DIR,
    image_format: str = "webp",
    max_image_width: int = DEFAULT_MAX_IMAGE_WIDTH,
    image_quality: int = DEFAULT_IMAGE_QUALITY,
    max_video_mb: float = GITHUB_SAFE_MAX_MB,
    video_embed_url: str | None = None,
    repo_url: str = DEFAULT_GITHUB_REPO_URL,
    repo_root: Path = ROOT,
) -> dict[str, Any]:
    """Export a clean read-only static portfolio into dist_dir without wiping .git metadata."""
    dist_dir.mkdir(parents=True, exist_ok=True)
    data_dir = dist_dir / "data"
    if data_dir.exists():
        shutil.rmtree(data_dir)
    assets_dir = dist_dir / "assets"
    if assets_dir.exists():
        for child in assets_dir.iterdir():
            if child.name == "video":
                continue
            if child.is_dir():
                shutil.rmtree(child)
            else:
                child.unlink()
    data_dir.mkdir(parents=True, exist_ok=True)
    assets_dir.mkdir(parents=True, exist_ok=True)

    optimizer = AssetOptimizer(
        dist_dir=dist_dir,
        repo_root=repo_root,
        image_format=image_format,
        max_width=max_image_width,
        quality=image_quality,
    )

    portfolio_data = build_portfolio_data(
        manifest_path=manifest_path,
        refs_dir=refs_dir,
        outputs_dir=outputs_dir,
        final_video_path=final_video_path,
        studio_demo_video_path=studio_demo_video_path,
        dist_dir=dist_dir,
        optimizer=optimizer,
        max_video_mb=max_video_mb,
        video_embed_url=video_embed_url,
        repo_url=repo_url,
    )

    # Write static JSON + offline JS fallback + HTML/CSS/JS bundle
    json_text = json.dumps(portfolio_data, indent=2, ensure_ascii=False) + "\n"
    (dist_dir / "data" / "portfolio.json").write_text(json_text, encoding="utf-8")
    (dist_dir / "data" / "portfolio.js").write_text(
        f"window.__PORTFOLIO_DATA__ = {json_text.rstrip()};\n",
        encoding="utf-8",
    )
    (dist_dir / "index.html").write_text(INDEX_HTML, encoding="utf-8")
    (dist_dir / "styles.css").write_text(STYLES_CSS, encoding="utf-8")
    (dist_dir / "app.js").write_text(APP_JS, encoding="utf-8")

    return portfolio_data


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Export a read-only static portfolio showcase into dist_portfolio/."
    )
    parser.add_argument(
        "--manifest",
        default=str(MANIFEST_PATH),
        help="Path to pipeline/manifest.json",
    )
    parser.add_argument(
        "--output-dir",
        default=str(DEFAULT_OUTPUT_DIR),
        help="Target output directory (default: dist_portfolio/)",
    )
    parser.add_argument(
        "--video",
        default=str(DEFAULT_FINAL_VIDEO),
        help="Path to final assembled 720p master MP4",
    )
    parser.add_argument(
        "--studio-demo-video",
        default=str(DEFAULT_STUDIO_DEMO_VIDEO),
        help="Path to Pipeline Studio UI walkthrough demo MP4",
    )
    parser.add_argument(
        "--format",
        choices=("webp", "jpeg"),
        default="webp",
        help="Optimized image format for keyframes & turnarounds (default: webp)",
    )
    parser.add_argument(
        "--max-width",
        type=int,
        default=DEFAULT_MAX_IMAGE_WIDTH,
        help=f"Maximum width in pixels for optimized images (default: {DEFAULT_MAX_IMAGE_WIDTH})",
    )
    parser.add_argument(
        "--quality",
        type=int,
        default=DEFAULT_IMAGE_QUALITY,
        help=f"Compression quality 40-95 (default: {DEFAULT_IMAGE_QUALITY})",
    )
    parser.add_argument(
        "--max-video-mb",
        type=float,
        default=GITHUB_SAFE_MAX_MB,
        help=f"Max video size in MB to copy into assets (default: {GITHUB_SAFE_MAX_MB} MB for GitHub 100 MB limit)",
    )
    parser.add_argument(
        "--video-embed-url",
        default=None,
        help="Optional external iframe embed URL (YouTube/Vimeo) if master video exceeds max size",
    )
    parser.add_argument(
        "--repo-url",
        default=DEFAULT_GITHUB_REPO_URL,
        help=f"GitHub repository URL linked in header & pipeline section (default: {DEFAULT_GITHUB_REPO_URL})",
    )
    args = parser.parse_args(argv)

    dist_dir = Path(args.output_dir)
    data = build_portfolio(
        manifest_path=Path(args.manifest),
        refs_dir=REFS_DIR,
        outputs_dir=OUTPUTS_DIR,
        final_video_path=Path(args.video),
        studio_demo_video_path=Path(args.studio_demo_video) if args.studio_demo_video else None,
        dist_dir=dist_dir,
        image_format=args.format,
        max_image_width=args.max_width,
        image_quality=args.quality,
        max_video_mb=args.max_video_mb,
        video_embed_url=args.video_embed_url,
        repo_url=args.repo_url,
    )

    stats = data["stats"]
    fv = data["featured_video"]
    print(f"=== Static Portfolio Built -> {dist_dir} ===")
    print(f"  Shots exported    : {stats['shot_count']} (active takes: {stats['active_takes']})")
    print(f"  Dev turnarounds   : {stats['turnaround_count']}")
    print(
        f"  Image optimization: {stats['raw_images_mb']} MB -> {stats['optimized_images_mb']} MB "
        f"(-{stats['image_savings_pct']}%)"
    )
    if fv["included"]:
        print(f"  Featured video    : {fv['path']} ({fv['size_mb']} MB, {fv['resolution']})")
    else:
        print(f"  Featured video    : placeholder ({fv['placeholder_reason']})")
    print(f"  Entrypoint        : {dist_dir / 'index.html'}")
    print(f"  Static JSON       : {dist_dir / 'data' / 'portfolio.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
