"""Unit and API tests for pipeline/comfy_worker.py and POST /api/tools/comfy."""

from __future__ import annotations

import json
import re
from pathlib import Path
from unittest.mock import MagicMock, patch

import httpx
import pytest
from fastapi.testclient import TestClient

from pipeline.comfy_worker import (
    ComfyConnectionError,
    load_workflow_api_json,
    patch_workflow,
    resolve_output_path,
    run_comfy_workflow,
)
import server.app as app_mod

SAMPLE_API_WORKFLOW = {
    "1": {
        "class_type": "LoadImage",
        "inputs": {"image": "placeholder.png", "upload": "image"},
    },
    "2": {
        "class_type": "KSampler",
        "inputs": {"seed": 123, "steps": 20, "cfg": 7.0},
    },
    "3": {
        "class_type": "KSamplerAdvanced",
        "inputs": {"noise_seed": 999, "steps": 15},
    },
    "4": {
        "class_type": "SaveImage",
        "inputs": {"filename_prefix": "ComfyUI", "images": ["2", 0]},
    },
}


def test_load_workflow_api_json_rejects_ui_format(tmp_path: Path) -> None:
    ui_path = tmp_path / "ui_graph.json"
    ui_path.write_text(json.dumps({"nodes": [], "links": []}), encoding="utf-8")

    with pytest.raises(ValueError, match="API format"):
        load_workflow_api_json(ui_path)

    with pytest.raises(FileNotFoundError):
        load_workflow_api_json(tmp_path / "missing.json")


def test_patch_workflow_injects_image_and_seeds_without_mutating_source() -> None:
    original = json.loads(json.dumps(SAMPLE_API_WORKFLOW))
    patched, report = patch_workflow(original, image_name="sh003_start.png", seed=777)

    # Original unchanged
    assert original["1"]["inputs"]["image"] == "placeholder.png"
    assert original["2"]["inputs"]["seed"] == 123
    assert original["3"]["inputs"]["noise_seed"] == 999

    # Patched updated
    assert patched["1"]["inputs"]["image"] == "sh003_start.png"
    assert patched["2"]["inputs"]["seed"] == 777
    assert patched["3"]["inputs"]["noise_seed"] == 777
    assert report == {"load_image_nodes": ["1"], "sampler_nodes": ["2", "3"]}


def test_resolve_output_path_auto_versions_under_shot_prep(tmp_path: Path) -> None:
    wf = tmp_path / "pipeline" / "workflows" / "upres_api.json"
    inp = tmp_path / "refs" / "frame.png"
    outputs = tmp_path / "outputs"

    p1 = resolve_output_path(
        output_arg=None,
        shot_id="sh003",
        workflow_path=wf,
        input_path=inp,
        outputs_dir=outputs,
        repo_root=tmp_path,
    )
    assert p1 == outputs / "sh003" / "prep" / "sh003_upres_api_v001.png"

    p1.parent.mkdir(parents=True)
    p1.write_bytes(b"png")
    p2 = resolve_output_path(
        output_arg=None,
        shot_id="sh003",
        workflow_path=wf,
        input_path=inp,
        outputs_dir=outputs,
        repo_root=tmp_path,
    )
    assert p2 == outputs / "sh003" / "prep" / "sh003_upres_api_v002.png"


def test_run_comfy_workflow_dry_run_validates_without_network(tmp_path: Path) -> None:
    wf_path = tmp_path / "pipeline" / "workflows" / "upres_api.json"
    wf_path.parent.mkdir(parents=True)
    wf_path.write_text(json.dumps(SAMPLE_API_WORKFLOW), encoding="utf-8")

    img_path = tmp_path / "refs" / "input.png"
    img_path.parent.mkdir(parents=True)
    img_path.write_bytes(b"\x89PNG\r\n\x1a\nfake")

    result = run_comfy_workflow(
        workflow_ref="pipeline/workflows/upres_api.json",
        input_ref="refs/input.png",
        shot_id="sh003",
        seed=42,
        dry_run=True,
        repo_root=tmp_path,
    )

    assert result["status"] == "dry_run"
    assert result["seed"] == 42
    assert re.fullmatch(r"[0-9a-f]{12}", result["input_hash"])
    assert result["patched_nodes"] == {"load_image_nodes": ["1"], "sampler_nodes": ["2", "3"]}
    assert not Path(result["output"]).exists()


