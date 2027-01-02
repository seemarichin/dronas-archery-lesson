"""Versioned, append-only store for shot start/end keyframes.

Layout (one folder per shot + slot, versions are never overwritten):

    refs/frames/<shot_id>/start/<shot_id>_start_v001.png
    refs/frames/<shot_id>/start/<shot_id>_start_v001.json   (provenance record)
    refs/frames/<shot_id>/end/<shot_id>_end_v001.jpeg

The manifest keeps plain paths (`video.first_frame` / `video.last_frame`) that point at
one version file, so omni_worker, validate.py, and take records need no changes.

Shared frames: a slot can mirror another shot's slot with
`video.first_frame_from = "sh018_5.last_frame"` (or `last_frame_from`). When the source
slot changes, every slot that mirrors it is updated to the same path.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pipeline.episode import default_episode_safe  # noqa: E402

FRAMES_DIR = default_episode_safe().frames_dir

Slot = Literal["first_frame", "last_frame"]
SLOT_NAMES: dict[str, str] = {"first_frame": "start", "last_frame": "end"}
LINK_FIELDS: dict[str, str] = {"first_frame": "first_frame_from", "last_frame": "last_frame_from"}
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}
_VERSION_RE = re.compile(r"_v(\d+)$")
_LINK_RE = re.compile(r"^(?P<shot>[A-Za-z0-9_\-]+)\.(?P<slot>first_frame|last_frame)$")


def _check_slot(slot: str) -> None:
    if slot not in SLOT_NAMES:
        raise ValueError(f"Unsupported keyframe slot '{slot}' (expected 'first_frame' or 'last_frame').")


def _check_shot_id(shot_id: str) -> None:
    if not shot_id or not re.fullmatch(r"[A-Za-z0-9_\-]+", shot_id):
        raise ValueError(f"Invalid shot_id '{shot_id}'.")


def file_sha256(path: Path, chunk_size: int = 1024 * 1024) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(chunk_size), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def to_repo_rel(path: Path, repo_root: Path = ROOT) -> str:
    try:
        return path.resolve().relative_to(repo_root.resolve()).as_posix()
    except ValueError:
        return path.as_posix()


def slot_dir(shot_id: str, slot: str, frames_dir: Path = FRAMES_DIR) -> Path:
    _check_shot_id(shot_id)
    _check_slot(slot)
    return frames_dir / shot_id / SLOT_NAMES[slot]


def _image_dimensions(path: Path) -> list[int] | None:
    try:
        from PIL import Image  # type: ignore

        with Image.open(path) as img:
            return [int(img.width), int(img.height)]
    except Exception:
        return None


def list_versions(
    shot_id: str,
    slot: str,
    *,
    frames_dir: Path = FRAMES_DIR,
    repo_root: Path = ROOT,
) -> list[dict[str, Any]]:
    """Return every stored version for a shot slot, oldest first."""
    folder = slot_dir(shot_id, slot, frames_dir)
    if not folder.exists():
        return []
    prefix = f"{shot_id}_{SLOT_NAMES[slot]}_v"
    versions: list[dict[str, Any]] = []
    for img in folder.iterdir():
        if not img.is_file() or img.suffix.lower() not in IMAGE_EXTENSIONS or not img.stem.startswith(prefix):
            continue
        match = _VERSION_RE.search(img.stem)
        if not match:
            continue
        record: dict[str, Any] = {}
        sidecar = img.with_suffix(".json")
        if sidecar.exists():
            try:
                loaded = json.loads(sidecar.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    record = loaded
            except (OSError, json.JSONDecodeError):
                record = {}
        version_num = int(match.group(1))
        versions.append(
            {
                **record,
                "version": f"v{version_num:03d}",
                "version_num": version_num,
                "path": to_repo_rel(img, repo_root),
                "sha256": record.get("sha256") or file_sha256(img),
            }
        )
    versions.sort(key=lambda v: v["version_num"])
    return versions


def add_version(
    shot_id: str,
    slot: str,
    src: Path,
    *,
    source: dict[str, Any] | None = None,
    note: str = "",
    parent_path: str | None = None,
    frames_dir: Path = FRAMES_DIR,
    repo_root: Path = ROOT,
) -> dict[str, Any]:
    """Add src as the next version for a shot slot; reuse an existing version if the bytes match.

    Returns the version record plus `"created": True` for a new file or `False` for a duplicate.
    Existing version files are never modified.
    """
    src = Path(src)
    if not src.exists() or not src.is_file():
        raise FileNotFoundError(f"Frame image not found: {src}")
    ext = src.suffix.lower()
    if ext not in IMAGE_EXTENSIONS:
        raise ValueError(f"Unsupported frame image type '{ext}' for {src.name}.")

    sha = file_sha256(src)
    existing = list_versions(shot_id, slot, frames_dir=frames_dir, repo_root=repo_root)
    for version in existing:
        if version.get("sha256") == sha:
            return {**version, "created": False}

    folder = slot_dir(shot_id, slot, frames_dir)
    folder.mkdir(parents=True, exist_ok=True)
    next_num = (existing[-1]["version_num"] + 1) if existing else 1
    while True:
        dest = folder / f"{shot_id}_{SLOT_NAMES[slot]}_v{next_num:03d}{ext}"
        if not dest.exists():
            break
        next_num += 1

    tmp = dest.with_name(f".{dest.stem}.tmp{dest.suffix}")
    try:
        shutil.copy2(src, tmp)
        os.replace(tmp, dest)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass

    parent_version = None
    if parent_path:
        for version in existing:
            if version["path"] == parent_path:
                parent_version = version["version"]
                break

    record = {
        "shot_id": shot_id,
        "slot": slot,
        "version": f"v{next_num:03d}",
        "sha256": sha,
        "size_bytes": dest.stat().st_size,
        "dimensions": _image_dimensions(dest),
        "source": source or {"type": "manual"},
        "parent_version": parent_version,
        "note": note,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    dest.with_suffix(".json").write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return {**record, "version_num": next_num, "path": to_repo_rel(dest, repo_root), "created": True}


def parse_link(value: Any) -> tuple[str, str] | None:
    """Parse 'sh018_5.last_frame' into ('sh018_5', 'last_frame'); None for empty values."""
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    if not isinstance(value, str):
        raise ValueError(f"Frame link must be a string like 'sh018_5.last_frame' (got {type(value).__name__}).")
    match = _LINK_RE.match(value.strip())
    if not match:
        raise ValueError(f"Invalid frame link '{value}' (expected '<shot_id>.first_frame' or '<shot_id>.last_frame').")
    return match.group("shot"), match.group("slot")


def _shots_of(raw_manifest: Any) -> list[dict[str, Any]]:
    shots = raw_manifest if isinstance(raw_manifest, list) else (raw_manifest or {}).get("shots", [])
    return [s for s in shots if isinstance(s, dict)]


def get_link(shot: dict[str, Any], slot: str) -> tuple[str, str] | None:
    video = shot.get("video") if isinstance(shot.get("video"), dict) else {}
    try:
        return parse_link(video.get(LINK_FIELDS[slot]))
    except ValueError:
        return None


def resolve_owner(raw_manifest: Any, shot_id: str, slot: str) -> tuple[str, str]:
    """Follow frame links to the shot slot that actually owns the image (cycle-safe)."""
    by_id = {s.get("shot_id"): s for s in _shots_of(raw_manifest)}
    current = (shot_id, slot)
    seen: set[tuple[str, str]] = set()
    while current not in seen:
        seen.add(current)
        shot = by_id.get(current[0])
        if shot is None:
            break
        link = get_link(shot, current[1])
        if link is None:
            break
        current = link
    return current


def linked_dependents(raw_manifest: Any, shot_id: str, slot: str) -> list[tuple[str, str]]:
    """Return every shot slot that mirrors (directly or through a chain) the given slot."""
    shots = _shots_of(raw_manifest)
    result: list[tuple[str, str]] = []
    queue = [(shot_id, slot)]
    seen = {(shot_id, slot)}
    while queue:
        target = queue.pop(0)
        for shot in shots:
            for s in SLOT_NAMES:
                if get_link(shot, s) == target:
                    key = (str(shot.get("shot_id")), s)
                    if key not in seen:
                        seen.add(key)
                        result.append(key)
                        queue.append(key)
    return result


def set_frame_in_manifest(raw_manifest: Any, shot_id: str, slot: str, path: str) -> list[tuple[str, str]]:
    """Set a slot's path in-memory and propagate it to every mirroring slot.

    Returns the list of (shot_id, slot) pairs that were changed, including the target.
    """
    _check_slot(slot)
    by_id = {s.get("shot_id"): s for s in _shots_of(raw_manifest)}
    if shot_id not in by_id:
        raise KeyError(f"Shot '{shot_id}' not found in manifest.")
    targets = [(shot_id, slot), *linked_dependents(raw_manifest, shot_id, slot)]
    changed: list[tuple[str, str]] = []
    for sid, s in targets:
        shot = by_id.get(sid)
        if shot is None:
            continue
        video = shot.get("video")
        if not isinstance(video, dict):
            video = {}
            shot["video"] = video
        if video.get(s) != path:
            video[s] = path
            changed.append((sid, s))
    return changed


def write_manifest_atomic(manifest_path: Path, raw_manifest: Any) -> None:
    tmp = manifest_path.with_name(f".{manifest_path.name}.tmp")
    try:
        tmp.write_text(json.dumps(raw_manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        os.replace(tmp, manifest_path)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass


def save_frame_version(
    *,
    manifest_path: Path,
    shot_id: str,
    slot: str,
    src: Path,
    source: dict[str, Any] | None = None,
    note: str = "",
    update_manifest: bool = True,
    frames_dir: Path = FRAMES_DIR,
    repo_root: Path = ROOT,
) -> dict[str, Any]:
    """Store src as a new version of the slot's owner and point the manifest (and mirrors) at it.

    If the slot mirrors another shot (e.g. sh019.first_frame -> sh018_5.last_frame), the version
    is added to the owning shot's history and every mirroring slot is updated together.
    """
    raw = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else {"shots": []}
    owner_shot, owner_slot = resolve_owner(raw, shot_id, slot)
    owner = next((s for s in _shots_of(raw) if s.get("shot_id") == owner_shot), None)
    current_path = None
    if owner is not None and isinstance(owner.get("video"), dict):
        current_path = owner["video"].get(owner_slot) or None

    record = add_version(
        owner_shot,
        owner_slot,
        src,
        source=source,
        note=note,
        parent_path=current_path,
        frames_dir=frames_dir,
        repo_root=repo_root,
    )

    changed: list[tuple[str, str]] = []
    if update_manifest and owner is not None:
        changed = set_frame_in_manifest(raw, owner_shot, owner_slot, record["path"])
        if changed:
            write_manifest_atomic(manifest_path, raw)

    return {
        **record,
        "owner_shot": owner_shot,
        "owner_slot": owner_slot,
        "manifest_updated": bool(changed) or (update_manifest and current_path == record["path"]),
        "updated_slots": [f"{sid}.{s}" for sid, s in changed],
    }


def select_frame_version(
    *,
    manifest_path: Path,
    shot_id: str,
    slot: str,
    version: str,
    frames_dir: Path = FRAMES_DIR,
    repo_root: Path = ROOT,
) -> dict[str, Any]:
    """Point a slot (and everything mirroring it) at an existing version of its owner's history."""
    raw = json.loads(manifest_path.read_text(encoding="utf-8"))
    owner_shot, owner_slot = resolve_owner(raw, shot_id, slot)
    if (owner_shot, owner_slot) != (shot_id, slot):
        raise PermissionError(
            f"{shot_id}.{slot} mirrors {owner_shot}.{owner_slot}; choose the version on {owner_shot} instead."
        )
    wanted = version.strip().lower()
    match = next(
        (v for v in list_versions(shot_id, slot, frames_dir=frames_dir, repo_root=repo_root) if v["version"] == wanted),
        None,
    )
    if match is None:
        raise FileNotFoundError(f"Version {version} not found for {shot_id}.{slot}.")
    changed = set_frame_in_manifest(raw, shot_id, slot, match["path"])
    if changed:
        write_manifest_atomic(manifest_path, raw)
    return {**match, "updated_slots": [f"{sid}.{s}" for sid, s in changed]}
