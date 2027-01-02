"""Unit/API tests for GET /api/shots/{shot_id}/takes and POST /api/shots/{shot_id}/takes/{take}/approve."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

import server.app as app_mod


def _setup_temp_workspace(tmp_path: Path, monkeypatch) -> tuple[TestClient, Path]:
    manifest_path = tmp_path / "pipeline" / "manifest.json"
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(
        json.dumps(
            {
                "shots": [
                    {
                        "shot_id": "sh003",
                        "sequence_order": 3,
                        "video": {"duration_sec": 4, "resolution": "720p"},
                    }
                ]
            }
        ),
        encoding="utf-8",
    )

    outputs_dir = tmp_path / "outputs"
    takes_dir = outputs_dir / "sh003" / "video" / "takes"
    takes_dir.mkdir(parents=True, exist_ok=True)

    v1_meta = {
        "shot_id": "sh003",
        "take": "v001",
        "duration_sec": 4,
        "resolution": "720p",
        "estimated_cost_usd": 0.278,
        "input_hash": "aaaa1111bbbb",
        "prompt": "First take prompt",
        "generated_at": "2026-12-20T10:00:00+00:00",
    }
    v2_meta = {
        "shot_id": "sh003",
        "take": "v002",
        "duration_sec": 5,
        "resolution": "1080p",
        "estimated_cost_usd": 0.5215,
        "input_hash": "cccc2222dddd",
        "prompt": "Second take prompt",
        "generated_at": "2026-12-21T10:00:00+00:00",
    }

    (takes_dir / "sh003_omni_v001.mp4").write_bytes(b"MP4_V1_BYTES")
    (takes_dir / "sh003_omni_v001.json").write_text(json.dumps(v1_meta), encoding="utf-8")
    (takes_dir / "sh003_omni_v002.mp4").write_bytes(b"MP4_V2_BYTES")
    (takes_dir / "sh003_omni_v002.json").write_text(json.dumps(v2_meta), encoding="utf-8")

    # Initially v002 is canonical
    canonical_dir = outputs_dir / "sh003" / "video"
    (canonical_dir / "sh003_omni.mp4").write_bytes(b"MP4_V2_BYTES")
    (canonical_dir / "sh003_omni.json").write_text(json.dumps(v2_meta), encoding="utf-8")

    monkeypatch.setattr(app_mod, "MANIFEST_PATH", manifest_path)
    monkeypatch.setattr(app_mod, "OUTPUTS_DIR", outputs_dir)

    return TestClient(app_mod.app), canonical_dir


def test_list_takes_returns_newest_first_with_active_flag_and_metadata(
    tmp_path: Path, monkeypatch
) -> None:
    client, _ = _setup_temp_workspace(tmp_path, monkeypatch)

    res = client.get("/api/shots/sh003/takes")
    assert res.status_code == 200, res.text
    data = res.json()

    assert data["shot_id"] == "sh003"
    assert data["active_take"] == "v002"
    takes = data["takes"]
    assert [t["take"] for t in takes] == ["v002", "v001"]

    v2, v1 = takes
    assert v2["is_active"] is True
    assert v2["video_url"] == "/media/outputs/sh003/video/takes/sh003_omni_v002.mp4"
    assert v2["duration_sec"] == 5
    assert v2["resolution"] == "1080p"
    assert v2["estimated_cost_usd"] == 0.5215
    assert v2["input_hash"] == "cccc2222dddd"
    assert v2["prompt"] == "Second take prompt"
    assert v2["created_at"] == "2026-12-21T10:00:00+00:00"
    assert v2["generated_at"] == "2026-12-21T10:00:00+00:00"

    assert v1["is_active"] is False
    assert v1["prompt"] == "First take prompt"


def test_approve_take_promotes_atomically_and_updates_canonical_sidecar(
    tmp_path: Path, monkeypatch
) -> None:
    client, canonical_dir = _setup_temp_workspace(tmp_path, monkeypatch)

    res = client.post("/api/shots/sh003/takes/v001/approve")
    assert res.status_code == 200, res.text
    approved = res.json()

    assert approved["take"] == "v001"
    assert approved["is_active"] is True
    assert approved["approved"] is True
    assert approved["approved_at"]
    assert approved["canonical_video_url"] == "/media/outputs/sh003/video/sh003_omni.mp4"

    # Canonical MP4 and JSON were atomically updated to v001
    assert (canonical_dir / "sh003_omni.mp4").read_bytes() == b"MP4_V1_BYTES"
    canonical_meta = json.loads((canonical_dir / "sh003_omni.json").read_text(encoding="utf-8"))
    assert canonical_meta["take"] == "v001"
    assert canonical_meta["approved"] is True
    assert canonical_meta["approved_at"] == approved["approved_at"]
    assert canonical_meta["prompt"] == "First take prompt"

    # Subsequent GET /takes reflects v001 as active and v002 as inactive
    res_after = client.get("/api/shots/sh003/takes")
    assert res_after.status_code == 200
    after_takes = {t["take"]: t for t in res_after.json()["takes"]}
    assert after_takes["v001"]["is_active"] is True
    assert after_takes["v001"]["approved"] is True
    assert after_takes["v002"]["is_active"] is False
    assert after_takes["v002"]["approved"] is False


def test_approve_take_rejects_missing_or_invalid_take(
    tmp_path: Path, monkeypatch
) -> None:
    client, _ = _setup_temp_workspace(tmp_path, monkeypatch)

    bad = client.post("/api/shots/sh003/takes/not-a-take/approve")
    assert bad.status_code == 400

    missing = client.post("/api/shots/sh003/takes/v099/approve")
    assert missing.status_code == 404


def _setup_snapshot_workspace(tmp_path: Path, monkeypatch) -> tuple[TestClient, Path]:
    """Workspace with a manifest prompt, a keyframe, and omni / edit / external take records."""
    manifest_path = tmp_path / "pipeline" / "manifest.json"
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(
        json.dumps(
            {
                "global_prompt_suffix": "Clean foreheads.",
                "shots": [
                    {
                        "shot_id": "sh019",
                        "sequence_order": 19,
                        "speaker": "None",
                        "video": {
                            "duration_sec": 4,
                            "prompt": "Arjuna releases the arrow.",
                            "first_frame": "refs/shots/sh019_start.png",
                        },
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    frame = tmp_path / "refs" / "shots" / "sh019_start.png"
    frame.parent.mkdir(parents=True, exist_ok=True)
    frame.write_bytes(b"ORIGINAL_FRAME")
    original_sha = app_mod.compute_file_sha256(frame)

    takes_dir = tmp_path / "outputs" / "sh019" / "video" / "takes"
    takes_dir.mkdir(parents=True, exist_ok=True)

    def write_take(label: str, meta: dict) -> None:
        (takes_dir / f"sh019_omni_{label}.mp4").write_bytes(label.encode())
        (takes_dir / f"sh019_omni_{label}.json").write_text(json.dumps(meta), encoding="utf-8")

    frame_assets = {
        "first_frame": {"path": "refs/shots/sh019_start.png", "sha256": original_sha},
        "last_frame": None,
    }
    write_take(
        "v001",
        {
            "take": "v001",
            "model": "gemini-omni-1.2-flash",
            "prompt": "Arjuna holds, then releases the arrow. Clean foreheads.",
            "prompt_source": "manifest.json",
            "first_frame": "refs/shots/sh019_start.png",
            "image_assets": frame_assets,
        },
    )
    write_take(
        "v002",
        {
            "take": "v002",
            "model": "gemini-omni-1.2-flash",
            "prompt": "Arjuna releases the arrow. Clean foreheads.",
            "prompt_source": "sh019_prompt.json",
            "first_frame": "refs/shots/sh019_start.png",
            "image_assets": frame_assets,
        },
    )
    write_take(
        "v003",
        {
            "take": "v003",
            "model": "gemini-omni-1.2-flash",
            "prompt": "Arjuna releases the arrow. Clean foreheads.",
            "prompt_source": "omni_video_edit_v002",
            "parent_take": "v002",
            "edit_prompt": "Remove the forehead marking. Keep everything else the same.",
        },
    )
    write_take(
        "v004",
        {
            "take": "v004",
            "model": "seedance",
            "prompt": "Arjuna releases the arrow. Clean foreheads.",
            "prompt_source": "seedance_external",
        },
    )

    canonical_dir = tmp_path / "outputs" / "sh019" / "video"
    (canonical_dir / "sh019_omni.mp4").write_bytes(b"v002")
    (canonical_dir / "sh019_omni.json").write_text(
        json.dumps({"take": "v002", "approved": True}), encoding="utf-8"
    )

    monkeypatch.setattr(app_mod, "MANIFEST_PATH", manifest_path)
    monkeypatch.setattr(app_mod, "OUTPUTS_DIR", tmp_path / "outputs")
    return TestClient(app_mod.app), frame


def test_takes_expose_current_prompt_and_per_take_match(tmp_path: Path, monkeypatch) -> None:
    client, _ = _setup_snapshot_workspace(tmp_path, monkeypatch)

    data = client.get("/api/shots/sh019/takes").json()
    assert data["current_prompt"] == "Arjuna releases the arrow. Clean foreheads."

    takes = {t["take"]: t for t in data["takes"]}
    assert takes["v001"]["prompt_matches_current"] is False
    assert takes["v002"]["prompt_matches_current"] is True


def test_takes_classify_kind_and_expose_edit_details(tmp_path: Path, monkeypatch) -> None:
    client, _ = _setup_snapshot_workspace(tmp_path, monkeypatch)

    takes = {t["take"]: t for t in client.get("/api/shots/sh019/takes").json()["takes"]}
    assert takes["v002"]["kind"] == "omni"
    assert takes["v003"]["kind"] == "edit"
    assert takes["v003"]["parent_take"] == "v002"
    assert takes["v003"]["edit_prompt"].startswith("Remove the forehead marking")
    assert takes["v004"]["kind"] == "external"
    assert takes["v004"]["model"] == "seedance"


def test_take_frames_flag_keyframe_changed_since_render(tmp_path: Path, monkeypatch) -> None:
    client, frame = _setup_snapshot_workspace(tmp_path, monkeypatch)

    takes = {t["take"]: t for t in client.get("/api/shots/sh019/takes").json()["takes"]}
    first = takes["v002"]["first_frame"]
    assert first["path"] == "refs/shots/sh019_start.png"
    assert first["exists"] is True
    assert first["changed_since_render"] is False
    assert takes["v002"]["last_frame"] is None

    frame.write_bytes(b"REPLACED_FRAME_CONTENT")
    takes_after = {t["take"]: t for t in client.get("/api/shots/sh019/takes").json()["takes"]}
    assert takes_after["v002"]["first_frame"]["changed_since_render"] is True


def test_approve_take_leaves_take_record_untouched(tmp_path: Path, monkeypatch) -> None:
    client, _ = _setup_temp_workspace(tmp_path, monkeypatch)
    take_json = tmp_path / "outputs" / "sh003" / "video" / "takes" / "sh003_omni_v001.json"
    before = take_json.read_bytes()

    res = client.post("/api/shots/sh003/takes/v001/approve")
    assert res.status_code == 200, res.text

    assert take_json.read_bytes() == before
    assert "approved" not in json.loads(before)
