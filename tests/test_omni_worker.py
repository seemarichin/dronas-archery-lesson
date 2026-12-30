"""Focused unit tests for pure logic in pipeline/omni_worker.py."""

from __future__ import annotations

import json
import re
from pathlib import Path
from unittest.mock import patch

import pytest

import pipeline.omni_worker as omni_worker
from pipeline.omni_worker import (
    COST_PER_SEC_USD,
    build_input_parts,
    clamp_duration_sec,
    compute_hash,
    estimate_cost_usd,
    get_next_take_version,
    normalize_resolution,
    process_shot_video,
)


class TestComputeHash:
    def test_deterministic_and_12_char_hex(self) -> None:
        payload_a = {"shot_id": "sh003", "prompt": "Sunrise", "duration_sec": 5}
        payload_b = {"duration_sec": 5, "prompt": "Sunrise", "shot_id": "sh003"}

        digest_a = compute_hash(payload_a)
        digest_b = compute_hash(payload_b)

        assert digest_a == digest_b
        assert len(digest_a) == 12
        assert re.fullmatch(r"[0-9a-f]{12}", digest_a)

    def test_changes_when_any_field_changes(self) -> None:
        base = {
            "shot_id": "sh003",
            "prompt": "Sunrise over Hastinapur",
            "duration_sec": 5,
            "resolution": "720p",
            "reference_images": ["refs/a.png"],
        }
        base_hash = compute_hash(base)

        assert compute_hash({**base, "prompt": "Sunset over Hastinapur"}) != base_hash
        assert compute_hash({**base, "duration_sec": 6}) != base_hash
        assert compute_hash({**base, "resolution": "1080p"}) != base_hash
        assert compute_hash({**base, "reference_images": ["refs/b.png"]}) != base_hash


class TestClampDurationSec:
    @pytest.mark.parametrize("raw", [None, "", "   "])
    def test_defaults_to_10_when_missing_or_empty(self, raw) -> None:
        assert clamp_duration_sec(raw) == (10, False)

    @pytest.mark.parametrize(
        ("raw", "expected"),
        [
            ("4s", (4, False)),
            (" 7S ", (7, False)),
            (4.6, (5, False)),
            ("4.6s", (5, False)),
            (3, (3, False)),
            (15, (15, False)),
        ],
    )
    def test_parses_strings_and_floats(self, raw, expected) -> None:
        assert clamp_duration_sec(raw) == expected

    @pytest.mark.parametrize("raw", [0, 1, 2, 2.4, "1s", -5])
    def test_clamps_below_3_up_to_3(self, raw) -> None:
        assert clamp_duration_sec(raw) == (3, True)
        assert clamp_duration_sec(raw, has_two_frames=True) == (3, True)

    def test_clamps_above_15_for_single_frame(self) -> None:
        assert clamp_duration_sec(15, has_two_frames=False) == (15, False)
        assert clamp_duration_sec(16, has_two_frames=False) == (15, True)
        assert clamp_duration_sec("25s", has_two_frames=False) == (15, True)

    def test_clamps_above_10_for_two_frames(self) -> None:
        assert clamp_duration_sec(10, has_two_frames=True) == (10, False)
        assert clamp_duration_sec(11, has_two_frames=True) == (10, True)
        assert clamp_duration_sec(15, has_two_frames=True) == (10, True)


class TestResolutionAndCost:
    @pytest.mark.parametrize(
        ("raw", "expected"),
        [
            (None, "720p"),
            ("", "720p"),
            ("360p", "360p"),
            ("720p", "720p"),
            ("1080P", "1080p"),
            (" 4K ", "4k"),
        ],
    )
    def test_normalize_valid_resolutions(self, raw, expected) -> None:
        assert normalize_resolution(raw) == expected

    @pytest.mark.parametrize("bad", ["480p", "2k", "8k", "ultra"])
    def test_normalize_invalid_resolution_raises(self, bad: str) -> None:
        with pytest.raises(ValueError, match="Unsupported resolution"):
            normalize_resolution(bad)

    @pytest.mark.parametrize("resolution", ["360p", "720p", "1080p", "4k"])
    @pytest.mark.parametrize("duration_sec", [3, 5, 10, 15])
    def test_estimate_cost_matches_rate_table(self, resolution: str, duration_sec: int) -> None:
        expected = round(duration_sec * COST_PER_SEC_USD[resolution], 4)
        assert estimate_cost_usd(duration_sec, resolution) == expected


