"""Local Gradio UI wrapping pipeline/frame_upres.py for visual keyframe selection & Nano Banana upres.

Features:
  - Source shot dropdown scanning outputs/*/video/*_omni.mp4
  - Target shot dropdown loaded from pipeline/manifest.json (custom shot IDs also allowed)
  - Video preview player, timestamp slider (step=0.04s) with live FFmpeg raw frame preview,
    and a 'Jump to Last Frame' button (-sseof -0.05)
  - Multi-select character turnaround references from refs/characters/
  - Editable restoration prompt pre-populated with global_prompt_suffix from manifest.json
  - 'Extract & Upres with Nano Banana' button showing Raw vs. Upres'd output side-by-side
  - 'Set as Next Shot Start Frame' button saving refs/shots/<target_shot>_start.png,
    writing its sidecar JSON, and updating <target_shot>.video.first_frame in manifest.json
"""

from __future__ import annotations

import itertools
import json
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import gradio as gr

PIPELINE_DIR = Path(__file__).resolve().parent
if str(PIPELINE_DIR) not in sys.path:
    sys.path.insert(0, str(PIPELINE_DIR))

import frame_upres as fu

try:
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover
    load_dotenv = None

ROOT = fu.ROOT
OUTPUTS_DIR = fu.OUTPUTS_DIR
MANIFEST_PATH = fu.DEFAULT_MANIFEST_PATH
REFS_CHAR_DIR = ROOT / "refs" / "characters"
REFS_SHOTS_DIR = fu.REFS_SHOTS_DIR

PREVIEW_DIR = Path(tempfile.gettempdir()) / "mahabharata_frame_upres_ui"
PREVIEW_DIR.mkdir(parents=True, exist_ok=True)
_preview_counter = itertools.count(1)

MODEL_CHOICES = [
    "gemini-nano-banana-3",
    "gemini-nano-banana-2.1",
    "gemini-3.1-flash-image",
    "gemini-3-pro-image",
    "gemini-2.5-flash-image",
]

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}


def load_manifest() -> dict:
    if not MANIFEST_PATH.exists():
        return {}
    try:
        return fu.load_effective_manifest(MANIFEST_PATH)
    except (OSError, json.JSONDecodeError):
        return {}


def list_source_shots() -> list[str]:
    """Scan outputs/*/video/*_omni.mp4 and return sorted shot_ids."""
    shots: list[str] = []
    if not OUTPUTS_DIR.exists():
        return shots
    for mp4 in sorted(OUTPUTS_DIR.glob("*/video/*_omni.mp4")):
        shot_id = mp4.parent.parent.name
        if mp4.name == f"{shot_id}_omni.mp4":
            shots.append(shot_id)
    return sorted(set(shots))


def list_target_shots() -> list[str]:
    """Read shot_ids from pipeline/manifest.json."""
    manifest = load_manifest()
    return [s["shot_id"] for s in manifest.get("shots", []) if s.get("shot_id")]


def list_character_refs() -> list[str]:
    """Return repo-relative POSIX paths for character turnarounds in refs/characters/."""
    if not REFS_CHAR_DIR.exists():
        return []
    paths = [
        p
        for p in sorted(REFS_CHAR_DIR.iterdir())
        if p.is_file() and p.suffix.lower() in IMAGE_EXTS
    ]
    return [fu.to_repo_posix(p) for p in paths]


def get_source_mp4(from_shot: str | None) -> Path | None:
    if not from_shot:
        return None
    candidate = OUTPUTS_DIR / from_shot / "video" / f"{from_shot}_omni.mp4"
    return candidate if candidate.exists() else None