def test_run_comfy_workflow_live_writes_output_and_sidecar_atomically(tmp_path: Path) -> None:
    wf_path = tmp_path / "pipeline" / "workflows" / "clean_tilak_api.json"
    wf_path.parent.mkdir(parents=True)
    wf_path.write_text(json.dumps(SAMPLE_API_WORKFLOW), encoding="utf-8")

    img_path = tmp_path / "refs" / "char.png"
    img_path.parent.mkdir(parents=True)
    img_path.write_bytes(b"INPUT_PNG")

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/upload/image":
            return httpx.Response(200, json={"name": "char.png", "subfolder": "", "type": "input"})
        if request.url.path == "/prompt":
            body = json.loads(request.content.decode("utf-8"))
            assert body["prompt"]["1"]["inputs"]["image"] == "char.png"
            assert body["prompt"]["2"]["inputs"]["seed"] == 99
            assert body["prompt"]["3"]["inputs"]["noise_seed"] == 99
            return httpx.Response(200, json={"prompt_id": "pid-12345"})
        if request.url.path == "/history/pid-12345":
            return httpx.Response(
                200,
                json={
                    "pid-12345": {
                        "status": {"completed": True, "status_str": "success"},
                        "outputs": {
                            "4": {
                                "images": [
                                    {"filename": "out_00001.png", "subfolder": "", "type": "output"}
                                ]
                            }
                        },
                    }
                },
            )
        if request.url.path == "/view":
            return httpx.Response(200, content=b"CLEAN_OUTPUT_PNG")
        return httpx.Response(404)

    mock_transport = httpx.MockTransport(handler)
    real_client_cls = httpx.Client

    with patch(
        "pipeline.comfy_worker.httpx.Client",
        side_effect=lambda *args, **kwargs: real_client_cls(transport=mock_transport),
    ):
        result = run_comfy_workflow(
            workflow_ref="pipeline/workflows/clean_tilak_api.json",
            input_ref="refs/char.png",
            shot_id="sh004",
            seed=99,
            dry_run=False,
            comfy_url="http://127.0.0.1:8188",
            repo_root=tmp_path,
        )

    out_path = Path(result["output_path"])
    sidecar_path = Path(result["sidecar_path"])
    assert out_path.read_bytes() == b"CLEAN_OUTPUT_PNG"
    assert sidecar_path.exists()

    sidecar = json.loads(sidecar_path.read_text(encoding="utf-8"))
    assert sidecar["worker"] == "comfyui"
    assert sidecar["workflow"] == "pipeline/workflows/clean_tilak_api.json"
    assert sidecar["input"] == "refs/char.png"
    assert sidecar["seed"] == 99
    assert sidecar["prompt_id"] == "pid-12345"
    assert re.fullmatch(r"[0-9a-f]{12}", sidecar["input_hash"])
    assert sidecar["generated_at"]


def test_run_comfy_workflow_skips_existing_explicit_output_unless_forced(tmp_path: Path) -> None:
    wf_path = tmp_path / "pipeline" / "workflows" / "upres_api.json"
    wf_path.parent.mkdir(parents=True)
    wf_path.write_text(json.dumps(SAMPLE_API_WORKFLOW), encoding="utf-8")

    img_path = tmp_path / "refs" / "char.png"
    img_path.parent.mkdir(parents=True)
    img_path.write_bytes(b"INPUT_PNG")

    out_path = tmp_path / "outputs" / "sh005" / "prep" / "out.png"
    out_path.parent.mkdir(parents=True)
    out_path.write_bytes(b"EXISTING_PNG")

    # Default force=False skips without calling ComfyUI
    with patch("pipeline.comfy_worker.httpx.Client") as m_client:
        skipped = run_comfy_workflow(
            workflow_ref=wf_path,
            input_ref=img_path,
            output_ref=out_path,
            shot_id="sh005",
            dry_run=False,
            force=False,
            repo_root=tmp_path,
        )
    assert skipped["status"] == "skipped"
    assert skipped["reason"] == "already_exists"
    m_client.assert_not_called()

    # force=True bypasses skip and runs workflow
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/upload/image":
            return httpx.Response(200, json={"name": "char.png", "subfolder": ""})
        if request.url.path == "/prompt":
            return httpx.Response(200, json={"prompt_id": "pid-force-img"})
        if request.url.path == "/history/pid-force-img":
            return httpx.Response(
                200,
                json={
                    "pid-force-img": {
                        "status": {"completed": True, "status_str": "success"},
                        "outputs": {
                            "4": {"images": [{"filename": "out.png", "subfolder": "", "type": "output"}]}
                        },
                    }
                },
            )
        if request.url.path == "/view":
            return httpx.Response(200, content=b"FORCED_PNG")
        return httpx.Response(404)

    real_client_cls = httpx.Client
    with patch(
        "pipeline.comfy_worker.httpx.Client",
        side_effect=lambda *args, **kwargs: real_client_cls(transport=httpx.MockTransport(handler)),
    ):
        forced = run_comfy_workflow(
            workflow_ref=wf_path,
            input_ref=img_path,
            output_ref=out_path,
            shot_id="sh005",
            dry_run=False,
            force=True,
            repo_root=tmp_path,
        )
    assert forced["status"] == "done"
    assert out_path.read_bytes() == b"FORCED_PNG"


