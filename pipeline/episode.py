"""Series / episode path resolution shared by every pipeline script, the server, and the portfolio.

Layout (clean multi-episode):

    series.json                                   shared: voices, global_prompt_suffix, default_episode
    episodes/<episode_id>/manifest.json            episode shots (small, git-friendly)
    episodes/<episode_id>/portfolio.json           optional portfolio page settings
    outputs/<episode_id>/<shot_id>/video/...       takes, prompts, stems (heavy media)
    outputs/<episode_id>/final/                    master + review cuts
    refs/frames/<episode_id>/<shot_id>/start|end/  versioned keyframes
    refs/audio/<episode_id>/<shot_id>/             isolated vocal / background stems
    refs/characters|props|environments/            shared series assets

Episode selection order: explicit argument (`--episode`) > HASTINAPUR_EPISODE env var >
series.json "default_episode". Without series.json the legacy single-episode layout is used
(pipeline/manifest.json, outputs/, refs/frames/), so older checkouts keep working.

Series settings are merged into the manifest when reading: episode values win, series values
fill gaps, and per-speaker voices merge (episode entries override series entries).
"""

from __future__ import annotations

import argparse
import json
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
SERIES_FILENAME = "series.json"
EPISODES_DIRNAME = "episodes"
ENV_VAR = "HASTINAPUR_EPISODE"
SERIES_KEYS = ("voices", "global_prompt_suffix")
_EPISODE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_\-]{0,63}$")


@dataclass(frozen=True)
class EpisodePaths:
    episode_id: str | None
    root: Path
    manifest_path: Path
    outputs_dir: Path
    frames_dir: Path
    audio_dir: Path
    portfolio_config: Path | None

    @property
    def final_dir(self) -> Path:
        return self.outputs_dir / "final"

    @property
    def is_legacy(self) -> bool:
        return self.episode_id is None

    @property
    def outputs_url_prefix(self) -> str:
        """URL prefix under the server's /media/outputs mount for this episode's outputs."""
        return f"/media/outputs/{self.episode_id}" if self.episode_id else "/media/outputs"


def validate_episode_id(episode_id: str) -> str:
    cleaned = (episode_id or "").strip()
    if not _EPISODE_ID_RE.match(cleaned):
        raise ValueError(
            f"Invalid episode id '{episode_id}' (use letters, digits, '_' or '-', e.g. 'ep02_the_tournament')."
        )
    return cleaned


def series_path(root: Path = ROOT) -> Path:
    return root / SERIES_FILENAME


def load_series(root: Path = ROOT) -> dict[str, Any]:
    path = series_path(root)
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"{path} must contain a JSON object.")
    return data


def episode_paths(episode_id: str, root: Path = ROOT) -> EpisodePaths:
    ep = validate_episode_id(episode_id)
    ep_dir = root / EPISODES_DIRNAME / ep
    return EpisodePaths(
        episode_id=ep,
        root=root,
        manifest_path=ep_dir / "manifest.json",
        outputs_dir=root / "outputs" / ep,
        frames_dir=root / "refs" / "frames" / ep,
        audio_dir=root / "refs" / "audio" / ep,
        portfolio_config=ep_dir / "portfolio.json",
    )


def legacy_paths(root: Path = ROOT) -> EpisodePaths:
    return EpisodePaths(
        episode_id=None,
        root=root,
        manifest_path=root / "pipeline" / "manifest.json",
        outputs_dir=root / "outputs",
        frames_dir=root / "refs" / "frames",
        audio_dir=root / "refs" / "audio",
        portfolio_config=None,
    )


def list_episodes(root: Path = ROOT) -> list[dict[str, Any]]:
    """Return every episode folder that has a manifest, sorted by episode_number then id."""
    episodes_dir = root / EPISODES_DIRNAME
    found: list[dict[str, Any]] = []
    if not episodes_dir.exists():
        return found
    for child in episodes_dir.iterdir():
        manifest = child / "manifest.json"
        if not child.is_dir() or not manifest.exists() or not _EPISODE_ID_RE.match(child.name):
            continue
        try:
            raw = json.loads(manifest.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            raw = {}
        raw = raw if isinstance(raw, dict) else {}
        shots = raw.get("shots") if isinstance(raw.get("shots"), list) else []
        found.append(
            {
                "id": child.name,
                "number": raw.get("episode_number"),
                "title": raw.get("episode_title") or child.name,
                "shot_count": len(shots),
            }
        )
    found.sort(key=lambda e: (e["number"] if isinstance(e["number"], int) else 10**6, e["id"]))
    return found


def resolve_episode(episode: str | None = None, *, root: Path = ROOT) -> EpisodePaths:
    """Resolve an episode's paths (argument > env var > series default > legacy layout)."""
    series = load_series(root)
    chosen = (episode or "").strip() or os.environ.get(ENV_VAR, "").strip() or str(
        series.get("default_episode") or ""
    ).strip()
    if not chosen:
        return legacy_paths(root)
    paths = episode_paths(chosen, root)
    if not paths.manifest_path.exists():
        available = ", ".join(e["id"] for e in list_episodes(root)) or "none"
        raise FileNotFoundError(f"Episode '{chosen}' has no manifest at {paths.manifest_path} (available: {available}).")
    return paths


def default_episode_safe(root: Path = ROOT) -> EpisodePaths:
    """Like resolve_episode() but never raises at import time (falls back to the legacy layout)."""
    try:
        return resolve_episode(root=root)
    except (OSError, ValueError, json.JSONDecodeError):
        return legacy_paths(root)


def apply_series_defaults(raw_manifest: Any, series: dict[str, Any]) -> Any:
    """Return a copy of the manifest with series-level voices / global_prompt_suffix filled in."""
    if not isinstance(raw_manifest, dict) or not series:
        return raw_manifest
    merged = dict(raw_manifest)
    series_voices = series.get("voices") if isinstance(series.get("voices"), dict) else {}
    episode_voices = merged.get("voices") if isinstance(merged.get("voices"), dict) else {}
    if series_voices or episode_voices:
        merged["voices"] = {**series_voices, **episode_voices}
    suffix = str(merged.get("global_prompt_suffix") or "").strip()
    if not suffix and series.get("global_prompt_suffix"):
        merged["global_prompt_suffix"] = series["global_prompt_suffix"]
    return merged


def load_effective_manifest(manifest_path: Path, root: Path = ROOT) -> Any:
    """Read a manifest and merge series defaults (for read-only uses; write back the raw file only)."""
    raw = json.loads(Path(manifest_path).read_text(encoding="utf-8"))
    return apply_series_defaults(raw, load_series(root))


def add_episode_argument(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--episode",
        default=None,
        help=(
            f"Episode id under episodes/ (default: ${ENV_VAR} or series.json default_episode). "
            "Sets the default manifest, outputs, and frames folders."
        ),
    )
