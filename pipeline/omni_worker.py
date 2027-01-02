"""Headless Gemini Omni 1.2 Flash video worker for the Mahabharata pipeline.

Reads shot definitions from pipeline/manifest.json, defaults to --dry-run
(requiring --live to call the paid API), estimates per-second cost, clamps
duration_sec to 3-15s, skips unchanged shots via input_hash, and writes
outputs/<shot_id>/video/<shot_id>_omni.mp4 alongside a sidecar .json.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import mimetypes
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

try:
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover - optional convenience when .env is used
    load_dotenv = None

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pipeline.episode import add_episode_argument, default_episode_safe, resolve_episode  # noqa: E402

OUTPUTS_DIR = default_episode_safe().outputs_dir
PIPELINE_DIR = ROOT / "pipeline"

DEFAULT_MODEL = "gemini-omni-1.2-flash"
DEFAULT_RESOLUTION = "720p"
DEFAULT_ASPECT_RATIO = "16:9"
DEFAULT_DURATION_SEC = 10
DEFAULT_LIVE_TIMEOUT_SEC = 240
DEFAULT_4K_TIMEOUT_SEC = 900
DEFAULT_UPLOAD_TIMEOUT_SEC = 120
MIN_DURATION_SEC = 3
MAX_DURATION_SEC = 15
TWO_FRAME_MAX_DURATION_SEC = 10

COST_PER_SEC_USD: dict[str, float] = {
    "360p": 0.0232,
    "720p": 0.0695,
    "1080p": 0.1043,
    "4k": 0.2085,
}


def compute_hash(payload: dict) -> str:
    """Compute a deterministic 12-char SHA-256 hash matching tts_engine.py."""
    encoded = json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()[:12]


def clamp_duration_sec(value: int | float | str | None, *, has_two_frames: bool = False) -> tuple[int, bool]:
    """Clamp duration_sec to an integer within [3, 15] (or [3, 10] for first+last frame)."""
    if value is None or str(value).strip() == "":
        raw_int = DEFAULT_DURATION_SEC
    else:
        raw_str = str(value).strip().lower()
        if raw_str.endswith("s"):
            raw_str = raw_str[:-1]
        raw_int = int(round(float(raw_str)))

    upper = TWO_FRAME_MAX_DURATION_SEC if has_two_frames else MAX_DURATION_SEC
    clamped = max(MIN_DURATION_SEC, min(upper, raw_int))
    return clamped, clamped != raw_int


def normalize_resolution(value: str | None) -> str:
    """Validate and normalize resolution to 360p, 720p, 1080p, or 4k."""
    res = (value or DEFAULT_RESOLUTION).strip().lower()
    if res not in COST_PER_SEC_USD:
        supported = ", ".join(COST_PER_SEC_USD.keys())
        raise ValueError(f"Unsupported resolution '{value}'. Choose one of: {supported}.")
    return res


def estimate_cost_usd(duration_sec: int, resolution: str) -> float:
    """Return estimated generation cost in USD for the given duration and resolution."""
    rate = COST_PER_SEC_USD[resolution]
    return round(duration_sec * rate, 4)


def sanitize_error(err: object) -> str:
    """Redact API keys and bearer tokens before printing errors."""
    text = str(err)
    api_key = os.environ.get("GEMINI_API_KEY")
    if api_key and len(api_key) >= 8:
        text = text.replace(api_key, "[REDACTED_KEY]")
    text = re.sub(r"AIza[0-9A-Za-z_\-]{30,}", "[REDACTED_KEY]", text)
    text = re.sub(r"AQ\.[0-9A-Za-z_\-]{20,}", "[REDACTED_KEY]", text)
    text = re.sub(r"Bearer\s+[A-Za-z0-9_\-\.]+", "Bearer [REDACTED_TOKEN]", text, flags=re.IGNORECASE)
    return text


def detect_mime_type(file_path: Path) -> str:
    ext = file_path.suffix.lower()
    mime_map = {
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".webp": "image/webp",
        ".mp4": "video/mp4",
    }
    if ext in mime_map:
        return mime_map[ext]
    guessed, _ = mimetypes.guess_type(str(file_path))
    return guessed or "application/octet-stream"


def is_file_uri(ref: str) -> bool:
    return "files/" in ref and ("generativelanguage.googleapis.com" in ref or ref.startswith("files/"))


def resolve_local_asset(ref: str) -> Path:
    path = Path(ref)
    if path.is_absolute():
        return path
    return (ROOT / path).resolve()


def upload_and_wait(
    client,
    types_mod,
    asset_ref: str,
    *,
    upload_timeout_sec: int = DEFAULT_UPLOAD_TIMEOUT_SEC,
) -> tuple[str, str]:
    """Upload a local asset via the Gemini Files API and poll until ACTIVE."""
    if is_file_uri(asset_ref):
        return asset_ref, "image/png"

    local_path = resolve_local_asset(asset_ref)
    if not local_path.exists():
        raise FileNotFoundError(f"Reference asset not found: {local_path}")

    mime_type = detect_mime_type(local_path)
    size_mb = local_path.stat().st_size / (1024 * 1024)
    t0 = time.monotonic()
    print(
        f"[UPLOAD] Uploading {local_path.name} ({size_mb:.2f} MB, {mime_type})...",
        flush=True,
    )
    file_obj = client.files.upload(
        file=str(local_path),
        config=types_mod.UploadFileConfig(
            display_name=local_path.name,
            mime_type=mime_type,
        ),
    )

    file_name = file_obj.name
    poll_interval = 3.0
    deadline = time.time() + upload_timeout_sec
    while True:
        state = getattr(file_obj, "state", None)
        state_name = state.name if hasattr(state, "name") else str(state)
        if state_name == "ACTIVE":
            elapsed = time.monotonic() - t0
            print(f"[UPLOAD] Ready: {local_path.name} ({elapsed:.1f}s)", flush=True)
            return file_obj.uri, (getattr(file_obj, "mime_type", None) or mime_type)
        if state_name == "FAILED":
            raise RuntimeError(f"Gemini Files API processing failed for '{local_path.name}'.")
        if time.time() > deadline:
            raise TimeoutError(
                f"Timed out after {upload_timeout_sec}s waiting for uploaded file "
                f"'{local_path.name}' ({file_name}) to become ACTIVE."
            )
        time.sleep(poll_interval)
        poll_interval = min(poll_interval * 1.2, 15.0)
        file_obj = client.files.get(name=file_name)


def resolve_omni_reference_images(
    *,
    shot_id: str,
    first_frame: str | None,
    last_frame: str | None,
    reference_images: list[str] | str | None,
) -> list[str]:
    """Return reference_images for Omni, omitting them with a warning if keyframes are set."""
    if isinstance(reference_images, str):
        cleaned = [reference_images.strip()] if reference_images.strip() else []
    elif isinstance(reference_images, list):
        cleaned = [str(r).strip() for r in reference_images if r and str(r).strip()]
    else:
        cleaned = []

    has_first = bool(first_frame and str(first_frame).strip())
    has_last = bool(last_frame and str(last_frame).strip())
    if (has_first or has_last) and cleaned:
        print(
            f"[WARN] {shot_id}: first_frame/last_frame is set; "
            f"ignoring reference_images ({len(cleaned)}) for Omni payload."
        )
        return []
    return cleaned


def build_input_parts(
    *,
    prompt: str,
    first_frame: str | None,
    last_frame: str | None,
    reference_images: list[str],
    client,
    types_mod,
    shot_id: str = "shot",
) -> list[dict]:
    """Build Interactions API input parts with natural-language bindings per Omni 1.2 Flash."""
    parts: list[dict] = []

    effective_first = (first_frame or "").strip() or None
    effective_last = (last_frame or "").strip() or None
    effective_refs = resolve_omni_reference_images(
        shot_id=shot_id,
        first_frame=effective_first,
        last_frame=effective_last,
        reference_images=reference_images,
    )

    f1_uri = None
    f1_mime = None
    if effective_first:
        f1_uri, f1_mime = upload_and_wait(client, types_mod, effective_first)
        parts.append({"type": "image", "uri": f1_uri, "mime_type": f1_mime})

    if effective_last:
        if effective_last == effective_first and f1_uri:
            parts.append({"type": "image", "uri": f1_uri, "mime_type": f1_mime})
        else:
            f2_uri, f2_mime = upload_and_wait(client, types_mod, effective_last)
            parts.append({"type": "image", "uri": f2_uri, "mime_type": f2_mime})

    for img_ref in effective_refs:
        img_uri, img_mime = upload_and_wait(client, types_mod, img_ref)
        parts.append({"type": "image", "uri": img_uri, "mime_type": img_mime})

    final_prompt = prompt
    lower = final_prompt.lower()
    if effective_first and effective_last:
        if "starting frame" not in lower and "first frame" not in lower:
            if effective_first == effective_last:
                final_prompt = f"{final_prompt} Use this image as both the starting frame and the final frame."
            else:
                final_prompt = f"{final_prompt} Use the first image as the starting frame and the second image as the final frame."
    elif effective_first:
        if "starting frame" not in lower and "first frame" not in lower:
            final_prompt = f"{final_prompt} Use this image as the starting frame."

    parts.append({"type": "text", "text": final_prompt})
    return parts


def compute_file_sha256(file_path: Path) -> str:
    """Compute a deterministic 12-char SHA-256 hash of a file's contents."""
    return compute_full_file_sha256(file_path)[:12]


