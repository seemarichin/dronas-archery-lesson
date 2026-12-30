"""Unit tests for local ffmpeg + Demucs voice isolation in pipeline/isolate_voices.py."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pipeline.isolate_voices as iv


def _make_manifest(tmp_path: Path) -> Path:
    manifest_path = tmp_path / "pipeline" / "manifest.json"
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(
        json.dumps(
            {
                "shots": [
                    {
                        "shot_id": "sh012",
                        "sequence_order": 12,
                        "dialogue": "You see too much. Step aside.",
                        "video": {"duration_sec": 5},
                        "audio": {"source": "omni_native"},
                    },
                    {
                        "shot_id": "sh020",
                        "sequence_order": 21,
                        "dialogue": "",
                        "video": {"duration_sec": 4},
                        "audio": {"source": "omni_native"},
                    },
                ]
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    return manifest_path


def test_missing_demucs_prints_pip_install_instruction(capsys) -> None:
    with patch.object(iv.shutil, "which", side_effect=lambda name: "ffmpeg" if name == "ffmpeg" else None), patch.object(
        iv.importlib.util, "find_spec", return_value=None
    ):
        rc = iv.main(["--shot", "sh012"])

    err = capsys.readouterr().err
    assert rc == 1
    assert "pip install demucs" in err


def test_isolate_shot_voice_extracts_44k_stereo_runs_demucs_and_updates_manifest(
    tmp_path: Path,
) -> None:
    manifest_path = _make_manifest(tmp_path)
    src_mp4 = tmp_path / "outputs" / "sh012" / "video" / "sh012_omni.mp4"
    src_mp4.parent.mkdir(parents=True, exist_ok=True)
    src_mp4.write_bytes(b"FAKE_SH012_MP4")
    refs_audio = tmp_path / "refs" / "audio"

    seen_cmds: list[list[str]] = []

    def fake_run(cmd, *args, **kwargs):
        seen_cmds.append(list(cmd))
        if cmd[0] == "ffmpeg":
            Path(cmd[-1]).write_bytes(b"RIFF_WAV_44K_STEREO")
        else:
            out_idx = cmd.index("-o") + 1
            model_idx = cmd.index("-n") + 1
            in_wav = Path(cmd[-1])
            stem_dir = Path(cmd[out_idx]) / cmd[model_idx] / in_wav.stem
            stem_dir.mkdir(parents=True, exist_ok=True)
            (stem_dir / "vocals.wav").write_bytes(b"VOCALS_WAV")
            (stem_dir / "no_vocals.wav").write_bytes(b"BG_WAV")
        return MagicMock(returncode=0, stdout="", stderr="")

    with patch.object(iv.shutil, "which", side_effect=lambda name: name), patch.object(
        iv.importlib.util, "find_spec", return_value=object()
    ), patch.object(iv.subprocess, "run", side_effect=fake_run):
        res = iv.isolate_shot_voice(
            shot_id="sh012",
            source_media=src_mp4,
            refs_audio_dir=refs_audio,
            update_manifest=True,
            manifest_path=manifest_path,
            repo_root=tmp_path,
        )

    assert res["status"] == "done"
    assert res["vocals"] == "refs/audio/sh012/vocals.wav"
    assert res["no_vocals"] == "refs/audio/sh012/no_vocals.wav"
    assert res["manifest_updated"] is True
    assert (refs_audio / "sh012" / "vocals.wav").read_bytes() == b"VOCALS_WAV"
    assert (refs_audio / "sh012" / "no_vocals.wav").read_bytes() == b"BG_WAV"

    # Verify ffmpeg 44.1kHz stereo WAV args and demucs --two-stems=vocals -n htdemucs
    ff_cmd, demucs_cmd = seen_cmds[0], seen_cmds[1]
    assert "-ar" in ff_cmd and "44100" in ff_cmd and "-ac" in ff_cmd and "2" in ff_cmd
    assert "--two-stems=vocals" in demucs_cmd and "-n" in demucs_cmd and "htdemucs" in demucs_cmd

    # Verify manifest.json recorded audio.isolated_vocals
    updated_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert updated_manifest["shots"][0]["audio"]["isolated_vocals"] == "refs/audio/sh012/vocals.wav"

    # Second run skips without invoking ffmpeg/demucs unless force=True
    with patch.object(iv.subprocess, "run") as m_sub:
        skipped = iv.isolate_shot_voice(
            shot_id="sh012",
            source_media=src_mp4,
            refs_audio_dir=refs_audio,
            force=False,
            manifest_path=manifest_path,
            repo_root=tmp_path,
        )
    assert skipped["status"] == "skipped"
    m_sub.assert_not_called()


def test_cli_batch_mode_processes_only_dialogue_shots_by_default(
    tmp_path: Path, monkeypatch
) -> None:
    manifest_path = _make_manifest(tmp_path)
    monkeypatch.setattr(iv, "ROOT", tmp_path)
    monkeypatch.setattr(iv, "OUTPUTS_DIR", tmp_path / "outputs")
    monkeypatch.setattr(iv, "REFS_AUDIO_DIR", tmp_path / "refs" / "audio")

    called_shots: list[str] = []

    def fake_isolate(**kwargs):
        called_shots.append(kwargs["shot_id"])
        return {"status": "done"}

    with patch.object(iv, "check_dependencies", return_value=[]), patch.object(
        iv, "isolate_shot_voice", side_effect=fake_isolate
    ):
        rc = iv.main(["--manifest", str(manifest_path)])

    assert rc == 0
    assert called_shots == ["sh012"]
