"""Final movie assembler that concatenates approved shot takes in sequence_order.

Reads pipeline/manifest.json, sorts shots by sequence_order, locates each shot's
canonical clip at outputs/<shot_id>/video/<shot_id>_omni.mp4 (and sidecar .json),
normalizes video (scale+pad, 24 fps, yuv420p) and audio (loudnorm or generated
stereo silence), optionally burns a subtle bottom-left director review slate
(`<shot_id> | <take> | <timecode>`) in `--mode review`, and atomically writes:
  - outputs/final/hastinapur_<mode>_<res>.mp4
  - outputs/final/hastinapur_<mode>_<res>.json
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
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
DEFAULT_MANIFEST_PATH = _DEFAULT_EPISODE.manifest_path
PIPELINE_DIR = ROOT / "pipeline"

DEFAULT_MODE = "master"
DEFAULT_RES = "1280x720"
DEFAULT_CROSSFADE_SEC = 0.12
TARGET_FPS = 24
TARGET_SAMPLE_RATE = 48000
AUDIO_BITRATE = "192k"

VALID_MODES = ("master", "review")
RES_PATTERN = re.compile(r"^(\d{2,4})x(\d{2,4})$", re.IGNORECASE)


def parse_resolution(res_str: str) -> tuple[int, int, str]:
    """Parse a 'WIDTHxHEIGHT' string into (width, height, canonical_str)."""
    cleaned = (res_str or "").strip().lower()
    match = RES_PATTERN.match(cleaned)
    if not match:
        raise ValueError(
            f"Invalid resolution '{res_str}'. Expected WIDTHxHEIGHT (e.g. 1280x720, 1920x1080, 3840x2160)."
        )
    width, height = int(match.group(1)), int(match.group(2))
    if width < 64 or height < 64 or width % 2 != 0 or height % 2 != 0:
        raise ValueError(
            f"Resolution '{res_str}' must have even dimensions >= 64 (got {width}x{height})."
        )
    return width, height, f"{width}x{height}"


def format_timecode(seconds: float) -> str:
    """Format seconds as MM:SS.s for fallback review slates."""
    total = max(0.0, float(seconds))
    mins = int(total // 60)
    secs = total - mins * 60
    return f"{mins:02d}:{secs:04.1f}"


def escape_drawtext_text(text: str) -> str:
    """Escape characters special to FFmpeg drawtext filter expressions."""
    escaped = text.replace("\\", "\\\\")
    escaped = escaped.replace(":", "\\:")
    escaped = escaped.replace("'", "\\'")
    escaped = escaped.replace("%", "\\%")
    return escaped


def find_slate_fontfile() -> str | None:
    """Return a readable monospace/sans TTF font path if available on the host."""
    candidates = [
        Path("C:/Windows/Fonts/consola.ttf"),
        Path("C:/Windows/Fonts/arial.ttf"),
        Path("C:/Windows/Fonts/segoeui.ttf"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
        Path("/System/Library/Fonts/Menlo.ttc"),
    ]
    for candidate in candidates:
        if candidate.exists():
            # FFmpeg filtergraph requires forward slashes and escaped drive colon
            return str(candidate).replace("\\", "/").replace(":", "\\:")
    return None


def probe_clip(clip_path: Path, ffprobe_bin: str) -> dict[str, Any]:
    """Inspect duration and audio stream presence via ffprobe."""
    cmd = [
        ffprobe_bin,
        "-v",
        "error",
        "-show_entries",
        "format=duration:stream=codec_type,duration,width,height",
        "-of",
        "json",
        str(clip_path),
    ]
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if proc.returncode != 0:
        err = (proc.stderr or "").strip()
        raise RuntimeError(f"ffprobe failed for {clip_path}: {err}")

    info = json.loads(proc.stdout or "{}")
    streams = info.get("streams") or []
    fmt = info.get("format") or {}

    has_audio = any(s.get("codec_type") == "audio" for s in streams)
    duration_val = fmt.get("duration")
    if duration_val is None:
        for stream in streams:
            if stream.get("duration") is not None:
                duration_val = stream.get("duration")
                break
    duration_sec = round(float(duration_val), 3) if duration_val is not None else 0.0

    video_stream = next((s for s in streams if s.get("codec_type") == "video"), {})
    video_dur_raw = video_stream.get("duration")
    video_duration_sec = (
        round(float(video_dur_raw), 3) if video_dur_raw is not None else duration_sec
    )
    return {
        "duration_sec": duration_sec,
        "video_duration_sec": video_duration_sec,
        "has_audio": has_audio,
        "width": video_stream.get("width"),
        "height": video_stream.get("height"),
    }


def read_json_safe(path: Path) -> dict[str, Any] | None:
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except (OSError, json.JSONDecodeError):
        return None


def sort_manifest_shots(raw_manifest: dict[str, Any] | list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return manifest shots sorted stably by integer sequence_order."""
    shots = raw_manifest if isinstance(raw_manifest, list) else raw_manifest.get("shots", [])
    if not isinstance(shots, list):
        raise ValueError("Manifest 'shots' must be a list.")

    def _sort_key(item: tuple[int, dict[str, Any]]) -> tuple[int, int]:
        idx, shot = item
        seq = shot.get("sequence_order") if isinstance(shot, dict) else None
        if isinstance(seq, int) and not isinstance(seq, bool):
            return (seq, idx)
        return (10**9, idx)

    return [shot for _, shot in sorted(enumerate(shots), key=_sort_key) if isinstance(shot, dict)]


