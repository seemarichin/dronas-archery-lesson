"""Thin FastAPI backend for the local animation pipeline."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import os
import re
import shutil
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any, Literal

from fastapi import Body, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pipeline.comfy_worker import (
    ComfyConnectionError,
    check_video_is_upscaled,
    ensure_upscaled_1080p,
)
from pipeline.frame_upres import (
    extract_and_clean_frame,
    save_cleaned_keyframe,
)
from pipeline.validate import validate_manifest

MANIFEST_PATH = ROOT / "pipeline" / "manifest.json"
PROMPT_BUILDER_PATH = ROOT / "pipeline" / "prompt_builder.py"
OMNI_WORKER_PATH = ROOT / "pipeline" / "omni_worker.py"
ASSEMBLE_PATH = ROOT / "pipeline" / "assemble.py"
COMFY_WORKER_PATH = ROOT / "pipeline" / "comfy_worker.py"
REFS_DIR = ROOT / "refs"
OUTPUTS_DIR = ROOT / "outputs"

# Ensure static media roots exist so StaticFiles mounts never fail startup
REFS_DIR.mkdir(parents=True, exist_ok=True)
OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)

_manifest_lock = threading.Lock()

app = FastAPI(title="Animation Pipeline API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/media/refs", StaticFiles(directory=str(REFS_DIR), check_dir=False), name="media_refs")
app.mount("/media/outputs", StaticFiles(directory=str(OUTPUTS_DIR), check_dir=False), name="media_outputs")


class VideoPatch(BaseModel):
    model_config = ConfigDict(extra="ignore")
    prompt: str | None = None


class AudioPatch(BaseModel):
    model_config = ConfigDict(extra="ignore")
    voice_direction: str | None = None


class ShotUpdate(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)
    video: VideoPatch | None = None
    audio: AudioPatch | None = None
    notes: str | None = None
    # Convenience aliases in case a client sends dotted/flat keys
    video_prompt: str | None = Field(default=None, alias="video.prompt")
    audio_voice_direction: str | None = Field(default=None, alias="audio.voice_direction")


class ShotRunRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")
    dry_run: bool = True
    force: bool = False


class UpresShotRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")
    take: str | None = None
    force: bool = False


class CleanFrameRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")
    take_path: str
    timestamp_sec: float | None = None
    frame_index: int | None = None
    prompt: str | None = None


class SaveKeyframeRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")
    temp_path: str
    slot: Literal["first_frame", "last_frame"]
    update_manifest: bool = True


class AssembleRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")
    mode: Literal["master", "review"] = "master"
    resolution: str = "1280x720"
    strict: bool = False


class ComfyToolRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")
    workflow: str
    input_path: str
    seed: int = 42
    shot_id: str | None = None
    dry_run: bool = False
    force: bool = False


def read_raw_manifest() -> dict[str, Any] | list[dict[str, Any]]:
    if not MANIFEST_PATH.exists():
        raise HTTPException(status_code=404, detail=f"Manifest not found at {MANIFEST_PATH}")
    try:
        data = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=500, detail=f"Failed to parse manifest.json: {exc}") from exc

    if isinstance(data, list):
        return data
    if isinstance(data, dict) and isinstance(data.get("shots"), list):
        return data
    raise HTTPException(
        status_code=500,
        detail="Unsupported manifest.json format: expected a top-level list or an object with a 'shots' list.",
    )


def extract_shots(raw_manifest: dict[str, Any] | list[dict[str, Any]]) -> list[dict[str, Any]]:
    if isinstance(raw_manifest, list):
        return raw_manifest
    return raw_manifest["shots"]


def find_shot(shots: list[dict[str, Any]], shot_id: str) -> dict[str, Any]:
    for shot in shots:
        if isinstance(shot, dict) and shot.get("shot_id") == shot_id:
            return shot
    raise HTTPException(status_code=404, detail=f"Shot '{shot_id}' not found")


def write_raw_manifest(raw_manifest: dict[str, Any] | list[dict[str, Any]]) -> None:
    MANIFEST_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = MANIFEST_PATH.with_name(f".{MANIFEST_PATH.name}.tmp")
    formatted = json.dumps(raw_manifest, indent=2, ensure_ascii=False) + "\n"
    try:
        tmp_path.write_text(formatted, encoding="utf-8")
        os.replace(tmp_path, MANIFEST_PATH)
    finally:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass


@app.get("/api/manifest")
def get_manifest() -> dict[str, Any] | list[dict[str, Any]]:
    """Return parsed pipeline/manifest.json (supporting both top-level list and {"shots": [...]})."""
    return read_raw_manifest()


@app.get("/api/shots/{shot_id}")
def get_shot(shot_id: str) -> dict[str, Any]:
    """Return a single shot object by shot_id or 404."""
    raw_manifest = read_raw_manifest()
    return find_shot(extract_shots(raw_manifest), shot_id)


@app.put("/api/shots/{shot_id}")
def update_shot(shot_id: str, payload: ShotUpdate) -> dict[str, Any]:
    """Update a shot's editable fields (video.prompt, audio.voice_direction, notes) and save manifest.json."""
    with _manifest_lock:
        raw_manifest = read_raw_manifest()
        shot = find_shot(extract_shots(raw_manifest), shot_id)

        new_video_prompt = (
            payload.video.prompt
            if payload.video is not None and payload.video.prompt is not None
            else payload.video_prompt
        )
        if new_video_prompt is not None:
            video_obj = shot.get("video")
            if not isinstance(video_obj, dict):
                video_obj = {}
                shot["video"] = video_obj
            video_obj["prompt"] = new_video_prompt

        new_voice_direction = (
            payload.audio.voice_direction
            if payload.audio is not None and payload.audio.voice_direction is not None
            else payload.audio_voice_direction
        )
        if new_voice_direction is not None:
            audio_obj = shot.get("audio")
            if not isinstance(audio_obj, dict):
                audio_obj = {}
                shot["audio"] = audio_obj
            voices_map = raw_manifest.get("voices") if isinstance(raw_manifest, dict) else None
            speaker_key = str(shot.get("speaker") or "").strip().lower()
            has_predefined_voice = bool(
                isinstance(voices_map, dict)
                and speaker_key
                and any(
                    str(k).strip().lower() in (speaker_key, speaker_key.split("(", 1)[0].strip())
                    for k in voices_map.keys()
                )
            )
            if not new_voice_direction.strip() and has_predefined_voice:
                audio_obj.pop("voice_direction", None)
            else:
                audio_obj["voice_direction"] = new_voice_direction

        if payload.notes is not None:
            shot["notes"] = payload.notes

        write_raw_manifest(raw_manifest)
        return shot


