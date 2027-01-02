"""One-time move from the single-episode layout to the series / episode layout.

Before:                               After:
  pipeline/manifest.json                series.json                      (voices, global suffix, default_episode)
  outputs/<shot>/..., outputs/final/    episodes/<ep>/manifest.json      (shots + episode title/number)
  refs/frames/<shot>/...                outputs/<ep>/<shot>/..., outputs/<ep>/final/
  refs/audio/<shot>/...                 refs/frames/<ep>/<shot>/...
                                        refs/audio/<ep>/<shot>/...

What moves: every shot folder (`sh...`) and `final/` under outputs/, and every shot folder under
refs/frames/ and refs/audio/. Shared things stay put: outputs/adhoc/, loose files in refs/audio/,
and refs/characters|props|environments|motion_graphics|shots|exploration/.

Manifest paths that point into moved folders (start/end frames, reference images, isolated
vocals) are rewritten. Take records are left untouched (the studio finds takes by folder; their
stored absolute paths are historical). The old manifest is kept as
pipeline/manifest.pre-episodes-backup.json.

If any folder fails to move (e.g. a video is open in the studio), already-moved folders are put
back and nothing else changes. Stop the studio before running with --apply.

Usage:
    python pipeline/migrate_to_episodes.py                 # preview
    python pipeline/migrate_to_episodes.py --apply
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pipeline.episode import (  # noqa: E402
    EPISODES_DIRNAME,
    SERIES_FILENAME,
    SERIES_KEYS,
    validate_episode_id,
)

SHOT_DIR_RE = re.compile(r"^sh\d", re.IGNORECASE)
DEFAULT_EPISODE_ID = "ep01_eye_of_the_bird"
BACKUP_NAME = "manifest.pre-episodes-backup.json"


def _plan_moves(root: Path, episode_id: str) -> list[tuple[Path, Path]]:
    moves: list[tuple[Path, Path]] = []
    outputs = root / "outputs"
    if outputs.exists():
        for child in sorted(outputs.iterdir()):
            if child.is_dir() and (SHOT_DIR_RE.match(child.name) or child.name == "final"):
                moves.append((child, outputs / episode_id / child.name))
    for sub in ("frames", "audio"):
        base = root / "refs" / sub
        if base.exists():
            for child in sorted(base.iterdir()):
                if child.is_dir() and SHOT_DIR_RE.match(child.name):
                    moves.append((child, base / episode_id / child.name))
    return moves


def _rewrite_path(value: Any, moved_prefixes: dict[str, str]) -> Any:
    if not isinstance(value, str):
        return value
    for old, new in moved_prefixes.items():
        if value.startswith(old):
            return new + value[len(old):]
    return value


def _rewrite_manifest_paths(manifest: dict[str, Any], moved_prefixes: dict[str, str]) -> int:
    changed = 0
    for shot in manifest.get("shots", []):
        if not isinstance(shot, dict):
            continue
        video = shot.get("video") if isinstance(shot.get("video"), dict) else None
        if video is not None:
            for key in ("first_frame", "last_frame"):
                new = _rewrite_path(video.get(key), moved_prefixes)
                if new != video.get(key):
                    video[key] = new
                    changed += 1
            refs = video.get("reference_images")
            if isinstance(refs, list):
                new_refs = [_rewrite_path(r, moved_prefixes) for r in refs]
                if new_refs != refs:
                    changed += sum(1 for a, b in zip(refs, new_refs) if a != b)
                    video["reference_images"] = new_refs
        audio = shot.get("audio") if isinstance(shot.get("audio"), dict) else None
        if audio is not None:
            new = _rewrite_path(audio.get("isolated_vocals"), moved_prefixes)
            if new != audio.get("isolated_vocals"):
                audio["isolated_vocals"] = new
                changed += 1
    return changed


def migrate_to_episodes(
    *,
    root: Path = ROOT,
    episode_id: str = DEFAULT_EPISODE_ID,
    episode_number: int = 1,
    episode_title: str = "The Eye of the Bird",
    series_title: str = "Chronicles of Hastinapur",
    apply: bool = False,
) -> dict[str, Any]:
    episode_id = validate_episode_id(episode_id)
    legacy_manifest = root / "pipeline" / "manifest.json"
    episode_manifest = root / EPISODES_DIRNAME / episode_id / "manifest.json"
    if episode_manifest.exists():
        raise FileExistsError(f"{episode_manifest} already exists; this project looks migrated already.")
    if not legacy_manifest.exists():
        raise FileNotFoundError(f"Legacy manifest not found at {legacy_manifest}.")

    legacy = json.loads(legacy_manifest.read_text(encoding="utf-8"))
    if not isinstance(legacy, dict) or not isinstance(legacy.get("shots"), list):
        raise ValueError("Legacy manifest must be an object with a 'shots' list.")

    moves = _plan_moves(root, episode_id)
    for _src, dest in moves:
        if dest.exists():
            raise FileExistsError(f"Destination already exists: {dest}")

    moved_prefixes: dict[str, str] = {}
    for src, dest in moves:
        old = src.relative_to(root).as_posix() + "/"
        moved_prefixes[old] = dest.relative_to(root).as_posix() + "/"

    series_path = root / SERIES_FILENAME
    series: dict[str, Any] = {}
    if series_path.exists():
        series = json.loads(series_path.read_text(encoding="utf-8"))
    series.setdefault("series_title", series_title)
    series["default_episode"] = series.get("default_episode") or episode_id
    for key in SERIES_KEYS:
        if key in legacy and key not in series:
            series[key] = legacy[key]

    episode = {k: v for k, v in legacy.items() if k not in SERIES_KEYS}
    episode = {
        "episode_number": episode_number,
        "episode_title": episode_title,
        **{k: v for k, v in episode.items() if k not in ("episode_number", "episode_title")},
    }
    rewritten = _rewrite_manifest_paths(episode, moved_prefixes)

    report: dict[str, Any] = {
        "episode_id": episode_id,
        "moves": [(s.relative_to(root).as_posix(), d.relative_to(root).as_posix()) for s, d in moves],
        "manifest_paths_rewritten": rewritten,
        "series_keys": sorted(series.keys()),
        "applied": False,
    }
    if not apply:
        return report

    done: list[tuple[Path, Path]] = []
    try:
        for src, dest in moves:
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(src), str(dest))
            done.append((src, dest))
    except Exception as exc:
        for src, dest in reversed(done):
            try:
                shutil.move(str(dest), str(src))
            except Exception:  # pragma: no cover - best effort rollback
                pass
        raise RuntimeError(f"Move failed ({exc}); rolled back {len(done)} folder(s). Close the studio and retry.") from exc

    episode_manifest.parent.mkdir(parents=True, exist_ok=True)
    episode_manifest.write_text(json.dumps(episode, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    series_path.write_text(json.dumps(series, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    backup = legacy_manifest.with_name(BACKUP_NAME)
    shutil.move(str(legacy_manifest), str(backup))

    report.update(applied=True, backup=backup.relative_to(root).as_posix())
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Move the project into the series / episode layout.")
    parser.add_argument("--episode-id", default=DEFAULT_EPISODE_ID)
    parser.add_argument("--episode-number", type=int, default=1)
    parser.add_argument("--episode-title", default="The Eye of the Bird")
    parser.add_argument("--series-title", default="Chronicles of Hastinapur")
    parser.add_argument("--apply", action="store_true", help="Perform the move (default: preview only)")
    args = parser.parse_args()

    try:
        report = migrate_to_episodes(
            episode_id=args.episode_id,
            episode_number=args.episode_number,
            episode_title=args.episode_title,
            series_title=args.series_title,
            apply=args.apply,
        )
    except Exception as exc:
        print(f"[ERR ] {exc}", file=sys.stderr)
        return 1

    for src, dest in report["moves"]:
        print(f"[move] {src} -> {dest}")
    print(f"[info] manifest paths rewritten: {report['manifest_paths_rewritten']}")
    print(f"[info] series.json keys: {', '.join(report['series_keys'])}")
    mode = "APPLIED" if report["applied"] else "DRY RUN"
    print(f"=== Episode migration [{mode}] {report['episode_id']}: {len(report['moves'])} folders ===")
    if report["applied"]:
        print(f"Old manifest kept at {report['backup']}")
    else:
        print("Re-run with --apply to migrate (stop the studio first).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