def build_normalize_command(
    *,
    ffmpeg_bin: str,
    input_mp4: Path,
    output_mp4: Path,
    width: int,
    height: int,
    has_audio: bool,
    duration_sec: float,
    mode: str,
    slate_text: str | None = None,
) -> list[str]:
    """Build FFmpeg command to normalize a single shot clip before concatenation."""
    vf_parts = [
        f"scale={width}:{height}:force_original_aspect_ratio=decrease",
        f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:black",
        "setsar=1",
        f"fps={TARGET_FPS}",
        "format=yuv420p",
    ]

    if mode == "review" and slate_text:
        font_size = max(16, int(round(height * 0.025)))
        margin = max(16, int(round(height * 0.03)))
        escaped_text = escape_drawtext_text(slate_text)
        fontfile = find_slate_fontfile()
        font_opt = f"fontfile='{fontfile}':" if fontfile else ""
        vf_parts.append(
            f"drawtext={font_opt}text='{escaped_text}':"
            f"x={margin}:y=h-th-{margin}:"
            f"fontsize={font_size}:fontcolor=white@0.88:"
            f"box=1:boxcolor=black@0.55:boxborderw=8"
        )

    vf = ",".join(vf_parts)

    cmd = [ffmpeg_bin, "-y", "-i", str(input_mp4)]
    if has_audio:
        cmd.extend(
            [
                "-vf",
                vf,
                "-af",
                f"loudnorm=I=-16:TP=-1.5:LRA=11,aresample={TARGET_SAMPLE_RATE},aformat=channel_layouts=stereo",
                "-map",
                "0:v:0",
                "-map",
                "0:a:0",
            ]
        )
    else:
        silent_dur = max(0.1, duration_sec or 1.0)
        cmd.extend(
            [
                "-f",
                "lavfi",
                "-t",
                f"{silent_dur:.3f}",
                "-i",
                f"anullsrc=channel_layout=stereo:sample_rate={TARGET_SAMPLE_RATE}",
                "-vf",
                vf,
                "-map",
                "0:v:0",
                "-map",
                "1:a:0",
                "-shortest",
            ]
        )

    cmd.extend(
        [
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            "18",
            "-pix_fmt",
            "yuv420p",
            "-r",
            str(TARGET_FPS),
            "-video_track_timescale",
            str(TARGET_FPS * 1000),
            "-c:a",
            "aac",
            "-b:a",
            AUDIO_BITRATE,
            "-ar",
            str(TARGET_SAMPLE_RATE),
            "-ac",
            "2",
            str(output_mp4),
        ]
    )
    return cmd