def compute_full_file_sha256(file_path: Path, chunk_size: int = 1024 * 1024) -> str:
    """Compute the full 64-char SHA-256 hex digest of a file."""
    hasher = hashlib.sha256()
    with file_path.open("rb") as f:
        while chunk := f.read(chunk_size):
            hasher.update(chunk)
    return hasher.hexdigest()


def inspect_image_asset(ref: str | None) -> dict | None:
    """Resolve an image path relative to repo root, check existence, and hash if found."""
    if not ref:
        return None
    ref_str = str(ref).strip()
    if not ref_str:
        return None

    if is_file_uri(ref_str):
        return {
            "ref": ref_str,
            "filename": ref_str,
            "resolved_path": ref_str,
            "exists": True,
            "status": "FOUND",
            "sha256": None,
        }

    resolved = resolve_local_asset(ref_str)
    exists = resolved.exists() and resolved.is_file()
    sha256 = compute_full_file_sha256(resolved) if exists else None
    return {
        "ref": ref_str,
        "filename": resolved.name,
        "resolved_path": str(resolved),
        "exists": exists,
        "status": "FOUND" if exists else "MISSING",
        "sha256": sha256,
    }


def format_asset_status(info: dict | None) -> str:
    """Format an inspected image asset for dry-run / live console logging."""
    if info is None:
        return "none"
    if info["sha256"]:
        return f"{info['ref']} [{info['status']}, sha256={info['sha256'][:12]}]"
    return f"{info['ref']} [{info['status']}]"


