"""Zero-cost, 100% local voice isolation for shot videos using ffmpeg + Meta Demucs.

Extracts 44.1 kHz 16-bit stereo WAV audio from shot videos with ffmpeg and runs
Meta's open-source Demucs (`--two-stems=vocals -n htdemucs`) locally to split
the track into:
  - refs/audio/<shot_id>/vocals.wav     (isolated character voice / dialogue)
  - refs/audio/<shot_id>/no_vocals.wav  (background ambience / music / SFX)
  - refs/audio/<shot_id>/stems.json     (SHA-256 hash + metadata for skip caching)

Optionally records `audio.isolated_vocals` in pipeline/manifest.json when
`--update-manifest` is passed. Requires zero API keys or tokens and makes no
network calls once the local htdemucs model weights are downloaded.

Usage Examples:
    # Isolate voice from a single manifest shot (e.g. sh012)
    python pipeline/isolate_voices.py --shot sh012

    # Isolate a single shot and record audio.isolated_vocals in manifest.json
    python pipeline/isolate_voices.py --shot sh012 --update-manifest

    # Isolate a standalone video/audio file (e.g. a specific take)
    python pipeline/isolate_voices.py --shot sh012 --input outputs/sh012/video/takes/sh012_omni_v005.mp4

    # Batch-process all shots with dialogue in pipeline/manifest.json
    python pipeline/isolate_voices.py --update-manifest

    # Force re-isolation even if source hash is unchanged
    python pipeline/isolate_voices.py --shot sh012 --force
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pipeline.episode import add_episode_argument, default_episode_safe, resolve_episode  # noqa: E402

_DEFAULT_EPISODE = default_episode_safe()
OUTPUTS_DIR = _DEFAULT_EPISODE.outputs_dir
PIPELINE_DIR = ROOT / "pipeline"
REFS_AUDIO_DIR = _DEFAULT_EPISODE.audio_dir

DEFAULT_MODEL = "htdemucs"
EXTRACT_SAMPLE_RATE = 44100
EXTRACT_CHANNELS = 2


def check_dependencies() -> list[str]:
    """Verify ffmpeg and demucs are installed locally; return list of human-readable errors."""
    missing: list[str] = []
    if not shutil.which("ffmpeg"):
        missing.append(
            "ffmpeg is not installed or not on PATH. "
            "Install ffmpeg (e.g. `winget install Gyan.FFmpeg` on Windows or `brew install ffmpeg` on macOS)."
        )
    has_demucs = importlib.util.find_spec("demucs") is not None or shutil.which("demucs") is not None
    if not has_demucs:
        missing.append(
            "demucs is not installed in this Python environment. Install it locally with:\n"
            "    pip install demucs"
        )
    return missing


def compute_file_sha256(file_path: Path, chunk_size: int = 1024 * 1024) -> str:
    """Compute the full 64-char SHA-256 hex digest of a file."""
    hasher = hashlib.sha256()
    with file_path.open("rb") as f:
        while chunk := f.read(chunk_size):
            hasher.update(chunk)
    return hasher.hexdigest()


def to_repo_posix(path: Path, *, repo_root: Path = ROOT) -> str:
    try:
        return path.resolve().relative_to(repo_root.resolve()).as_posix()
    except ValueError:
        return str(path)


def infer_shot_id_from_path(input_path: Path) -> str:
    """Infer a clean shot_id folder name from a standalone --input filename."""
    stem = input_path.stem
    m = re.match(r"^(sh\d+[a-z0-9_]*?)(?:_omni(?:_v\d+)?|_final)?$", stem, re.IGNORECASE)
    if m:
        return m.group(1)
    cleaned = re.sub(r"[^a-zA-Z0-9_\-]+", "_", stem).strip("_")
    return cleaned or "clip"


def atomic_move_or_copy(src: Path, dst: Path) -> None:
    """Atomically place src at dst via a same-directory temp file and os.replace."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp_dst = dst.with_name(f".{dst.stem}.tmp{dst.suffix}")
    try:
        shutil.copy2(src, tmp_dst)
        os.replace(tmp_dst, dst)
    finally:
        if tmp_dst.exists():
            try:
                tmp_dst.unlink()
            except OSError:
                pass