class TestGetNextTakeVersion:
    def test_returns_v001_when_takes_dir_missing_or_empty(self, tmp_path) -> None:
        video_dir = tmp_path / "outputs" / "sh003" / "video"

        label, video_path, meta_path = get_next_take_version(video_dir, "sh003")
        assert label == "v001"
        assert video_path == video_dir / "takes" / "sh003_omni_v001.mp4"
        assert meta_path == video_dir / "takes" / "sh003_omni_v001.json"

        # Same when takes/ exists but is empty
        (video_dir / "takes").mkdir(parents=True)
        label2, video_path2, meta_path2 = get_next_take_version(video_dir, "sh003")
        assert (label2, video_path2, meta_path2) == (label, video_path, meta_path)

    def test_increments_past_highest_matching_mp4_and_ignores_unrelated_files(
        self, tmp_path
    ) -> None:
        video_dir = tmp_path / "outputs" / "sh003" / "video"
        takes_dir = video_dir / "takes"
        takes_dir.mkdir(parents=True)

        # Matching takes with a gap (v001 and v003)
        (takes_dir / "sh003_omni_v001.mp4").write_bytes(b"mp4")
        (takes_dir / "sh003_omni_v003.mp4").write_bytes(b"mp4")

        # Non-matching files that must be ignored
        (takes_dir / "sh003_omni_v999.json").write_text("{}", encoding="utf-8")
        (takes_dir / "sh004_omni_v010.mp4").write_bytes(b"mp4")
        (takes_dir / "sh003_omni_final.mp4").write_bytes(b"mp4")
        (takes_dir / "notes.txt").write_text("hi", encoding="utf-8")

        label, video_path, meta_path = get_next_take_version(video_dir, "sh003")
        assert label == "v004"
        assert video_path == takes_dir / "sh003_omni_v004.mp4"
        assert meta_path == takes_dir / "sh003_omni_v004.json"


