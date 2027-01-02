"""Tests for the versioned keyframe store, shared-frame links, and the frames API."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import server.app as app_mod
from pipeline import frame_store
from pipeline.validate import validate_manifest


def _img(path: Path, payload: bytes) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(payload)
    return path


def _manifest(tmp_path: Path, shots: list[dict]) -> Path:
    manifest_path = tmp_path / "pipeline" / "manifest.json"
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps({"shots": shots}, indent=2), encoding="utf-8")
    return manifest_path


def _read(manifest_path: Path) -> dict:
    return json.loads(manifest_path.read_text(encoding="utf-8"))


def test_add_version_numbers_dedupes_and_never_overwrites(tmp_path: Path) -> None:
    frames = tmp_path / "refs" / "frames"
    a = _img(tmp_path / "a.png", b"IMAGE_A")
    b = _img(tmp_path / "b.png", b"IMAGE_B")

    v1 = frame_store.add_version("sh001", "first_frame", a, frames_dir=frames, repo_root=tmp_path)
    v2 = frame_store.add_version(
        "sh001", "first_frame", b, frames_dir=frames, repo_root=tmp_path, parent_path=v1["path"]
    )
    again = frame_store.add_version("sh001", "first_frame", a, frames_dir=frames, repo_root=tmp_path)

    assert v1["path"] == "refs/frames/sh001/start/sh001_start_v001.png"
    assert v1["created"] is True
    assert v2["version"] == "v002"
    assert v2["parent_version"] == "v001"
    assert again["created"] is False and again["version"] == "v001"
    assert (frames / "sh001" / "start" / "sh001_start_v001.png").read_bytes() == b"IMAGE_A"

    listed = frame_store.list_versions("sh001", "first_frame", frames_dir=frames, repo_root=tmp_path)
    assert [v["version"] for v in listed] == ["v001", "v002"]


def test_add_version_keeps_original_format(tmp_path: Path) -> None:
    frames = tmp_path / "refs" / "frames"
    jpeg = _img(tmp_path / "shot.jpeg", b"JPEG_BYTES")
    rec = frame_store.add_version("sh002", "last_frame", jpeg, frames_dir=frames, repo_root=tmp_path)
    assert rec["path"].endswith("sh002_end_v001.jpeg")


def test_parse_link_rejects_bad_values() -> None:
    assert frame_store.parse_link("sh018_5.last_frame") == ("sh018_5", "last_frame")
    assert frame_store.parse_link("") is None
    with pytest.raises(ValueError):
        frame_store.parse_link("sh018_5.middle")


def test_save_to_mirrored_slot_updates_owner_and_all_mirrors(tmp_path: Path) -> None:
    frames = tmp_path / "refs" / "frames"
    manifest_path = _manifest(
        tmp_path,
        [
            {"shot_id": "sh018", "sequence_order": 1, "video": {"first_frame": "", "last_frame": "old.png"}},
            {
                "shot_id": "sh019",
                "sequence_order": 2,
                "video": {"first_frame": "old.png", "first_frame_from": "sh018.last_frame"},
            },
        ],
    )
    new_img = _img(tmp_path / "new.png", b"NEW_SHARED_FRAME")

    saved = frame_store.save_frame_version(
        manifest_path=manifest_path,
        shot_id="sh019",
        slot="first_frame",
        src=new_img,
        frames_dir=frames,
        repo_root=tmp_path,
    )

    assert saved["owner_shot"] == "sh018" and saved["owner_slot"] == "last_frame"
    assert saved["path"] == "refs/frames/sh018/end/sh018_end_v001.png"
    assert sorted(saved["updated_slots"]) == ["sh018.last_frame", "sh019.first_frame"]
    shots = {s["shot_id"]: s for s in _read(manifest_path)["shots"]}
    assert shots["sh018"]["video"]["last_frame"] == saved["path"]
    assert shots["sh019"]["video"]["first_frame"] == saved["path"]


def test_select_version_switches_and_blocks_mirrors(tmp_path: Path) -> None:
    frames = tmp_path / "refs" / "frames"
    manifest_path = _manifest(
        tmp_path,
        [
            {"shot_id": "sh021", "sequence_order": 1, "video": {"first_frame": "x.png", "last_frame": ""}},
            {
                "shot_id": "sh022",
                "sequence_order": 2,
                "video": {"first_frame": "", "first_frame_from": "sh021.last_frame"},
            },
        ],
    )
    for payload in (b"END_A", b"END_B"):
        frame_store.save_frame_version(
            manifest_path=manifest_path,
            shot_id="sh021",
            slot="last_frame",
            src=_img(tmp_path / "tmp.png", payload),
            frames_dir=frames,
            repo_root=tmp_path,
        )
    shots = {s["shot_id"]: s for s in _read(manifest_path)["shots"]}
    assert shots["sh022"]["video"]["first_frame"].endswith("sh021_end_v002.png")

    frame_store.select_frame_version(
        manifest_path=manifest_path,
        shot_id="sh021",
        slot="last_frame",
        version="v001",
        frames_dir=frames,
        repo_root=tmp_path,
    )
    shots = {s["shot_id"]: s for s in _read(manifest_path)["shots"]}
    assert shots["sh021"]["video"]["last_frame"].endswith("sh021_end_v001.png")
    assert shots["sh022"]["video"]["first_frame"].endswith("sh021_end_v001.png")

    with pytest.raises(PermissionError):
        frame_store.select_frame_version(
            manifest_path=manifest_path,
            shot_id="sh022",
            slot="first_frame",
            version="v002",
            frames_dir=frames,
            repo_root=tmp_path,
        )


def test_validator_checks_frame_links(tmp_path: Path) -> None:
    manifest_path = _manifest(
        tmp_path,
        [
            {"shot_id": "sh001", "sequence_order": 1, "video": {"duration_sec": 4, "last_frame": "", "first_frame": ""}},
            {
                "shot_id": "sh002",
                "sequence_order": 2,
                "video": {"duration_sec": 4, "first_frame": "a.png", "first_frame_from": "sh001.last_frame"},
            },
            {
                "shot_id": "sh003",
                "sequence_order": 3,
                "video": {"duration_sec": 4, "first_frame_from": "sh999.last_frame"},
            },
            {
                "shot_id": "sh004",
                "sequence_order": 4,
                "video": {"duration_sec": 4, "last_frame_from": "not a link"},
            },
        ],
    )
    result = validate_manifest(manifest_path, check_assets=False, repo_root=tmp_path)
    assert any("unknown shot 'sh999'" in e for e in result["errors"])
    assert any("sh004" in e and "last_frame_from" in e for e in result["errors"])
    assert any("sh002" in w and "different image" in w for w in result["warnings"])


def _api_workspace(tmp_path: Path, monkeypatch) -> TestClient:
    manifest_path = _manifest(
        tmp_path,
        [
            {"shot_id": "sh018", "sequence_order": 1, "video": {"first_frame": "", "last_frame": ""}},
            {
                "shot_id": "sh019",
                "sequence_order": 2,
                "video": {"first_frame": "", "first_frame_from": "sh018.last_frame"},
            },
        ],
    )
    frames = tmp_path / "refs" / "frames"
    v1 = frame_store.save_frame_version(
        manifest_path=manifest_path, shot_id="sh018", slot="last_frame",
        src=_img(tmp_path / "f1.png", b"FRAME_ONE"), frames_dir=frames, repo_root=tmp_path,
    )
    frame_store.save_frame_version(
        manifest_path=manifest_path, shot_id="sh018", slot="last_frame",
        src=_img(tmp_path / "f2.png", b"FRAME_TWO"), frames_dir=frames, repo_root=tmp_path,
    )

    takes_dir = tmp_path / "outputs" / "sh019" / "video" / "takes"
    takes_dir.mkdir(parents=True, exist_ok=True)
    (takes_dir / "sh019_omni_v004.json").write_text(
        json.dumps({"take": "v004", "image_assets": {"first_frame": {"sha256": v1["sha256"]}}}),
        encoding="utf-8",
    )

    monkeypatch.setattr(app_mod, "ROOT", tmp_path)
    monkeypatch.setattr(app_mod, "MANIFEST_PATH", manifest_path)
    monkeypatch.setattr(app_mod, "OUTPUTS_DIR", tmp_path / "outputs")
    monkeypatch.setattr(app_mod, "REFS_DIR", tmp_path / "refs")
    monkeypatch.setattr(app_mod, "FRAMES_DIR", frames)
    return TestClient(app_mod.app)


def test_frames_endpoint_lists_history_links_and_take_usage(tmp_path: Path, monkeypatch) -> None:
    client = _api_workspace(tmp_path, monkeypatch)

    data = client.get("/api/shots/sh019/frames").json()
    start = data["first_frame"]
    assert start["link"] == "sh018.last_frame"
    assert start["owner"] == "sh018.last_frame"
    assert start["in_store"] is True
    assert [v["version"] for v in start["versions"]] == ["v002", "v001"]
    assert start["versions"][0]["is_current"] is True
    assert start["versions"][1]["used_by_takes"] == ["v004"]

    owner = client.get("/api/shots/sh018/frames").json()["last_frame"]
    assert owner["mirrored_by"] == ["sh019.first_frame"]


def test_select_endpoint_updates_mirrors_and_rejects_mirror_slot(tmp_path: Path, monkeypatch) -> None:
    client = _api_workspace(tmp_path, monkeypatch)

    res = client.post("/api/shots/sh018/frames/last_frame/select", json={"version": "v001"})
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["shot"]["video"]["last_frame"].endswith("sh018_end_v001.png")
    assert {s["shot_id"] for s in body["updated_shots"]} == {"sh018", "sh019"}

    blocked = client.post("/api/shots/sh019/frames/first_frame/select", json={"version": "v002"})
    assert blocked.status_code == 409

    missing = client.post("/api/shots/sh018/frames/last_frame/select", json={"version": "v099"})
    assert missing.status_code == 404


def test_migrate_frames_imports_links_shared_images_and_is_rerunnable(tmp_path: Path) -> None:
    from pipeline.migrate_frames import migrate_frames

    frames = tmp_path / "refs" / "frames"
    _img(tmp_path / "refs" / "shots" / "sh021_start.jpeg", b"START_21")
    _img(tmp_path / "refs" / "shots" / "sh021_end.jpeg", b"SHARED_END")
    _img(tmp_path / "refs" / "characters" / "hero.jpeg", b"HERO")
    manifest_path = _manifest(
        tmp_path,
        [
            {
                "shot_id": "sh022",
                "sequence_order": 22,
                "video": {"first_frame": "refs/shots/sh021_end.jpeg", "last_frame": ""},
            },
            {
                "shot_id": "sh021",
                "sequence_order": 21,
                "video": {
                    "first_frame": "refs/shots/sh021_start.jpeg",
                    "last_frame": "refs/shots/sh021_end.jpeg",
                },
            },
            {"shot_id": "sh003", "sequence_order": 3, "video": {"first_frame": "refs/characters/hero.jpeg"}},
            {"shot_id": "sh004", "sequence_order": 4, "video": {"first_frame": "refs/shots/missing.png"}},
        ],
    )

    preview = migrate_frames(manifest_path=manifest_path, frames_dir=frames, repo_root=tmp_path)
    assert preview["applied"] is False
    assert not frames.exists()

    report = migrate_frames(manifest_path=manifest_path, frames_dir=frames, repo_root=tmp_path, apply=True)
    assert report["applied"] is True and report["backup_path"]
    shots = {s["shot_id"]: s for s in _read(manifest_path)["shots"]}

    assert shots["sh021"]["video"]["first_frame"] == "refs/frames/sh021/start/sh021_start_v001.jpeg"
    assert shots["sh021"]["video"]["last_frame"] == "refs/frames/sh021/end/sh021_end_v001.jpeg"
    assert shots["sh022"]["video"]["first_frame"] == "refs/frames/sh021/end/sh021_end_v001.jpeg"
    assert shots["sh022"]["video"]["first_frame_from"] == "sh021.last_frame"
    assert shots["sh003"]["video"]["first_frame"] == "refs/frames/sh003/start/sh003_start_v001.jpeg"
    assert shots["sh004"]["video"]["first_frame"] == "refs/shots/missing.png"
    # Originals are left in place and bytes are unchanged
    assert (tmp_path / "refs" / "shots" / "sh021_end.jpeg").exists()
    assert (frames / "sh021" / "end" / "sh021_end_v001.jpeg").read_bytes() == b"SHARED_END"

    rerun = migrate_frames(manifest_path=manifest_path, frames_dir=frames, repo_root=tmp_path, apply=True)
    assert rerun["applied"] is False
    assert not (frames / "sh021" / "end" / "sh021_end_v002.jpeg").exists()
