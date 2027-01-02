"""One-time migration of manifest start/end keyframes into the versioned frame store.

For every shot (in sequence_order) and every set `video.first_frame` / `video.last_frame`:
  * the current image is copied into refs/frames/<shot>/<start|end>/ as v001 (original
    bytes and format are kept, so nothing is re-encoded);
  * if the exact same image (by SHA-256) is already used by an earlier slot, the slot is
    linked instead (`video.<slot>_from = "<shot>.<slot>"`) and points at the same file;
  * the manifest path is updated to the versioned file.

Nothing is deleted: the original files in refs/shots/, refs/characters/, etc. stay where
they are, so existing take records and portfolio references keep working. Slots already
pointing into refs/frames/ are skipped, so the script is safe to re-run.

Defaults to a dry run. Use --apply to write the frame store and manifest (a timestamped
backup of manifest.json is written first).

Usage:
    python pipeline/migrate_frames.py            # preview
    python pipeline/migrate_frames.py --apply    # migrate
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pipeline.frame_store import (  # noqa: E402
    FRAMES_DIR,
    LINK_FIELDS,
    add_version,
    file_sha256,
    write_manifest_atomic,
)
from pipeline.episode import add_episode_argument, default_episode_safe, resolve_episode  # noqa: E402

DEFAULT_MANIFEST_PATH = default_episode_safe().manifest_path
SLOTS = ("first_frame", "last_frame")


def _sort_key(shot: dict[str, Any]) -> tuple[int, str]:
    order = shot.get("sequence_order")
    return (order if isinstance(order, int) else 10**6, str(shot.get("shot_id") or ""))


def migrate_frames(
    *,
    manifest_path: Path = DEFAULT_MANIFEST_PATH,
    frames_dir: Path = FRAMES_DIR,
    repo_root: Path = ROOT,
    apply: bool = False,
) -> dict[str, Any]:
    """Plan (and optionally apply) the migration. Returns a report of actions per slot."""
    raw = json.loads(manifest_path.read_text(encoding="utf-8"))
    shots = raw if isinstance(raw, list) else raw.get("shots", [])
    frames_prefix = frames_dir.resolve().relative_to(repo_root.resolve()).as_posix() + "/"

    owners_by_sha: dict[str, tuple[str, str, str]] = {}  # sha -> (shot_id, slot, new_path)
    actions: list[dict[str, Any]] = []
    changed = False

    for shot in sorted((s for s in shots if isinstance(s, dict)), key=_sort_key):
        shot_id = str(shot.get("shot_id") or "").strip()
        video = shot.get("video")
        if not shot_id or not isinstance(video, dict):
            continue
        for slot in SLOTS:
            ref = str(video.get(slot) or "").strip()
            if not ref:
                continue
            action: dict[str, Any] = {"shot_id": shot_id, "slot": slot, "from": ref}
            src = (repo_root / ref).resolve() if not Path(ref).is_absolute() else Path(ref)

            if ref.startswith(frames_prefix):
                action["action"] = "skip_already_versioned"
                if src.exists():
                    owners_by_sha.setdefault(file_sha256(src), (shot_id, slot, ref))
                actions.append(action)
                continue
            if not src.exists() or not src.is_file():
                action["action"] = "skip_missing_file"
                actions.append(action)
                continue

            sha = file_sha256(src)
            owner = owners_by_sha.get(sha)
            if owner is not None:
                owner_shot, owner_slot, owner_path = owner
                action.update(action="link", to=owner_path, link=f"{owner_shot}.{owner_slot}")
                if apply:
                    video[slot] = owner_path
                    video[LINK_FIELDS[slot]] = f"{owner_shot}.{owner_slot}"
                    changed = True
                actions.append(action)
                continue

            if apply:
                record = add_version(
                    shot_id,
                    slot,
                    src,
                    source={"type": "migrated", "original_path": ref},
                    note=f"Imported from {ref}",
                    frames_dir=frames_dir,
                    repo_root=repo_root,
                )
                new_path = record["path"]
                video[slot] = new_path
                changed = True
            else:
                slot_name = "start" if slot == "first_frame" else "end"
                new_path = f"{frames_prefix}{shot_id}/{slot_name}/{shot_id}_{slot_name}_v001{src.suffix.lower()}"
            owners_by_sha[sha] = (shot_id, slot, new_path)
            action.update(action="import", to=new_path)
            actions.append(action)

    backup_path = None
    if apply and changed:
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        backup_path = manifest_path.with_name(f"manifest.backup-{stamp}.json")
        shutil.copy2(manifest_path, backup_path)
        write_manifest_atomic(manifest_path, raw)

    return {
        "applied": apply and changed,
        "backup_path": str(backup_path) if backup_path else None,
        "actions": actions,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Move manifest keyframes into the versioned frame store.")
    parser.add_argument("--manifest", default=None, help="Path to manifest.json (default: the selected episode's manifest)")
    add_episode_argument(parser)
    parser.add_argument("--apply", action="store_true", help="Write the frame store and manifest (default: dry run)")
    args = parser.parse_args()

    episode = resolve_episode(args.episode)
    report = migrate_frames(
        manifest_path=Path(args.manifest) if args.manifest else episode.manifest_path,
        frames_dir=episode.frames_dir,
        apply=args.apply,
    )
    counts: dict[str, int] = {}
    for a in report["actions"]:
        counts[a["action"]] = counts.get(a["action"], 0) + 1
        detail = f" -> {a['to']}" if "to" in a else ""
        link = f"  (shares {a['link']})" if a.get("link") else ""
        print(f"[{a['action']:>22}] {a['shot_id']}.{a['slot']}: {a['from']}{detail}{link}")

    mode = "APPLIED" if report["applied"] else ("DRY RUN" if not args.apply else "NO CHANGES")
    summary = ", ".join(f"{k}={v}" for k, v in sorted(counts.items()))
    print(f"=== Frame migration [{mode}] {summary} ===")
    if report["backup_path"]:
        print(f"Manifest backup: {report['backup_path']}")
    elif not args.apply:
        print("Re-run with --apply to migrate.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