class TestForceRerun:
    def _seed_existing_shot(self, tmp_path: Path, shot_id: str = "sh005") -> tuple[dict, Path, Path]:
        shot = {
            "shot_id": shot_id,
            "sequence_order": 5,
            "video": {
                "prompt": "Arjuna draws his bow in the banyan clearing.",
                "duration_sec": 4,
                "resolution": "720p",
                "aspect_ratio": "16:9",
                "strip_omni_vocals": True,
                "first_frame": None,
                "last_frame": None,
                "reference_images": [],
            },
        }
        outputs_dir = tmp_path / "outputs"
        # First dry-run computes the exact canonical input_hash
        first = process_shot_video(shot, outputs_dir=outputs_dir, live=False, force=False)
        video_dir = outputs_dir / shot_id / "video"
        video_dir.mkdir(parents=True, exist_ok=True)
        (video_dir / f"{shot_id}_omni.mp4").write_bytes(b"EXISTING_MP4")
        (video_dir / f"{shot_id}_omni.json").write_text(
            json.dumps({"shot_id": shot_id, "input_hash": first["input_hash"]}),
            encoding="utf-8",
        )
        manifest_path = tmp_path / "manifest.json"
        manifest_path.write_text(json.dumps({"shots": [shot]}), encoding="utf-8")
        return shot, outputs_dir, manifest_path

    def test_default_skips_existing_shot_and_force_true_reruns(self, tmp_path: Path) -> None:
        shot, outputs_dir, _ = self._seed_existing_shot(tmp_path, "sh005")

        # Default (force=False) skips unchanged shot
        skipped = process_shot_video(shot, outputs_dir=outputs_dir, live=False, force=False)
        assert skipped["status"] == "skipped"
        assert skipped["estimated_cost_usd"] == 0.0

        # force=True bypasses skip check and plans a fresh run
        forced = process_shot_video(shot, outputs_dir=outputs_dir, live=False, force=True)
        assert forced["status"] == "dry_run"
        assert forced["estimated_cost_usd"] > 0.0

    def test_cli_force_flag_forwarded_to_process_and_ensure_upscaled_1080p(
        self, tmp_path: Path, monkeypatch
    ) -> None:
        _, outputs_dir, manifest_path = self._seed_existing_shot(tmp_path, "sh005")
        monkeypatch.setattr(omni_worker, "OUTPUTS_DIR", outputs_dir)

        # Default CLI without --force passes force=False and skips
        with patch.object(
            omni_worker,
            "process_shot_video",
            wraps=omni_worker.process_shot_video,
        ) as m_proc:
            rc = omni_worker.main(["--manifest", str(manifest_path), "--shot", "sh005"])
            assert rc == 0
            assert m_proc.call_args.kwargs["force"] is False

        # CLI with --force --live --upres forwards force=True to both process_shot_video and ensure_upscaled_1080p
        with patch.object(
            omni_worker,
            "process_shot_video",
            return_value={"status": "done", "estimated_cost_usd": 0.278},
        ) as m_proc, patch(
            "pipeline.comfy_worker.ensure_upscaled_1080p",
            return_value={"status": "completed", "path": "video/sh005_omni_1080p.mp4", "prompt_id": "p1"},
        ) as m_upres:
            rc = omni_worker.main(
                ["--manifest", str(manifest_path), "--shot", "sh005", "--live", "--upres", "--force"]
            )
            assert rc == 0
            assert m_proc.call_args.kwargs["force"] is True
            assert m_upres.call_args.kwargs["force"] is True
            assert m_upres.call_args.kwargs["shot_id"] == "sh005"


