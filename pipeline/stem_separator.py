"""Vocal/background stem separator for Omni-generated shot videos using ffmpeg + Demucs.

Reads shots from pipeline/manifest.json, filters for video.strip_omni_vocals == true,
hashes outputs/<shot_id>/video/<shot_id>_omni.mp4 (SHA-256), skips unchanged shots,
extracts a temporary 44.1 kHz stereo WAV with ffmpeg, runs
`python -m demucs --two-stems=vocals -n <model>`, moves outputs to
outputs/<shot_id>/stems/<shot_id>_no_vocals.wav and <shot_id>_vocals.wav,
cleans up temp files, and writes <shot_id>_stems.json.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pipeline.episode import add_episode_argument, default_episode_safe, resolve_episode  # noqa: E402

OUTPUTS_DIR = default_episode_safe().outputs_dir
PIPELINE_DIR = ROOT / "pipeline"

DEFAULT_MODEL = "htdemucs"
EXTRACT_SAMPLE_RATE = 44100
EXTRACT_CHANNELS = 2


def compute_file_sha256(file_path: Path, chunk_size: int = 1024 * 1024) -> str:
    """Compute the full SHA-256 hex digest of a file."""
    hasher = hashlib.sha256()
    with file_path.open("rb") as f:
        while chunk := f.read(chunk_size):
            hasher.update(chunk)
    return hasher.hexdigest()


def extract_stereo_wav(source_mp4: Path, dest_wav: Path) -> None:
    """Extract a 44.1 kHz 16-bit stereo WAV from source_mp4 using ffmpeg."""
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        raise RuntimeError(
            "ffmpeg not found in PATH. Please install ffmpeg to extract audio from MP4 files."
        )

    cmd = [
        ffmpeg_bin,
        "-y",
        "-i",
        str(source_mp4),
        "-vn",
        "-acodec",
        "pcm_s16le",
        "-ar",
        str(EXTRACT_SAMPLE_RATE),
        "-ac",
        str(EXTRACT_CHANNELS),
        str(dest_wav),
    ]
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if proc.returncode != 0:
        err_tail = (proc.stderr or "").strip().splitlines()[-8:]
        raise RuntimeError(
            f"ffmpeg failed extracting WAV from '{source_mp4}' (exit {proc.returncode}):\n"
            + "\n".join(err_tail)
        )


def run_demucs(input_wav: Path, out_dir: Path, model: str) -> tuple[Path, Path]:
    """Run `python -m demucs --two-stems=vocals -n <model>` and return (no_vocals, vocals)."""
    cmd = [
        sys.executable,
        "-m",
        "demucs",
        "--two-stems=vocals",
        "-n",
        model,
        "-o",
        str(out_dir),
        str(input_wav),
    ]
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if proc.returncode != 0:
        err_tail = (proc.stderr or proc.stdout or "").strip().splitlines()[-12:]
        raise RuntimeError(
            f"demucs failed for '{input_wav.name}' with model '{model}' (exit {proc.returncode}):\n"
            + "\n".join(err_tail)
        )

    expected_dir = out_dir / model / input_wav.stem
    no_vocals = expected_dir / "no_vocals.wav"
    vocals = expected_dir / "vocals.wav"

    if not no_vocals.exists():
        matches = list(out_dir.rglob("no_vocals.wav"))
        if not matches:
            raise FileNotFoundError(f"Demucs finished but no_vocals.wav was not found under {out_dir}")
        no_vocals = matches[0]

    if not vocals.exists():
        matches = list(out_dir.rglob("vocals.wav"))
        if not matches:
            raise FileNotFoundError(f"Demucs finished but vocals.wav was not found under {out_dir}")
        vocals = matches[0]

    return no_vocals, vocals


def separate_shot_stems(
    shot: dict,
    outputs_dir: Path,
    *,
    model: str = DEFAULT_MODEL,
    force: bool = False,
) -> dict:
    """Separate vocals and background stems for a single manifest shot."""
    shot_id = shot["shot_id"]
    video_cfg = shot.get("video") or {}
    if not bool(video_cfg.get("strip_omni_vocals", False)):
        print(f"[SKIP] {shot_id}: video.strip_omni_vocals is not true")
        return {"shot_id": shot_id, "status": "not_requested"}

    source_mp4 = outputs_dir / shot_id / "video" / f"{shot_id}_omni.mp4"
    if not source_mp4.exists():
        print(f"[WARN] {shot_id}: source MP4 not found ({source_mp4}), skipping")
        return {"shot_id": shot_id, "status": "missing_source", "source_mp4": str(source_mp4)}

    source_sha256 = compute_file_sha256(source_mp4)

    stems_dir = outputs_dir / shot_id / "stems"
    no_vocals_path = stems_dir / f"{shot_id}_no_vocals.wav"
    vocals_path = stems_dir / f"{shot_id}_vocals.wav"
    meta_path = stems_dir / f"{shot_id}_stems.json"

    if not force and no_vocals_path.exists() and meta_path.exists():
        try:
            existing = json.loads(meta_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            existing = {}
        if (
            existing.get("source_sha256") == source_sha256
            and existing.get("model") == model
        ):
            print(
                f"[SKIP] {shot_id}: unchanged (sha256={source_sha256[:12]}, model={model}) -> {no_vocals_path}"
            )
            return {**existing, "status": "skipped"}

    stems_dir.mkdir(parents=True, exist_ok=True)
    print(f"[RUN ] {shot_id}: separating stems with model={model} (sha256={source_sha256[:12]})")

    with tempfile.TemporaryDirectory(dir=stems_dir, prefix=f".tmp_{shot_id}_") as tmp_dir_str:
        tmp_dir = Path(tmp_dir_str)
        temp_wav = tmp_dir / f"{shot_id}_source_44k_stereo.wav"
        demucs_out_dir = tmp_dir / "demucs_out"
        demucs_out_dir.mkdir(parents=True, exist_ok=True)

        print(f"       Extracting {EXTRACT_SAMPLE_RATE} Hz stereo WAV via ffmpeg...")
        extract_stereo_wav(source_mp4, temp_wav)

        print(f"       Running python -m demucs --two-stems=vocals -n {model}...")
        demucs_no_vocals, demucs_vocals = run_demucs(temp_wav, demucs_out_dir, model)

        # Move stems into final outputs/<shot_id>/stems/ locations
        if no_vocals_path.exists():
            no_vocals_path.unlink()
        if vocals_path.exists():
            vocals_path.unlink()
        shutil.move(str(demucs_no_vocals), str(no_vocals_path))
        shutil.move(str(demucs_vocals), str(vocals_path))

    sidecar = {
        "shot_id": shot_id,
        "model": model,
        "source_mp4": str(source_mp4),
        "source_sha256": source_sha256,
        "no_vocals_path": str(no_vocals_path),
        "vocals_path": str(vocals_path),
        "sample_rate": EXTRACT_SAMPLE_RATE,
        "channels": EXTRACT_CHANNELS,
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }
    meta_path.write_text(json.dumps(sidecar, indent=2) + "\n", encoding="utf-8")
    print(f"[DONE] {shot_id}: {no_vocals_path} + {vocals_path} (meta: {meta_path})")
    return {**sidecar, "status": "done"}


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Separate Omni video audio into vocals and no_vocals stems using ffmpeg + Demucs."
    )
    parser.add_argument(
        "--manifest",
        default=None,
        help="Path to manifest.json (default: the selected episode's manifest)",
    )
    add_episode_argument(parser)
    parser.add_argument("--shot", help="Optional single shot_id to process (e.g. sh010)")
    parser.add_argument(
        "--model",
        default=DEFAULT_MODEL,
        help=f"Demucs model name (default: {DEFAULT_MODEL})",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Re-run separation even if source MP4 hash and model are unchanged",
    )
    args = parser.parse_args()

    episode = resolve_episode(args.episode)
    manifest_path = Path(args.manifest) if args.manifest else episode.manifest_path
    if not manifest_path.exists():
        print(f"[ERR ] Manifest not found: {manifest_path}", file=sys.stderr)
        return 1

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    shots = manifest.get("shots", [])
    if args.shot:
        shots = [s for s in shots if s.get("shot_id") == args.shot]
        if not shots:
            print(f"[ERR ] Shot '{args.shot}' not found in {manifest_path}", file=sys.stderr)
            return 1

    print(f"=== Stem Separator [model={args.model}] | manifest={manifest_path} ===")
    counts = {"done": 0, "skipped": 0, "missing_source": 0, "not_requested": 0}
    for shot in shots:
        result = separate_shot_stems(
            shot=shot,
            outputs_dir=episode.outputs_dir,
            model=args.model,
            force=args.force,
        )
        status = result.get("status", "")
        if status in counts:
            counts[status] += 1

    print(
        f"=== Summary: total_shots={len(shots)} | done={counts['done']} | "
        f"skipped={counts['skipped']} | missing_source={counts['missing_source']} | "
        f"not_requested={counts['not_requested']} ==="
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
