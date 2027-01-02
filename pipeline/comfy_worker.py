"""Headless ComfyUI API worker for deterministic local image prep (inpainting, upscaling).

Reads COMFYUI_URL from the environment (default http://127.0.0.1:8188), loads an
exported ComfyUI API workflow JSON (`Save (API Format)`), dynamically injects the
uploaded input image filename into LoadImage nodes and a locked seed into
KSampler / KSamplerAdvanced nodes, submits to /prompt, polls /history/{prompt_id},
downloads the resulting image via /view, saves it atomically alongside a sidecar
.json, and supports --dry-run validation without contacting ComfyUI.
"""

from __future__ import annotations

import argparse
import copy
from datetime import datetime, timezone
import hashlib
import json
import mimetypes
import os
import re
import shutil
import subprocess
import sys
import time
import uuid
from pathlib import Path
from typing import Any

import httpx

try:
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover
    load_dotenv = None

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pipeline.episode import default_episode_safe  # noqa: E402

OUTPUTS_DIR = default_episode_safe().outputs_dir
PIPELINE_DIR = ROOT / "pipeline"
WORKFLOWS_DIR = PIPELINE_DIR / "workflows"

DEFAULT_COMFYUI_URL = "http://127.0.0.1:8188"
DEFAULT_SEED = 42
DEFAULT_TIMEOUT_SEC = 300

DEFAULT_VIDEO_UPSCALE_WORKFLOW = "workflows/video_upscale_ultrasharp_1080p_api.json"
ULTRASHARP_MODEL_NAME = "4x-UltraSharpV2_Lite.safetensors"
TARGET_UPSCALE_WIDTH = 1920
TARGET_UPSCALE_HEIGHT = 1080

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_INVALID_INPUT = 2
EXIT_UNREACHABLE = 53


class ComfyConnectionError(RuntimeError):
    """Raised when the local ComfyUI server cannot be reached."""


def get_comfyui_url(override: str | None = None) -> str:
    """Return normalized ComfyUI base URL from CLI override or COMFYUI_URL env var."""
    raw = (override or os.environ.get("COMFYUI_URL") or DEFAULT_COMFYUI_URL).strip()
    return raw.rstrip("/")


def compute_file_sha256(file_path: Path, chunk_size: int = 1024 * 1024) -> str:
    """Compute the full 64-char SHA-256 hex digest of a file."""
    hasher = hashlib.sha256()
    with file_path.open("rb") as f:
        while chunk := f.read(chunk_size):
            hasher.update(chunk)
    return hasher.hexdigest()


def compute_input_hash(*, workflow_sha256: str, input_sha256: str, seed: int) -> str:
    """Compute deterministic 12-char SHA-256 hash matching omni_worker.py."""
    payload = {
        "workflow_sha256": workflow_sha256,
        "input_sha256": input_sha256,
        "seed": int(seed),
    }
    encoded = json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()[:12]


def detect_mime_type(file_path: Path) -> str:
    ext = file_path.suffix.lower()
    mime_map = {
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".webp": "image/webp",
        ".mp4": "video/mp4",
        ".mov": "video/quicktime",
        ".webm": "video/webm",
        ".mkv": "video/x-matroska",
    }
    if ext in mime_map:
        return mime_map[ext]
    guessed, _ = mimetypes.guess_type(str(file_path))
    return guessed or "application/octet-stream"


def resolve_repo_path(ref: str | Path, *, repo_root: Path = ROOT) -> Path:
    path = Path(ref)
    if path.is_absolute():
        return path
    return (repo_root / path).resolve()


def resolve_workflow_path(workflow_ref: str | Path, *, repo_root: Path = ROOT) -> Path:
    """Resolve workflow path relative to repo root, checking pipeline/workflows, workflows, and comfyui."""
    direct = resolve_repo_path(workflow_ref, repo_root=repo_root)
    if direct.exists():
        return direct
    name = Path(workflow_ref).name
    for folder in (
        repo_root / "pipeline" / "workflows",
        repo_root / "workflows",
        repo_root / "comfyui",
    ):
        candidate = (folder / name).resolve()
        if candidate.exists():
            return candidate
    return direct


def _build_comfy_headers() -> dict[str, str]:
    api_key = (
        os.environ.get("COMFY_API_KEY")
        or os.environ.get("COMFYUI_API_KEY")
        or ""
    ).strip()
    if api_key:
        return {"X-API-Key": api_key}
    return {}