class TestReferenceImagesWithKeyframes:
    def test_first_frame_set_omits_reference_images_and_warns(self, capsys, tmp_path: Path) -> None:
        uploaded: list[str] = []

        def fake_upload(_client, _types, ref: str):
            uploaded.append(ref)
            return f"uri://{ref}", "image/png"

        with patch.object(omni_worker, "upload_and_wait", side_effect=fake_upload):
            parts = build_input_parts(
                prompt="Wide shot of Hastinapur",
                first_frame="refs/start.png",
                last_frame=None,
                reference_images=["refs/char1.png", "refs/char2.png"],
                client=object(),
                types_mod=object(),
                shot_id="sh003",
            )

        out = capsys.readouterr().out
        assert (
            "[WARN] sh003: first_frame/last_frame is set; "
            "ignoring reference_images (2) for Omni payload."
        ) in out
        assert uploaded == ["refs/start.png"]
        image_uris = [p["uri"] for p in parts if p["type"] == "image"]
        assert image_uris == ["uri://refs/start.png"]

        # Also verify process_shot_video dry-run strips reference_images without mutating shot dict
        shot = {
            "shot_id": "sh003",
            "video": {
                "prompt": "Wide shot of Hastinapur",
                "duration_sec": 4,
                "first_frame": "refs/start.png",
                "last_frame": "",
                "reference_images": ["refs/char1.png", "refs/char2.png"],
            },
        }
        dry = process_shot_video(shot, outputs_dir=tmp_path / "outputs", live=False)
        dry_out = capsys.readouterr().out
        assert dry["reference_images"] == []
        assert shot["video"]["reference_images"] == ["refs/char1.png", "refs/char2.png"]
        assert (
            "[WARN] sh003: first_frame/last_frame is set; "
            "ignoring reference_images (2) for Omni payload."
        ) in dry_out

    def test_last_frame_set_omits_reference_images_and_warns(self, capsys) -> None:
        uploaded: list[str] = []

        def fake_upload(_client, _types, ref: str):
            uploaded.append(ref)
            return f"uri://{ref}", "image/png"

        with patch.object(omni_worker, "upload_and_wait", side_effect=fake_upload):
            parts = build_input_parts(
                prompt="Character turnaround",
                first_frame=None,
                last_frame="refs/end.png",
                reference_images=["refs/char1.png"],
                client=object(),
                types_mod=object(),
                shot_id="sh004",
            )

        out = capsys.readouterr().out
        assert (
            "[WARN] sh004: first_frame/last_frame is set; "
            "ignoring reference_images (1) for Omni payload."
        ) in out
        assert uploaded == ["refs/end.png"]
        image_uris = [p["uri"] for p in parts if p["type"] == "image"]
        assert image_uris == ["uri://refs/end.png"]

    def test_no_keyframes_keeps_reference_images_without_warning(self, capsys) -> None:
        uploaded: list[str] = []

        def fake_upload(_client, _types, ref: str):
            uploaded.append(ref)
            return f"uri://{ref}", "image/png"

        with patch.object(omni_worker, "upload_and_wait", side_effect=fake_upload):
            parts = build_input_parts(
                prompt="Action beat in forest",
                first_frame=None,
                last_frame=None,
                reference_images=["refs/char1.png", "refs/char2.png"],
                client=object(),
                types_mod=object(),
                shot_id="sh005",
            )

        out = capsys.readouterr().out
        assert "[WARN]" not in out
        assert uploaded == ["refs/char1.png", "refs/char2.png"]
        image_uris = [p["uri"] for p in parts if p["type"] == "image"]
        assert image_uris == ["uri://refs/char1.png", "uri://refs/char2.png"]


class TestLiveRunTimeouts:
    def test_api_dry_run_endpoint_returns_124_and_partial_logs_on_omni_timeout(
        self, tmp_path: Path, monkeypatch
    ) -> None:
        import subprocess
        from unittest.mock import MagicMock
        from fastapi.testclient import TestClient
        import server.app as server_app

        manifest_file = tmp_path / "manifest.json"
        manifest_file.write_text(
            json.dumps(
                {
                    "project": "test",
                    "shots": [
                        {
                            "shot_id": "sh011",
                            "sequence_order": 1,
                            "video": {
                                "duration_sec": 5,
                                "prompt": "Test shot",
                                "first_frame": "",
                                "last_frame": "",
                                "reference_images": [],
                            },
                        }
                    ],
                }
            ),
            encoding="utf-8",
        )
        monkeypatch.setattr(server_app, "MANIFEST_PATH", manifest_file)

        calls = {"n": 0}

        def fake_run(cmd, **kwargs):
            calls["n"] += 1
            if calls["n"] == 1:
                assert "-u" in cmd
                return MagicMock(returncode=0, stdout="[DONE] sh011 prompt built\n", stderr="")
            assert "--live" in cmd
            assert "--timeout" in cmd
            assert kwargs.get("timeout") == 330
            raise subprocess.TimeoutExpired(
                cmd=cmd,
                timeout=kwargs["timeout"],
                output=b"[UPLOAD] Ready: sh011_start.png (2.1s)\n[API ] sh011: calling gemini-omni-1.2-flash...\n",
                stderr=b"",
            )

        monkeypatch.setattr(server_app.subprocess, "run", fake_run)
        client = TestClient(server_app.app)
        resp = client.post("/api/shots/sh011/dry-run", json={"dry_run": False})
        assert resp.status_code == 200
        body = resp.json()
        assert body["returncode"] == 124
        assert body["mode"] == "live"
        assert "[API ] sh011: calling gemini-omni-1.2-flash..." in body["stdout"]
        assert "timed out after 330s" in body["stderr"]
