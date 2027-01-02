"""Extract a keyframe from a rendered shot video and upscale/sharpen it with Gemini (Nano Banana).

Extracts a lossless PNG from outputs/<from_shot>/video/<from_shot>_omni.mp4
(defaulting to the last frame via `ffmpeg -sseof -0.05`, or an explicit `--time`)
to refs/shots/<to_shot>_start_raw.png, then uses the Gemini image editing API
(Nano Banana) with optional character turnaround `--refs` and `global_prompt_suffix`
from pipeline/manifest.json to produce a crisp, faithful refs/shots/<to_shot>_start.png
plus a sidecar refs/shots/<to_shot>_start.json. Optionally updates
`<to_shot>.video.first_frame` in pipeline/manifest.json via `--update-manifest`.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import io
import json
import mimetypes
import os
import re
import shutil
import subprocess
import sys
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

try:
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover
    load_dotenv = None

try:
    from PIL import Image
except ImportError:  # pragma: no cover
    Image = None

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pipeline.frame_store import FRAMES_DIR, save_frame_version  # noqa: E402
from pipeline.episode import (  # noqa: E402
    add_episode_argument,
    default_episode_safe,
    load_effective_manifest,
    resolve_episode,
)

_DEFAULT_EPISODE = default_episode_safe()
OUTPUTS_DIR = _DEFAULT_EPISODE.outputs_dir
DEFAULT_MANIFEST_PATH = _DEFAULT_EPISODE.manifest_path
PIPELINE_DIR = ROOT / "pipeline"
REFS_SHOTS_DIR = ROOT / "refs" / "shots"

DEFAULT_MODEL = "gemini-nano-banana-3"
DEFAULT_ASPECT_RATIO = "16:9"
DEFAULT_IMAGE_SIZE = "2K"
DEFAULT_LAST_FRAME_OFFSET = "-0.05"

DEFAULT_CLEAN_UPRES_PROMPT = (
    "ONLY on human characters (the young prince archers and elderly Guru Drona), remove any tilak "
    "or forehead marking strictly from their human foreheads so their foreheads have completely "
    "smooth, plain, bare, unmarked natural skin matching the surrounding lighting. "
    "DO NOT remove, erase, or alter any painted dots, eye target markings, patterns, carvings, "
    "or fine details on the wooden bird, animals, arrows, bows, jewelry, clothing, props, or "
    "background—preserve every painted dot and detail on the wooden bird and all props exactly "
    "as in the source frame. "
    "Upscale and sharpen the entire image cleanly to crisp 1920x1080 3D animated film quality "
    "while keeping the exact facial features, expression, pose, clothing, props, lighting, "
    "and background unchanged."
)

DEFAULT_UPRES_ONLY_PROMPT = (
    "Upscale and sharpen the entire image cleanly to crisp 1920x1080 3D animated film quality "
    "while keeping every single detail—including all painted dots, eye target markings, carvings, "
    "feathers, props, facial features, expression, pose, clothing, lighting, and background—100% "
    "unchanged and intact. Do not remove or alter any markings or details."
)


def compute_file_sha256(file_path: Path, chunk_size: int = 1024 * 1024) -> str:
    """Compute the full SHA-256 hex digest of a file."""
    hasher = hashlib.sha256()
    with file_path.open("rb") as f:
        while chunk := f.read(chunk_size):
            hasher.update(chunk)
    return hasher.hexdigest()


def detect_mime_type(file_path: Path) -> str:
    ext = file_path.suffix.lower()
    mime_map = {
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".webp": "image/webp",
    }
    if ext in mime_map:
        return mime_map[ext]
    guessed, _ = mimetypes.guess_type(str(file_path))
    return guessed or "image/png"


def sanitize_error(err: object) -> str:
    """Redact API keys and bearer tokens before printing errors."""
    text = str(err)
    api_key = os.environ.get("GEMINI_API_KEY")
    if api_key and len(api_key) >= 8:
        text = text.replace(api_key, "[REDACTED_KEY]")
    text = re.sub(r"AIza[0-9A-Za-z_\-]{30,}", "[REDACTED_KEY]", text)
    text = re.sub(r"AQ\.[0-9A-Za-z_\-]{20,}", "[REDACTED_KEY]", text)
    text = re.sub(
        r"Bearer\s+[A-Za-z0-9_\-\.]+",
        "Bearer [REDACTED_TOKEN]",
        text,
        flags=re.IGNORECASE,
    )
    return text


def resolve_repo_path(path_str: str) -> Path:
    path = Path(path_str)
    if path.is_absolute():
        return path.resolve()
    return (ROOT / path).resolve()


def to_repo_posix(path: Path) -> str:
    try:
        return path.resolve().relative_to(ROOT.resolve()).as_posix()
    except ValueError:
        return str(path)


def probe_video_duration_sec(source_mp4: Path) -> float | None:
    """Return video duration in seconds via ffprobe, or None if unavailable/unreadable."""
    ffprobe_bin = shutil.which("ffprobe")
    if not ffprobe_bin:
        return None
    cmd = [
        ffprobe_bin,
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        str(source_mp4),
    ]
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if proc.returncode != 0:
        return None
    raw = (proc.stdout or "").strip()
    if not raw:
        return None
    try:
        dur = float(raw.splitlines()[0].strip())
    except ValueError:
        return None
    return dur if dur > 0 else None


def clamp_timestamp_sec(
    timestamp_sec: float,
    duration_sec: float | None,
    *,
    end_margin: float = 0.1,
) -> float:
    """Clamp timestamp_sec safely inside [0.0, max(0.0, duration_sec - end_margin)]."""
    ts = max(0.0, float(timestamp_sec))
    if duration_sec is not None and duration_sec > 0:
        ts = min(ts, max(0.0, float(duration_sec) - end_margin))
    return round(ts, 3)


def extract_frame_png(
    source_mp4: Path,
    dest_png: Path,
    *,
    time_spec: str | None = None,
    frame_index: int | None = None,
) -> list[str]:
    """Extract a lossless PNG frame from source_mp4 using ffmpeg.

    Supports an explicit `time_spec` (`-ss`), an explicit 0-based `frame_index`
    (`-vf select=eq(n\\,<idx>)`), or defaults to the last frame via `-sseof -0.05`.
    Falls back to `-sseof -0.1` / `-0.25` if seeking near EOF yields 0 frames.
    """
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        raise RuntimeError(
            "ffmpeg not found in PATH. Please install ffmpeg to extract video frames."
        )

    dest_png.parent.mkdir(parents=True, exist_ok=True)
    if dest_png.exists():
        dest_png.unlink()

    def _run_extract(
        seek_args: list[str],
        extra_output_args: list[str] | None = None,
    ) -> tuple[subprocess.CompletedProcess, list[str]]:
        cmd = [
            ffmpeg_bin,
            "-y",
            *seek_args,
            "-i",
            str(source_mp4),
            *(extra_output_args or []),
            "-frames:v",
            "1",
            "-update",
            "1",
            "-c:v",
            "png",
            str(dest_png),
        ]
        proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        return proc, cmd

    def _succeeded(proc: subprocess.CompletedProcess) -> bool:
        return proc.returncode == 0 and dest_png.exists() and dest_png.stat().st_size > 0

    if frame_index is not None:
        idx = max(0, int(frame_index))
        proc, cmd = _run_extract([], ["-vf", f"select=eq(n\\,{idx})", "-vsync", "vfr"])
    elif time_spec is not None and str(time_spec).strip() != "":
        proc, cmd = _run_extract(["-ss", str(time_spec).strip()])
        if not _succeeded(proc):
            proc, cmd = _run_extract(["-sseof", "-0.1"])
        if not _succeeded(proc):
            proc, cmd = _run_extract(["-sseof", "-0.25"])
    else:
        proc, cmd = _run_extract(["-sseof", DEFAULT_LAST_FRAME_OFFSET])
        # Fallback for short/VFR MP4s where -0.05s lands after the final keyframe timestamp
        if not _succeeded(proc):
            proc, cmd = _run_extract(["-sseof", "-0.25"])

    if not _succeeded(proc):
        err_tail = (proc.stderr or "").strip().splitlines()[-8:]
        raise RuntimeError(
            f"ffmpeg failed extracting frame from '{source_mp4}' (exit {proc.returncode}):\n"
            + "\n".join(err_tail)
        )

    return cmd


def build_upres_prompt(
    *,
    ref_paths: list[Path],
    global_prompt_suffix: str = "",
) -> str:
    """Build a strict fidelity-preserving upscale/sharpen prompt for Nano Banana."""
    parts = [
        "Faithfully upscale, de-blur, and sharpen the first image into a crisp, high-resolution cinematic still.",
        "Preserve the exact camera angle, framing, composition, character positions, poses, facial expressions, "
        "gaze direction, wardrobe, props, background layout, color palette, and lighting from the first image without "
        "cropping, zooming, recomposing, or altering any pose or action.",
        "Remove video compression artifacts, blockiness, and low-resolution softness while restoring fine natural "
        "textures in skin, hair, beards, fabric weaves, foliage, and wood.",
    ]

    if ref_paths:
        ref_names = ", ".join(p.name for p in ref_paths)
        parts.append(
            f"Use the additional character turnaround reference image(s) ({ref_names}) strictly to restore "
            "accurate facial likeness, hair/beard styling, and costume details for the characters already present "
            "in the first image, while keeping their exact pose, angle, position, and lighting from the first image."
        )

    prompt = " ".join(parts)
    suffix = (global_prompt_suffix or "").strip()
    if suffix:
        prompt = f"{prompt} {suffix}"
    return prompt


def save_output_as_png(image_bytes: bytes, dest_png: Path) -> list[int] | None:
    """Write returned image bytes as a true PNG file and return [width, height] if Pillow is installed."""
    dest_png.parent.mkdir(parents=True, exist_ok=True)
    if Image is not None:
        with Image.open(io.BytesIO(image_bytes)) as img:
            dims = [int(img.width), int(img.height)]
            img.save(dest_png, format="PNG")
            return dims
    dest_png.write_bytes(image_bytes)
    return None


def call_nano_banana_upres(
    *,
    raw_png: Path,
    ref_paths: list[Path],
    prompt: str,
    model: str,
    aspect_ratio: str,
    image_size: str,
) -> bytes:
    """Call Gemini image editing (Nano Banana) via google-genai and return output image bytes."""
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError(
            "GEMINI_API_KEY environment variable is not set. "
            "Set it in your environment or .env file before running frame_upres.py."
        )

    from google import genai
    from google.genai import errors, types

    client = genai.Client(api_key=api_key)

    contents: list = [
        types.Part.from_bytes(data=raw_png.read_bytes(), mime_type="image/png"),
    ]
    for ref_path in ref_paths:
        contents.append(
            types.Part.from_bytes(
                data=ref_path.read_bytes(),
                mime_type=detect_mime_type(ref_path),
            )
        )
    contents.append(prompt)

    config_kwargs: dict = {
        "response_modalities": ["IMAGE"],
    }
    if hasattr(types, "ImageConfig"):
        img_cfg_kwargs = {"aspect_ratio": aspect_ratio}
        if image_size and "image_size" in getattr(types.ImageConfig, "model_fields", {}):
            img_cfg_kwargs["image_size"] = image_size
        config_kwargs["image_config"] = types.ImageConfig(**img_cfg_kwargs)

    try:
        response = client.models.generate_content(
            model=model,
            contents=contents,
            config=types.GenerateContentConfig(**config_kwargs),
        )
    except errors.APIError as exc:
        raise RuntimeError(f"Gemini image API error ({model}): {sanitize_error(exc)}") from exc
    except Exception as exc:
        raise RuntimeError(f"Gemini image editing call failed ({model}): {sanitize_error(exc)}") from exc

    candidates = getattr(response, "candidates", None) or []
    for candidate in candidates:
        content = getattr(candidate, "content", None)
        parts = getattr(content, "parts", None) or []
        for part in parts:
            inline_data = getattr(part, "inline_data", None)
            if inline_data and getattr(inline_data, "data", None):
                data = inline_data.data
                if isinstance(data, str):
                    return base64.b64decode(data)
                return bytes(data)

    raise RuntimeError(f"Model '{model}' returned no image data in response.")


def update_manifest_keyframe(
    manifest_path: Path,
    shot_id: str,
    slot: Literal["first_frame", "last_frame"],
    new_frame_path: str,
) -> bool:
    """Atomically update <shot_id>.video.<first_frame|last_frame> in pipeline/manifest.json."""
    if slot not in ("first_frame", "last_frame"):
        raise ValueError(f"Unsupported keyframe slot '{slot}' (expected 'first_frame' or 'last_frame').")

    raw = json.loads(manifest_path.read_text(encoding="utf-8"))
    shots = raw if isinstance(raw, list) else raw.get("shots", [])
    updated = False
    for shot in shots:
        if isinstance(shot, dict) and shot.get("shot_id") == shot_id:
            video_cfg = shot.get("video")
            if not isinstance(video_cfg, dict):
                video_cfg = {}
                shot["video"] = video_cfg
            video_cfg[slot] = new_frame_path
            updated = True

    if updated:
        tmp_path = manifest_path.with_name(f".{manifest_path.name}.tmp")
        try:
            tmp_path.write_text(
                json.dumps(raw, indent=2, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
            os.replace(tmp_path, manifest_path)
        finally:
            if tmp_path.exists():
                try:
                    tmp_path.unlink()
                except OSError:
                    pass
    return updated


def update_manifest_first_frame(manifest_path: Path, to_shot: str, new_first_frame: str) -> bool:
    """Update <to_shot>.video.first_frame in pipeline/manifest.json."""
    return update_manifest_keyframe(manifest_path, to_shot, "first_frame", new_first_frame)


def _resolve_take_video_path(
    take_path: str | Path,
    *,
    outputs_dir: Path = OUTPUTS_DIR,
    repo_root: Path = ROOT,
) -> Path:
    """Resolve a take video path from a /media/outputs/... URL, repo-relative path, or absolute path."""
    raw = str(take_path).strip()
    if raw.startswith("/media/outputs/"):
        rel = raw[len("/media/outputs/"):].lstrip("/")
        return (outputs_dir / rel).resolve()
    if raw.startswith("media/outputs/"):
        rel = raw[len("media/outputs/"):].lstrip("/")
        return (outputs_dir / rel).resolve()
    p = Path(raw)
    if p.is_absolute():
        return p.resolve()
    if raw.startswith("outputs/"):
        candidate = (outputs_dir / raw[len("outputs/"):]).resolve()
        if candidate.exists():
            return candidate
    return (repo_root / p).resolve()


def extract_and_clean_frame(
    *,
    take_path: str | Path,
    shot_id: str,
    timestamp_sec: float | None = None,
    frame_index: int | None = None,
    prompt: str | None = None,
    model: str | None = None,
    aspect_ratio: str = DEFAULT_ASPECT_RATIO,
    image_size: str = DEFAULT_IMAGE_SIZE,
    outputs_dir: Path = OUTPUTS_DIR,
    repo_root: Path = ROOT,
) -> dict[str, Any]:
    """Extract a frame from a take MP4 and clean/upscale it with Nano Banana Pro.

    Saves the resulting PNG to a temporary preview path under
    `outputs/<shot_id>/prep/clean_previews/` so the UI can display it before saving.
    """
    if load_dotenv is not None and not os.environ.get("GEMINI_API_KEY"):
        env_path = repo_root / ".env"
        if env_path.exists():
            load_dotenv(env_path)

    resolved_video = _resolve_take_video_path(
        take_path,
        outputs_dir=outputs_dir,
        repo_root=repo_root,
    )
    if not resolved_video.exists() or not resolved_video.is_file():
        raise FileNotFoundError(f"Take video not found: {resolved_video}")

    effective_prompt = (prompt or "").strip() or DEFAULT_CLEAN_UPRES_PROMPT
    effective_model = (model or os.environ.get("NANO_BANANA_PRO_MODEL") or DEFAULT_MODEL).strip()

    time_spec: str | None = None
    effective_timestamp: float | None = None
    if frame_index is None and timestamp_sec is not None:
        duration_sec = probe_video_duration_sec(resolved_video)
        effective_timestamp = clamp_timestamp_sec(timestamp_sec, duration_sec)
        time_spec = f"{effective_timestamp:.3f}"

    preview_dir = outputs_dir / shot_id / "prep" / "clean_previews"
    preview_dir.mkdir(parents=True, exist_ok=True)
    token = uuid.uuid4().hex[:10]
    preview_png = preview_dir / f"{shot_id}_clean_{token}.png"

    with tempfile.TemporaryDirectory(prefix="clean_frame_") as tmp_dir:
        raw_png = Path(tmp_dir) / f"{shot_id}_raw.png"
        extract_frame_png(
            resolved_video,
            raw_png,
            time_spec=time_spec,
            frame_index=frame_index,
        )
        image_bytes = call_nano_banana_upres(
            raw_png=raw_png,
            ref_paths=[],
            prompt=effective_prompt,
            model=effective_model,
            aspect_ratio=aspect_ratio,
            image_size=image_size,
        )

    tmp_preview = preview_png.with_name(f".{preview_png.stem}.tmp{preview_png.suffix}")
    try:
        dims = save_output_as_png(image_bytes, tmp_preview)
        os.replace(tmp_preview, preview_png)
    finally:
        if tmp_preview.exists():
            try:
                tmp_preview.unlink()
            except OSError:
                pass

    preview_url = None
    for base in (ROOT / "outputs", outputs_dir):
        try:
            preview_url = "/media/outputs/" + preview_png.resolve().relative_to(base.resolve()).as_posix()
            break
        except ValueError:
            continue

    try:
        temp_path_rel = preview_png.resolve().relative_to(repo_root.resolve()).as_posix()
    except ValueError:
        temp_path_rel = str(preview_png)

    generated_at = datetime.now(timezone.utc).isoformat()
    try:
        take_rel = resolved_video.resolve().relative_to(repo_root.resolve()).as_posix()
    except ValueError:
        take_rel = str(resolved_video)
    take_match = re.search(r"_omni_(v\d+)\.mp4$", resolved_video.name, re.IGNORECASE)
    provenance = {
        "type": "clean_upres",
        "take_path": take_rel,
        "take": take_match.group(1).lower() if take_match else None,
        "timestamp_sec": effective_timestamp,
        "frame_index": int(frame_index) if frame_index is not None else None,
        "prompt": effective_prompt,
        "model": effective_model,
        "generated_at": generated_at,
    }
    try:
        preview_png.with_suffix(".json").write_text(
            json.dumps(provenance, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
    except OSError:
        pass

    return {
        "shot_id": shot_id,
        "preview_url": preview_url,
        "temp_path": temp_path_rel,
        "preview_path": str(preview_png),
        "image_bytes": image_bytes,
        "prompt": effective_prompt,
        "model": effective_model,
        "timestamp_sec": effective_timestamp,
        "frame_index": int(frame_index) if frame_index is not None else None,
        "dimensions": dims,
        "generated_at": generated_at,
    }


def save_cleaned_keyframe(
    *,
    shot_id: str,
    temp_path: str | Path,
    slot: Literal["first_frame", "last_frame"],
    update_manifest: bool = True,
    manifest_path: Path = DEFAULT_MANIFEST_PATH,
    frames_dir: Path = FRAMES_DIR,
    repo_root: Path = ROOT,
) -> dict[str, Any]:
    """Store a cleaned preview PNG as a new keyframe version and optionally point the manifest at it.

    Versions live in refs/frames/<shot>/<start|end>/ and are never overwritten. If the slot mirrors
    another shot's frame (video.<slot>_from), the version is added to that shot and all mirrors update.
    """
    if slot not in ("first_frame", "last_frame"):
        raise ValueError(f"Invalid slot '{slot}'. Expected 'first_frame' or 'last_frame'.")

    src = Path(temp_path)
    if not src.is_absolute():
        src = (repo_root / src).resolve()
    else:
        src = src.resolve()

    if not src.exists() or not src.is_file():
        raise FileNotFoundError(f"Cleaned preview image not found: {src}")

    source: dict[str, Any] = {"type": "clean_upres"}
    preview_meta = src.with_suffix(".json")
    if preview_meta.exists():
        try:
            loaded = json.loads(preview_meta.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                source = loaded
        except (OSError, json.JSONDecodeError):
            pass

    saved = save_frame_version(
        manifest_path=manifest_path,
        shot_id=shot_id,
        slot=slot,
        src=src,
        source=source,
        update_manifest=update_manifest and manifest_path.exists(),
        frames_dir=frames_dir,
        repo_root=repo_root,
    )

    return {
        "shot_id": shot_id,
        "slot": slot,
        "path": saved["path"],
        "version": saved["version"],
        "created": saved["created"],
        "owner_shot": saved["owner_shot"],
        "owner_slot": saved["owner_slot"],
        "updated_slots": saved["updated_slots"],
        "media_url": f"/media/{saved['path']}",
        "manifest_updated": saved["manifest_updated"],
    }


def infer_aspect_ratio(manifest: dict, to_shot: str, from_shot: str) -> str:
    shots_by_id = {s.get("shot_id"): s for s in manifest.get("shots", [])}
    for sid in (to_shot, from_shot):
        shot = shots_by_id.get(sid)
        if shot and isinstance(shot.get("video"), dict):
            ar = shot["video"].get("aspect_ratio")
            if ar:
                return str(ar).strip()
    return DEFAULT_ASPECT_RATIO


def run_frame_upres(
    *,
    from_shot: str,
    to_shot: str,
    manifest_path: Path = DEFAULT_MANIFEST_PATH,
    source_video: Path | None = None,
    time_spec: str | None = None,
    refs: list[str] | None = None,
    model: str = DEFAULT_MODEL,
    aspect_ratio: str | None = None,
    image_size: str = DEFAULT_IMAGE_SIZE,
    update_manifest: bool = False,
    dry_run: bool = False,
    outputs_dir: Path | None = None,
    frames_dir: Path | None = None,
) -> dict:
    """Extract raw frame from from_shot, upres via Nano Banana, save PNG + JSON sidecar."""
    manifest = {}
    if manifest_path.exists():
        manifest = load_effective_manifest(manifest_path)
    global_prompt_suffix = (manifest.get("global_prompt_suffix") or "").strip()
    effective_outputs = outputs_dir if outputs_dir is not None else OUTPUTS_DIR

    resolved_video = (
        source_video.resolve()
        if source_video is not None
        else (effective_outputs / from_shot / "video" / f"{from_shot}_omni.mp4").resolve()
    )
    if not resolved_video.exists():
        raise FileNotFoundError(
            f"Source video for '{from_shot}' not found: {resolved_video}"
        )

    ref_paths: list[Path] = []
    for ref_str in refs or []:
        ref_path = resolve_repo_path(ref_str)
        if not ref_path.exists() or not ref_path.is_file():
            raise FileNotFoundError(f"Character turnaround reference not found: {ref_path}")
        ref_paths.append(ref_path)

    resolved_ar = (aspect_ratio or infer_aspect_ratio(manifest, to_shot, from_shot)).strip()
    raw_png = REFS_SHOTS_DIR / f"{to_shot}_start_raw.png"
    out_png = REFS_SHOTS_DIR / f"{to_shot}_start.png"
    sidecar_json = REFS_SHOTS_DIR / f"{to_shot}_start.json"

    prompt = build_upres_prompt(
        ref_paths=ref_paths,
        global_prompt_suffix=global_prompt_suffix,
    )

    print(
        f"[EXTRACT] {from_shot} ({time_spec or f'last frame via -sseof {DEFAULT_LAST_FRAME_OFFSET}'}) -> {raw_png}"
    )
    extract_frame_png(resolved_video, raw_png, time_spec=time_spec)
    raw_sha256 = compute_file_sha256(raw_png)

    if dry_run:
        print(
            f"[DRY ] {from_shot} -> {to_shot}: model={model} | aspect_ratio={resolved_ar} | "
            f"image_size={image_size} | refs={[p.name for p in ref_paths]}"
        )
        print(f"       raw_png : {raw_png} (sha256={raw_sha256[:12]})")
        print(f"       out_png : {out_png}")
        print(f"       sidecar : {sidecar_json}")
        print(f"       prompt  : {prompt}")
        return {
            "status": "dry_run",
            "from_shot": from_shot,
            "to_shot": to_shot,
            "raw_frame_path": str(raw_png),
            "output_path": str(out_png),
            "sidecar_path": str(sidecar_json),
            "prompt": prompt,
        }

    print(
        f"[UPRES] Calling {model} (aspect_ratio={resolved_ar}, image_size={image_size}, "
        f"refs={len(ref_paths)}) -> {out_png}"
    )
    image_bytes = call_nano_banana_upres(
        raw_png=raw_png,
        ref_paths=ref_paths,
        prompt=prompt,
        model=model,
        aspect_ratio=resolved_ar,
        image_size=image_size,
    )
    out_dims = save_output_as_png(image_bytes, out_png)
    out_sha256 = compute_file_sha256(out_png)

    out_rel = to_repo_posix(out_png)
    manifest_updated = False
    frame_version: dict | None = None
    if update_manifest:
        if not manifest_path.exists():
            print(f"[WARN] Manifest not found ({manifest_path}); skipping --update-manifest")
        else:
            try:
                frame_version = save_frame_version(
                    manifest_path=manifest_path,
                    shot_id=to_shot,
                    slot="first_frame",
                    src=out_png,
                    source={
                        "type": "frame_upres_cli",
                        "from_shot": from_shot,
                        "source_video": to_repo_posix(resolved_video),
                        "extract_time": time_spec if time_spec else f"sseof:{DEFAULT_LAST_FRAME_OFFSET}",
                        "model": model,
                        "prompt": prompt,
                    },
                    frames_dir=frames_dir if frames_dir is not None else FRAMES_DIR,
                )
                manifest_updated = bool(frame_version.get("manifest_updated"))
                print(
                    f"[MANIFEST] {to_shot}.video.first_frame -> {frame_version['path']} "
                    f"({frame_version['version']})"
                )
            except KeyError:
                print(
                    f"[WARN] Shot '{to_shot}' not found in {manifest_path}; "
                    f"skipped --update-manifest (saved image at {out_rel})"
                )

    sidecar = {
        "from_shot": from_shot,
        "to_shot": to_shot,
        "source_video": to_repo_posix(resolved_video),
        "source_video_sha256": compute_file_sha256(resolved_video),
        "extract_time": time_spec if time_spec else f"sseof:{DEFAULT_LAST_FRAME_OFFSET}",
        "raw_frame_path": to_repo_posix(raw_png),
        "raw_frame_sha256": raw_sha256,
        "output_path": out_rel,
        "output_sha256": out_sha256,
        "output_dimensions": out_dims,
        "refs": [
            {
                "path": to_repo_posix(p),
                "filename": p.name,
                "sha256": compute_file_sha256(p),
            }
            for p in ref_paths
        ],
        "model": model,
        "aspect_ratio": resolved_ar,
        "image_size": image_size,
        "global_prompt_suffix": global_prompt_suffix,
        "prompt": prompt,
        "manifest_updated": manifest_updated,
        "frame_version": frame_version["path"] if frame_version else None,
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }
    sidecar_json.write_text(
        json.dumps(sidecar, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    print(f"[DONE] Saved upres frame: {out_png}")
    print(f"       Sidecar metadata: {sidecar_json}")
    return {**sidecar, "status": "done"}


def main() -> int:
    if load_dotenv is not None:
        env_path = ROOT / ".env"
        if env_path.exists():
            load_dotenv(env_path)

    parser = argparse.ArgumentParser(
        description=(
            "Extract a frame from a rendered shot MP4 and faithfully upscale/sharpen it with "
            "Gemini image editing (Nano Banana) for the next shot's first_frame."
        )
    )
    parser.add_argument("--from-shot", required=True, help="Source shot_id (e.g. sh010)")
    parser.add_argument("--to-shot", required=True, help="Target shot_id (e.g. sh020)")
    parser.add_argument(
        "--time",
        dest="time_spec",
        default=None,
        help="Optional timestamp to extract (e.g. 00:02.50 or 2.5). Defaults to last frame via ffmpeg -sseof -0.05.",
    )
    parser.add_argument(
        "--refs",
        nargs="+",
        action="extend",
        default=[],
        help="Optional character turnaround image path(s) to preserve facial/costume fidelity.",
    )
    parser.add_argument(
        "--manifest",
        default=None,
        help="Path to manifest.json (default: the selected episode's manifest)",
    )
    add_episode_argument(parser)
    parser.add_argument(
        "--source-video",
        default=None,
        help="Optional override path to source MP4 (default: outputs/<from_shot>/video/<from_shot>_omni.mp4)",
    )
    parser.add_argument(
        "--model",
        default=DEFAULT_MODEL,
        help=f"Gemini image editing model ID (default: {DEFAULT_MODEL})",
    )
    parser.add_argument(
        "--aspect-ratio",
        default=None,
        help="Output aspect ratio (default: inferred from manifest or 16:9)",
    )
    parser.add_argument(
        "--image-size",
        default=DEFAULT_IMAGE_SIZE,
        choices=["1K", "2K", "4K"],
        help=f"Output resolution tier (default: {DEFAULT_IMAGE_SIZE})",
    )
    parser.add_argument(
        "--update-manifest",
        action="store_true",
        help="Store the result as a new <to_shot> start-frame version and point video.first_frame at it",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Extract raw PNG and preview the Nano Banana prompt/config without calling the API",
    )
    args = parser.parse_args()

    try:
        episode = resolve_episode(args.episode)
        run_frame_upres(
            from_shot=args.from_shot,
            to_shot=args.to_shot,
            manifest_path=Path(args.manifest) if args.manifest else episode.manifest_path,
            source_video=Path(args.source_video) if args.source_video else None,
            time_spec=args.time_spec,
            refs=args.refs,
            model=args.model,
            aspect_ratio=args.aspect_ratio,
            image_size=args.image_size,
            update_manifest=args.update_manifest,
            dry_run=args.dry_run,
            outputs_dir=episode.outputs_dir,
            frames_dir=episode.frames_dir,
        )
        return 0
    except Exception as exc:
        print(f"[ERR ] {sanitize_error(exc)}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