def asset_to_sidecar_record(info: dict | None) -> dict | None:
    """Return compact filename/path/sha256 metadata for input_hash and sidecar JSON."""
    if info is None:
        return None
    return {
        "path": info["ref"],
        "filename": info["filename"],
        "exists": info["exists"],
        "sha256": info["sha256"],
    }


def get_next_take_version(video_dir: Path, shot_id: str) -> tuple[str, Path, Path]:
    """Scan outputs/<shot_id>/video/takes/ for <shot_id>_omni_v*.mp4 and pick the next v###."""
    takes_dir = video_dir / "takes"
    pattern = re.compile(rf"^{re.escape(shot_id)}_omni_v(\d+)\.mp4$", re.IGNORECASE)
    highest = 0
    if takes_dir.exists():
        for mp4_file in takes_dir.glob("*.mp4"):
            match = pattern.match(mp4_file.name)
            if match:
                highest = max(highest, int(match.group(1)))

    take_label = f"v{highest + 1:03d}"
    take_video_path = takes_dir / f"{shot_id}_omni_{take_label}.mp4"
    take_meta_path = takes_dir / f"{shot_id}_omni_{take_label}.json"
    return take_label, take_video_path, take_meta_path


def embed_mp4_metadata(video_path: Path, metadata_payload: dict) -> bool:
    """Losslessly embed JSON metadata into MP4 container comment tag via temp file + atomic replace."""
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        print(
            f"[WARN] ffmpeg not found in PATH; skipping MP4 metadata embedding for {video_path.name}",
            file=sys.stderr,
        )
        return False

    comment_json = json.dumps(metadata_payload, ensure_ascii=False, separators=(",", ":"))
    tmp_path = video_path.with_name(f".{video_path.stem}.tmp_meta{video_path.suffix}")
    cmd = [
        ffmpeg_bin,
        "-y",
        "-i",
        str(video_path),
        "-map",
        "0",
        "-c",
        "copy",
        "-metadata",
        f"comment={comment_json}",
        str(tmp_path),
    ]

    try:
        proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        if proc.returncode != 0 or not tmp_path.exists():
            err_tail = (proc.stderr or "").strip().splitlines()[-6:]
            print(
                f"[WARN] ffmpeg metadata embed failed for {video_path.name} (exit {proc.returncode}): "
                + " | ".join(err_tail),
                file=sys.stderr,
            )
            return False
        os.replace(tmp_path, video_path)
        return True
    finally:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass


def atomic_copy(src: Path, dst: Path) -> None:
    """Copy src to dst using a same-directory temp file and atomic os.replace."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp_dst = dst.with_name(f".{dst.stem}.tmp_copy{dst.suffix}")
    try:
        shutil.copy2(src, tmp_dst)
        os.replace(tmp_dst, dst)
    finally:
        if tmp_dst.exists():
            try:
                tmp_dst.unlink()
            except OSError:
                pass


def load_built_prompt(outputs_dir: Path, shot_id: str) -> tuple[dict | None, str | None]:
    """Load outputs/<shot_id>/video/<shot_id>_prompt.json and its hash if present."""
    prompt_path = outputs_dir / shot_id / "video" / f"{shot_id}_prompt.json"
    if not prompt_path.exists():
        return None, None
    try:
        data = json.loads(prompt_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"[WARN] {shot_id}: failed reading {prompt_path} ({exc}), falling back to manifest")
        return None, None
    if not isinstance(data, dict):
        return None, None
    prompt_hash = data.get("input_hash") or compute_file_sha256(prompt_path)
    # Combine file digest with stored input_hash so manual edits to _prompt.json also invalidate cache
    file_hash = compute_file_sha256(prompt_path)
    combined_hash = f"{prompt_hash[:12]}:{file_hash}"
    return data, combined_hash


def process_shot_video(
    shot: dict,
    outputs_dir: Path,
    *,
    live: bool = False,
    force: bool = False,
    model: str = DEFAULT_MODEL,
    timeout_sec: int = DEFAULT_LIVE_TIMEOUT_SEC,
) -> dict:
    """Process a single manifest shot for Gemini Omni video generation (or dry-run)."""
    shot_id = shot["shot_id"]
    video_cfg = shot.get("video")
    if not video_cfg or not isinstance(video_cfg, dict):
        print(f"[WARN] {shot_id}: missing 'video' section in manifest, skipping")
        return {"shot_id": shot_id, "status": "no_video_config", "estimated_cost_usd": 0.0}

    built_prompt, prompt_json_hash = load_built_prompt(outputs_dir, shot_id)
    prompt_source = "manifest.json"
    if built_prompt and (built_prompt.get("prompt") or "").strip():
        prompt = built_prompt["prompt"].strip()
        prompt_source = f"{shot_id}_prompt.json"
    else:
        prompt = (video_cfg.get("prompt") or "").strip()

    if not prompt:
        print(f"[WARN] {shot_id}: empty video.prompt, skipping")
        return {"shot_id": shot_id, "status": "empty_prompt", "estimated_cost_usd": 0.0}

    first_frame = (video_cfg.get("first_frame") or "").strip() or None
    last_frame = (video_cfg.get("last_frame") or "").strip() or None
    if last_frame and not first_frame:
        raise ValueError(f"{shot_id}: video.last_frame requires video.first_frame.")

    reference_images = resolve_omni_reference_images(
        shot_id=shot_id,
        first_frame=first_frame,
        last_frame=last_frame,
        reference_images=video_cfg.get("reference_images"),
    )

    first_frame_info = inspect_image_asset(first_frame)
    last_frame_info = inspect_image_asset(last_frame)
    ref_images_info = [
        info for ref in reference_images if (info := inspect_image_asset(ref)) is not None
    ]

    image_assets = {
        "first_frame": asset_to_sidecar_record(first_frame_info),
        "last_frame": asset_to_sidecar_record(last_frame_info),
        "reference_images": [asset_to_sidecar_record(info) for info in ref_images_info],
    }

    if built_prompt and built_prompt.get("duration_sec") is not None:
        raw_duration = built_prompt["duration_sec"]
    else:
        raw_duration = video_cfg.get("duration_sec", DEFAULT_DURATION_SEC)

    duration_sec, was_clamped = clamp_duration_sec(
        raw_duration,
        has_two_frames=bool(first_frame and last_frame),
    )
    resolution = normalize_resolution(video_cfg.get("resolution"))
    aspect_ratio = (video_cfg.get("aspect_ratio") or DEFAULT_ASPECT_RATIO).strip()
    if aspect_ratio not in ("16:9", "9:16"):
        raise ValueError(f"{shot_id}: unsupported aspect_ratio '{aspect_ratio}' (use '16:9' or '9:16').")

    strip_omni_vocals = bool(video_cfg.get("strip_omni_vocals", True))
    cost_per_sec = COST_PER_SEC_USD[resolution]
    est_cost = estimate_cost_usd(duration_sec, resolution)

    shot_model = video_cfg.get("model") or model
    hash_payload = {
        "shot_id": shot_id,
        "model": shot_model,
        "prompt": prompt,
        "prompt_json_hash": prompt_json_hash,
        "duration_sec": duration_sec,
        "resolution": resolution,
        "aspect_ratio": aspect_ratio,
        "first_frame": first_frame,
        "last_frame": last_frame,
        "reference_images": reference_images,
        "image_assets": image_assets,
        "strip_omni_vocals": strip_omni_vocals,
    }
    input_hash = compute_hash(hash_payload)

    video_dir = outputs_dir / shot_id / "video"
    video_path = video_dir / f"{shot_id}_omni.mp4"
    meta_path = video_dir / f"{shot_id}_omni.json"

    if not force and video_path.exists() and meta_path.exists():
        try:
            existing = json.loads(meta_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            existing = {}
        if existing.get("input_hash") == input_hash:
            print(f"[SKIP] {shot_id}: unchanged (hash {input_hash}) -> {video_path}")
            return {
                **existing,
                "status": "skipped",
                "estimated_cost_usd": 0.0,
            }

    clamp_note = f" (clamped from {raw_duration}s)" if was_clamped else ""
    next_take_label, next_take_video, next_take_meta = get_next_take_version(video_dir, shot_id)
    ref_images_display = (
        ", ".join(format_asset_status(info) for info in ref_images_info)
        if ref_images_info
        else "[]"
    )
    if not live:
        print(
            f"[DRY ] {shot_id}: model={shot_model} | {duration_sec}s{clamp_note} @ {resolution} ({aspect_ratio}) | "
            f"est=${est_cost:.4f} (${cost_per_sec:.4f}/s) | strip_omni_vocals={strip_omni_vocals} | "
            f"src={prompt_source} | next_take={next_take_label} | hash={input_hash}"
        )
        print(f"       prompt          : {prompt}")
        print(f"       first_frame     : {format_asset_status(first_frame_info)}")
        print(f"       last_frame      : {format_asset_status(last_frame_info)}")
        print(f"       reference_images: {ref_images_display}")
        print(f"       take_video      : {next_take_video}")
        print(f"       video           : {video_path}")
        print(f"       sidecar         : {meta_path}")
        return {
            **hash_payload,
            "take": next_take_label,
            "take_video_path": str(next_take_video),
            "take_meta_path": str(next_take_meta),
            "prompt_source": prompt_source,
            "input_hash": input_hash,
            "cost_per_sec_usd": cost_per_sec,
            "estimated_cost_usd": est_cost,
            "video_path": str(video_path),
            "meta_path": str(meta_path),
            "status": "dry_run",
        }

    # Verify all configured image files exist before making any paid API call
    missing_assets = [
        info
        for info in (first_frame_info, last_frame_info, *ref_images_info)
        if info is not None and not info["exists"]
    ]
    if missing_assets:
        missing_desc = ", ".join(f"{m['ref']} ({m['resolved_path']})" for m in missing_assets)
        raise FileNotFoundError(
            f"{shot_id}: missing required image asset(s): {missing_desc}"
        )

    # Live API call via google-genai Interactions API
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError(
            "GEMINI_API_KEY environment variable is not set. "
            "Set it in your environment or .env file before running with --live."
        )

    from google import genai
    from google.genai import errors, types

    effective_timeout = int(
        video_cfg.get("timeout_sec")
        or (max(timeout_sec, DEFAULT_4K_TIMEOUT_SEC) if resolution == "4k" else timeout_sec)
    )
    client = genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(timeout=effective_timeout * 1000),
    )

    print(
        f"[LIVE] {shot_id}: model={shot_model} | {duration_sec}s{clamp_note} @ {resolution} ({aspect_ratio}) | "
        f"est=${est_cost:.4f} (${cost_per_sec:.4f}/s) | timeout={effective_timeout}s | src={prompt_source} | hash={input_hash}",
        flush=True,
    )
    print(f"       prompt          : {prompt}", flush=True)
    print(f"       first_frame     : {format_asset_status(first_frame_info)}", flush=True)
    print(f"       last_frame      : {format_asset_status(last_frame_info)}", flush=True)
    print(f"       reference_images: {ref_images_display}", flush=True)

    input_parts = build_input_parts(
        prompt=prompt,
        first_frame=first_frame,
        last_frame=last_frame,
        reference_images=reference_images,
        client=client,
        types_mod=types,
        shot_id=shot_id,
    )

    response_format = {
        "type": "video",
        "delivery": "uri",
        "aspect_ratio": aspect_ratio,
        "duration": f"{duration_sec}s",
        "resolution": resolution,
    }

    api_t0 = time.monotonic()
    print(
        f"[API ] {shot_id}: calling {shot_model} ({duration_sec}s @ {resolution}, timeout={effective_timeout}s)...",
        flush=True,
    )
    try:
        interaction = client.interactions.create(
            model=shot_model,
            input=input_parts,
            response_format=response_format,
            timeout=float(effective_timeout),
        )
    except errors.APIError as exc:
        raise RuntimeError(f"{shot_id}: Gemini Omni API error: {sanitize_error(exc)}") from exc
    except Exception as exc:
        elapsed = time.monotonic() - api_t0
        err_text = sanitize_error(exc)
        if "timed out" in err_text.lower() or "timeout" in type(exc).__name__.lower():
            raise RuntimeError(
                f"{shot_id}: Timed out after {elapsed:.1f}s (limit {effective_timeout}s) "
                f"calling Gemini Omni API: {err_text}"
            ) from exc
        raise RuntimeError(f"{shot_id}: Failed calling Gemini Omni API: {err_text}") from exc

    api_elapsed = time.monotonic() - api_t0
    print(
        f"[API ] {shot_id}: response received in {api_elapsed:.1f}s "
        f"(interaction_id={getattr(interaction, 'id', None)})",
        flush=True,
    )

    output_video = getattr(interaction, "output_video", None)
    video_uri = getattr(output_video, "uri", None) if output_video else None
    if not video_uri:
        raise RuntimeError(f"{shot_id}: No output video URI returned by {shot_model}.")

    video_dir.mkdir(parents=True, exist_ok=True)
    dl_t0 = time.monotonic()
    print(f"[DOWN] {shot_id}: downloading generated video...", flush=True)
    try:
        video_bytes = client.files.download(file=video_uri)
    except Exception as exc:
        raise RuntimeError(f"{shot_id}: Failed downloading generated video: {sanitize_error(exc)}") from exc
    dl_elapsed = time.monotonic() - dl_t0
    print(
        f"[DOWN] {shot_id}: downloaded {len(video_bytes) / (1024 * 1024):.2f} MB in {dl_elapsed:.1f}s",
        flush=True,
    )

    # Pick next take version right before saving so renders are never overwritten
    take_label, take_video_path, take_meta_path = get_next_take_version(video_dir, shot_id)
    take_video_path.parent.mkdir(parents=True, exist_ok=True)
    take_video_path.write_bytes(video_bytes)

    embedded_metadata = {
        "shot_id": shot_id,
        "take": take_label,
        "model": shot_model,
        "duration_sec": duration_sec,
        "resolution": resolution,
        "input_hash": input_hash,
        "prompt": prompt,
        "image_assets": {
            "first_frame": first_frame_info["filename"] if first_frame_info else None,
            "last_frame": last_frame_info["filename"] if last_frame_info else None,
            "reference_images": [info["filename"] for info in ref_images_info],
        },
    }
    metadata_embedded = embed_mp4_metadata(take_video_path, embedded_metadata)

    sidecar = {
        **hash_payload,
        "take": take_label,
        "take_video_path": str(take_video_path),
        "take_meta_path": str(take_meta_path),
        "prompt_source": prompt_source,
        "input_hash": input_hash,
        "cost_per_sec_usd": cost_per_sec,
        "estimated_cost_usd": est_cost,
        "video_path": str(video_path),
        "interaction_id": getattr(interaction, "id", None),
        "metadata_embedded": metadata_embedded,
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }
    take_meta_path.write_text(json.dumps(sidecar, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # Copy versioned take + sidecar to canonical paths for downstream pipeline steps
    atomic_copy(take_video_path, video_path)
    atomic_copy(take_meta_path, meta_path)

    print(
        f"[DONE] {shot_id} ({take_label}): saved {take_video_path} -> {video_path} "
        f"(est=${est_cost:.4f}, mp4_meta={metadata_embedded})"
    )
    return {**sidecar, "status": "done"}


def main(argv: list[str] | None = None) -> int:
    if load_dotenv is not None:
        env_path = ROOT / ".env"
        if env_path.exists():
            load_dotenv(env_path)

    parser = argparse.ArgumentParser(
        description="Gemini Omni 1.2 Flash video worker (defaults to --dry-run; pass --live to call the paid API)."
    )
    parser.add_argument("--manifest", default=None, help="Path to manifest.json (default: the selected episode's manifest)")
    add_episode_argument(parser)
    parser.add_argument("--shot", help="Optional single shot_id to run (e.g. sh010)")
    parser.add_argument(
        "--force",
        action="store_true",
        default=False,
        help="Bypass idempotency/skip checks and re-run even if outputs already exist",
    )
    parser.add_argument(
        "--upres",
        action="store_true",
        default=False,
        help="After processing each shot in --live mode, run ensure_upscaled_1080p (forwarding --force)",
    )
    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument(
        "--dry-run",
        dest="live",
        action="store_false",
        help="Preview planned API calls and estimated costs without calling the paid API (default)",
    )
    mode_group.add_argument(
        "--live",
        dest="live",
        action="store_true",
        help="Actually call the paid Gemini Omni API and download generated videos",
    )
    parser.set_defaults(live=False)
    parser.add_argument("--model", default=DEFAULT_MODEL, help=f"Omni model ID (default: {DEFAULT_MODEL})")
    parser.add_argument(
        "--timeout",
        type=int,
        default=DEFAULT_LIVE_TIMEOUT_SEC,
        help=f"HTTP timeout in seconds for live calls (default: {DEFAULT_LIVE_TIMEOUT_SEC}; 4k auto-uses >= {DEFAULT_4K_TIMEOUT_SEC}s)",
    )
    args = parser.parse_args(argv)

    episode = resolve_episode(args.episode)
    manifest_path = Path(args.manifest) if args.manifest else episode.manifest_path
    outputs_dir = episode.outputs_dir
    if not manifest_path.exists():
        print(f"[ERR ] Manifest not found: {manifest_path}", file=sys.stderr)
        return 1

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    shots = manifest.get("shots", [])
    if args.shot:
        shots = [s for s in shots if s.get("shot_id") == args.shot]
        if not shots:
            print(f"[ERR ] Shot '{args.shot}' not found in {manifest_path}", file=sys.stderr)
            return 1

    mode_label = "LIVE (PAID API)" if args.live else "DRY-RUN (pass --live to call paid API)"
    print(f"=== Omni Worker [{mode_label}] | manifest={manifest_path} ===")

    total_est_cost = 0.0
    counts = {"done": 0, "dry_run": 0, "skipped": 0, "other": 0}

    for shot in shots:
        result = process_shot_video(
            shot=shot,
            outputs_dir=outputs_dir,
            live=args.live,
            force=args.force,
            model=args.model,
            timeout_sec=args.timeout,
        )
        status = result.get("status", "other")
        counts[status if status in counts else "other"] += 1
        total_est_cost += float(result.get("estimated_cost_usd", 0.0))

        if args.upres and args.live and status in ("done", "skipped"):
            shot_id = shot["shot_id"]
            if str(ROOT) not in sys.path:
                sys.path.insert(0, str(ROOT))
            from pipeline.comfy_worker import ensure_upscaled_1080p

            shot_dir = outputs_dir / shot_id
            upres_res = ensure_upscaled_1080p(
                f"video/{shot_id}_omni.mp4",
                shot_id=shot_id,
                shot_dir=shot_dir,
                force=args.force,
            )
            print(f"[UPRS] {shot_id}: {upres_res}")

    print(
        f"=== Summary: total_shots={len(shots)} | dry_run={counts['dry_run']} | "
        f"done={counts['done']} | skipped={counts['skipped']} | "
        f"estimated_cost=${total_est_cost:.4f} ==="
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
