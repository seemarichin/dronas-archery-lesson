"""Unit tests for idempotent 1080p video upscaling in pipeline/comfy_worker.py."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import httpx
from fastapi.testclient import TestClient

import pipeline.comfy_worker as comfy_worker
from pipeline.comfy_worker import (
    ComfyConnectionError,
    ROOT,
    load_workflow_api_json,
    patch_video_upscale_workflow,
    upscale_video_1080p,
)
import server.app as app_mod

REAL_UPSCALE_WORKFLOW_PATH = ROOT / "comfyui" / "video_upscale_ultrasharp_1080p_api.json"


def _make_ffprobe_result(width: int, height: int) -> MagicMock:
    return MagicMock(
        returncode=0,
        stdout=json.dumps({"streams": [{"width": width, "height": height}]}),
        stderr="",
    )


def _setup_shot_fixture(tmp_path: Path, shot_id: str = "sh003") -> tuple[Path, Path, Path]:
    """Create a temp repo layout with workflows/video_upscale_ultrasharp_1080p_api.json and a shot dir."""
    wf_dst = tmp_path / "workflows" / "video_upscale_ultrasharp_1080p_api.json"
    wf_dst.parent.mkdir(parents=True, exist_ok=True)
    wf_dst.write_text(REAL_UPSCALE_WORKFLOW_PATH.read_text(encoding="utf-8"), encoding="utf-8")

    shot_dir = tmp_path / "outputs" / shot_id
    video_dir = shot_dir / "video"
    video_dir.mkdir(parents=True, exist_ok=True)
    source_video = video_dir / f"{shot_id}_omni.mp4"
    source_video.write_bytes(b"SOURCE_720P_MP4")
    return tmp_path, shot_dir, source_video


def test_patch_video_upscale_workflow_patches_exact_nodes() -> None:
    workflow = load_workflow_api_json(REAL_UPSCALE_WORKFLOW_PATH)
    original_video = workflow["1"]["inputs"]["video"]
    original_prefix = workflow["6"]["inputs"]["filename_prefix"]

    # Mutate copy fields first to confirm patch sets every target value explicitly
    workflow["21"]["inputs"]["model_name"] = "other_model.safetensors"
    workflow["23"]["inputs"]["upscale_method"] = "bilinear"
    workflow["23"]["inputs"]["width"] = 1280
    workflow["23"]["inputs"]["height"] = 720
    workflow["23"]["inputs"]["crop"] = "center"

    patched = patch_video_upscale_workflow(
        workflow,
        uploaded_video="uploaded_sh007.mp4",
        shot_id="sh007",
    )

    # Original dict untouched
    assert workflow["1"]["inputs"]["video"] == original_video
    assert workflow["6"]["inputs"]["filename_prefix"] == original_prefix

    # Exact node assertions
    assert patched["1"]["class_type"] == "VHS_LoadVideo"
    assert patched["1"]["inputs"]["video"] == "uploaded_sh007.mp4"

    assert patched["21"]["class_type"] == "UpscaleModelLoader"
    assert patched["21"]["inputs"]["model_name"] == "4x-UltraSharpV2_Lite.safetensors"

    assert patched["23"]["class_type"] == "ImageScale"
    assert patched["23"]["inputs"]["upscale_method"] == "lanczos"
    assert patched["23"]["inputs"]["width"] == 1920
    assert patched["23"]["inputs"]["height"] == 1080
    assert patched["23"]["inputs"]["crop"] == "disabled"

    assert patched["6"]["class_type"] == "VHS_VideoCombine"
    assert patched["6"]["inputs"]["filename_prefix"] == "birds_eye/sh007_1080p"


def test_upscale_skips_when_1080p_output_already_exists(tmp_path: Path) -> None:
    repo_root, shot_dir, source_video = _setup_shot_fixture(tmp_path, "sh003")
    existing_1080p = source_video.with_name("sh003_omni_1080p.mp4")
    existing_1080p.write_bytes(b"EXISTING_1080P")

    with patch("pipeline.comfy_worker.subprocess.run") as m_ffprobe, patch(
        "pipeline.comfy_worker.httpx.Client"
    ) as m_client:
        result = upscale_video_1080p(
            "video/sh003_omni.mp4",
            shot_id="sh003",
            shot_dir=shot_dir,
            repo_root=repo_root,
        )

    assert result == {
        "status": "skipped",
        "reason": "already_exists",
        "path": "video/sh003_omni_1080p.mp4",
    }
    m_ffprobe.assert_not_called()
    m_client.assert_not_called()


def test_upscale_skips_when_source_is_already_1920x1080(tmp_path: Path) -> None:
    repo_root, shot_dir, _ = _setup_shot_fixture(tmp_path, "sh003")

    with patch("pipeline.comfy_worker.shutil.which", return_value="ffprobe"), patch(
        "pipeline.comfy_worker.subprocess.run",
        return_value=_make_ffprobe_result(1920, 1080),
    ) as m_ffprobe, patch("pipeline.comfy_worker.httpx.Client") as m_client:
        result = upscale_video_1080p(
            "video/sh003_omni.mp4",
            shot_id="sh003",
            shot_dir=shot_dir,
            repo_root=repo_root,
        )

    assert result["status"] == "skipped"
    assert "1920x1080" in result["reason"]
    assert result["path"] == "video/sh003_omni.mp4"
    m_ffprobe.assert_called_once()
    m_client.assert_not_called()


def test_upscale_queues_and_downloads_when_source_is_1280x720(tmp_path: Path) -> None:
    repo_root, shot_dir, _ = _setup_shot_fixture(tmp_path, "sh004")
    captured_prompt: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/upload/image":
            return httpx.Response(
                200,
                json={"name": "sh004_omni.mp4", "subfolder": "", "type": "input"},
            )
        if request.url.path == "/prompt":
            body = json.loads(request.content.decode("utf-8"))
            captured_prompt.update(body["prompt"])
            return httpx.Response(200, json={"prompt_id": "upscale-pid-001"})
        if request.url.path == "/history/upscale-pid-001":
            return httpx.Response(
                200,
                json={
                    "upscale-pid-001": {
                        "status": {"completed": True, "status_str": "success"},
                        "outputs": {
                            "6": {
                                "gifs": [
                                    {
                                        "filename": "sh004_1080p_00001.mp4",
                                        "subfolder": "birds_eye",
                                        "type": "output",
                                    }
                                ]
                            }
                        },
                    }
                },
            )
        if request.url.path == "/view":
            assert request.url.params["filename"] == "sh004_1080p_00001.mp4"
            assert request.url.params["subfolder"] == "birds_eye"
            return httpx.Response(200, content=b"UPSCALED_1080P_MP4_BYTES")
        return httpx.Response(404)

    real_client_cls = httpx.Client
    mock_transport = httpx.MockTransport(handler)

    with patch("pipeline.comfy_worker.shutil.which", return_value="ffprobe"), patch(
        "pipeline.comfy_worker.subprocess.run",
        return_value=_make_ffprobe_result(1280, 720),
    ), patch(
        "pipeline.comfy_worker.httpx.Client",
        side_effect=lambda *args, **kwargs: real_client_cls(transport=mock_transport),
    ):
        result = upscale_video_1080p(
            "video/sh004_omni.mp4",
            shot_id="sh004",
            shot_dir=shot_dir,
            repo_root=repo_root,
        )

    assert result == {
        "status": "completed",
        "path": "video/sh004_omni_1080p.mp4",
        "prompt_id": "upscale-pid-001",
    }

    # Verify exact node patches sent to Comfy
    assert captured_prompt["1"]["inputs"]["video"] == "sh004_omni.mp4"
    assert captured_prompt["21"]["inputs"]["model_name"] == "4x-UltraSharpV2_Lite.safetensors"
    assert captured_prompt["23"]["inputs"]["upscale_method"] == "lanczos"
    assert captured_prompt["23"]["inputs"]["width"] == 1920
    assert captured_prompt["23"]["inputs"]["height"] == 1080
    assert captured_prompt["23"]["inputs"]["crop"] == "disabled"
    assert captured_prompt["6"]["inputs"]["filename_prefix"] == "birds_eye/sh004_1080p"

    # Verify saved file and shot-relative sidecar
    out_file = shot_dir / "video" / "sh004_omni_1080p.mp4"
    assert out_file.read_bytes() == b"UPSCALED_1080P_MP4_BYTES"
    sidecar = json.loads((shot_dir / "video" / "sh004_omni_1080p.json").read_text(encoding="utf-8"))
    assert sidecar["source"] == "video/sh004_omni.mp4"
    assert sidecar["output"] == "video/sh004_omni_1080p.mp4"
    assert sidecar["prompt_id"] == "upscale-pid-001"


def test_upscale_force_overrides_existing_output_and_resolution_skip(tmp_path: Path) -> None:
    repo_root, shot_dir, source_video = _setup_shot_fixture(tmp_path, "sh005")
    existing_1080p = source_video.with_name("sh005_omni_1080p.mp4")
    existing_1080p.write_bytes(b"OLD_1080P")

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/upload/image":
            return httpx.Response(200, json={"name": "sh005_omni.mp4", "subfolder": ""})
        if request.url.path == "/prompt":
            return httpx.Response(200, json={"prompt_id": "force-pid-002"})
        if request.url.path == "/history/force-pid-002":
            return httpx.Response(
                200,
                json={
                    "force-pid-002": {
                        "status": {"completed": True, "status_str": "success"},
                        "outputs": {
                            "6": {
                                "videos": [
                                    {"filename": "sh005_1080p.mp4", "subfolder": "birds_eye", "type": "output"}
                                ]
                            }
                        },
                    }
                },
            )
        if request.url.path == "/view":
            return httpx.Response(200, content=b"NEW_FORCED_1080P")
        return httpx.Response(404)

    real_client_cls = httpx.Client
    mock_transport = httpx.MockTransport(handler)

    with patch("pipeline.comfy_worker.subprocess.run") as m_ffprobe, patch(
        "pipeline.comfy_worker.httpx.Client",
        side_effect=lambda *args, **kwargs: real_client_cls(transport=mock_transport),
    ):
        result = upscale_video_1080p(
            "video/sh005_omni.mp4",
            shot_id="sh005",
            shot_dir=shot_dir,
            force=True,
            repo_root=repo_root,
        )

    assert result == {
        "status": "completed",
        "path": "video/sh005_omni_1080p.mp4",
        "prompt_id": "force-pid-002",
    }
    assert existing_1080p.read_bytes() == b"NEW_FORCED_1080P"
    m_ffprobe.assert_not_called()


def test_api_upres_endpoint_and_is_upscaled_metadata(tmp_path: Path, monkeypatch) -> None:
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

    # v001 is 720p (not upscaled), v002 already has _1080p.mp4 (upscaled)
    (takes_dir / "sh003_omni_v001.mp4").write_bytes(b"v1-720p")
    (takes_dir / "sh003_omni_v001.json").write_text(
        json.dumps({"take": "v001", "resolution": "720p", "duration_sec": 4}),
        encoding="utf-8",
    )
    (takes_dir / "sh003_omni_v002.mp4").write_bytes(b"v2-720p")
    (takes_dir / "sh003_omni_v002_1080p.mp4").write_bytes(b"v2-1080p")
    (takes_dir / "sh003_omni_v002.json").write_text(
        json.dumps({"take": "v002", "resolution": "720p", "duration_sec": 4}),
        encoding="utf-8",
    )
    (outputs_dir / "sh003" / "video" / "sh003_omni.mp4").write_bytes(b"canon-720p")
    (outputs_dir / "sh003" / "video" / "sh003_omni.json").write_text(
        json.dumps({"take": "v001", "resolution": "720p"}),
        encoding="utf-8",
    )

    monkeypatch.setattr(app_mod, "MANIFEST_PATH", manifest_path)
    monkeypatch.setattr(app_mod, "OUTPUTS_DIR", outputs_dir)
    client = TestClient(app_mod.app)

    # 1. GET /api/shots/sh003/takes reports is_upscaled accurately per take
    r_takes = client.get("/api/shots/sh003/takes")
    assert r_takes.status_code == 200, r_takes.text
    data = r_takes.json()
    assert data["is_upscaled"] is False
    by_take = {t["take"]: t for t in data["takes"]}
    assert by_take["v001"]["is_upscaled"] is False
    assert by_take["v002"]["is_upscaled"] is True
    assert by_take["v002"]["upscaled_path"] == "video/takes/sh003_omni_v002_1080p.mp4"

    # 2. POST /api/shots/sh003/upres on already-upscaled v002 returns skipped
    r_skip = client.post("/api/shots/sh003/upres", json={"take": "v002"})
    assert r_skip.status_code == 200, r_skip.text
    assert r_skip.json()["status"] == "skipped"
    assert r_skip.json()["path"] == "video/takes/sh003_omni_v002_1080p.mp4"

    # 3. POST /api/shots/sh003/upres on v001 delegates to ensure_upscaled_1080p
    with patch.object(
        app_mod,
        "ensure_upscaled_1080p",
        return_value={
            "status": "completed",
            "path": "video/takes/sh003_omni_v001_1080p.mp4",
            "prompt_id": "pid-api-77",
        },
    ) as m_upres:
        r_ok = client.post("/api/shots/sh003/upres", json={"take": "v001"})
        assert r_ok.status_code == 200, r_ok.text
        assert r_ok.json() == {
            "shot_id": "sh003",
            "take": "v001",
            "status": "completed",
            "path": "video/takes/sh003_omni_v001_1080p.mp4",
            "prompt_id": "pid-api-77",
        }
        m_upres.assert_called_once()

    # 4. Unreachable ComfyUI surfaces HTTP 503
    with patch.object(
        app_mod,
        "ensure_upscaled_1080p",
        side_effect=ComfyConnectionError("ComfyUI unreachable"),
    ):
        r_503 = client.post("/api/shots/sh003/upres", json={"take": "v001"})
        assert r_503.status_code == 503, r_503.text


def test_comfy_worker_cli_upres_forwards_force_flag(tmp_path: Path, monkeypatch) -> None:
    repo_root, shot_dir, source_video = _setup_shot_fixture(tmp_path, "sh005")
    existing_1080p = source_video.with_name("sh005_omni_1080p.mp4")
    existing_1080p.write_bytes(b"EXISTING_1080P")

    monkeypatch.setattr(comfy_worker, "OUTPUTS_DIR", repo_root / "outputs")

    # Without --force: forwards force=False and skips existing output
    with patch.object(
        comfy_worker,
        "ensure_upscaled_1080p",
        wraps=comfy_worker.ensure_upscaled_1080p,
    ) as m_upres:
        rc = comfy_worker.main(["--upres-1080p", "--shot", "sh005"])
        assert rc == 0
        assert m_upres.call_args.kwargs["force"] is False

    # With --force: forwards force=True to ensure_upscaled_1080p
    with patch.object(
        comfy_worker,
        "ensure_upscaled_1080p",
        return_value={"status": "completed", "path": "video/sh005_omni_1080p.mp4", "prompt_id": "p-force"},
    ) as m_upres:
        rc = comfy_worker.main(["--upres-1080p", "--shot", "sh005", "--force"])
        assert rc == 0
        assert m_upres.call_args.kwargs["force"] is True
        assert m_upres.call_args.kwargs["shot_id"] == "sh005"