def test_run_comfy_workflow_unreachable_raises_comfy_connection_error(tmp_path: Path) -> None:
    wf_path = tmp_path / "pipeline" / "workflows" / "upres_api.json"
    wf_path.parent.mkdir(parents=True)
    wf_path.write_text(json.dumps(SAMPLE_API_WORKFLOW), encoding="utf-8")

    img_path = tmp_path / "refs" / "char.png"
    img_path.parent.mkdir(parents=True)
    img_path.write_bytes(b"INPUT_PNG")

    def fail_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("Connection refused", request=request)

    real_client_cls = httpx.Client
    with patch(
        "pipeline.comfy_worker.httpx.Client",
        side_effect=lambda *args, **kwargs: real_client_cls(
            transport=httpx.MockTransport(fail_handler)
        ),
    ):
        with pytest.raises(ComfyConnectionError, match="not running or unreachable"):
            run_comfy_workflow(
                workflow_ref=wf_path,
                input_ref=img_path,
                dry_run=False,
                repo_root=tmp_path,
            )


def test_api_tools_comfy_handles_unreachable_503_invalid_400_and_success(
    tmp_path: Path, monkeypatch
) -> None:
    client = TestClient(app_mod.app)

    # 1. Unreachable ComfyUI -> HTTP 503 with friendly message
    unreach_proc = MagicMock(returncode=53, stdout="", stderr="[UNREACHABLE] Connection refused\n")
    with patch.object(app_mod.subprocess, "run", return_value=unreach_proc):
        r503 = client.post(
            "/api/tools/comfy",
            json={
                "workflow": "pipeline/workflows/upres_api.json",
                "input_path": "refs/shots/sh003_last.jpeg",
                "seed": 42,
                "shot_id": "sh003",
                "dry_run": False,
            },
        )
        assert r503.status_code == 503, r503.text
        assert "ComfyUI not running" in r503.json()["detail"]["message"]

    # 2. Invalid workflow/input -> HTTP 400
    invalid_proc = MagicMock(returncode=2, stdout="", stderr="[ERR ] Workflow not found\n")
    with patch.object(app_mod.subprocess, "run", return_value=invalid_proc):
        r400 = client.post(
            "/api/tools/comfy",
            json={
                "workflow": "pipeline/workflows/missing.json",
                "input_path": "refs/missing.png",
                "seed": 42,
                "dry_run": True,
            },
        )
        assert r400.status_code == 400, r400.text

    # 3. Live success returns media URL + sidecar JSON
    prep_dir = tmp_path / "outputs" / "sh003" / "prep"
    prep_dir.mkdir(parents=True)
    out_png = prep_dir / "sh003_upres_api_v001.png"
    out_json = prep_dir / "sh003_upres_api_v001.json"
    out_png.write_bytes(b"PNG")
    out_json.write_text(
        json.dumps({"worker": "comfyui", "seed": 42, "prompt_id": "pid-9"}),
        encoding="utf-8",
    )

    monkeypatch.setattr(app_mod, "OUTPUTS_DIR", tmp_path / "outputs")
    ok_proc = MagicMock(
        returncode=0,
        stdout=f"[DONE] Saved\n[OUT ] output={out_png}\n[META] sidecar={out_json}\n",
        stderr="",
    )
    with patch.object(app_mod.subprocess, "run", return_value=ok_proc):
        r200 = client.post(
            "/api/tools/comfy",
            json={
                "workflow": "pipeline/workflows/upres_api.json",
                "input_path": "refs/shots/sh003_last.jpeg",
                "seed": 42,
                "shot_id": "sh003",
                "dry_run": False,
            },
        )
        assert r200.status_code == 200, r200.text
        data = r200.json()
        assert data["mode"] == "live"
        assert data["output_url"] == "/media/outputs/sh003/prep/sh003_upres_api_v001.png"
        assert data["sidecar"]["worker"] == "comfyui"
        assert data["sidecar"]["prompt_id"] == "pid-9"