def to_repo_relative(path: Path, *, repo_root: Path = ROOT) -> str:
    try:
        return path.resolve().relative_to(repo_root.resolve()).as_posix()
    except ValueError:
        return str(path)


def get_next_versioned_output(
    prep_dir: Path,
    stem_prefix: str,
    ext: str = ".png",
) -> Path:
    """Return next non-overwriting versioned path `<stem_prefix>_v###.<ext>` inside prep_dir."""
    clean_ext = ext if ext.startswith(".") else f".{ext}"
    pattern = re.compile(
        rf"^{re.escape(stem_prefix)}_v(\d+){re.escape(clean_ext)}$",
        re.IGNORECASE,
    )
    highest = 0
    if prep_dir.exists():
        for f in prep_dir.iterdir():
            if f.is_file():
                m = pattern.match(f.name)
                if m:
                    highest = max(highest, int(m.group(1)))
    return prep_dir / f"{stem_prefix}_v{highest + 1:03d}{clean_ext}"


def resolve_output_path(
    *,
    output_arg: str | Path | None,
    shot_id: str | None,
    workflow_path: Path,
    input_path: Path,
    outputs_dir: Path = OUTPUTS_DIR,
    repo_root: Path = ROOT,
) -> Path:
    """Determine destination image path (explicit --output or auto-versioned under outputs/<shot_id>/prep/)."""
    if output_arg:
        return resolve_repo_path(output_arg, repo_root=repo_root)

    wf_slug = re.sub(r"[^a-zA-Z0-9_\-]+", "_", workflow_path.stem).strip("_") or "comfy"
    if shot_id:
        prep_dir = outputs_dir / shot_id / "prep"
        return get_next_versioned_output(prep_dir, f"{shot_id}_{wf_slug}", ".png")

    input_slug = re.sub(r"[^a-zA-Z0-9_\-]+", "_", input_path.stem).strip("_") or "image"
    return get_next_versioned_output(outputs_dir / "comfy", f"{input_slug}_{wf_slug}", ".png")