def atomic_write_json(path: Path, payload: dict[str, Any] | list[Any]) -> None:
    """Atomically write formatted JSON via a same-directory temp file and os.replace."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_name(f".{path.name}.tmp")
    formatted = json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
    try:
        tmp_path.write_text(formatted, encoding="utf-8")
        os.replace(tmp_path, path)
    finally:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass


def extract_stereo_wav(source_media: Path, dest_wav: Path) -> list[str]:
    """Extract a 44.1 kHz 16-bit stereo WAV from source_media using ffmpeg."""
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        raise RuntimeError(
            "ffmpeg not found in PATH. Please install ffmpeg to extract audio."
        )

    dest_wav.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        ffmpeg_bin,
        "-y",
        "-i",
        str(source_media),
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
    if proc.returncode != 0 or not dest_wav.exists() or dest_wav.stat().st_size == 0:
        err_tail = (proc.stderr or "").strip().splitlines()[-10:]
        raise RuntimeError(
            f"ffmpeg failed extracting 44.1kHz stereo WAV from '{source_media}' "
            f"(exit {proc.returncode}):\n" + "\n".join(err_tail)
        )
    return cmd


def run_demucs_vocals(
    input_wav: Path,
    out_dir: Path,
    *,
    model: str = DEFAULT_MODEL,
    device: str | None = None,
) -> tuple[Path, Path]:
    """Run local Meta Demucs (`--two-stems=vocals -n htdemucs`) and return (vocals, no_vocals)."""
    if importlib.util.find_spec("demucs") is not None:
        base_cmd = [sys.executable, "-m", "demucs"]
    else:
        demucs_bin = shutil.which("demucs")
        if not demucs_bin:
            raise RuntimeError(
                "demucs is not installed. Run `pip install demucs` to enable local voice isolation."
            )
        base_cmd = [demucs_bin]

    cmd = [
        *base_cmd,
        "--two-stems=vocals",
        "-n",
        model,
        "-o",
        str(out_dir),
    ]
    if device:
        cmd.extend(["-d", device])
    cmd.append(str(input_wav))

    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if proc.returncode != 0:
        err_tail = (proc.stderr or proc.stdout or "").strip().splitlines()[-12:]
        raise RuntimeError(
            f"demucs failed for '{input_wav.name}' (model={model}, exit {proc.returncode}):\n"
            + "\n".join(err_tail)
        )

    expected_dir = out_dir / model / input_wav.stem
    vocals = expected_dir / "vocals.wav"
    no_vocals = expected_dir / "no_vocals.wav"

    if not vocals.exists():
        matches = list(out_dir.rglob("vocals.wav"))
        if not matches:
            raise FileNotFoundError(f"Demucs finished but vocals.wav was not found under {out_dir}")
        vocals = matches[0]
    if not no_vocals.exists():
        matches = list(out_dir.rglob("no_vocals.wav"))
        if not matches:
            raise FileNotFoundError(f"Demucs finished but no_vocals.wav was not found under {out_dir}")
        no_vocals = matches[0]

    return vocals, no_vocals


def update_manifest_isolated_vocals(
    manifest_path: Path,
    shot_id: str,
    vocals_rel_path: str,
) -> bool:
    """Atomically set `shot.audio.isolated_vocals` for shot_id in manifest.json."""
    if not manifest_path.exists():
        return False
    raw = json.loads(manifest_path.read_text(encoding="utf-8"))
    shots = raw if isinstance(raw, list) else raw.get("shots", [])
    updated = False
    for shot in shots:
        if isinstance(shot, dict) and shot.get("shot_id") == shot_id:
            audio_cfg = shot.get("audio")
            if not isinstance(audio_cfg, dict):
                audio_cfg = {}
                shot["audio"] = audio_cfg
            audio_cfg["isolated_vocals"] = vocals_rel_path
            updated = True
    if updated:
        atomic_write_json(manifest_path, raw)
    return updated


def isolate_shot_voice(
    *,
    shot_id: str,
    source_media: Path,
    refs_audio_dir: Path = REFS_AUDIO_DIR,
    model: str = DEFAULT_MODEL,
    device: str | None = None,
    force: bool = False,
    update_manifest: bool = False,
    manifest_path: Path = _DEFAULT_EPISODE.manifest_path,
    repo_root: Path = ROOT,
) -> dict[str, Any]:
    """Isolate vocals.wav and no_vocals.wav for one shot into refs/audio/<shot_id>/."""
    if not source_media.exists() or not source_media.is_file():
        print(f"[WARN] {shot_id}: source video/audio not found ({source_media}), skipping")
        return {
            "shot_id": shot_id,
            "status": "missing_source",
            "source": str(source_media),
        }

    source_sha256 = compute_file_sha256(source_media)
    dest_dir = refs_audio_dir / shot_id
    vocals_dst = dest_dir / "vocals.wav"
    no_vocals_dst = dest_dir / "no_vocals.wav"
    meta_dst = dest_dir / "stems.json"
    vocals_rel = to_repo_posix(vocals_dst, repo_root=repo_root)
    no_vocals_rel = to_repo_posix(no_vocals_dst, repo_root=repo_root)

    if not force and vocals_dst.exists() and no_vocals_dst.exists() and meta_dst.exists():
        try:
            existing = json.loads(meta_dst.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            existing = {}
        if existing.get("source_sha256") == source_sha256 and existing.get("model") == model:
            manifest_updated = False
            if update_manifest:
                manifest_updated = update_manifest_isolated_vocals(manifest_path, shot_id, vocals_rel)
            print(
                f"[SKIP] {shot_id}: unchanged (sha256={source_sha256[:12]}, model={model}) -> {vocals_rel}"
            )
            return {
                **existing,
                "status": "skipped",
                "manifest_updated": manifest_updated,
            }

    dest_dir.mkdir(parents=True, exist_ok=True)
    print(
        f"[RUN ] {shot_id}: extracting 44.1kHz stereo WAV & running local demucs ({model}) "
        f"from {source_media.name}"
    )

    with tempfile.TemporaryDirectory(prefix=f"isolate_{shot_id}_") as tmp_str:
        tmp_dir = Path(tmp_str)
        extracted_wav = tmp_dir / f"{shot_id}_44k_stereo.wav"
        demucs_out = tmp_dir / "demucs_out"
        demucs_out.mkdir(parents=True, exist_ok=True)

        extract_stereo_wav(source_media, extracted_wav)
        demucs_vocals, demucs_no_vocals = run_demucs_vocals(
            extracted_wav,
            demucs_out,
            model=model,
            device=device,
        )
        atomic_move_or_copy(demucs_vocals, vocals_dst)
        atomic_move_or_copy(demucs_no_vocals, no_vocals_dst)

    manifest_updated = False
    if update_manifest:
        manifest_updated = update_manifest_isolated_vocals(manifest_path, shot_id, vocals_rel)
        if manifest_updated:
            print(f"[META] Updated {shot_id}.audio.isolated_vocals -> {vocals_rel}")

    sidecar: dict[str, Any] = {
        "shot_id": shot_id,
        "model": model,
        "source": to_repo_posix(source_media, repo_root=repo_root),
        "source_sha256": source_sha256,
        "vocals": vocals_rel,
        "no_vocals": no_vocals_rel,
        "sample_rate": EXTRACT_SAMPLE_RATE,
        "channels": EXTRACT_CHANNELS,
        "manifest_updated": manifest_updated,
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }
    atomic_write_json(meta_dst, sidecar)

    print(f"[DONE] {shot_id}: saved {vocals_rel} & {no_vocals_rel}")
    return {**sidecar, "status": "done"}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Local voice isolator using ffmpeg (44.1kHz stereo WAV) + Meta Demucs "
            "(--two-stems=vocals -n htdemucs). Saves stems under refs/audio/<shot_id>/."
        )
    )
    parser.add_argument(
        "--manifest",
        default=None,
        help="Path to manifest.json (default: the selected episode's manifest)",
    )
    add_episode_argument(parser)
    parser.add_argument(
        "--shot",
        help="Optional single shot_id to isolate (e.g. sh012)",
    )
    parser.add_argument(
        "--input",
        dest="input_path",
        help="Optional standalone video/audio file to isolate instead of outputs/<shot_id>/video/<shot_id>_omni.mp4",
    )
    parser.add_argument(
        "--model",
        default=DEFAULT_MODEL,
        help=f"Demucs model name (default: {DEFAULT_MODEL})",
    )
    parser.add_argument(
        "--device",
        default=None,
        help="Optional PyTorch device for Demucs (e.g. cpu, cuda)",
    )
    parser.add_argument(
        "--all-shots",
        action="store_true",
        default=False,
        help="When batch-processing manifest.json, include shots without dialogue too",
    )
    parser.add_argument(
        "--update-manifest",
        action="store_true",
        default=False,
        help="Write audio.isolated_vocals path into pipeline/manifest.json for each processed shot",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        default=False,
        help="Re-run Demucs even if source SHA-256 hash and model are unchanged",
    )
    args = parser.parse_args(argv)

    dep_errors = check_dependencies()
    if dep_errors:
        print("[ERR ] Missing required local dependencies:", file=sys.stderr)
        for msg in dep_errors:
            print(f"  - {msg}", file=sys.stderr)
        return 1

    episode = resolve_episode(args.episode)
    manifest_path = Path(args.manifest) if args.manifest else episode.manifest_path
    refs_audio_dir = episode.audio_dir
    outputs_dir = episode.outputs_dir

    # Standalone --input mode
    if args.input_path:
        src_path = Path(args.input_path)
        if not src_path.is_absolute():
            src_path = (ROOT / src_path).resolve()
        shot_id = args.shot or infer_shot_id_from_path(src_path)
        try:
            res = isolate_shot_voice(
                shot_id=shot_id,
                source_media=src_path,
                refs_audio_dir=refs_audio_dir,
                model=args.model,
                device=args.device,
                force=args.force,
                update_manifest=args.update_manifest,
                manifest_path=manifest_path,
                repo_root=ROOT,
            )
            return 0 if res.get("status") in ("done", "skipped") else 1
        except Exception as exc:
            print(f"[ERR ] {exc}", file=sys.stderr)
            return 1

    # Manifest mode (single --shot or batch all dialogue shots)
    if not manifest_path.exists():
        print(f"[ERR ] Manifest not found: {manifest_path}", file=sys.stderr)
        return 1

    raw_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    shots = raw_manifest if isinstance(raw_manifest, list) else raw_manifest.get("shots", [])

    if args.shot:
        target_shots = [s for s in shots if isinstance(s, dict) and s.get("shot_id") == args.shot]
        if not target_shots:
            print(f"[ERR ] Shot '{args.shot}' not found in {manifest_path}", file=sys.stderr)
            return 1
    else:
        target_shots = [
            s
            for s in shots
            if isinstance(s, dict)
            and (args.all_shots or bool(str(s.get("dialogue") or "").strip()))
        ]

    print(
        f"=== Voice Isolator [local Demucs model={args.model}, shots={len(target_shots)}] "
        f"| manifest={manifest_path} ==="
    )
    counts = {"done": 0, "skipped": 0, "missing_source": 0, "error": 0}

    for shot in target_shots:
        shot_id = str(shot["shot_id"])
        source_mp4 = outputs_dir / shot_id / "video" / f"{shot_id}_omni.mp4"
        try:
            res = isolate_shot_voice(
                shot_id=shot_id,
                source_media=source_mp4,
                refs_audio_dir=refs_audio_dir,
                model=args.model,
                device=args.device,
                force=args.force,
                update_manifest=args.update_manifest,
                manifest_path=manifest_path,
                repo_root=ROOT,
            )
            status = res.get("status", "error")
            counts[status if status in counts else "error"] += 1
        except Exception as exc:
            counts["error"] += 1
            print(f"[ERR ] {shot_id}: {exc}", file=sys.stderr)

    print(
        f"=== Summary: total={len(target_shots)} | done={counts['done']} | "
        f"skipped={counts['skipped']} | missing={counts['missing_source']} | "
        f"errors={counts['error']} ==="
    )
    return 0 if counts["error"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