def _read_json_safe(path: Path) -> dict[str, Any] | None:
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except (OSError, json.JSONDecodeError):
        return None


def _atomic_copy_file(src: Path, dst: Path) -> None:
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


def _atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    """Write JSON payload to path atomically via a same-directory temp file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_name(f".{path.name}.tmp")
    formatted = json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
    try:
        tmp_path.write_text(formatted, encoding="utf-8")
        os.replace(tmp_path, path)
    finally:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass


def _build_take_record(
    *,
    shot_id: str,
    take_label: str,
    mp4_file: Path,
    meta: dict[str, Any],
    active_take: str | None,
    latest_meta: dict[str, Any] | None,
) -> dict[str, Any]:
    is_active = bool(active_take and take_label.lower() == active_take.lower())
    generated_at = meta.get("generated_at")
    created_at = meta.get("created_at") or generated_at
    if not created_at and mp4_file.exists():
        created_at = datetime.fromtimestamp(mp4_file.stat().st_mtime, tz=timezone.utc).isoformat()
    approved = bool(is_active and latest_meta and latest_meta.get("approved"))
    approved_at = (latest_meta.get("approved_at") if is_active and latest_meta else None)
    shot_dir = OUTPUTS_DIR / shot_id
    is_upscaled, upscaled_path = check_video_is_upscaled(
        mp4_file,
        shot_dir=shot_dir,
        meta=meta,
    )
    return {
        "take": take_label,
        "video_url": f"/media/outputs/{shot_id}/video/takes/{mp4_file.name}",
        "created_at": created_at,
        "generated_at": generated_at,
        "duration_sec": meta.get("duration_sec"),
        "resolution": meta.get("resolution"),
        "estimated_cost_usd": meta.get("estimated_cost_usd"),
        "input_hash": meta.get("input_hash"),
        "prompt": meta.get("prompt"),
        "is_active": is_active,
        "approved": approved,
        "approved_at": approved_at,
        "is_upscaled": is_upscaled,
        "upscaled_path": upscaled_path,
    }


@app.get("/api/shots/{shot_id}/takes")
def get_shot_takes(shot_id: str) -> dict[str, Any]:
    """Return latest rendered video and versioned take previews for a shot."""
    if not shot_id or shot_id.startswith("-") or "/" in shot_id or "\\" in shot_id or ".." in shot_id:
        raise HTTPException(status_code=400, detail="Invalid shot_id")

    raw_manifest = read_raw_manifest()
    find_shot(extract_shots(raw_manifest), shot_id)

    video_dir = OUTPUTS_DIR / shot_id / "video"
    latest_video = video_dir / f"{shot_id}_omni.mp4"
    latest_meta = _read_json_safe(video_dir / f"{shot_id}_omni.json")
    active_take_raw = latest_meta.get("take") if latest_meta else None
    active_take = str(active_take_raw).strip() if active_take_raw else None

    takes: list[dict[str, Any]] = []
    takes_dir = video_dir / "takes"
    pattern = re.compile(rf"^{re.escape(shot_id)}_omni_v(\d+)\.mp4$", re.IGNORECASE)
    if takes_dir.exists():
        matched: list[tuple[int, Path]] = []
        for mp4_file in takes_dir.glob("*.mp4"):
            m = pattern.match(mp4_file.name)
            if m:
                matched.append((int(m.group(1)), mp4_file))
        for version_num, mp4_file in sorted(matched, key=lambda item: item[0], reverse=True):
            default_label = f"v{version_num:03d}"
            meta = _read_json_safe(takes_dir / f"{shot_id}_omni_{default_label}.json") or {}
            take_label = str(meta.get("take") or default_label).strip()
            takes.append(
                _build_take_record(
                    shot_id=shot_id,
                    take_label=take_label,
                    mp4_file=mp4_file,
                    meta=meta,
                    active_take=active_take,
                    latest_meta=latest_meta,
                )
            )

    shot_is_upscaled, shot_upscaled_path = check_video_is_upscaled(
        latest_video,
        shot_dir=OUTPUTS_DIR / shot_id,
        meta=latest_meta,
    )

    return {
        "shot_id": shot_id,
        "active_take": active_take,
        "is_upscaled": shot_is_upscaled,
        "upscaled_path": shot_upscaled_path,
        "latest_video_url": (
            f"/media/outputs/{shot_id}/video/{latest_video.name}"
            if latest_video.exists()
            else None
        ),
        "latest_meta": latest_meta,
        "takes": takes,
    }


@app.post("/api/shots/{shot_id}/upres")
def upres_shot_video(
    shot_id: str,
    payload: UpresShotRequest | None = Body(default=None),
) -> dict[str, Any]:
    """Idempotently upscale a shot (or specific take) video to 1080p via ComfyUI UltraSharp."""
    if not shot_id or shot_id.startswith("-") or "/" in shot_id or "\\" in shot_id or ".." in shot_id:
        raise HTTPException(status_code=400, detail="Invalid shot_id")

    raw_manifest = read_raw_manifest()
    find_shot(extract_shots(raw_manifest), shot_id)

    req = payload or UpresShotRequest()
    shot_dir = OUTPUTS_DIR / shot_id
    video_dir = shot_dir / "video"

    take_label: str | None = None
    if req.take is not None and req.take.strip():
        raw_take = req.take.strip()
        if not re.fullmatch(r"v\d+", raw_take, re.IGNORECASE):
            raise HTTPException(
                status_code=400,
                detail=f"Invalid take label '{raw_take}' (expected e.g. 'v001')",
            )
        take_label = raw_take.lower()
        source_mp4 = video_dir / "takes" / f"{shot_id}_omni_{take_label}.mp4"
    else:
        source_mp4 = video_dir / f"{shot_id}_omni.mp4"

    if not source_mp4.exists():
        raise HTTPException(
            status_code=404,
            detail=f"Source video not found: {source_mp4.name}",
        )

    try:
        result = ensure_upscaled_1080p(
            source_mp4,
            shot_id=shot_id,
            shot_dir=shot_dir,
            force=req.force,
        )
    except ComfyConnectionError as exc:
        raise HTTPException(
            status_code=503,
            detail={
                "message": str(exc),
                "shot_id": shot_id,
                "take": take_label,
            },
        ) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Failed upscaling {shot_id}: {exc}",
        ) from exc

    return {
        "shot_id": shot_id,
        "take": take_label,
        **result,
    }


def _resolve_under_outputs(raw_path: str) -> Path:
    """Resolve a /media/outputs/... or outputs/... path and enforce it resides under OUTPUTS_DIR."""
    cleaned = raw_path.strip()
    if not cleaned:
        raise HTTPException(status_code=400, detail="Path must not be empty")
    if cleaned.startswith("/media/outputs/"):
        candidate = (OUTPUTS_DIR / cleaned[len("/media/outputs/"):].lstrip("/")).resolve()
    elif cleaned.startswith("media/outputs/"):
        candidate = (OUTPUTS_DIR / cleaned[len("media/outputs/"):].lstrip("/")).resolve()
    elif cleaned.startswith("outputs/"):
        candidate = (OUTPUTS_DIR / cleaned[len("outputs/"):].lstrip("/")).resolve()
    else:
        p = Path(cleaned)
        candidate = p.resolve() if p.is_absolute() else (ROOT / p).resolve()

    outputs_root = OUTPUTS_DIR.resolve()
    try:
        candidate.relative_to(outputs_root)
    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail="Path must reside within the outputs/ directory",
        ) from exc
    return candidate


@app.post("/api/shots/{shot_id}/clean-frame")
def clean_shot_frame(shot_id: str, payload: CleanFrameRequest) -> dict[str, Any]:
    """Extract a frame at timestamp_sec from a take video and clean+upscale it via Nano Banana Pro."""
    if not shot_id or shot_id.startswith("-") or "/" in shot_id or "\\" in shot_id or ".." in shot_id:
        raise HTTPException(status_code=400, detail="Invalid shot_id")

    raw_manifest = read_raw_manifest()
    shot = find_shot(extract_shots(raw_manifest), shot_id)

    resolved_take = _resolve_under_outputs(payload.take_path)
    if not resolved_take.exists() or not resolved_take.is_file():
        raise HTTPException(status_code=404, detail=f"Take video not found: {resolved_take.name}")

    video_cfg = shot.get("video") if isinstance(shot.get("video"), dict) else {}
    aspect_ratio = str(video_cfg.get("aspect_ratio") or "16:9").strip()

    try:
        result = extract_and_clean_frame(
            take_path=resolved_take,
            shot_id=shot_id,
            timestamp_sec=payload.timestamp_sec,
            frame_index=payload.frame_index,
            prompt=payload.prompt,
            aspect_ratio=aspect_ratio,
            outputs_dir=OUTPUTS_DIR,
            repo_root=ROOT,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Failed cleaning frame for {shot_id}: {exc}",
        ) from exc

    return {
        "shot_id": shot_id,
        "preview_url": result["preview_url"],
        "temp_path": result["temp_path"],
        "prompt": result["prompt"],
        "model": result["model"],
        "timestamp_sec": result["timestamp_sec"],
        "frame_index": result["frame_index"],
        "dimensions": result["dimensions"],
    }


@app.post("/api/shots/{shot_id}/save-keyframe")
def save_shot_keyframe(shot_id: str, payload: SaveKeyframeRequest) -> dict[str, Any]:
    """Save a cleaned preview PNG to refs/shots/<shot_id>_<start|end>.png and update manifest."""
    if not shot_id or shot_id.startswith("-") or "/" in shot_id or "\\" in shot_id or ".." in shot_id:
        raise HTTPException(status_code=400, detail="Invalid shot_id")

    resolved_temp = _resolve_under_outputs(payload.temp_path)
    if not resolved_temp.exists() or not resolved_temp.is_file():
        raise HTTPException(status_code=404, detail=f"Cleaned preview file not found: {resolved_temp.name}")

    with _manifest_lock:
        raw_manifest = read_raw_manifest()
        find_shot(extract_shots(raw_manifest), shot_id)

        try:
            saved = save_cleaned_keyframe(
                shot_id=shot_id,
                temp_path=resolved_temp,
                slot=payload.slot,
                update_manifest=payload.update_manifest,
                manifest_path=MANIFEST_PATH,
                refs_shots_dir=REFS_DIR / "shots",
                repo_root=ROOT,
            )
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:
            raise HTTPException(
                status_code=500,
                detail=f"Failed saving keyframe for {shot_id}: {exc}",
            ) from exc

        updated_shot = find_shot(extract_shots(read_raw_manifest()), shot_id)

    return {
        **saved,
        "shot": updated_shot,
    }


@app.post("/api/shots/{shot_id}/takes/{take}/approve")
def approve_shot_take(shot_id: str, take: str) -> dict[str, Any]:
    """Atomically promote a versioned take (.mp4 + .json) to the canonical shot output."""
    if not shot_id or shot_id.startswith("-") or "/" in shot_id or "\\" in shot_id or ".." in shot_id:
        raise HTTPException(status_code=400, detail="Invalid shot_id")
    if not re.fullmatch(r"v\d+", take, re.IGNORECASE):
        raise HTTPException(status_code=400, detail=f"Invalid take label '{take}' (expected e.g. 'v001')")

    raw_manifest = read_raw_manifest()
    find_shot(extract_shots(raw_manifest), shot_id)

    take_label = take.lower()
    video_dir = OUTPUTS_DIR / shot_id / "video"
    takes_dir = video_dir / "takes"
    take_mp4 = takes_dir / f"{shot_id}_omni_{take_label}.mp4"
    take_json = takes_dir / f"{shot_id}_omni_{take_label}.json"

    if not take_mp4.exists():
        raise HTTPException(status_code=404, detail=f"Take video not found: {take_mp4.name}")
    if not take_json.exists():
        raise HTTPException(status_code=404, detail=f"Take sidecar JSON not found: {take_json.name}")

    try:
        sidecar_data = json.loads(take_json.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=500, detail=f"Failed reading take sidecar JSON: {exc}") from exc
    if not isinstance(sidecar_data, dict):
        raise HTTPException(status_code=500, detail="Take sidecar JSON must be an object")

    canonical_mp4 = video_dir / f"{shot_id}_omni.mp4"
    canonical_json = video_dir / f"{shot_id}_omni.json"

    approved_at = datetime.now(timezone.utc).isoformat()
    canonical_meta = {
        **sidecar_data,
        "take": str(sidecar_data.get("take") or take_label),
        "video_path": str(canonical_mp4),
        "approved": True,
        "approved_at": approved_at,
    }

    _atomic_copy_file(take_mp4, canonical_mp4)
    _atomic_write_json(canonical_json, canonical_meta)

    record = _build_take_record(
        shot_id=shot_id,
        take_label=canonical_meta["take"],
        mp4_file=take_mp4,
        meta=sidecar_data,
        active_take=canonical_meta["take"],
        latest_meta=canonical_meta,
    )
    return {
        **record,
        "shot_id": shot_id,
        "canonical_video_url": f"/media/outputs/{shot_id}/video/{canonical_mp4.name}",
    }


@app.post("/api/shots/{shot_id}/dry-run")
def dry_run_shot(
    shot_id: str,
    payload: ShotRunRequest | None = Body(default=None),
    dry_run: bool | None = None,
) -> dict[str, Any]:
    """Run prompt_builder.py then omni_worker.py for a single shot in dry-run (default) or live mode."""
    if not shot_id or shot_id.startswith("-"):
        raise HTTPException(status_code=400, detail="Invalid shot_id")

    raw_manifest = read_raw_manifest()
    shot = find_shot(extract_shots(raw_manifest), shot_id)

    validation = validate_manifest(MANIFEST_PATH)
    if not validation["valid"]:
        raise HTTPException(
            status_code=400,
            detail={
                "message": "Manifest validation failed",
                "errors": validation["errors"],
                "warnings": validation["warnings"],
            },
        )

    if not PROMPT_BUILDER_PATH.exists():
        raise HTTPException(status_code=500, detail=f"prompt_builder.py not found at {PROMPT_BUILDER_PATH}")
    if not OMNI_WORKER_PATH.exists():
        raise HTTPException(status_code=500, detail=f"omni_worker.py not found at {OMNI_WORKER_PATH}")

    if dry_run is not None:
        effective_dry_run = dry_run
    elif payload is not None:
        effective_dry_run = payload.dry_run
    else:
        effective_dry_run = True

    mode_str = "dry_run" if effective_dry_run else "live"
    effective_force = bool(payload.force) if payload is not None else False

    def _decode_partial(value: str | bytes | None) -> str:
        if value is None:
            return ""
        if isinstance(value, bytes):
            return value.decode("utf-8", errors="replace")
        return value

    prompt_cmd = [sys.executable, "-u", str(PROMPT_BUILDER_PATH), "--shot", shot_id]
    if effective_force:
        prompt_cmd.append("--force")

    prompt_timeout_sec = 120
    try:
        prompt_proc = subprocess.run(
            prompt_cmd,
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            timeout=prompt_timeout_sec,
        )
    except subprocess.TimeoutExpired as exc:
        partial_out = _decode_partial(exc.stdout)
        partial_err = _decode_partial(exc.stderr)
        timeout_msg = f"prompt_builder.py timed out after {prompt_timeout_sec}s for {shot_id}."
        full_err = f"{partial_err.rstrip()}\n{timeout_msg}".strip() if partial_err.strip() else timeout_msg
        return {
            "shot_id": shot_id,
            "mode": mode_str,
            "step": "prompt_builder",
            "returncode": 124,
            "stdout": partial_out,
            "stderr": full_err + "\n",
            "prompt_builder": {
                "returncode": 124,
                "stdout": partial_out,
                "stderr": full_err,
            },
        }

    if prompt_proc.returncode != 0:
        return {
            "shot_id": shot_id,
            "mode": mode_str,
            "step": "prompt_builder",
            "returncode": prompt_proc.returncode,
            "stdout": prompt_proc.stdout,
            "stderr": prompt_proc.stderr,
            "prompt_builder": {
                "returncode": prompt_proc.returncode,
                "stdout": prompt_proc.stdout,
                "stderr": prompt_proc.stderr,
            },
        }

    video_cfg = shot.get("video") if isinstance(shot.get("video"), dict) else {}
    shot_res = str(video_cfg.get("resolution") or "720p").strip().lower()
    shot_http_timeout = int(video_cfg.get("timeout_sec") or (900 if shot_res == "4k" else 240))
    omni_subprocess_timeout = 60 if effective_dry_run else (shot_http_timeout + 90)

    omni_flag = "--dry-run" if effective_dry_run else "--live"
    omni_cmd = [sys.executable, "-u", str(OMNI_WORKER_PATH), "--shot", shot_id, omni_flag]
    if not effective_dry_run:
        omni_cmd.extend(["--timeout", str(shot_http_timeout)])
    if effective_force:
        omni_cmd.append("--force")

    try:
        omni_proc = subprocess.run(
            omni_cmd,
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            timeout=omni_subprocess_timeout,
        )
        omni_returncode = omni_proc.returncode
        omni_stdout = omni_proc.stdout
        omni_stderr = omni_proc.stderr
    except subprocess.TimeoutExpired as exc:
        omni_returncode = 124
        omni_stdout = _decode_partial(exc.stdout)
        partial_err = _decode_partial(exc.stderr)
        timeout_msg = (
            f"omni_worker.py ({mode_str}) timed out after {omni_subprocess_timeout}s for {shot_id}. "
            "Check the last logged [UPLOAD]/[API]/[DOWN] stage above to see where it stalled."
        )
        omni_stderr = f"{partial_err.rstrip()}\n{timeout_msg}".strip() if partial_err.strip() else timeout_msg

    stdout_sections = [
        f"--- [1/2] prompt_builder.py --shot {shot_id} ---\n"
        + (prompt_proc.stdout.rstrip() if prompt_proc.stdout.strip() else "(no stdout)"),
        f"--- [2/2] omni_worker.py --shot {shot_id} {omni_flag} ---\n"
        + (omni_stdout.rstrip() if omni_stdout.strip() else "(no stdout)"),
    ]
    stderr_sections: list[str] = []
    if prompt_proc.stderr.strip():
        stderr_sections.append(f"--- [1/2] prompt_builder.py stderr ---\n{prompt_proc.stderr.rstrip()}")
    if omni_stderr.strip():
        stderr_sections.append(f"--- [2/2] omni_worker.py stderr ---\n{omni_stderr.rstrip()}")

    return {
        "shot_id": shot_id,
        "mode": mode_str,
        "returncode": omni_returncode,
        "stdout": "\n\n".join(stdout_sections) + "\n",
        "stderr": ("\n\n".join(stderr_sections) + "\n") if stderr_sections else "",
        "prompt_builder": {
            "returncode": prompt_proc.returncode,
            "stdout": prompt_proc.stdout,
            "stderr": prompt_proc.stderr,
        },
        "omni_worker": {
            "returncode": omni_returncode,
            "stdout": omni_stdout,
            "stderr": omni_stderr,
        },
    }


@app.post("/api/assemble")
def assemble_movie_endpoint(
    payload: AssembleRequest | None = Body(default=None),
) -> dict[str, Any]:
    """Run pipeline/assemble.py to build a master cut or director review reel."""
    req = payload or AssembleRequest()
    res_clean = req.resolution.strip().lower()
    res_match = re.fullmatch(r"(\d{2,4})x(\d{2,4})", res_clean)
    if not res_match:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid resolution '{req.resolution}'. Expected WIDTHxHEIGHT (e.g. 1280x720).",
        )
    w, h = int(res_match.group(1)), int(res_match.group(2))
    if w < 64 or h < 64 or w % 2 != 0 or h % 2 != 0:
        raise HTTPException(
            status_code=400,
            detail=f"Resolution '{req.resolution}' must have even dimensions >= 64.",
        )
    canonical_res = f"{w}x{h}"

    if not ASSEMBLE_PATH.exists():
        raise HTTPException(status_code=500, detail=f"assemble.py not found at {ASSEMBLE_PATH}")

    cmd = [
        sys.executable,
        str(ASSEMBLE_PATH),
        "--mode",
        req.mode,
        "--res",
        canonical_res,
    ]
    if req.strict:
        cmd.append("--strict")

    proc = subprocess.run(
        cmd,
        cwd=str(ROOT),
        capture_output=True,
        text=True,
    )

    final_dir = OUTPUTS_DIR / "final"
    output_mp4 = final_dir / f"hastinapur_{req.mode}_{canonical_res}.mp4"
    output_json = final_dir / f"hastinapur_{req.mode}_{canonical_res}.json"
    summary = _read_json_safe(output_json) if proc.returncode == 0 else None

    return {
        "mode": req.mode,
        "resolution": canonical_res,
        "returncode": proc.returncode,
        "stdout": proc.stdout,
        "stderr": proc.stderr,
        "video_url": (
            f"/media/outputs/final/{output_mp4.name}"
            if proc.returncode == 0 and output_mp4.exists()
            else None
        ),
        "summary": summary,
    }


def _parse_stdout_marker(stdout: str, prefix: str) -> Path | None:
    for line in stdout.splitlines():
        if line.startswith(prefix):
            raw = line[len(prefix):].strip()
            if raw:
                return Path(raw)
    return None


def _path_to_media_url(path: Path | None) -> str | None:
    if path is None:
        return None
    try:
        resolved = path.resolve()
    except OSError:
        return None
    for mount_prefix, base_dir in (
        ("/media/outputs", OUTPUTS_DIR.resolve()),
        ("/media/refs", REFS_DIR.resolve()),
    ):
        try:
            rel = resolved.relative_to(base_dir).as_posix()
            return f"{mount_prefix}/{rel}"
        except ValueError:
            continue
    return None


@app.post("/api/tools/comfy")
def run_comfy_tool(payload: ComfyToolRequest) -> dict[str, Any]:
    """Run headless ComfyUI workflow via pipeline/comfy_worker.py."""
    workflow_str = payload.workflow.strip()
    input_str = payload.input_path.strip()
    shot_id = payload.shot_id.strip() if payload.shot_id else None

    if not workflow_str:
        raise HTTPException(status_code=400, detail="workflow path is required")
    if not input_str:
        raise HTTPException(status_code=400, detail="input_path is required")
    if shot_id and (shot_id.startswith("-") or "/" in shot_id or "\\" in shot_id or ".." in shot_id):
        raise HTTPException(status_code=400, detail="Invalid shot_id")
    if not COMFY_WORKER_PATH.exists():
        raise HTTPException(status_code=500, detail=f"comfy_worker.py not found at {COMFY_WORKER_PATH}")

    cmd = [
        sys.executable,
        str(COMFY_WORKER_PATH),
        "--workflow",
        workflow_str,
        "--input",
        input_str,
        "--seed",
        str(payload.seed),
    ]
    if shot_id:
        cmd.extend(["--shot", shot_id])
    if payload.dry_run:
        cmd.append("--dry-run")
    if payload.force:
        cmd.append("--force")

    proc = subprocess.run(
        cmd,
        cwd=str(ROOT),
        capture_output=True,
        text=True,
    )

    if proc.returncode == 53 or "[UNREACHABLE]" in (proc.stderr or ""):
        comfy_url = os.environ.get("COMFYUI_URL", "http://127.0.0.1:8188")
        raise HTTPException(
            status_code=503,
            detail={
                "message": f"ComfyUI not running or unreachable at {comfy_url}. Start ComfyUI and try again.",
                "comfyui_url": comfy_url,
                "stdout": proc.stdout,
                "stderr": proc.stderr,
            },
        )

    if proc.returncode == 2:
        raise HTTPException(
            status_code=400,
            detail={
                "message": (proc.stderr or "Invalid ComfyUI workflow or input path").strip(),
                "returncode": proc.returncode,
                "stdout": proc.stdout,
                "stderr": proc.stderr,
            },
        )

    if proc.returncode != 0:
        raise HTTPException(
            status_code=500,
            detail={
                "message": (proc.stderr or f"ComfyUI worker failed (exit {proc.returncode})").strip(),
                "returncode": proc.returncode,
                "stdout": proc.stdout,
                "stderr": proc.stderr,
            },
        )

    output_path = _parse_stdout_marker(proc.stdout, "[OUT ] output=")
    sidecar_path = _parse_stdout_marker(proc.stdout, "[META] sidecar=")
    sidecar = _read_json_safe(sidecar_path) if (sidecar_path and not payload.dry_run) else None
    output_url = (
        _path_to_media_url(output_path)
        if (output_path and not payload.dry_run and output_path.exists())
        else None
    )

    return {
        "mode": "dry_run" if payload.dry_run else "live",
        "returncode": proc.returncode,
        "output_url": output_url,
        "output_path": str(output_path) if output_path else None,
        "sidecar": sidecar,
        "stdout": proc.stdout,
        "stderr": proc.stderr,
    }
