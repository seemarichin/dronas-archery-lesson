"""Unit and API tests for Clean & Upres Frame (Nano Banana Pro) workflow."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

import pipeline.frame_upres as frame_upres
from pipeline.frame_upres import (
    DEFAULT_CLEAN_UPRES_PROMPT,
    extract_and_clean_frame,
    save_cleaned_keyframe,
)
import server.app as app_mod

# Valid 1x1 PNG bytes so Pillow (if installed) can open/save cleanly
TINY_PNG_BYTES = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\xcf\xc0"
    b"\x00\x00\x03\x01\x01\x00\x18\xdd\x8d\xb0\x00\x00\x00\x00IEND\xaeB`\x82"
)


def _mock_ffmpeg_write_png(cmd, *args, **kwargs):
    """Fake subprocess.run for ffmpeg that writes TINY_PNG_BYTES to the output path."""
    dest = Path(cmd[-1])
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(TINY_PNG_BYTES)
    return MagicMock(returncode=0, stdout="", stderr="")


def _setup_temp_repo(tmp_path: Path, shot_id: str = "sh003") -> tuple[Path, Path, Path]:
    manifest_path = tmp_path / "pipeline" / "manifest.json"
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(
        json.dumps(
            {
                "shots": [
                    {
                        "shot_id": shot_id,
                        "sequence_order": 3,
                        "video": {
                            "duration_sec": 4,
                            "aspect_ratio": "16:9",
                            "first_frame": "refs/shots/old_first.jpeg",
                            "last_frame": "",
                        },
                    }
                ]
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    outputs_dir = tmp_path / "outputs"
    take_mp4 = outputs_dir / shot_id / "video" / "takes" / f"{shot_id}_omni_v002.mp4"
    take_mp4.parent.mkdir(parents=True, exist_ok=True)
    take_mp4.write_bytes(b"FAKE_TAKE_MP4")

    return manifest_path, outputs_dir, take_mp4


def test_extract_and_clean_frame_uses_ffmpeg_and_nano_banana_with_default_and_override_prompt(
    tmp_path: Path,
) -> None:
    _, outputs_dir, take_mp4 = _setup_temp_repo(tmp_path, "sh003")

    with patch.object(frame_upres.shutil, "which", return_value="ffmpeg"), patch.object(
        frame_upres.subprocess, "run", side_effect=_mock_ffmpeg_write_png
    ) as m_ff, patch.object(
        frame_upres, "call_nano_banana_upres", return_value=TINY_PNG_BYTES
    ) as m_nb:
        res_default = extract_and_clean_frame(
            take_path=take_mp4,
            shot_id="sh003",
            timestamp_sec=1.75,
            outputs_dir=outputs_dir,
            repo_root=tmp_path,
        )

    # Verify ffmpeg seek argument & Nano Banana call with default prompt
    ff_cmd = m_ff.call_args[0][0]
    assert "-ss" in ff_cmd and "1.750" in ff_cmd
    assert m_nb.call_args.kwargs["prompt"] == DEFAULT_CLEAN_UPRES_PROMPT
    assert "human characters" in DEFAULT_CLEAN_UPRES_PROMPT.lower()
    assert "wooden bird" in DEFAULT_CLEAN_UPRES_PROMPT.lower()
    assert "painted dots" in DEFAULT_CLEAN_UPRES_PROMPT.lower()
    assert res_default["preview_url"].startswith("/media/outputs/sh003/prep/clean_previews/")
    assert res_default["temp_path"].startswith("outputs/sh003/prep/clean_previews/")
    assert (tmp_path / res_default["temp_path"]).exists()

    # Verify custom prompt override + frame_index mode
    with patch.object(frame_upres.shutil, "which", return_value="ffmpeg"), patch.object(
        frame_upres.subprocess, "run", side_effect=_mock_ffmpeg_write_png
    ) as m_ff2, patch.object(
        frame_upres, "call_nano_banana_upres", return_value=TINY_PNG_BYTES
    ) as m_nb2:
        res_custom = extract_and_clean_frame(
            take_path="/media/outputs/sh003/video/takes/sh003_omni_v002.mp4",
            shot_id="sh003",
            frame_index=12,
            prompt="Custom prompt override",
            outputs_dir=outputs_dir,
            repo_root=tmp_path,
        )

    ff_cmd2 = m_ff2.call_args[0][0]
    assert "-vf" in ff_cmd2 and "select=eq(n\\,12)" in ff_cmd2
    assert m_nb2.call_args.kwargs["prompt"] == "Custom prompt override"
    assert res_custom["prompt"] == "Custom prompt override"


def test_save_cleaned_keyframe_first_and_last_slots_and_manifest_update(
    tmp_path: Path,
) -> None:
    manifest_path, outputs_dir, _ = _setup_temp_repo(tmp_path, "sh003")
    frames_dir = tmp_path / "refs" / "frames"

    temp_preview = outputs_dir / "sh003" / "prep" / "clean_previews" / "sh003_clean_abc.png"
    temp_preview.parent.mkdir(parents=True, exist_ok=True)
    temp_preview.write_bytes(TINY_PNG_BYTES)

    # 1. Save as first_frame -> new versioned file and manifest updated
    saved_first = save_cleaned_keyframe(
        shot_id="sh003",
        temp_path="outputs/sh003/prep/clean_previews/sh003_clean_abc.png",
        slot="first_frame",
        update_manifest=True,
        manifest_path=manifest_path,
        frames_dir=frames_dir,
        repo_root=tmp_path,
    )
    assert saved_first["path"] == "refs/frames/sh003/start/sh003_start_v001.png"
    assert saved_first["version"] == "v001"
    assert saved_first["manifest_updated"] is True
    assert (frames_dir / "sh003" / "start" / "sh003_start_v001.png").read_bytes() == TINY_PNG_BYTES

    manifest_after_first = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert (
        manifest_after_first["shots"][0]["video"]["first_frame"]
        == "refs/frames/sh003/start/sh003_start_v001.png"
    )

    # 2. Save as last_frame -> separate end history
    saved_last = save_cleaned_keyframe(
        shot_id="sh003",
        temp_path="outputs/sh003/prep/clean_previews/sh003_clean_abc.png",
        slot="last_frame",
        update_manifest=True,
        manifest_path=manifest_path,
        frames_dir=frames_dir,
        repo_root=tmp_path,
    )
    assert saved_last["path"] == "refs/frames/sh003/end/sh003_end_v001.png"
    assert saved_last["manifest_updated"] is True

    manifest_after_last = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert (
        manifest_after_last["shots"][0]["video"]["last_frame"]
        == "refs/frames/sh003/end/sh003_end_v001.png"
    )

    # 3. A different image becomes v002; v001 is left untouched
    temp_preview.write_bytes(TINY_PNG_BYTES + b"\x00changed")
    saved_v2 = save_cleaned_keyframe(
        shot_id="sh003",
        temp_path="outputs/sh003/prep/clean_previews/sh003_clean_abc.png",
        slot="first_frame",
        manifest_path=manifest_path,
        frames_dir=frames_dir,
        repo_root=tmp_path,
    )
    assert saved_v2["version"] == "v002"
    assert (frames_dir / "sh003" / "start" / "sh003_start_v001.png").read_bytes() == TINY_PNG_BYTES


def test_api_clean_frame_and_save_keyframe_endpoints(tmp_path: Path, monkeypatch) -> None:
    manifest_path, outputs_dir, _ = _setup_temp_repo(tmp_path, "sh003")
    refs_dir = tmp_path / "refs"
    refs_dir.mkdir(parents=True, exist_ok=True)

    monkeypatch.setattr(app_mod, "ROOT", tmp_path)
    monkeypatch.setattr(app_mod, "MANIFEST_PATH", manifest_path)
    monkeypatch.setattr(app_mod, "OUTPUTS_DIR", outputs_dir)
    monkeypatch.setattr(app_mod, "REFS_DIR", refs_dir)
    monkeypatch.setattr(app_mod, "FRAMES_DIR", refs_dir / "frames")
    client = TestClient(app_mod.app)

    # 1. Path traversal rejected
    bad = client.post(
        "/api/shots/sh003/clean-frame",
        json={"take_path": "../pipeline/manifest.json", "timestamp_sec": 0.5},
    )
    assert bad.status_code == 400

    # 2. POST /api/shots/sh003/clean-frame extracts + cleans and returns preview_url + temp_path
    with patch.object(frame_upres.shutil, "which", return_value="ffmpeg"), patch.object(
        frame_upres.subprocess, "run", side_effect=_mock_ffmpeg_write_png
    ), patch.object(
        frame_upres, "call_nano_banana_upres", return_value=TINY_PNG_BYTES
    ):
        r_clean = client.post(
            "/api/shots/sh003/clean-frame",
            json={
                "take_path": "/media/outputs/sh003/video/takes/sh003_omni_v002.mp4",
                "timestamp_sec": 2.25,
            },
        )
    assert r_clean.status_code == 200, r_clean.text
    clean_data = r_clean.json()
    assert clean_data["preview_url"].startswith("/media/outputs/sh003/prep/clean_previews/")
    assert clean_data["temp_path"].startswith("outputs/sh003/prep/clean_previews/")

    # 3. POST /api/shots/sh003/save-keyframe stores a versioned end frame & updates manifest
    r_save = client.post(
        "/api/shots/sh003/save-keyframe",
        json={
            "temp_path": clean_data["temp_path"],
            "slot": "last_frame",
            "update_manifest": True,
        },
    )
    assert r_save.status_code == 200, r_save.text
    save_data = r_save.json()
    assert save_data["path"] == "refs/frames/sh003/end/sh003_end_v001.png"
    assert save_data["manifest_updated"] is True
    assert save_data["shot"]["video"]["last_frame"] == "refs/frames/sh003/end/sh003_end_v001.png"
    assert (refs_dir / "frames" / "sh003" / "end" / "sh003_end_v001.png").exists()

    # 4. The version record keeps where the frame came from (take + timestamp + prompt)
    record = json.loads(
        (refs_dir / "frames" / "sh003" / "end" / "sh003_end_v001.json").read_text(encoding="utf-8")
    )
    assert record["source"]["type"] == "clean_upres"
    assert record["source"]["take"] == "v002"
    assert record["source"]["timestamp_sec"] is not None
    assert record["source"]["prompt"] == DEFAULT_CLEAN_UPRES_PROMPT


def test_extract_and_clean_frame_clamps_timestamp_at_or_past_duration(
    tmp_path: Path,
) -> None:
    _, outputs_dir, take_mp4 = _setup_temp_repo(tmp_path, "sh003")

    calls: list[list[str]] = []

    def fake_run(cmd, *args, **kwargs):
        calls.append(list(cmd))
        if "ffprobe" in str(cmd[0]):
            return MagicMock(returncode=0, stdout="5.000\n", stderr="")
        return _mock_ffmpeg_write_png(cmd, *args, **kwargs)

    with patch.object(
        frame_upres.shutil, "which", side_effect=lambda name: name
    ), patch.object(
        frame_upres.subprocess, "run", side_effect=fake_run
    ), patch.object(
        frame_upres, "call_nano_banana_upres", return_value=TINY_PNG_BYTES
    ):
        res_exact_end = extract_and_clean_frame(
            take_path=take_mp4,
            shot_id="sh003",
            timestamp_sec=5.0,
            outputs_dir=outputs_dir,
            repo_root=tmp_path,
        )
        res_past_end = extract_and_clean_frame(
            take_path=take_mp4,
            shot_id="sh003",
            timestamp_sec=8.25,
            outputs_dir=outputs_dir,
            repo_root=tmp_path,
        )

    assert res_exact_end["timestamp_sec"] == 4.9
    assert res_past_end["timestamp_sec"] == 4.9
    ffmpeg_calls = [c for c in calls if c[0] == "ffmpeg"]
    assert len(ffmpeg_calls) == 2
    for ff_cmd in ffmpeg_calls:
        assert "-ss" in ff_cmd and "4.900" in ff_cmd


def test_extract_frame_png_falls_back_to_sseof_when_ss_produces_empty_output(
    tmp_path: Path,
) -> None:
    _, _, take_mp4 = _setup_temp_repo(tmp_path, "sh003")
    dest_png = tmp_path / "out.png"
    seen_cmds: list[list[str]] = []

    def fake_ffmpeg(cmd, *args, **kwargs):
        seen_cmds.append(list(cmd))
        if "-ss" in cmd:
            # Simulate ffmpeg encoding 0 frames at EOF
            return MagicMock(returncode=0, stdout="", stderr="Output file is empty, nothing was encoded")
        return _mock_ffmpeg_write_png(cmd, *args, **kwargs)

    with patch.object(frame_upres.shutil, "which", return_value="ffmpeg"), patch.object(
        frame_upres.subprocess, "run", side_effect=fake_ffmpeg
    ):
        final_cmd = frame_upres.extract_frame_png(take_mp4, dest_png, time_spec="5.000")

    assert dest_png.exists() and dest_png.read_bytes() == TINY_PNG_BYTES
    assert len(seen_cmds) == 2
    assert "-ss" in seen_cmds[0]
    assert "-sseof" in final_cmd and "-0.1" in final_cmd