def build_xfade_filtergraph(
    durations: list[float],
    fade_sec: float,
    *,
    fps: int = TARGET_FPS,
) -> tuple[str, list[float], list[float]]:
    """Build FFmpeg filter_complex script chaining xfade + acrossfade across normalized clips.

    Returns (filter_script, per_cut_fades, per_cut_offsets).
    Each clip's audio is padded/trimmed to its exact video duration before acrossfade
    so audio and video stay tightly synchronized across long timelines.
    """
    if len(durations) < 2:
        raise ValueError("build_xfade_filtergraph requires at least 2 clips.")
    if fade_sec <= 0:
        raise ValueError("fade_sec must be > 0 for xfade filtergraph.")

    lines: list[str] = []
    timebase = f"1/{fps * 1000}"

    # Prepare every input stream with identical timebase, pixel format, fps, and exact audio sample count
    for idx, dur in enumerate(durations):
        safe_dur = max(0.05, float(dur))
        exact_samples = max(1, int(round(safe_dur * TARGET_SAMPLE_RATE)))
        lines.append(
            f"[{idx}:v]settb={timebase},fps={fps},format=yuv420p,setpts=PTS-STARTPTS[v{idx}]"
        )
        lines.append(
            f"[{idx}:a]aresample={TARGET_SAMPLE_RATE},aformat=channel_layouts=stereo,"
            f"apad,atrim=end_sample={exact_samples},asetpts=PTS-STARTPTS[a{idx}]"
        )

    per_cut_fades: list[float] = []
    per_cut_offsets: list[float] = []

    timeline_dur = max(0.05, float(durations[0]))
    prev_v = "v0"
    prev_a = "a0"

    for idx in range(1, len(durations)):
        prev_dur = max(0.05, float(durations[idx - 1]))
        curr_dur = max(0.05, float(durations[idx]))
        eff_fade = round(min(float(fade_sec), prev_dur * 0.4, curr_dur * 0.4), 3)
        eff_fade = max(0.01, eff_fade)
        offset = round(max(0.0, timeline_dur - eff_fade), 3)

        out_v = "vout" if idx == len(durations) - 1 else f"vx{idx}"
        out_a = "aout" if idx == len(durations) - 1 else f"ax{idx}"

        lines.append(
            f"[{prev_v}][v{idx}]xfade=transition=fade:duration={eff_fade:.3f}:offset={offset:.3f}[{out_v}]"
        )
        lines.append(
            f"[{prev_a}][a{idx}]acrossfade=d={eff_fade:.3f}:c1=tri:c2=tri[{out_a}]"
        )

        per_cut_fades.append(eff_fade)
        per_cut_offsets.append(offset)
        timeline_dur = offset + curr_dur
        prev_v = out_v
        prev_a = out_a

    return ";\n".join(lines), per_cut_fades, per_cut_offsets


def atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    """Write JSON atomically via a same-directory temp file and os.replace."""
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


def _media_url_for(path: Path) -> str:
    """Return the server's /media/outputs URL for a file under outputs/ (episode-aware)."""
    try:
        rel = path.resolve().relative_to((ROOT / "outputs").resolve()).as_posix()
        return f"/media/outputs/{rel}"
    except ValueError:
        return f"/media/outputs/final/{path.name}"