def load_workflow_api_json(workflow_path: Path) -> dict[str, Any]:
    """Load and validate an exported ComfyUI API format workflow JSON."""
    if not workflow_path.exists() or not workflow_path.is_file():
        raise FileNotFoundError(f"ComfyUI workflow JSON not found: {workflow_path}")

    try:
        data = json.loads(workflow_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Failed to parse workflow JSON ({workflow_path}): {exc}") from exc

    if not isinstance(data, dict) or not data:
        raise ValueError("ComfyUI API workflow must be a non-empty JSON object mapping node IDs to nodes.")

    # Detect accidental UI-format export (has top-level 'nodes' list and 'links' list)
    if isinstance(data.get("nodes"), list) and isinstance(data.get("links"), list):
        raise ValueError(
            "Workflow appears to be in ComfyUI UI format, not API format. "
            "Enable Dev Mode in ComfyUI and export with 'Save (API Format)'."
        )

    valid_node_count = 0
    for node_id, node in data.items():
        if not isinstance(node, dict) or "class_type" not in node or not isinstance(node.get("inputs"), dict):
            raise ValueError(
                f"Invalid node '{node_id}' in API workflow: expected dict with 'class_type' and 'inputs' dict."
            )
        valid_node_count += 1

    if valid_node_count == 0:
        raise ValueError("ComfyUI API workflow contains no valid nodes.")

    return data


def patch_workflow(
    workflow: dict[str, Any],
    *,
    image_name: str,
    seed: int,
) -> tuple[dict[str, Any], dict[str, list[str]]]:
    """Return a deep-copied workflow with LoadImage filename and KSampler seed(s) injected."""
    patched = copy.deepcopy(workflow)
    load_image_nodes: list[str] = []
    sampler_nodes: list[str] = []

    for node_id, node in patched.items():
        class_type = str(node.get("class_type") or "")
        inputs = node.get("inputs")
        if not isinstance(inputs, dict):
            continue

        if class_type == "LoadImage":
            inputs["image"] = image_name
            load_image_nodes.append(str(node_id))

        if class_type == "KSampler":
            inputs["seed"] = int(seed)
            sampler_nodes.append(str(node_id))
        elif class_type == "KSamplerAdvanced":
            inputs["noise_seed"] = int(seed)
            sampler_nodes.append(str(node_id))
        elif "KSampler" in class_type:
            if "noise_seed" in inputs:
                inputs["noise_seed"] = int(seed)
                sampler_nodes.append(str(node_id))
            elif "seed" in inputs:
                inputs["seed"] = int(seed)
                sampler_nodes.append(str(node_id))

    return patched, {
        "load_image_nodes": load_image_nodes,
        "sampler_nodes": sampler_nodes,
    }


def upload_image_to_comfy(client: httpx.Client, comfy_url: str, input_path: Path) -> str:
    """Upload a local image to ComfyUI's /upload/image endpoint and return its server-side name."""
    mime = detect_mime_type(input_path)
    try:
        resp = client.post(
            f"{comfy_url}/upload/image",
            files={"image": (input_path.name, input_path.read_bytes(), mime)},
            data={"overwrite": "true"},
        )
    except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
        raise ComfyConnectionError(
            f"ComfyUI is not running or unreachable at {comfy_url}: {exc}"
        ) from exc

    if resp.status_code >= 400:
        raise RuntimeError(f"ComfyUI /upload/image failed (HTTP {resp.status_code}): {resp.text}")

    payload = resp.json()
    name = payload.get("name")
    if not name:
        raise RuntimeError(f"ComfyUI /upload/image response missing 'name': {payload}")
    subfolder = (payload.get("subfolder") or "").strip("/")
    return f"{subfolder}/{name}" if subfolder else str(name)


def submit_prompt_to_comfy(
    client: httpx.Client,
    comfy_url: str,
    patched_workflow: dict[str, Any],
    client_id: str,
) -> str:
    """Submit a patched API workflow to POST /prompt and return its prompt_id."""
    try:
        resp = client.post(
            f"{comfy_url}/prompt",
            json={"prompt": patched_workflow, "client_id": client_id},
        )
    except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
        raise ComfyConnectionError(
            f"ComfyUI is not running or unreachable at {comfy_url}: {exc}"
        ) from exc

    if resp.status_code >= 400:
        raise RuntimeError(f"ComfyUI /prompt failed (HTTP {resp.status_code}): {resp.text}")

    payload = resp.json()
    if payload.get("error") or payload.get("node_errors"):
        raise RuntimeError(f"ComfyUI rejected workflow: {json.dumps(payload)}")
    prompt_id = payload.get("prompt_id")
    if not prompt_id:
        raise RuntimeError(f"ComfyUI /prompt response missing 'prompt_id': {payload}")
    return str(prompt_id)


def extract_output_image_ref(history_entry: dict[str, Any]) -> dict[str, str]:
    """Find the first generated image record in a ComfyUI /history/{prompt_id} entry."""
    outputs = history_entry.get("outputs") or {}
    fallback_img: dict[str, str] | None = None

    for node_output in outputs.values():
        if not isinstance(node_output, dict):
            continue
        images = node_output.get("images")
        if not isinstance(images, list):
            continue
        for img in images:
            if not isinstance(img, dict) or not img.get("filename"):
                continue
            ref = {
                "filename": str(img["filename"]),
                "subfolder": str(img.get("subfolder") or ""),
                "type": str(img.get("type") or "output"),
            }
            if ref["type"] == "output":
                return ref
            if fallback_img is None:
                fallback_img = ref

    if fallback_img is not None:
        return fallback_img
    raise RuntimeError("ComfyUI workflow completed, but produced no output images in history.")


def poll_comfy_history(
    client: httpx.Client,
    comfy_url: str,
    prompt_id: str,
    *,
    timeout_sec: int = DEFAULT_TIMEOUT_SEC,
    poll_interval: float = 1.0,
) -> dict[str, Any]:
    """Poll GET /history/{prompt_id} until execution finishes or times out."""
    deadline = time.monotonic() + timeout_sec
    while True:
        try:
            resp = client.get(f"{comfy_url}/history/{prompt_id}")
        except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
            raise ComfyConnectionError(
                f"Lost connection to ComfyUI at {comfy_url} while polling {prompt_id}: {exc}"
            ) from exc

        if resp.status_code >= 400:
            raise RuntimeError(
                f"ComfyUI /history/{prompt_id} failed (HTTP {resp.status_code}): {resp.text}"
            )

        data = resp.json()
        entry = data.get(prompt_id)
        if isinstance(entry, dict):
            status = entry.get("status") or {}
            status_str = str(status.get("status_str") or "").lower()
            if status_str == "error":
                raise RuntimeError(f"ComfyUI execution failed for prompt {prompt_id}: {status}")
            if status.get("completed") or entry.get("outputs"):
                return entry

        if time.monotonic() >= deadline:
            raise TimeoutError(
                f"Timed out after {timeout_sec}s waiting for ComfyUI prompt '{prompt_id}'."
            )
        time.sleep(poll_interval)


def download_comfy_image(
    client: httpx.Client,
    comfy_url: str,
    image_ref: dict[str, str],
) -> bytes:
    """Download a generated output image via GET /view."""
    try:
        resp = client.get(
            f"{comfy_url}/view",
            params={
                "filename": image_ref["filename"],
                "subfolder": image_ref.get("subfolder", ""),
                "type": image_ref.get("type", "output"),
            },
        )
    except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
        raise ComfyConnectionError(
            f"ComfyUI unreachable while downloading {image_ref['filename']}: {exc}"
        ) from exc

    if resp.status_code >= 400:
        raise RuntimeError(
            f"ComfyUI /view failed for {image_ref['filename']} (HTTP {resp.status_code}): {resp.text}"
        )
    return resp.content


def atomic_write_bytes(path: Path, data: bytes) -> None:
    """Atomically write raw bytes using a same-directory temp file and os.replace."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_name(f".{path.stem}.tmp{path.suffix}")
    try:
        tmp_path.write_bytes(data)
        os.replace(tmp_path, path)
    finally:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass


def atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    """Atomically write formatted JSON using a same-directory temp file and os.replace."""
    formatted = (json.dumps(payload, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    atomic_write_bytes(path, formatted)


def _to_shot_relative(path: Path, shot_dir: Path) -> str:
    """Return POSIX path relative to shot_dir (falling back to filename if outside)."""
    try:
        return path.resolve().relative_to(shot_dir.resolve()).as_posix()
    except ValueError:
        return path.name


def probe_video_resolution(video_path: Path) -> tuple[int, int]:
    """Return (width, height) of the primary video stream using ffprobe."""
    ffprobe_bin = shutil.which("ffprobe")
    if not ffprobe_bin:
        raise RuntimeError("ffprobe not found in PATH; required to check source video resolution.")

    cmd = [
        ffprobe_bin,
        "-v",
        "error",
        "-select_streams",
        "v:0",
        "-show_entries",
        "stream=width,height",
        "-of",
        "json",
        str(video_path),
    ]
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"ffprobe failed for {video_path}: {(proc.stderr or '').strip()}")

    data = json.loads(proc.stdout or "{}")
    streams = data.get("streams") or []
    if not streams or streams[0].get("width") is None or streams[0].get("height") is None:
        raise RuntimeError(f"ffprobe could not determine video dimensions for {video_path}")

    return int(streams[0]["width"]), int(streams[0]["height"])


def patch_video_upscale_workflow(
    workflow: dict[str, Any],
    *,
    uploaded_video: str,
    shot_id: str,
    model_name: str = ULTRASHARP_MODEL_NAME,
    width: int = TARGET_UPSCALE_WIDTH,
    height: int = TARGET_UPSCALE_HEIGHT,
) -> dict[str, Any]:
    """Deep-copy and patch nodes '1', '21', '23', '6' for the 1080p UltraSharp workflow."""
    patched = copy.deepcopy(workflow)

    required_nodes = {
        "1": "VHS_LoadVideo",
        "21": "UpscaleModelLoader",
        "23": "ImageScale",
        "6": "VHS_VideoCombine",
    }
    for node_id, expected_class in required_nodes.items():
        node = patched.get(node_id)
        if not isinstance(node, dict) or not isinstance(node.get("inputs"), dict):
            raise ValueError(
                f"Upscale workflow missing required node '{node_id}' ({expected_class})."
            )
        actual_class = node.get("class_type")
        if actual_class != expected_class:
            raise ValueError(
                f"Upscale workflow node '{node_id}' expected class_type '{expected_class}', got '{actual_class}'."
            )

    patched["1"]["inputs"]["video"] = uploaded_video
    patched["21"]["inputs"]["model_name"] = model_name
    patched["23"]["inputs"]["upscale_method"] = "lanczos"
    patched["23"]["inputs"]["width"] = int(width)
    patched["23"]["inputs"]["height"] = int(height)
    patched["23"]["inputs"]["crop"] = "disabled"
    patched["6"]["inputs"]["filename_prefix"] = f"birds_eye/{shot_id}_1080p"

    return patched


def extract_output_video_ref(history_entry: dict[str, Any]) -> dict[str, str]:
    """Find the generated video record from VHS_VideoCombine (node '6' or any output node)."""
    outputs = history_entry.get("outputs") or {}
    ordered_nodes: list[Any] = []
    if "6" in outputs:
        ordered_nodes.append(outputs["6"])
    for node_id, node_output in outputs.items():
        if node_id != "6":
            ordered_nodes.append(node_output)

    fallback_ref: dict[str, str] | None = None
    for node_output in ordered_nodes:
        if not isinstance(node_output, dict):
            continue
        for key in ("gifs", "videos", "images"):
            items = node_output.get(key)
            if not isinstance(items, list):
                continue
            for item in items:
                if not isinstance(item, dict) or not item.get("filename"):
                    continue
                ref = {
                    "filename": str(item["filename"]),
                    "subfolder": str(item.get("subfolder") or ""),
                    "type": str(item.get("type") or "output"),
                }
                if ref["type"] == "output":
                    return ref
                if fallback_ref is None:
                    fallback_ref = ref

    if fallback_ref is not None:
        return fallback_ref
    raise RuntimeError("ComfyUI upscale workflow completed, but produced no output video in history.")


def upscale_video_1080p(
    source_video: str | Path,
    *,
    shot_id: str,
    shot_dir: str | Path | None = None,
    workflow_ref: str | Path = DEFAULT_VIDEO_UPSCALE_WORKFLOW,
    force: bool = False,
    comfy_url: str | None = None,
    timeout_sec: int = DEFAULT_TIMEOUT_SEC,
    repo_root: Path = ROOT,
) -> dict[str, Any]:
    """Idempotently upscale a shot video to 1920x1080 via ComfyUI UltraSharp workflow.

    Skips when `{source_stem}_1080p.mp4` already exists or ffprobe reports the source
    is already >= 1920x1080 (unless `force=True`). All returned paths are relative to
    the shot directory.
    """
    src_in = Path(source_video)
    if shot_dir is not None:
        resolved_shot_dir = resolve_repo_path(shot_dir, repo_root=repo_root)
        source_path = src_in if src_in.is_absolute() else (resolved_shot_dir / src_in).resolve()
    else:
        source_path = resolve_repo_path(src_in, repo_root=repo_root)
        resolved_shot_dir = (
            source_path.parent.parent
            if source_path.parent.name == "video"
            else source_path.parent
        )

    output_path = source_path.with_name(f"{source_path.stem}_1080p.mp4")

    # 1. Idempotency check: skip if target _1080p.mp4 already exists
    if not force and output_path.exists() and output_path.is_file():
        return {
            "status": "skipped",
            "reason": "already_exists",
            "path": _to_shot_relative(output_path, resolved_shot_dir),
        }

    if not source_path.exists() or not source_path.is_file():
        raise FileNotFoundError(f"Source video not found: {source_path}")

    # 2. Idempotency check: skip if source video is already >= 1920x1080
    if not force:
        src_width, src_height = probe_video_resolution(source_path)
        if src_width >= TARGET_UPSCALE_WIDTH and src_height >= TARGET_UPSCALE_HEIGHT:
            return {
                "status": "skipped",
                "reason": f"already_1080p_or_higher ({src_width}x{src_height})",
                "path": _to_shot_relative(source_path, resolved_shot_dir),
            }

    workflow_path = resolve_workflow_path(workflow_ref, repo_root=repo_root)
    workflow = load_workflow_api_json(workflow_path)
    base_url = get_comfyui_url(comfy_url)
    client_id = f"hastinapur-upscale-{uuid.uuid4().hex[:12]}"

    with httpx.Client(
        timeout=httpx.Timeout(60.0, connect=10.0),
        headers=_build_comfy_headers(),
    ) as client:
        uploaded_name = upload_image_to_comfy(client, base_url, source_path)
        patched_workflow = patch_video_upscale_workflow(
            workflow,
            uploaded_video=uploaded_name,
            shot_id=shot_id,
        )
        prompt_id = submit_prompt_to_comfy(client, base_url, patched_workflow, client_id)
        history_entry = poll_comfy_history(
            client,
            base_url,
            prompt_id,
            timeout_sec=timeout_sec,
        )
        video_ref = extract_output_video_ref(history_entry)
        video_bytes = download_comfy_image(client, base_url, video_ref)

    atomic_write_bytes(output_path, video_bytes)

    rel_source = _to_shot_relative(source_path, resolved_shot_dir)
    rel_output = _to_shot_relative(output_path, resolved_shot_dir)
    sidecar_path = output_path.with_suffix(".json")
    atomic_write_json(
        sidecar_path,
        {
            "worker": "comfyui",
            "operation": "video_upscale_1080p",
            "shot_id": shot_id,
            "workflow": to_repo_relative(workflow_path, repo_root=repo_root),
            "source": rel_source,
            "output": rel_output,
            "model_name": ULTRASHARP_MODEL_NAME,
            "target_resolution": f"{TARGET_UPSCALE_WIDTH}x{TARGET_UPSCALE_HEIGHT}",
            "prompt_id": prompt_id,
            "comfy_output": video_ref,
            "generated_at": datetime.now(timezone.utc).isoformat(),
        },
    )

    return {
        "status": "completed",
        "path": rel_output,
        "prompt_id": prompt_id,
    }


ensure_upscaled_1080p = upscale_video_1080p

_RESOLUTION_PROBE_CACHE: dict[tuple[str, int, int], tuple[int, int]] = {}


def _meta_indicates_1080p_or_higher(meta: dict[str, Any] | None) -> bool:
    if not isinstance(meta, dict):
        return False
    res = str(meta.get("resolution") or "").strip().lower()
    if res in ("1080p", "4k", "2160p"):
        return True
    m = re.fullmatch(r"(\d{3,4})x(\d{3,4})", res)
    if m:
        return int(m.group(1)) >= TARGET_UPSCALE_WIDTH and int(m.group(2)) >= TARGET_UPSCALE_HEIGHT
    return False


def check_video_is_upscaled(
    video_path: Path,
    *,
    shot_dir: Path,
    meta: dict[str, Any] | None = None,
) -> tuple[bool, str | None]:
    """Return (is_upscaled, shot_relative_output_path) for a shot or take video.

    True if `{stem}_1080p.mp4` already exists OR source video resolution is >= 1920x1080.
    """
    upscaled_candidate = video_path.with_name(f"{video_path.stem}_1080p.mp4")
    if upscaled_candidate.exists() and upscaled_candidate.is_file():
        return True, _to_shot_relative(upscaled_candidate, shot_dir)

    if video_path.exists() and video_path.is_file():
        try:
            st = video_path.stat()
            cache_key = (str(video_path.resolve()), st.st_mtime_ns, st.st_size)
            dims = _RESOLUTION_PROBE_CACHE.get(cache_key)
            if dims is None:
                dims = probe_video_resolution(video_path)
                _RESOLUTION_PROBE_CACHE[cache_key] = dims
            if dims[0] >= TARGET_UPSCALE_WIDTH and dims[1] >= TARGET_UPSCALE_HEIGHT:
                return True, _to_shot_relative(video_path, shot_dir)
            return False, None
        except Exception:
            # Fallback to sidecar metadata if ffprobe fails (e.g. non-video placeholder in tests)
            if _meta_indicates_1080p_or_higher(meta):
                return True, _to_shot_relative(video_path, shot_dir)
            return False, None

    return False, None


def run_comfy_workflow(
    *,
    workflow_ref: str | Path,
    input_ref: str | Path,
    output_ref: str | Path | None = None,
    shot_id: str | None = None,
    seed: int = DEFAULT_SEED,
    dry_run: bool = False,
    force: bool = False,
    comfy_url: str | None = None,
    timeout_sec: int = DEFAULT_TIMEOUT_SEC,
    repo_root: Path = ROOT,
    outputs_dir: Path | None = None,
) -> dict[str, Any]:
    """Validate, patch, and execute (or dry-run) a headless ComfyUI API workflow."""
    base_url = get_comfyui_url(comfy_url)
    effective_outputs_dir = (
        outputs_dir
        if outputs_dir is not None
        else (OUTPUTS_DIR if repo_root.resolve() == ROOT.resolve() else repo_root / "outputs")
    )

    workflow_path = resolve_workflow_path(workflow_ref, repo_root=repo_root)
    workflow = load_workflow_api_json(workflow_path)

    input_path = resolve_repo_path(input_ref, repo_root=repo_root)
    if not input_path.exists() or not input_path.is_file():
        raise FileNotFoundError(f"Input image not found: {input_path}")

    output_path = resolve_output_path(
        output_arg=output_ref,
        shot_id=shot_id,
        workflow_path=workflow_path,
        input_path=input_path,
        outputs_dir=effective_outputs_dir,
        repo_root=repo_root,
    )
    sidecar_path = output_path.with_suffix(".json")

    if not dry_run and not force and output_ref is not None and output_path.exists() and output_path.is_file():
        print(f"[SKIP] Output already exists (pass --force to rerun) -> {output_path}")
        print(f"[OUT ] output={output_path}")
        print(f"[META] sidecar={sidecar_path}")
        return {
            "status": "skipped",
            "reason": "already_exists",
            "worker": "comfyui",
            "output": str(output_path),
            "output_path": str(output_path),
            "sidecar_path": str(sidecar_path),
            "shot_id": shot_id,
        }

    wf_sha = compute_file_sha256(workflow_path)
    in_sha = compute_file_sha256(input_path)
    input_hash = compute_input_hash(workflow_sha256=wf_sha, input_sha256=in_sha, seed=seed)

    preview_patched, patch_report = patch_workflow(
        workflow,
        image_name=input_path.name,
        seed=seed,
    )

    if dry_run:
        print(f"=== ComfyUI Worker [DRY-RUN] | url={base_url} ===")
        print(f"  workflow          : {to_repo_relative(workflow_path, repo_root=repo_root)} (nodes={len(preview_patched)})")
        print(f"  input             : {to_repo_relative(input_path, repo_root=repo_root)} (sha256={in_sha[:12]})")
        print(f"  output            : {output_path}")
        print(f"  sidecar           : {sidecar_path}")
        print(f"  seed              : {seed}")
        print(f"  input_hash        : {input_hash}")
        print(f"  patched LoadImage : {patch_report['load_image_nodes']}")
        print(f"  patched KSampler  : {patch_report['sampler_nodes']}")
        print(f"[OUT ] output={output_path}")
        print(f"[META] sidecar={sidecar_path}")
        return {
            "status": "dry_run",
            "worker": "comfyui",
            "comfyui_url": base_url,
            "workflow": to_repo_relative(workflow_path, repo_root=repo_root),
            "input": to_repo_relative(input_path, repo_root=repo_root),
            "output": str(output_path),
            "sidecar_path": str(sidecar_path),
            "shot_id": shot_id,
            "seed": int(seed),
            "input_hash": input_hash,
            "patched_nodes": patch_report,
            "patched_workflow": preview_patched,
        }

    print(f"=== ComfyUI Worker [LIVE] | url={base_url} ===")
    print(f"  workflow : {to_repo_relative(workflow_path, repo_root=repo_root)}")
    print(f"  input    : {to_repo_relative(input_path, repo_root=repo_root)} (seed={seed}, hash={input_hash})")

    client_id = f"hastinapur-{uuid.uuid4().hex[:12]}"
    with httpx.Client(timeout=httpx.Timeout(30.0, connect=5.0)) as client:
        uploaded_name = upload_image_to_comfy(client, base_url, input_path)
        print(f"[UP  ] Uploaded input image as '{uploaded_name}'")

        patched_workflow, patch_report = patch_workflow(
            workflow,
            image_name=uploaded_name,
            seed=seed,
        )
        prompt_id = submit_prompt_to_comfy(client, base_url, patched_workflow, client_id)
        print(f"[RUN ] Submitted prompt_id={prompt_id} (LoadImage={patch_report['load_image_nodes']}, KSampler={patch_report['sampler_nodes']})")

        history_entry = poll_comfy_history(
            client,
            base_url,
            prompt_id,
            timeout_sec=timeout_sec,
        )
        image_ref = extract_output_image_ref(history_entry)
        image_bytes = download_comfy_image(client, base_url, image_ref)

    atomic_write_bytes(output_path, image_bytes)

    sidecar: dict[str, Any] = {
        "worker": "comfyui",
        "workflow": to_repo_relative(workflow_path, repo_root=repo_root),
        "input": to_repo_relative(input_path, repo_root=repo_root),
        "output": to_repo_relative(output_path, repo_root=repo_root),
        "shot_id": shot_id,
        "seed": int(seed),
        "prompt_id": prompt_id,
        "input_hash": input_hash,
        "comfyui_url": base_url,
        "patched_nodes": patch_report,
        "comfy_output": image_ref,
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }
    atomic_write_json(sidecar_path, sidecar)

    print(f"[DONE] Saved output -> {output_path}")
    print(f"[OUT ] output={output_path}")
    print(f"[META] sidecar={sidecar_path}")
    return {
        **sidecar,
        "status": "done",
        "output_path": str(output_path),
        "sidecar_path": str(sidecar_path),
    }


def main(argv: list[str] | None = None) -> int:
    if load_dotenv is not None:
        env_path = ROOT / ".env"
        if env_path.exists():
            load_dotenv(env_path)

    parser = argparse.ArgumentParser(
        description="Headless ComfyUI API worker for deterministic local image and 1080p video workflows."
    )
    parser.add_argument(
        "--workflow",
        help="Path to exported ComfyUI API JSON (required unless --upres-1080p is set)",
    )
    parser.add_argument(
        "--input",
        help="Source media path (relative to repo root or absolute; optional with --upres-1080p --shot)",
    )
    parser.add_argument(
        "--output",
        help="Destination image path (optional; auto-versioned under outputs/<shot_id>/prep/ if --shot is set)",
    )
    parser.add_argument(
        "--shot",
        help="Optional shot_id (auto-versioned under outputs/<shot_id>/prep/, or target shot for --upres-1080p)",
    )
    parser.add_argument(
        "--upres-1080p",
        action="store_true",
        default=False,
        help="Run the idempotent 1080p UltraSharp video upscaler via ensure_upscaled_1080p",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        default=False,
        help="Bypass idempotency/skip checks and rerun even if outputs already exist",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=DEFAULT_SEED,
        help=f"Locked deterministic seed injected into KSampler nodes (default: {DEFAULT_SEED})",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate workflow JSON and input image and print patched payload summary without calling ComfyUI",
    )
    parser.add_argument(
        "--url",
        help=f"Optional ComfyUI server URL override (default: $COMFYUI_URL or {DEFAULT_COMFYUI_URL})",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=DEFAULT_TIMEOUT_SEC,
        help=f"Seconds to wait for ComfyUI execution to finish (default: {DEFAULT_TIMEOUT_SEC})",
    )
    args = parser.parse_args(argv)

    try:
        if args.upres_1080p:
            if not args.shot:
                parser.error("--upres-1080p requires --shot <shot_id>")
            shot_dir = OUTPUTS_DIR / args.shot
            source_video = (
                args.input
                if args.input
                else f"video/{args.shot}_omni.mp4"
            )
            result = ensure_upscaled_1080p(
                source_video,
                shot_id=args.shot,
                shot_dir=shot_dir,
                workflow_ref=args.workflow or DEFAULT_VIDEO_UPSCALE_WORKFLOW,
                force=args.force,
                comfy_url=args.url,
                timeout_sec=args.timeout,
            )
            print(json.dumps(result, ensure_ascii=False))
        else:
            if not args.workflow or not args.input:
                parser.error("--workflow and --input are required unless --upres-1080p is set")
            run_comfy_workflow(
                workflow_ref=args.workflow,
                input_ref=args.input,
                output_ref=args.output,
                shot_id=args.shot,
                seed=args.seed,
                dry_run=args.dry_run,
                force=args.force,
                comfy_url=args.url,
                timeout_sec=args.timeout,
            )
    except ComfyConnectionError as exc:
        print(f"[UNREACHABLE] {exc}", file=sys.stderr)
        return EXIT_UNREACHABLE
    except (FileNotFoundError, ValueError) as exc:
        print(f"[ERR ] {exc}", file=sys.stderr)
        return EXIT_INVALID_INPUT
    except Exception as exc:
        print(f"[ERR ] {exc}", file=sys.stderr)
        return EXIT_ERROR

    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
