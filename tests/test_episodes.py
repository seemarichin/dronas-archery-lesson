"""Tests for series / episode path resolution, series defaults, episode switching, and migration."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import server.app as app_mod
from pipeline import episode as ep_mod
from pipeline.migrate_to_episodes import migrate_to_episodes


def _write(path: Path, data) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(data, (dict, list)):
        path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    else:
        path.write_bytes(data)
    return path


def _two_episode_root(tmp_path: Path) -> Path:
    _write(
        tmp_path / "series.json",
        {
            "series_title": "Test Series",
            "default_episode": "ep01_a",
            "voices": {"Drona": "Warm elder voice", "Bhima": "Series Bhima"},
            "global_prompt_suffix": "Clean foreheads.",
        },
    )
    _write(
        tmp_path / "episodes" / "ep01_a" / "manifest.json",
        {"episode_number": 1, "episode_title": "First", "shots": [{"shot_id": "sh001", "sequence_order": 1}]},
    )
    _write(
        tmp_path / "episodes" / "ep02_b" / "manifest.json",
        {
            "episode_number": 2,
            "episode_title": "Second",
            "voices": {"Bhima": "Older Bhima"},
            "shots": [{"shot_id": "sh001", "sequence_order": 1}, {"shot_id": "sh002", "sequence_order": 2}],
        },
    )
    return tmp_path


def test_resolve_episode_order_and_paths(tmp_path: Path, monkeypatch) -> None:
    root = _two_episode_root(tmp_path)
    monkeypatch.delenv(ep_mod.ENV_VAR, raising=False)

    default = ep_mod.resolve_episode(root=root)
    assert default.episode_id == "ep01_a"
    assert default.manifest_path == root / "episodes" / "ep01_a" / "manifest.json"
    assert default.outputs_dir == root / "outputs" / "ep01_a"
    assert default.frames_dir == root / "refs" / "frames" / "ep01_a"
    assert default.audio_dir == root / "refs" / "audio" / "ep01_a"
    assert default.outputs_url_prefix == "/media/outputs/ep01_a"

    monkeypatch.setenv(ep_mod.ENV_VAR, "ep02_b")
    assert ep_mod.resolve_episode(root=root).episode_id == "ep02_b"
    assert ep_mod.resolve_episode("ep01_a", root=root).episode_id == "ep01_a"

    with pytest.raises(FileNotFoundError):
        ep_mod.resolve_episode("ep09_missing", root=root)
    with pytest.raises(ValueError):
        ep_mod.resolve_episode("../escape", root=root)


def test_legacy_layout_without_series_json(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.delenv(ep_mod.ENV_VAR, raising=False)
    paths = ep_mod.resolve_episode(root=tmp_path)
    assert paths.is_legacy
    assert paths.manifest_path == tmp_path / "pipeline" / "manifest.json"
    assert paths.outputs_dir == tmp_path / "outputs"


def test_list_episodes_sorted_by_number(tmp_path: Path) -> None:
    root = _two_episode_root(tmp_path)
    episodes = ep_mod.list_episodes(root)
    assert [e["id"] for e in episodes] == ["ep01_a", "ep02_b"]
    assert episodes[1]["title"] == "Second" and episodes[1]["shot_count"] == 2


def test_series_defaults_merge_with_episode_overrides(tmp_path: Path) -> None:
    root = _two_episode_root(tmp_path)
    merged = ep_mod.load_effective_manifest(root / "episodes" / "ep02_b" / "manifest.json", root=root)
    assert merged["voices"] == {"Drona": "Warm elder voice", "Bhima": "Older Bhima"}
    assert merged["global_prompt_suffix"] == "Clean foreheads."


def test_server_switches_episode_and_prefixes_media_urls(tmp_path: Path, monkeypatch) -> None:
    root = _two_episode_root(tmp_path)
    take_dir = root / "outputs" / "ep02_b" / "sh002" / "video" / "takes"
    _write(take_dir / "sh002_omni_v001.mp4", b"MP4")
    _write(take_dir / "sh002_omni_v001.json", {"take": "v001", "prompt": "p"})

    monkeypatch.setattr(app_mod, "ROOT", root)
    app_mod._activate_episode(ep_mod.episode_paths("ep01_a", root))
    client = TestClient(app_mod.app)
    try:
        listing = client.get("/api/episodes").json()
        assert listing["active"] == "ep01_a"
        assert listing["series_title"] == "Test Series"
        assert [e["id"] for e in listing["episodes"]] == ["ep01_a", "ep02_b"]

        manifest = client.get("/api/manifest").json()
        assert manifest["voices"]["Drona"] == "Warm elder voice"
        assert len(manifest["shots"]) == 1

        switched = client.post("/api/episodes/active", json={"episode": "ep02_b"})
        assert switched.status_code == 200, switched.text
        assert switched.json()["active"] == "ep02_b"
        assert len(client.get("/api/manifest").json()["shots"]) == 2

        takes = client.get("/api/shots/sh002/takes").json()["takes"]
        assert takes[0]["video_url"] == "/media/outputs/ep02_b/sh002/video/takes/sh002_omni_v001.mp4"

        assert client.post("/api/episodes/active", json={"episode": "ep09_missing"}).status_code == 404
        assert client.post("/api/episodes/active", json={"episode": "../x"}).status_code == 400
        assert app_mod._subprocess_env()[ep_mod.ENV_VAR] == "ep02_b"
    finally:
        app_mod._activate_episode(ep_mod.default_episode_safe())


def test_migrate_to_episodes_moves_folders_and_rewrites_paths(tmp_path: Path) -> None:
    root = tmp_path
    _write(
        root / "pipeline" / "manifest.json",
        {
            "project": "demo",
            "global_prompt_suffix": "Clean foreheads.",
            "voices": {"Drona": "Warm"},
            "shots": [
                {
                    "shot_id": "sh001",
                    "sequence_order": 1,
                    "video": {
                        "first_frame": "refs/frames/sh001/start/sh001_start_v001.png",
                        "last_frame": "refs/characters/hero.png",
                    },
                    "audio": {"isolated_vocals": "refs/audio/sh001/vocals.wav"},
                }
            ],
        },
    )
    _write(root / "outputs" / "sh001" / "video" / "sh001_omni.mp4", b"MP4")
    _write(root / "outputs" / "final" / "master.mp4", b"FINAL")
    _write(root / "outputs" / "adhoc" / "forest.mp4", b"ADHOC")
    _write(root / "refs" / "frames" / "sh001" / "start" / "sh001_start_v001.png", b"PNG")
    _write(root / "refs" / "audio" / "sh001" / "vocals.wav", b"WAV")
    _write(root / "refs" / "audio" / "ambience.wav", b"SHARED")
    _write(root / "refs" / "characters" / "hero.png", b"HERO")

    preview = migrate_to_episodes(root=root, episode_id="ep01_demo", episode_title="Demo")
    assert preview["applied"] is False
    assert (root / "outputs" / "sh001").exists()
    assert len(preview["moves"]) == 4

    report = migrate_to_episodes(root=root, episode_id="ep01_demo", episode_title="Demo", apply=True)
    assert report["applied"] is True

    assert (root / "outputs" / "ep01_demo" / "sh001" / "video" / "sh001_omni.mp4").exists()
    assert (root / "outputs" / "ep01_demo" / "final" / "master.mp4").exists()
    assert (root / "outputs" / "adhoc" / "forest.mp4").exists()
    assert (root / "refs" / "frames" / "ep01_demo" / "sh001" / "start" / "sh001_start_v001.png").exists()
    assert (root / "refs" / "audio" / "ep01_demo" / "sh001" / "vocals.wav").exists()
    assert (root / "refs" / "audio" / "ambience.wav").exists()
    assert not (root / "pipeline" / "manifest.json").exists()
    assert (root / "pipeline" / "manifest.pre-episodes-backup.json").exists()

    series = json.loads((root / "series.json").read_text(encoding="utf-8"))
    assert series["default_episode"] == "ep01_demo"
    assert series["voices"] == {"Drona": "Warm"}
    assert series["global_prompt_suffix"] == "Clean foreheads."

    manifest = json.loads((root / "episodes" / "ep01_demo" / "manifest.json").read_text(encoding="utf-8"))
    shot = manifest["shots"][0]
    assert "voices" not in manifest and "global_prompt_suffix" not in manifest
    assert manifest["episode_title"] == "Demo" and manifest["episode_number"] == 1
    assert shot["video"]["first_frame"] == "refs/frames/ep01_demo/sh001/start/sh001_start_v001.png"
    assert shot["video"]["last_frame"] == "refs/characters/hero.png"
    assert shot["audio"]["isolated_vocals"] == "refs/audio/ep01_demo/sh001/vocals.wav"

    resolved = ep_mod.resolve_episode(root=root)
    assert resolved.episode_id == "ep01_demo"

    with pytest.raises(FileExistsError):
        migrate_to_episodes(root=root, episode_id="ep01_demo", apply=True)
