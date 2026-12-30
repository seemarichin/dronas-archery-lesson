"""Focused unit tests for manifest schema and asset validation in pipeline/validate.py."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from pipeline.validate import validate_manifest


def _write_manifest(tmp_path: Path, payload: dict) -> Path:
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return manifest_path


def test_valid_minimal_manifest_passes(tmp_path: Path) -> None:
    manifest_path = _write_manifest(
        tmp_path,
        {
            "shots": [
                {
                    "shot_id": "sh001",
                    "sequence_order": 1,
                    "video": {
                        "duration_sec": 5,
                        "aspect_ratio": "16:9",
                        "resolution": "720p",
                    },
                }
            ]
        },
    )

    result = validate_manifest(manifest_path, repo_root=tmp_path)
    assert result == {"valid": True, "errors": [], "warnings": []}


def test_duplicate_shot_id_fails(tmp_path: Path) -> None:
    manifest_path = _write_manifest(
        tmp_path,
        {
            "shots": [
                {"shot_id": "sh002", "sequence_order": 1, "video": {"duration_sec": 4}},
                {"shot_id": "sh002", "sequence_order": 2, "video": {"duration_sec": 5}},
            ]
        },
    )

    result = validate_manifest(manifest_path, repo_root=tmp_path)
    assert result["valid"] is False
    assert any("duplicate shot_id 'sh002'" in err for err in result["errors"])


@pytest.mark.parametrize(
    ("field", "bad_value"),
    [
        ("aspect_ratio", "4:3"),
        ("aspect_ratio", "21:9"),
        ("resolution", "480p"),
        ("resolution", "8k"),
    ],
)
def test_invalid_aspect_ratio_or_resolution_fails(
    tmp_path: Path, field: str, bad_value: str
) -> None:
    manifest_path = _write_manifest(
        tmp_path,
        {
            "shots": [
                {
                    "shot_id": "sh001",
                    "sequence_order": 1,
                    "video": {"duration_sec": 5, field: bad_value},
                }
            ]
        },
    )

    result = validate_manifest(manifest_path, repo_root=tmp_path)
    assert result["valid"] is False
    assert any(field in err for err in result["errors"])


def test_missing_local_asset_fails_when_check_assets_true_and_passes_when_false(
    tmp_path: Path,
) -> None:
    manifest_path = _write_manifest(
        tmp_path,
        {
            "shots": [
                {
                    "shot_id": "sh003",
                    "sequence_order": 3,
                    "video": {
                        "duration_sec": 4,
                        "first_frame": "refs/missing_first.png",
                        "last_frame": "refs/missing_last.png",
                        "reference_images": ["refs/missing_ref.png"],
                    },
                }
            ]
        },
    )

    res_checked = validate_manifest(manifest_path, check_assets=True, repo_root=tmp_path)
    assert res_checked["valid"] is False
    assert any("video.first_frame" in err for err in res_checked["errors"])
    assert any("video.last_frame" in err for err in res_checked["errors"])
    assert any("video.reference_images[0]" in err for err in res_checked["errors"])

    res_unchecked = validate_manifest(manifest_path, check_assets=False, repo_root=tmp_path)
    assert res_unchecked["valid"] is True
    assert res_unchecked["errors"] == []


def test_existing_local_assets_and_gemini_file_uris_pass(tmp_path: Path) -> None:
    refs_dir = tmp_path / "refs"
    refs_dir.mkdir()
    (refs_dir / "start.png").write_bytes(b"png")

    manifest_path = _write_manifest(
        tmp_path,
        {
            "shots": [
                {
                    "shot_id": "sh005",
                    "sequence_order": 5,
                    "video": {
                        "duration_sec": 6,
                        "first_frame": "refs/start.png",
                        "reference_images": [
                            "files/abc123",
                            "https://generativelanguage.googleapis.com/v1beta/files/xyz789",
                        ],
                    },
                }
            ]
        },
    )

    result = validate_manifest(manifest_path, check_assets=True, repo_root=tmp_path)
    assert result["valid"] is True
    assert result["errors"] == []


def test_missing_duration_and_two_frame_over_10s_produce_warnings(tmp_path: Path) -> None:
    refs_dir = tmp_path / "refs"
    refs_dir.mkdir()
    (refs_dir / "a.png").write_bytes(b"png")
    (refs_dir / "b.png").write_bytes(b"png")

    manifest_path = _write_manifest(
        tmp_path,
        {
            "shots": [
                {
                    "shot_id": "sh010",
                    "sequence_order": 1,
                    "video": {
                        "first_frame": "refs/a.png",
                    },
                },
                {
                    "shot_id": "sh011",
                    "sequence_order": 2,
                    "video": {
                        "duration_sec": 12,
                        "first_frame": "refs/a.png",
                        "last_frame": "refs/b.png",
                    },
                },
                {
                    "shot_id": "sh012",
                    "sequence_order": 3,
                    "video": {
                        "duration_sec": 18,
                    },
                },
            ]
        },
    )

    result = validate_manifest(manifest_path, check_assets=True, repo_root=tmp_path)
    assert result["valid"] is True
    assert result["errors"] == []
    assert any("sh010" in w and "duration_sec is missing" in w for w in result["warnings"])
    assert any("sh011" in w and "10s limit" in w for w in result["warnings"])
    assert any("sh012" in w and "15s limit" in w for w in result["warnings"])


def test_empty_shots_and_invalid_sequence_order_fail(tmp_path: Path) -> None:
    empty_manifest = _write_manifest(tmp_path, {"shots": []})
    empty_res = validate_manifest(empty_manifest, repo_root=tmp_path)
    assert empty_res["valid"] is False
    assert any("non-empty" in err for err in empty_res["errors"])

    bad_seq_manifest = _write_manifest(
        tmp_path,
        {
            "shots": [
                {"shot_id": "sh001", "sequence_order": True, "video": {"duration_sec": 5}},
                {"shot_id": "sh002", "video": {"duration_sec": 5}},
            ]
        },
    )
    bad_seq_res = validate_manifest(bad_seq_manifest, repo_root=tmp_path)
    assert bad_seq_res["valid"] is False
    assert sum("sequence_order" in err for err in bad_seq_res["errors"]) == 2