def assemble_movie(
    *,
    manifest_path: Path = DEFAULT_MANIFEST_PATH,
    outputs_dir: Path = OUTPUTS_DIR,
    mode: str = DEFAULT_MODE,
    resolution: str = DEFAULT_RES,
    crossfade_sec: float = DEFAULT_CROSSFADE_SEC,
    strict: bool = False,
) -> dict[str, Any]:
    """Concatenate approved canonical shot clips in sequence_order into a master or review cut."""
    if mode not in VALID_MODES:
        raise ValueError(f"Unsupported mode '{mode}'. Choose one of: {', '.join(VALID_MODES)}.")
    if crossfade_sec < 0:
        raise ValueError(f"crossfade_sec must be >= 0 (got {crossfade_sec}).")

    width, height, canonical_res = parse_resolution(resolution)

    if not manifest_path.exists():
        raise FileNotFoundError(f"Manifest not found: {manifest_path}")

    ffmpeg_bin = shutil.which("ffmpeg")
    ffprobe_bin = shutil.which("ffprobe")
    if not ffmpeg_bin or not ffprobe_bin:
        raise RuntimeError(
            "Both 'ffmpeg' and 'ffprobe' must be available in PATH to assemble movies."
        )

    raw_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    sorted_shots = sort_manifest_shots(raw_manifest)

    print(
        f"=== Movie Assembly [mode={mode}, res={canonical_res}, fps={TARGET_FPS}, "
        f"crossfade={crossfade_sec:g}s, strict={strict}] | manifest={manifest_path} ==="
    )

    resolved_clips: list[dict[str, Any]] = []
    skipped_shots: list[str] = []
    seen_shot_ids: set[str] = set()

    for shot in sorted_shots:
        shot_id = str(shot.get("shot_id") or "").strip()
        if not shot_id:
            continue
        if shot_id in seen_shot_ids:
            print(f"[WARN] {shot_id}: duplicate shot_id in manifest, skipping duplicate entry")
            continue
        seen_shot_ids.add(shot_id)

        clip_path = outputs_dir / shot_id / "video" / f"{shot_id}_omni.mp4"
        meta_path = outputs_dir / shot_id / "video" / f"{shot_id}_omni.json"

        if not clip_path.exists():
            print(f"[WARN] {shot_id}: missing canonical clip ({clip_path}), skipping")
            skipped_shots.append(shot_id)
            continue

        sidecar = read_json_safe(meta_path) or {}
        probe = probe_clip(clip_path, ffprobe_bin)
        resolved_clips.append(
            {
                "shot": shot,
                "shot_id": shot_id,
                "sequence_order": shot.get("sequence_order"),
                "clip_path": clip_path,
                "meta_path": meta_path,
                "sidecar": sidecar,
                "take": str(sidecar.get("take") or "canonical"),
                "approved": bool(sidecar.get("approved", False)),
                "approved_at": sidecar.get("approved_at"),
                "duration_sec": probe["duration_sec"],
                "has_audio": probe["has_audio"],
            }
        )

    if strict and skipped_shots:
        raise FileNotFoundError(
            f"Strict mode enabled: missing canonical clip(s) for shot(s): {', '.join(skipped_shots)}"
        )

    if not resolved_clips:
        raise RuntimeError(
            f"No canonical shot clips found under {outputs_dir}/<shot_id>/video/<shot_id>_omni.mp4."
        )

    final_dir = outputs_dir / "final"
    final_dir.mkdir(parents=True, exist_ok=True)
    output_mp4 = final_dir / f"hastinapur_{mode}_{canonical_res}.mp4"
    output_json = final_dir / f"hastinapur_{mode}_{canonical_res}.json"
    tmp_output_mp4 = final_dir / f".{output_mp4.stem}.tmp{output_mp4.suffix}"

    included_records: list[dict[str, Any]] = []
    running_start_sec = 0.0

    with tempfile.TemporaryDirectory(prefix="assemble_norm_") as tmp_dir_str:
        tmp_dir = Path(tmp_dir_str)
        norm_paths: list[Path] = []
        norm_durations: list[float] = []
        concat_entries: list[str] = []

        for idx, item in enumerate(resolved_clips):
            shot_id = item["shot_id"]
            take = item["take"]
            dur = item["duration_sec"]
            end_sec = round(running_start_sec + dur, 3)

            manifest_tc = (item["shot"].get("timecode") or "").strip()
            slate_tc = manifest_tc or f"{format_timecode(running_start_sec)}-{format_timecode(end_sec)}"
            slate_text = f"{shot_id} | {take} | {slate_tc}" if mode == "review" else None

            norm_path = tmp_dir / f"{idx:03d}_{shot_id}.mp4"
            audio_desc = "loudnorm" if item["has_audio"] else "silent stereo track"
            print(
                f"[NORM] ({idx + 1}/{len(resolved_clips)}) {shot_id} [{take}] "
                f"({dur:.2f}s, {audio_desc})"
                + (f" slate='{slate_text}'" if slate_text else "")
            )

            norm_cmd = build_normalize_command(
                ffmpeg_bin=ffmpeg_bin,
                input_mp4=item["clip_path"],
                output_mp4=norm_path,
                width=width,
                height=height,
                has_audio=item["has_audio"],
                duration_sec=dur,
                mode=mode,
                slate_text=slate_text,
            )
            proc = subprocess.run(norm_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            if proc.returncode != 0:
                err_tail = (proc.stderr or "").strip().splitlines()[-12:]
                raise RuntimeError(
                    f"ffmpeg normalization failed for '{shot_id}' (exit {proc.returncode}):\n"
                    + "\n".join(err_tail)
                )

            norm_probe = probe_clip(norm_path, ffprobe_bin)
            norm_dur = norm_probe.get("video_duration_sec") or norm_probe["duration_sec"] or dur
            end_sec = round(running_start_sec + norm_dur, 3)

            norm_paths.append(norm_path)
            norm_durations.append(norm_dur)
            escaped_concat_path = str(norm_path).replace("\\", "/").replace("'", "'\\''")
            concat_entries.append(f"file '{escaped_concat_path}'")

            included_records.append(
                {
                    "shot_id": shot_id,
                    "sequence_order": item["sequence_order"],
                    "take": take,
                    "approved": item["approved"],
                    "approved_at": item["approved_at"],
                    "timecode": slate_tc,
                    "start_sec": round(running_start_sec, 3),
                    "end_sec": end_sec,
                    "duration_sec": round(norm_dur, 3),
                    "had_audio": item["has_audio"],
                    "source_video": str(item["clip_path"]),
                }
            )
            running_start_sec = end_sec

        use_xfade = crossfade_sec > 0 and len(norm_paths) >= 2
        if use_xfade:
            filter_script, cut_fades, cut_offsets = build_xfade_filtergraph(
                norm_durations,
                crossfade_sec,
                fps=TARGET_FPS,
            )
            # Update shot start/end timestamps to reflect overlapping crossfades
            for idx, rec in enumerate(included_records):
                if idx == 0:
                    rec["start_sec"] = 0.0
                    rec["end_sec"] = round(norm_durations[0], 3)
                else:
                    rec["start_sec"] = cut_offsets[idx - 1]
                    rec["end_sec"] = round(cut_offsets[idx - 1] + norm_durations[idx], 3)
                    rec["crossfade_in_sec"] = cut_fades[idx - 1]
            running_start_sec = included_records[-1]["end_sec"]

            join_cmd: list[str] = [ffmpeg_bin, "-y"]
            for p in norm_paths:
                join_cmd.extend(["-i", str(p)])
            join_cmd.extend(
                [
                    "-filter_complex",
                    filter_script.replace("\n", ""),
                    "-map",
                    "[vout]",
                    "-map",
                    "[aout]",
                    "-c:v",
                    "libx264",
                    "-preset",
                    "medium",
                    "-crf",
                    "18",
                    "-pix_fmt",
                    "yuv420p",
                    "-r",
                    str(TARGET_FPS),
                    "-c:a",
                    "aac",
                    "-b:a",
                    AUDIO_BITRATE,
                    "-ar",
                    str(TARGET_SAMPLE_RATE),
                    "-ac",
                    "2",
                    "-movflags",
                    "+faststart",
                    str(tmp_output_mp4),
                ]
            )
            join_desc = (
                f"Joining {len(included_records)} normalized clips with "
                f"{crossfade_sec:g}s xfade+acrossfade -> {output_mp4}"
            )
        else:
            concat_list_path = tmp_dir / "concat_list.txt"
            concat_list_path.write_text("\n".join(concat_entries) + "\n", encoding="utf-8")
            join_cmd = [
                ffmpeg_bin,
                "-y",
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                str(concat_list_path),
                "-c",
                "copy",
                "-movflags",
                "+faststart",
                str(tmp_output_mp4),
            ]
            join_desc = f"Concatenating {len(included_records)} normalized clips (hard cuts) -> {output_mp4}"

        try:
            print(f"[JOIN] {join_desc}")
            concat_proc = subprocess.run(
                join_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True
            )
            if concat_proc.returncode != 0 or not tmp_output_mp4.exists():
                err_tail = (concat_proc.stderr or "").strip().splitlines()[-12:]
                raise RuntimeError(
                    f"ffmpeg join failed (exit {concat_proc.returncode}):\n"
                    + "\n".join(err_tail)
                )
            os.replace(tmp_output_mp4, output_mp4)
        finally:
            if tmp_output_mp4.exists():
                try:
                    tmp_output_mp4.unlink()
                except OSError:
                    pass

    final_probe = probe_clip(output_mp4, ffprobe_bin)
    total_runtime = round(final_probe["duration_sec"] or running_start_sec, 3)

    summary: dict[str, Any] = {
        "mode": mode,
        "resolution": canonical_res,
        "width": width,
        "height": height,
        "fps": TARGET_FPS,
        "crossfade_sec": float(crossfade_sec),
        "output_path": str(output_mp4),
        "video_url": _media_url_for(output_mp4),
        "shot_count": len(included_records),
        "total_duration_sec": total_runtime,
        "skipped_shots": skipped_shots,
        "shots": included_records,
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }
    atomic_write_json(output_json, summary)

    print(
        f"[DONE] Saved {output_mp4} ({len(included_records)} shots, "
        f"{total_runtime:.2f}s total, skipped={len(skipped_shots)})"
    )
    print(f"       Sidecar: {output_json}")
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Assemble approved canonical shot clips into a master cut or director review reel."
    )
    parser.add_argument(
        "--manifest",
        default=None,
        help="Path to manifest.json (default: the selected episode's manifest)",
    )
    add_episode_argument(parser)
    parser.add_argument(
        "--mode",
        choices=VALID_MODES,
        default=DEFAULT_MODE,
        help="Assembly mode: 'master' (clean cut) or 'review' (burned-in shot/take/timecode slate)",
    )
    parser.add_argument(
        "--res",
        default=DEFAULT_RES,
        help=f"Target resolution WIDTHxHEIGHT (default: {DEFAULT_RES}; e.g. 1920x1080, 3840x2160)",
    )
    parser.add_argument(
        "--crossfade",
        type=float,
        default=DEFAULT_CROSSFADE_SEC,
        help=(
            f"Crossfade duration in seconds between consecutive shots via xfade+acrossfade "
            f"(default: {DEFAULT_CROSSFADE_SEC:g}; set 0 for hard cuts)"
        ),
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Fail instead of skipping if any manifest shot is missing its canonical _omni.mp4 clip",
    )
    args = parser.parse_args()

    try:
        episode = resolve_episode(args.episode)
        assemble_movie(
            manifest_path=Path(args.manifest) if args.manifest else episode.manifest_path,
            outputs_dir=episode.outputs_dir,
            mode=args.mode,
            resolution=args.res,
            crossfade_sec=args.crossfade,
            strict=args.strict,
        )
    except Exception as exc:
        print(f"[ERR ] {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