def probe_video_duration(video_path: Path) -> float:
    """Return exact video duration in seconds via ffprobe (fallback 5.0s)."""
    ffprobe_bin = shutil.which("ffprobe")
    if not ffprobe_bin:
        return 5.0
    try:
        out = subprocess.check_output(
            [
                ffprobe_bin,
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                str(video_path),
            ],
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
        dur = float(out)
        return max(0.04, round(dur, 3))
    except Exception:
        return 5.0


def next_preview_png(prefix: str) -> Path:
    """Allocate a fresh preview PNG path so Gradio always refreshes the displayed image."""
    idx = next(_preview_counter)
    # Keep temp preview folder tidy (keep latest 12 previews)
    existing = sorted(PREVIEW_DIR.glob("preview_*.png"), key=lambda p: p.stat().st_mtime)
    for old in existing[:-12]:
        try:
            old.unlink()
        except OSError:
            pass
    return PREVIEW_DIR / f"preview_{prefix}_{idx:05d}.png"


def get_default_restoration_prompt(selected_refs: list[str] | None = None) -> str:
    """Build the editable restoration prompt pre-populated with global_prompt_suffix."""
    manifest = load_manifest()
    suffix = (manifest.get("global_prompt_suffix") or "").strip()
    ref_paths = [fu.resolve_repo_path(r) for r in (selected_refs or []) if r]
    return fu.build_upres_prompt(ref_paths=ref_paths, global_prompt_suffix=suffix)


def extract_live_preview(
    from_shot: str | None,
    timestamp_sec: float | None,
    use_last_frame: bool = False,
) -> tuple[str | None, str]:
    """Extract a single frame for live UI preview and return (image_path, caption)."""
    video_path = get_source_mp4(from_shot)
    if video_path is None:
        return None, "Select a rendered source shot (`outputs/<shot_id>/video/<shot_id>_omni.mp4`) to preview."

    preview_png = next_preview_png(from_shot or "frame")
    time_spec = None if use_last_frame else f"{max(0.0, float(timestamp_sec or 0.0)):.3f}"
    try:
        fu.extract_frame_png(video_path, preview_png, time_spec=time_spec)
    except Exception as exc:
        return None, f"**FFmpeg error:** {fu.sanitize_error(exc)}"

    label = f"last frame (`-sseof {fu.DEFAULT_LAST_FRAME_OFFSET}`)" if use_last_frame else f"`{float(timestamp_sec or 0.0):.2f}s`"
    return str(preview_png), f"Previewing **{from_shot}** at {label}."


def on_source_shot_change(from_shot: str | None):
    """Load video preview, configure timestamp slider to exact duration, and extract last frame."""
    video_path = get_source_mp4(from_shot)
    if video_path is None:
        return (
            None,
            gr.Slider(minimum=0.0, maximum=10.0, step=0.04, value=0.0),
            None,
            False,
            "No source MP4 found for the selected shot.",
        )

    duration = probe_video_duration(video_path)
    last_ts = max(0.0, round(duration - 0.05, 2))
    preview_img, msg = extract_live_preview(from_shot, last_ts, use_last_frame=True)
    return (
        str(video_path),
        gr.Slider(minimum=0.0, maximum=duration, step=0.04, value=last_ts),
        preview_img,
        True,
        f"Loaded `{fu.to_repo_posix(video_path)}` ({duration:.2f}s). {msg}",
    )


def on_slider_change(from_shot: str | None, timestamp_sec: float, is_last_frame_flag: bool):
    """Update live FFmpeg raw frame preview when scrubbing the timestamp slider."""
    video_path = get_source_mp4(from_shot)
    if video_path is None:
        return None, False, "Select a source shot first."
    preview_img, msg = extract_live_preview(from_shot, timestamp_sec, use_last_frame=False)
    return preview_img, False, msg


def on_jump_last_frame(from_shot: str | None):
    """Jump slider to the last frame and extract using ffmpeg -sseof -0.05."""
    video_path = get_source_mp4(from_shot)
    if video_path is None:
        raise gr.Error("Please select a valid Source Shot first.")

    duration = probe_video_duration(video_path)
    last_ts = max(0.0, round(duration - 0.05, 2))
    preview_img, msg = extract_live_preview(from_shot, last_ts, use_last_frame=True)
    return (
        gr.Slider(minimum=0.0, maximum=duration, step=0.04, value=last_ts),
        preview_img,
        True,
        msg,
    )


def on_refresh_lists(current_source: str | None, current_target: str | None, current_refs: list[str] | None):
    """Refresh source shots, target shots, and character turnaround refs from disk."""
    sources = list_source_shots()
    targets = list_target_shots()
    chars = list_character_refs()

    src_val = current_source if current_source in sources else (sources[0] if sources else None)
    tgt_val = current_target if current_target else (targets[1] if len(targets) > 1 else (targets[0] if targets else "sh020"))
    ref_val = [r for r in (current_refs or []) if r in chars]

    return (
        gr.update(choices=sources, value=src_val),
        gr.update(choices=targets, value=tgt_val),
        gr.update(choices=chars, value=ref_val),
    )


def on_app_load():
    """Initialize dropdowns, video preview, slider, and default restoration prompt on page load."""
    sources = list_source_shots()
    targets = list_target_shots()
    chars = list_character_refs()

    src_val = sources[0] if sources else None
    if src_val and src_val in targets:
        idx = targets.index(src_val)
        tgt_val = targets[idx + 1] if idx + 1 < len(targets) else "sh020"
    else:
        tgt_val = targets[0] if targets else "sh020"

    prompt_val = get_default_restoration_prompt([])

    if src_val:
        video_val, slider_upd, raw_img, is_last, status = on_source_shot_change(src_val)
    else:
        video_val = None
        slider_upd = gr.Slider(minimum=0.0, maximum=10.0, step=0.04, value=0.0)
        raw_img = None
        is_last = True
        status = (
            "No rendered `outputs/*/video/*_omni.mp4` files found yet. "
            "Render a shot with `omni_worker.py --live` then click **Refresh Lists**."
        )

    return (
        gr.update(choices=sources, value=src_val),
        gr.update(choices=targets, value=tgt_val),
        gr.update(choices=chars, value=[]),
        prompt_val,
        video_val,
        slider_upd,
        raw_img,
        is_last,
        status,
    )


def run_extract_and_upres(
    from_shot: str | None,
    to_shot: str | None,
    timestamp_sec: float,
    use_last_frame: bool,
    selected_refs: list[str] | None,
    restoration_prompt: str,
    model: str,
    aspect_ratio: str,
    image_size: str,
    progress=gr.Progress(track_tqdm=False),
):
    """Extract lossless raw PNG and run Nano Banana upres, returning Raw vs Upres'd side-by-side."""
    if not from_shot:
        raise gr.Error("Please select a Source Shot.")
    target_id = (to_shot or "").strip()
    if not target_id:
        raise gr.Error("Please select or enter a Target Shot ID (e.g. sh020).")

    video_path = get_source_mp4(from_shot)
    if video_path is None:
        raise gr.Error(f"Source video not found: outputs/{from_shot}/video/{from_shot}_omni.mp4")

    prompt_text = (restoration_prompt or "").strip()
    if not prompt_text:
        raise gr.Error("Restoration prompt cannot be empty.")

    ref_paths: list[Path] = []
    for ref_str in selected_refs or []:
        ref_path = fu.resolve_repo_path(ref_str)
        if not ref_path.exists():
            raise gr.Error(f"Reference image not found: {ref_path}")
        ref_paths.append(ref_path)

    REFS_SHOTS_DIR.mkdir(parents=True, exist_ok=True)
    raw_png = REFS_SHOTS_DIR / f"{target_id}_start_raw.png"
    candidate_png = PREVIEW_DIR / f"candidate_{target_id}_{next(_preview_counter):05d}.png"

    time_spec = None if use_last_frame else f"{max(0.0, float(timestamp_sec or 0.0)):.3f}"
    progress(0.15, desc="Extracting lossless raw PNG with FFmpeg...")
    fu.extract_frame_png(video_path, raw_png, time_spec=time_spec)
    raw_sha256 = fu.compute_file_sha256(raw_png)

    # Also copy raw PNG to a unique preview file so Gradio forces an immediate image refresh
    raw_display_png = next_preview_png(f"{target_id}_raw")
    shutil.copy2(raw_png, raw_display_png)

    progress(0.45, desc=f"Upscaling & sharpening with {model} ({image_size})...")
    image_bytes = fu.call_nano_banana_upres(
        raw_png=raw_png,
        ref_paths=ref_paths,
        prompt=prompt_text,
        model=model,
        aspect_ratio=aspect_ratio,
        image_size=image_size,
    )
    out_dims = fu.save_output_as_png(image_bytes, candidate_png)
    cand_sha256 = fu.compute_file_sha256(candidate_png)

    manifest = load_manifest()
    global_suffix = (manifest.get("global_prompt_suffix") or "").strip()

    pending_state = {
        "from_shot": from_shot,
        "to_shot": target_id,
        "source_video": fu.to_repo_posix(video_path),
        "source_video_sha256": fu.compute_file_sha256(video_path),
        "extract_time": (
            f"sseof:{fu.DEFAULT_LAST_FRAME_OFFSET}"
            if use_last_frame
            else f"{max(0.0, float(timestamp_sec or 0.0)):.3f}"
        ),
        "raw_frame_path": fu.to_repo_posix(raw_png),
        "raw_frame_sha256": raw_sha256,
        "candidate_png": str(candidate_png),
        "output_sha256": cand_sha256,
        "output_dimensions": out_dims,
        "refs": [
            {
                "path": fu.to_repo_posix(p),
                "filename": p.name,
                "sha256": fu.compute_file_sha256(p),
            }
            for p in ref_paths
        ],
        "model": model,
        "aspect_ratio": aspect_ratio,
        "image_size": image_size,
        "global_prompt_suffix": global_suffix,
        "prompt": prompt_text,
    }

    dims_str = f"{out_dims[0]}x{out_dims[1]}" if out_dims else "unknown"
    status_md = (
        f"**Upres ready for review!** ({dims_str}, model=`{model}`)  \n"
        f"**Raw extracted:** `{fu.to_repo_posix(raw_png)}`  \n"
        f"Compare **Raw Frame** vs **Upres'd Output** side-by-side, then click "
        f"**Set as Next Shot Start Frame** to approve and save to `refs/shots/{target_id}_start.png`."
    )
    progress(1.0, desc="Done!")
    return str(raw_display_png), str(candidate_png), pending_state, status_md


def approve_and_set_start_frame(pending_state: dict | None, current_to_shot: str | None):
    """Copy approved upres PNG to refs/shots/<target_shot>_start.png, write JSON, update manifest."""
    if not pending_state or not pending_state.get("candidate_png"):
        raise gr.Error("Run 'Extract & Upres with Nano Banana' first before approving.")

    candidate_png = Path(pending_state["candidate_png"])
    if not candidate_png.exists():
        raise gr.Error("Staged upres image not found. Please run 'Extract & Upres with Nano Banana' again.")

    target_id = (current_to_shot or pending_state.get("to_shot") or "").strip()
    if not target_id:
        raise gr.Error("Please specify a Target Shot ID.")

    REFS_SHOTS_DIR.mkdir(parents=True, exist_ok=True)
    final_png = REFS_SHOTS_DIR / f"{target_id}_start.png"
    sidecar_json = REFS_SHOTS_DIR / f"{target_id}_start.json"

    # Atomic copy into refs/shots/<target_shot>_start.png
    tmp_png = final_png.with_name(f".{final_png.stem}.tmp.png")
    try:
        shutil.copy2(candidate_png, tmp_png)
        os.replace(tmp_png, final_png)
    finally:
        if tmp_png.exists():
            try:
                tmp_png.unlink()
            except OSError:
                pass

    final_rel = fu.to_repo_posix(final_png)
    manifest_updated = False
    manifest_note = ""
    if MANIFEST_PATH.exists():
        try:
            version = fu.save_frame_version(
                manifest_path=MANIFEST_PATH,
                shot_id=target_id,
                slot="first_frame",
                src=final_png,
                source={
                    "type": "frame_upres_ui",
                    "from_shot": pending_state.get("from_shot"),
                    "extract_time": pending_state.get("extract_time"),
                },
            )
            manifest_updated = bool(version.get("manifest_updated"))
            final_rel = version["path"]
            manifest_note = (
                f"Saved as `{target_id}` start-frame {version['version']} and set "
                f"`{target_id}.video.first_frame` -> `{final_rel}`."
            )
        except KeyError:
            manifest_note = (
                f"Note: `{target_id}` was not found in the manifest, "
                f"so it was not modified (image & sidecar were still saved)."
            )
    else:
        manifest_note = f"Note: `{MANIFEST_PATH}` not found; manifest was not modified."

    sidecar = {
        "from_shot": pending_state["from_shot"],
        "to_shot": target_id,
        "source_video": pending_state["source_video"],
        "source_video_sha256": pending_state["source_video_sha256"],
        "extract_time": pending_state["extract_time"],
        "raw_frame_path": pending_state["raw_frame_path"],
        "raw_frame_sha256": pending_state["raw_frame_sha256"],
        "output_path": final_rel,
        "output_sha256": fu.compute_file_sha256(final_png),
        "output_dimensions": pending_state.get("output_dimensions"),
        "refs": pending_state.get("refs", []),
        "model": pending_state["model"],
        "aspect_ratio": pending_state["aspect_ratio"],
        "image_size": pending_state["image_size"],
        "global_prompt_suffix": pending_state.get("global_prompt_suffix", ""),
        "prompt": pending_state["prompt"],
        "manifest_updated": manifest_updated,
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }
    sidecar_json.write_text(
        json.dumps(sidecar, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    gr.Info(f"Saved {final_rel}!")
    status_md = (
        f"**Approved & Saved:** `{final_png}`  \n"
        f"**Sidecar JSON:** `{sidecar_json}`  \n"
        f"**Manifest:** {manifest_note}"
    )
    return status_md


def build_ui() -> gr.Blocks:
    if load_dotenv is not None:
        env_path = ROOT / ".env"
        if env_path.exists():
            load_dotenv(env_path)

    sources = list_source_shots()
    targets = list_target_shots()
    chars = list_character_refs()
    default_prompt = get_default_restoration_prompt([])

    with gr.Blocks(title="Frame Upres Studio — Nano Banana Bridge") as demo:
        use_last_frame_state = gr.State(True)
        pending_upres_state = gr.State(None)

        gr.Markdown(
            "# Frame Upres Studio (Nano Banana)\n"
            "Scrub a rendered Omni shot to pick a transition keyframe, restore & sharpen it "
            "with Nano Banana, compare side-by-side, and set it as the next shot's `first_frame`."
        )

        with gr.Row():
            source_shot_dd = gr.Dropdown(
                label="Source Shot (outputs/*/video/*_omni.mp4)",
                choices=sources,
                value=sources[0] if sources else None,
                interactive=True,
                scale=3,
            )
            target_shot_dd = gr.Dropdown(
                label="Target Shot (pipeline/manifest.json)",
                choices=targets,
                value=targets[1] if len(targets) > 1 else (targets[0] if targets else "sh020"),
                allow_custom_value=True,
                interactive=True,
                scale=3,
            )
            refresh_btn = gr.Button("Refresh Lists", scale=1)

        with gr.Row():
            with gr.Column(scale=1):
                video_preview = gr.Video(
                    label="Source Video Preview",
                    interactive=False,
                )
                with gr.Row():
                    timestamp_slider = gr.Slider(
                        label="Timestamp (seconds)",
                        minimum=0.0,
                        maximum=10.0,
                        step=0.04,
                        value=0.0,
                        interactive=True,
                        scale=4,
                    )
                    last_frame_btn = gr.Button("Jump to Last Frame", scale=1)

            with gr.Column(scale=1):
                refs_multiselect = gr.Dropdown(
                    label="Character Turnaround Refs (optional, from refs/characters/)",
                    choices=chars,
                    value=[],
                    multiselect=True,
                    interactive=True,
                )
                with gr.Row():
                    model_dd = gr.Dropdown(
                        label="Nano Banana Model",
                        choices=MODEL_CHOICES,
                        value=fu.DEFAULT_MODEL,
                        allow_custom_value=True,
                        interactive=True,
                        scale=2,
                    )
                    aspect_dd = gr.Dropdown(
                        label="Aspect Ratio",
                        choices=["16:9", "9:16"],
                        value=fu.DEFAULT_ASPECT_RATIO,
                        interactive=True,
                        scale=1,
                    )
                    size_dd = gr.Dropdown(
                        label="Output Size",
                        choices=["1K", "2K", "4K"],
                        value=fu.DEFAULT_IMAGE_SIZE,
                        interactive=True,
                        scale=1,
                    )

                prompt_box = gr.Textbox(
                    label="Restoration Prompt (pre-populated with global_prompt_suffix from manifest.json)",
                    value=default_prompt,
                    lines=6,
                    interactive=True,
                )
                with gr.Row():
                    rebuild_prompt_btn = gr.Button("Rebuild Default Prompt", scale=1)
                    upres_btn = gr.Button(
                        "Extract & Upres with Nano Banana",
                        variant="primary",
                        scale=2,
                    )

        status_md = gr.Markdown(value="Select a source shot to begin.")

        gr.Markdown("### Raw Extracted Frame vs. Nano Banana Upres")
        with gr.Row():
            raw_image_view = gr.Image(
                label="Raw Extracted Frame (FFmpeg)",
                type="filepath",
                interactive=False,
            )
            upres_image_view = gr.Image(
                label="Upres'd Output (Nano Banana)",
                type="filepath",
                interactive=False,
            )

        approve_btn = gr.Button(
            "Set as Next Shot Start Frame",
            variant="primary",
        )

        # Startup load
        demo.load(
            fn=on_app_load,
            inputs=[],
            outputs=[
                source_shot_dd,
                target_shot_dd,
                refs_multiselect,
                prompt_box,
                video_preview,
                timestamp_slider,
                raw_image_view,
                use_last_frame_state,
                status_md,
            ],
        )

        refresh_btn.click(
            fn=on_refresh_lists,
            inputs=[source_shot_dd, target_shot_dd, refs_multiselect],
            outputs=[source_shot_dd, target_shot_dd, refs_multiselect],
        )

        source_shot_dd.input(
            fn=on_source_shot_change,
            inputs=[source_shot_dd],
            outputs=[
                video_preview,
                timestamp_slider,
                raw_image_view,
                use_last_frame_state,
                status_md,
            ],
        )

        timestamp_slider.input(
            fn=on_slider_change,
            inputs=[source_shot_dd, timestamp_slider, use_last_frame_state],
            outputs=[raw_image_view, use_last_frame_state, status_md],
            trigger_mode="always_last",
        )

        last_frame_btn.click(
            fn=on_jump_last_frame,
            inputs=[source_shot_dd],
            outputs=[timestamp_slider, raw_image_view, use_last_frame_state, status_md],
        )

        rebuild_prompt_btn.click(
            fn=get_default_restoration_prompt,
            inputs=[refs_multiselect],
            outputs=[prompt_box],
        )

        upres_btn.click(
            fn=run_extract_and_upres,
            inputs=[
                source_shot_dd,
                target_shot_dd,
                timestamp_slider,
                use_last_frame_state,
                refs_multiselect,
                prompt_box,
                model_dd,
                aspect_dd,
                size_dd,
            ],
            outputs=[
                raw_image_view,
                upres_image_view,
                pending_upres_state,
                status_md,
            ],
        )

        approve_btn.click(
            fn=approve_and_set_start_frame,
            inputs=[pending_upres_state, target_shot_dd],
            outputs=[status_md],
        )

    return demo


if __name__ == "__main__":
    app = build_ui()
    app.launch(server_name="127.0.0.1", server_port=7861, inbrowser=True)
