"""Unit and integration tests for pipeline/assemble.py and POST /api/assemble."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from pipeline.assemble import (
    DEFAULT_CROSSFADE_SEC,
    assemble_movie,
    build_normalize_command,
    build_xfade_filtergraph,
    escape_drawtext_text,
    parse_resolution,
    probe_clip,
    sort_manifest_shots,
)
import server.app as app_mod


def test_parse_resolution_valid_and_invalid() -> None:
    assert parse_resolution("1280x720") == (1280, 720, "1280x720")
    assert parse_resolution(" 1920X1080 ") == (1920, 1080, "1920x1080")
    assert parse_resolution("3840x2160") == (3840, 2160, "3840x2160")

    for bad in ["720p", "1280x721", "10x10", "abc", ""]:
        with pytest.raises(ValueError):
            parse_resolution(bad)


def test_sort_manifest_shots_orders_by_sequence_order() -> None:
    manifest = {
        "shots": [
            {"shot_id": "sh010", "sequence_order": 10},
            {"shot_id": "sh002", "sequence_order": 2},
            {"shot_id": "sh_no_seq"},
            {"shot_id": "sh003", "sequence_order": 3},
        ]
    }
    ordered = [s["shot_id"] for s in sort_manifest_shots(manifest)]
    assert ordered == ["sh002", "sh003", "sh010", "sh_no_seq"]


def test_escape_drawtext_and_normalize_commands() -> None:
    escaped = escape_drawtext_text("sh002 | v003 | 00:09 - 00:21")
    assert "\\:" in escaped

    cmd_master_silent = build_normalize_command(
        ffmpeg_bin="ffmpeg",
        input_mp4=Path("in.mp4"),
        output_mp4=Path("out.mp4"),
        width=1280,
        height=720,
        has_audio=False,
        duration_sec=3.0,
        mode="master",
    )
    assert "anullsrc=channel_layout=stereo:sample_rate=48000" in " ".join(cmd_master_silent)
    assert "drawtext=" not in " ".join(cmd_master_silent)

    cmd_review_audio = build_normalize_command(
        ffmpeg_bin="ffmpeg",
        input_mp4=Path("in.mp4"),
        output_mp4=Path("out.mp4"),
        width=1920,
        height=1080,
        has_audio=True,
        duration_sec=4.0,
        mode="review",
        slate_text="sh002 | v003 | 00:09 - 00:21",
    )
    joined = " ".join(cmd_review_audio)
    assert "loudnorm=" in joined
    assert "drawtext=" in joined
    assert "fps=24" in joined
    assert "format=yuv420p" in joined


@pytest.mark.skipif(
    not (shutil.which("ffmpeg") and shutil.which("ffprobe")),
    reason="ffmpeg/ffprobe required for integration test",
)
def test_assemble_movie_end_to_end_mixed_audio_and_strict_mode(tmp_path: Path) -> None:
    ffmpeg = shutil.which("ffmpeg")
    ffprobe = shutil.which("ffprobe")
    assert ffmpeg and ffprobe

    outputs_dir = tmp_path / "outputs"
    sh1_dir = outputs_dir / "sh001" / "video"
    sh2_dir = outputs_dir / "sh002" / "video"
    sh1_dir.mkdir(parents=True)
    sh2_dir.mkdir(parents=True)

    # sh001: 640x360 @ 30fps WITH audio
    subprocess.run(
        [
            ffmpeg, "-y",
            "-f", "lavfi", "-i", "color=c=navy:s=640x360:d=1:r=30",
            "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=44100:duration=1",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
            str(sh1_dir / "sh001_omni.mp4"),
        ],
        check=True,
        capture_output=True,
    )
    (sh1_dir / "sh001_omni.json").write_text(
        json.dumps({"shot_id": "sh001", "take": "v002", "approved": True}),
        encoding="utf-8",
    )

    # sh002: 480x270 @ 25fps VIDEO-ONLY (no audio stream)
    subprocess.run(
        [
            ffmpeg, "-y",
            "-f", "lavfi", "-i", "color=c=goldenrod:s=480x270:d=1:r=25",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-an",
            str(sh2_dir / "sh002_omni.mp4"),
        ],
        check=True,
        capture_output=True,
    )
    (sh2_dir / "sh002_omni.json").write_text(
        json.dumps({"shot_id": "sh002", "take": "v001", "approved": True}),
        encoding="utf-8",
    )

    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(
        json.dumps(
            {
                "shots": [
                    {"shot_id": "sh002", "sequence_order": 2, "timecode": "00:01 - 00:02"},
                    {"shot_id": "sh003_missing", "sequence_order": 3},
                    {"shot_id": "sh001", "sequence_order": 1, "timecode": "00:00 - 00:01"},
                ]
            }
        ),
        encoding="utf-8",
    )

    # Strict mode must fail because sh003_missing has no clip
    with pytest.raises(FileNotFoundError, match="sh003_missing"):
        assemble_movie(
            manifest_path=manifest_path,
            outputs_dir=outputs_dir,
            mode="master",
            resolution="640x360",
            strict=True,
        )

    # Review mode skips missing clip cleanly and produces normalized output + sidecar
    summary = assemble_movie(
        manifest_path=manifest_path,
        outputs_dir=outputs_dir,
        mode="review",
        resolution="640x360",
        strict=False,
    )

    out_mp4 = outputs_dir / "final" / "hastinapur_review_640x360.mp4"
    out_json = outputs_dir / "final" / "hastinapur_review_640x360.json"
    assert out_mp4.exists()
    assert out_json.exists()
    assert summary["mode"] == "review"
    assert summary["shot_count"] == 2
    assert summary["skipped_shots"] == ["sh003_missing"]
    assert [s["shot_id"] for s in summary["shots"]] == ["sh001", "sh002"]
    assert [s["take"] for s in summary["shots"]] == ["v002", "v001"]
    assert summary["total_duration_sec"] >= 1.8

    probed = probe_clip(out_mp4, ffprobe)
    assert probed["has_audio"] is True
    assert probed["width"] == 640 and probed["height"] == 360


def test_api_assemble_endpoint(tmp_path: Path, monkeypatch) -> None:
    final_dir = tmp_path / "outputs" / "final"
    final_dir.mkdir(parents=True)
    mp4 = final_dir / "hastinapur_review_1280x720.mp4"
    sidecar_path = final_dir / "hastinapur_review_1280x720.json"
    mp4.write_bytes(b"fake-mp4")
    sidecar_data = {
        "mode": "review",
        "resolution": "1280x720",
        "shot_count": 2,
        "total_duration_sec": 8.0,
        "skipped_shots": [],
        "shots": [],
    }
    sidecar_path.write_text(json.dumps(sidecar_data), encoding="utf-8")

    monkeypatch.setattr(app_mod, "OUTPUTS_DIR", tmp_path / "outputs")
    client = TestClient(app_mod.app)

    bad_res = client.post("/api/assemble", json={"mode": "master", "resolution": "bad"})
    assert bad_res.status_code == 400

    fake_proc = MagicMock(returncode=0, stdout="[DONE] ok\n", stderr="")
    with patch.object(app_mod.subprocess, "run", return_value=fake_proc) as m_run:
        res = client.post(
            "/api/assemble",
            json={"mode": "review", "resolution": "1280x720"},
        )
        assert res.status_code == 200, res.text
        data = res.json()
        assert data["mode"] == "review"
        assert data["resolution"] == "1280x720"
        assert data["returncode"] == 0
        assert data["video_url"] == "/media/outputs/final/hastinapur_review_1280x720.mp4"
        assert data["summary"]["shot_count"] == 2
        cmd = m_run.call_args[0][0]
        assert "--mode" in cmd and "review" in cmd and "--res" in cmd and "1280x720" in cmd


def test_build_xfade_filtergraph_offsets_and_syntax() -> None:
    assert DEFAULT_CROSSFADE_SEC == 0.12
    script, fades, offsets = build_xfade_filtergraph([4.0, 3.0, 5.0], 0.12)

    assert fades == [0.12, 0.12]
    assert offsets == [3.88, 6.76]
    assert "xfade=transition=fade:duration=0.120:offset=3.880[vx1]" in script
    assert "xfade=transition=fade:duration=0.120:offset=6.760[vout]" in script
    assert "acrossfade=d=0.120:c1=tri:c2=tri[ax1]" in script
    assert "acrossfade=d=0.120:c1=tri:c2=tri[aout]" in script

    # Clamps safely on very short clips
    _, short_fades, short_offsets = build_xfade_filtergraph([0.2, 0.2], 0.12)
    assert short_fades == [0.08]
    assert short_offsets == [0.12]


@pytest.mark.skipif(
    not (shutil.which("ffmpeg") and shutil.which("ffprobe")),
    reason="ffmpeg/ffprobe required for integration test",
)
def test_assemble_normalizes_1080p_into_720p_and_applies_crossfade_vs_hard_cut(
    tmp_path: Path,
) -> None:
    ffmpeg = shutil.which("ffmpeg")
    ffprobe = shutil.which("ffprobe")
    assert ffmpeg and ffprobe

    outputs_dir = tmp_path / "outputs"
    s1_dir = outputs_dir / "sh014" / "video"
    s2_dir = outputs_dir / "sh022" / "video"
    s1_dir.mkdir(parents=True)
    s2_dir.mkdir(parents=True)

    # sh014 at 1280x720 @ 24fps
    subprocess.run(
        [
            ffmpeg, "-y",
            "-f", "lavfi", "-i", "color=c=navy:s=1280x720:d=1.5:r=24",
            "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=1.5",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
            str(s1_dir / "sh014_omni.mp4"),
        ],
        check=True,
        capture_output=True,
    )
    # sh022 at 1920x1080 @ 30fps (simulating mismatched resolution & fps)
    subprocess.run(
        [
            ffmpeg, "-y",
            "-f", "lavfi", "-i", "color=c=darkred:s=1920x1080:d=1.5:r=30",
            "-f", "lavfi", "-i", "sine=frequency=660:sample_rate=48000:duration=1.5",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
            str(s2_dir / "sh022_omni.mp4"),
        ],
        check=True,
        capture_output=True,
    )

    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(
        json.dumps(
            {
                "shots": [
                    {"shot_id": "sh014", "sequence_order": 14},
                    {"shot_id": "sh022", "sequence_order": 22},
                ]
            }
        ),
        encoding="utf-8",
    )

    # 1. Default crossfade (0.12s) normalized to 1280x720
    xfade_summary = assemble_movie(
        manifest_path=manifest_path,
        outputs_dir=outputs_dir,
        mode="master",
        resolution="1280x720",
    )
    out_mp4 = outputs_dir / "final" / "hastinapur_master_1280x720.mp4"
    probed = probe_clip(out_mp4, ffprobe)
    assert probed["width"] == 1280 and probed["height"] == 720
    assert probed["has_audio"] is True
    assert xfade_summary["crossfade_sec"] == 0.12
    assert xfade_summary["shots"][1]["crossfade_in_sec"] == 0.12

    # 2. Hard cuts (crossfade_sec=0) should be ~0.12s longer than crossfaded cut
    hard_summary = assemble_movie(
        manifest_path=manifest_path,
        outputs_dir=outputs_dir,
        mode="master",
        resolution="1280x720",
        crossfade_sec=0.0,
    )
    assert hard_summary["crossfade_sec"] == 0.0
    assert hard_summary["total_duration_sec"] > xfade_summary["total_duration_sec"] + 0.05
