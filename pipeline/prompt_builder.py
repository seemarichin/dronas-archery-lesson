"""Multimodal audio-to-video prompt builder using Gemini (google-genai SDK).

Reads shots from pipeline/manifest.json, inspects outputs/<shot_id>/audio/<shot_id>_dialog.wav
and <shot_id>_dialog.json, uploads the WAV to the Gemini Files API, asks the model for
structured acting/pacing analysis + a combined Omni video prompt, computes padded/clamped
duration_sec, caches via SHA-256 input_hash, and writes
outputs/<shot_id>/video/<shot_id>_prompt.json.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import sys
import time
import wave
from datetime import datetime, timezone
from pathlib import Path

from pydantic import BaseModel, Field

try:
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover
    load_dotenv = None

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pipeline.episode import (  # noqa: E402
    add_episode_argument,
    default_episode_safe,
    load_effective_manifest,
    resolve_episode,
)

OUTPUTS_DIR = default_episode_safe().outputs_dir
PIPELINE_DIR = ROOT / "pipeline"

DEFAULT_MODEL = "gemini-3.5-flash-lite"
DEFAULT_PAD_SEC = 0.5
MIN_DURATION_SEC = 3
MAX_DURATION_SEC = 15
KEYFRAME_MAX_DURATION_SEC = 10


class PromptBuildResponse(BaseModel):
    tone: str = Field(
        description="Emotional tone, vocal warmth/intensity, and demeanor heard in the audio."
    )
    pacing_notes: str = Field(
        description="Speech rhythm, exact pauses/beats, cadence, and emphasized words heard in the audio."
    )
    acting_cues: list[str] = Field(
        description="Chronological facial expression, gaze, head/body posture, and lip-sync cues timed to the audio."
    )
    prompt: str = Field(
        description=(
            "Final single-paragraph video generation prompt for Gemini Omni 1.2 Flash combining "
            "the visual setting from video.prompt, any background_action for non-speaking characters, "
            "the exact spoken dialogue line, facial/lip-sync acting direction matching the audio's "
            "emotion and pauses, and ambient sound cues."
        )
    )


def compute_file_sha256(file_path: Path, chunk_size: int = 1024 * 1024) -> str:
    """Compute the full SHA-256 hex digest of a file."""
    hasher = hashlib.sha256()
    with file_path.open("rb") as f:
        while chunk := f.read(chunk_size):
            hasher.update(chunk)
    return hasher.hexdigest()


def compute_input_hash(
    wav_sha256: str,
    video_prompt: str,
    dialogue: str,
    model: str,
    background_action: str = "",
    global_prompt_suffix: str = "",
    speaker: str = "",
    voice_direction: str = "",
    duration_sec: int | float | None = None,
) -> str:
    """Compute a SHA-256 digest covering inputs so manifest edits invalidate cached prompts."""
    payload = {
        "wav_sha256": wav_sha256,
        "video_prompt": video_prompt,
        "background_action": background_action,
        "global_prompt_suffix": global_prompt_suffix,
        "dialogue": dialogue,
        "speaker": speaker,
        "voice_direction": voice_direction,
        "duration_sec": duration_sec,
        "model": model,
    }
    encoded = json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


_NON_VOCAL_PREFIXES = (
    "sfx",
    "ambient",
    "no dialogue",
    "music only",
    "score only",
    "instrumental",
)

_ARTICLE_PREFIXES = ("a ", "an ", "the ", "two ", "three ", "four ", "five ")


def _is_non_vocal_direction(vd_core: str) -> bool:
    """Return True for SFX/ambient-only directions that should not be injected as spoken voice."""
    lowered = vd_core.strip().lower()
    return lowered.startswith(_NON_VOCAL_PREFIXES)


def _format_in_voice_phrase(vd_core: str) -> str:
    """Format a voice description for inline 'speaking aloud in <phrase>' placement."""
    cleaned = vd_core.strip()
    if not cleaned:
        return ""

    first_word = re.split(r"[\s,;:]+", cleaned, maxsplit=1)[0]
    if first_word and not first_word.isupper() and len(cleaned) > 1:
        cleaned = cleaned[0].lower() + cleaned[1:]
    elif len(cleaned) == 1:
        cleaned = cleaned.lower()

    lowered = cleaned.lower()
    if lowered.startswith(_ARTICLE_PREFIXES):
        return cleaned

    if lowered[0] in "aeiou" and not lowered.startswith(("uni", "use", "eu", "one")):
        return f"an {cleaned}"
    return f"a {cleaned}"


def resolve_voice_direction(shot: dict, voices: dict[str, str] | None = None) -> str:
    """Resolve voice_direction from shot.audio.voice_direction, falling back to manifest.voices[speaker]."""
    audio_cfg = shot.get("audio") or {}
    explicit = (audio_cfg.get("voice_direction") or "").strip()
    if explicit:
        return explicit

    if not voices or not isinstance(voices, dict):
        return ""

    speaker = (shot.get("speaker") or "").strip()
    if not speaker or speaker.lower() == "none":
        return ""

    lookup = {str(k).strip().lower(): str(v).strip() for k, v in voices.items() if k and v}
    direct = lookup.get(speaker.lower())
    if direct:
        return direct

    base_speaker = speaker.split("(", 1)[0].strip().lower()
    return lookup.get(base_speaker, "")


def append_voice_direction(
    prompt: str,
    *,
    speaker: str = "",
    voice_direction: str = "",
    dialogue: str = "",
) -> str:
    """Inject audio.voice_direction at high-priority dialogue position if non-empty and not duplicated.

    Placement priority:
    1. Inline right before a bare speaker/comma `saying:` or `says:` cue (e.g.
       `and Yudhishthira saying:` or `rustling leaves, saying:`) so Omni binds the
       vocal timbre directly to the quoted line.
    2. If `dialogue` is provided and not already present in `prompt`, append a unified
       `Dialogue & Voice:` clause pairing voice direction immediately before the quote.
    3. Otherwise append `"{speaker} voice: {voice_direction}."` (or `"Voice: ..."` when
       speaker is empty or `"None"`).
    """
    base = (prompt or "").strip()
    vd = (voice_direction or "").strip()
    if not vd:
        return base

    vd_core = vd.rstrip(".!?").strip()
    if not vd_core:
        return base

    base_lower = base.lower()
    if vd.lower() in base_lower or vd_core.lower() in base_lower:
        return base

    spk = (speaker or "").strip()
    if spk.lower() == "none":
        spk = ""

    is_vocal = not _is_non_vocal_direction(vd_core)
    if is_vocal and base:
        in_voice = _format_in_voice_phrase(vd_core)

        # 1a. Match e.g. "and Yudhishthira saying:" or "Bhima says:"
        if spk:
            speaker_cue_re = re.compile(
                rf"(?i)(?P<and>\band\s+)?(?P<spk>{re.escape(spk)})\s+(?P<verb>saying|says)\s*:"
            )
            match = speaker_cue_re.search(base)
            if match:
                and_prefix = match.group("and") or ""
                verb = match.group("verb")
                replacement = f"{and_prefix}{spk} speaking aloud in {in_voice}, {verb}:"
                return base[: match.start()] + replacement + base[match.end() :]

        # 1b. Match bare comma cue e.g. "rustling leaves, saying: '...'"
        bare_cue_re = re.compile(r"(?i),\s*(?P<verb>saying|says)\s*:")
        match = bare_cue_re.search(base)
        if match:
            verb = match.group("verb")
            if spk:
                replacement = f", and {spk} speaking aloud in {in_voice}, {verb}:"
            else:
                replacement = f", in {in_voice}, {verb}:"
            return base[: match.start()] + replacement + base[match.end() :]

        # 2. Purely visual prompt + explicit dialogue not yet in prompt
        dlg = (dialogue or "").strip()
        if dlg and dlg.lower() not in base_lower:
            if spk:
                clause = f"Dialogue & Voice: {spk} speaks aloud in {in_voice}: '{dlg}'"
            else:
                clause = f"Dialogue & Voice: Spoken in {in_voice}: '{dlg}'"
            return f"{base} {clause}"

    # 3. Fallback trailing voice clause (preserves prose prompts and SFX/ambient cues)
    terminal = "" if vd[-1] in ".!?" else "."
    voice_clause = f"{spk} voice: {vd}{terminal}" if spk else f"Voice: {vd}{terminal}"
    return f"{base} {voice_clause}" if base else voice_clause


def assemble_final_prompt(
    base_prompt: str,
    *,
    background_action: str = "",
    speaker: str = "",
    voice_direction: str = "",
    dialogue: str = "",
    global_prompt_suffix: str = "",
    include_background_action: bool = False,
) -> str:
    """Assemble the final prompt with optional background_action, voice_direction, and suffix."""
    final_prompt = (base_prompt or "").strip()

    bg = (background_action or "").strip()
    if include_background_action and bg and bg.lower() not in final_prompt.lower():
        final_prompt = f"{final_prompt} {bg}" if final_prompt else bg

    final_prompt = append_voice_direction(
        final_prompt,
        speaker=speaker,
        voice_direction=voice_direction,
        dialogue=dialogue,
    )

    suffix = (global_prompt_suffix or "").strip()
    if suffix and suffix.lower() not in final_prompt.lower():
        final_prompt = f"{final_prompt} {suffix}" if final_prompt else suffix

    return final_prompt


def read_wav_duration_sec(wav_path: Path) -> float:
    """Read WAV duration in seconds using the standard library wave module."""
    with wave.open(str(wav_path), "rb") as wf:
        frames = wf.getnframes()
        rate = wf.getframerate()
        if rate <= 0:
            raise ValueError(f"Invalid sample rate ({rate}) in {wav_path}")
        return round(frames / rate, 3)


def calculate_duration_sec(
    audio_duration_sec: float,
    pad_sec: float = DEFAULT_PAD_SEC,
    *,
    has_keyframe: bool = False,
) -> int:
    """Calculate clamped integer video duration from audio duration + padding.

    Uses 3-10s when first_frame or last_frame is set, otherwise 3-15s.
    """
    raw_ceiled = math.ceil(float(audio_duration_sec) + float(pad_sec))
    upper = KEYFRAME_MAX_DURATION_SEC if has_keyframe else MAX_DURATION_SEC
    return max(MIN_DURATION_SEC, min(upper, raw_ceiled))


def sanitize_error(err: object) -> str:
    """Redact API keys and bearer tokens before printing errors."""
    text = str(err)
    api_key = os.environ.get("GEMINI_API_KEY")
    if api_key and len(api_key) >= 8:
        text = text.replace(api_key, "[REDACTED_KEY]")
    text = re.sub(r"AIza[0-9A-Za-z_\-]{30,}", "[REDACTED_KEY]", text)
    text = re.sub(r"AQ\.[0-9A-Za-z_\-]{20,}", "[REDACTED_KEY]", text)
    text = re.sub(
        r"Bearer\s+[A-Za-z0-9_\-\.]+",
        "Bearer [REDACTED_TOKEN]",
        text,
        flags=re.IGNORECASE,
    )
    return text


def wait_for_file_active(client, file_obj, timeout_sec: int = 120):
    """Wait until an uploaded Gemini File reaches ACTIVE state."""
    deadline = time.time() + timeout_sec
    poll_interval = 1.5
    current = file_obj
    while True:
        state = getattr(current, "state", None)
        state_name = state.name if hasattr(state, "name") else str(state)
        if state_name in ("ACTIVE", "None", ""):
            return current
        if state_name == "FAILED":
            raise RuntimeError(f"Gemini Files API processing failed for '{getattr(current, 'name', '')}'.")
        if time.time() > deadline:
            raise TimeoutError(f"Timed out waiting for uploaded file '{getattr(current, 'name', '')}' to be ACTIVE.")
        time.sleep(poll_interval)
        poll_interval = min(poll_interval * 1.3, 8.0)
        current = client.files.get(name=current.name)


def build_instruction_text(
    *,
    character: str,
    dialogue: str,
    base_video_prompt: str,
    background_action: str = "",
    audio_duration_sec: float,
    duration_sec: int,
) -> str:
    """Build the multimodal analysis prompt sent alongside the dialogue WAV."""
    bg_context = (
        f"Background action (non-speaking characters): {background_action}\n"
        if background_action
        else ""
    )
    bg_bullet = (
        "   - Naturally blends the non-speaking characters' background actions and reactions from "
        "background_action into the same continuous shot, timed smoothly against the speaker's delivery "
        "without pulling primary focus away from the speaker.\n"
        if background_action
        else ""
    )
    return (
        "You are a film director preparing a prompt for Gemini Omni 1.2 Flash video generation.\n"
        "Listen carefully to the attached character dialogue audio clip and analyze its vocal tone, "
        "emotional subtext, exact pauses, breathing, and pacing.\n\n"
        f"Character: {character}\n"
        f"Exact dialogue line: \"{dialogue}\"\n"
        f"Audio duration: {audio_duration_sec:.3f}s (target video duration: {duration_sec}s)\n"
        f"Base visual & ambience direction (video.prompt): {base_video_prompt}\n"
        f"{bg_context}\n"
        "Return structured JSON with:\n"
        "1. tone: concise description of the voice's emotion, warmth, gravity, and intensity.\n"
        "2. pacing_notes: description of speech cadence, pauses, and emphasized words timed to the clip.\n"
        "3. acting_cues: list of specific facial expression, eye contact, head/hand movement, and "
        "lip-sync acting beats matching the audio's emotion and pauses (and background character reactions if provided).\n"
        "4. prompt: a single cohesive, vivid Gemini Omni 1.2 Flash video prompt (single unbroken shot) that:\n"
        "   - Preserves the setting, lighting, composition, and ambient soundscape from video.prompt "
        "(ignore any 'no dialogue' phrase in video.prompt since this shot includes spoken dialogue).\n"
        f"{bg_bullet}"
        "   - Includes the exact dialogue line verbatim in quotes so the character speaks it naturally.\n"
        "   - Directs facial expressions, micro-expressions, posture, and natural lip-sync timing "
        "matching the audio's actual emotion and pauses.\n"
        "   - Specifies subtle ambient sound cues that sit beneath the voice.\n"
    )


def build_shot_prompt(
    shot: dict,
    outputs_dir: Path,
    *,
    model: str = DEFAULT_MODEL,
    pad_sec: float = DEFAULT_PAD_SEC,
    global_prompt_suffix: str = "",
    voices: dict[str, str] | None = None,
    force: bool = False,
) -> dict:
    """Build and cache outputs/<shot_id>/video/<shot_id>_prompt.json for one manifest shot."""
    shot_id = shot["shot_id"]
    audio_dir = outputs_dir / shot_id / "audio"
    dialog_wav = audio_dir / f"{shot_id}_dialog.wav"
    dialog_json = audio_dir / f"{shot_id}_dialog.json"

    video_cfg = shot.get("video") or {}
    audio_cfg = shot.get("audio") or {}
    base_video_prompt = (video_cfg.get("prompt") or "").strip()
    background_action = (video_cfg.get("background_action") or "").strip()
    voice_direction = resolve_voice_direction(shot, voices)
    audio_source = (audio_cfg.get("source") or "").strip().lower()
    speaker = (shot.get("speaker") or "").strip()
    suffix = (global_prompt_suffix or "").strip()

    video_dir = outputs_dir / shot_id / "video"
    prompt_path = video_dir / f"{shot_id}_prompt.json"

    has_dialog_inputs = dialog_wav.exists() and dialog_json.exists()
    if not has_dialog_inputs:
        if audio_source == "omni_native" and base_video_prompt:
            dialogue = (shot.get("dialogue") or "").strip()
            raw_duration = video_cfg.get("duration_sec")
            input_hash = compute_input_hash(
                wav_sha256="",
                video_prompt=base_video_prompt,
                background_action=background_action,
                global_prompt_suffix=suffix,
                dialogue=dialogue,
                speaker=speaker,
                voice_direction=voice_direction,
                duration_sec=raw_duration,
                model="manifest_direct_v2",
            )

            if not force and prompt_path.exists():
                try:
                    existing = json.loads(prompt_path.read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError):
                    existing = {}
                if existing.get("input_hash") == input_hash:
                    print(f"[SKIP] {shot_id}: unchanged (hash {input_hash[:12]}) -> {prompt_path}")
                    return {**existing, "status": "skipped"}

            final_prompt = assemble_final_prompt(
                base_video_prompt,
                background_action=background_action,
                speaker=speaker,
                voice_direction=voice_direction,
                dialogue=dialogue,
                global_prompt_suffix=suffix,
                include_background_action=True,
            )

            video_dir.mkdir(parents=True, exist_ok=True)
            output_payload = {
                "shot_id": shot_id,
                "speaker": speaker,
                "audio_source": audio_source,
                "model": "manifest_direct_v2",
                "input_hash": input_hash,
                "dialogue": dialogue,
                "base_video_prompt": base_video_prompt,
                "background_action": background_action,
                "voice_direction": voice_direction,
                "global_prompt_suffix": suffix,
                "duration_sec": raw_duration,
                "prompt": final_prompt,
                "generated_at": datetime.now(timezone.utc).isoformat(),
            }
            prompt_path.write_text(
                json.dumps(output_payload, indent=2, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
            print(f"[DONE] {shot_id}: saved {prompt_path} (mode=omni_native, duration={raw_duration}s)")
            return {**output_payload, "status": "done"}

        missing = []
        if not dialog_wav.exists():
            missing.append(f"dialog wav ({dialog_wav})")
        if not dialog_json.exists():
            missing.append(f"dialog json ({dialog_json})")
        print(f"[WARN] {shot_id}: missing required audio input(s): {', '.join(missing)}, skipping")
        return {"shot_id": shot_id, "status": "missing_inputs", "missing": missing}

    dialog_meta = json.loads(dialog_json.read_text(encoding="utf-8"))
    dialogue = (shot.get("dialogue") or dialog_meta.get("raw_text") or "").strip()
    character = (shot.get("character") or speaker or dialog_meta.get("character") or "Speaker").strip()

    audio_duration_sec = dialog_meta.get("duration_sec")
    if audio_duration_sec is None:
        audio_duration_sec = read_wav_duration_sec(dialog_wav)
    else:
        audio_duration_sec = float(audio_duration_sec)

    has_keyframe = bool(video_cfg.get("first_frame") or video_cfg.get("last_frame"))
    duration_sec = calculate_duration_sec(
        audio_duration_sec,
        pad_sec=pad_sec,
        has_keyframe=has_keyframe,
    )

    wav_sha256 = compute_file_sha256(dialog_wav)
    input_hash = compute_input_hash(
        wav_sha256=wav_sha256,
        video_prompt=base_video_prompt,
        background_action=background_action,
        global_prompt_suffix=suffix,
        dialogue=dialogue,
        speaker=speaker,
        voice_direction=voice_direction,
        model=model,
    )

    if not force and prompt_path.exists():
        try:
            existing = json.loads(prompt_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            existing = {}
        if existing.get("input_hash") == input_hash:
            print(f"[SKIP] {shot_id}: unchanged (hash {input_hash[:12]}) -> {prompt_path}")
            return {**existing, "status": "skipped"}

    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError(
            "GEMINI_API_KEY environment variable is not set. "
            "Set it in your environment or .env file before running prompt_builder.py."
        )

    from google import genai
    from google.genai import errors, types

    print(
        f"[RUN ] {shot_id}: analyzing {dialog_wav.name} ({audio_duration_sec:.3f}s -> {duration_sec}s) "
        f"with {model} (hash {input_hash[:12]})"
    )
    client = genai.Client(api_key=api_key)

    uploaded_file = None
    try:
        uploaded_file = client.files.upload(file=str(dialog_wav))
        uploaded_file = wait_for_file_active(client, uploaded_file)

        instruction = build_instruction_text(
            character=character,
            dialogue=dialogue,
            base_video_prompt=base_video_prompt,
            background_action=background_action,
            audio_duration_sec=audio_duration_sec,
            duration_sec=duration_sec,
        )

        response = client.models.generate_content(
            model=model,
            contents=[uploaded_file, instruction],
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=PromptBuildResponse,
                temperature=0.3,
            ),
        )
    except errors.APIError as exc:
        raise RuntimeError(f"{shot_id}: Gemini API error: {sanitize_error(exc)}") from exc
    except Exception as exc:
        raise RuntimeError(f"{shot_id}: Prompt generation failed: {sanitize_error(exc)}") from exc
    finally:
        if uploaded_file is not None and getattr(uploaded_file, "name", None):
            try:
                client.files.delete(name=uploaded_file.name)
            except Exception:
                pass

    raw_text = (getattr(response, "text", None) or "").strip()
    if not raw_text:
        raise RuntimeError(f"{shot_id}: Model '{model}' returned an empty response.")

    parsed = PromptBuildResponse.model_validate_json(raw_text)
    final_prompt = assemble_final_prompt(
        parsed.prompt.strip(),
        speaker=speaker,
        voice_direction=voice_direction,
        dialogue=dialogue,
        global_prompt_suffix=suffix,
        include_background_action=False,
    )

    video_dir.mkdir(parents=True, exist_ok=True)
    output_payload = {
        "shot_id": shot_id,
        "character": character,
        "speaker": speaker,
        "model": model,
        "input_hash": input_hash,
        "wav_sha256": wav_sha256,
        "dialog_wav": str(dialog_wav),
        "dialogue": dialogue,
        "base_video_prompt": base_video_prompt,
        "background_action": background_action,
        "voice_direction": voice_direction,
        "global_prompt_suffix": suffix,
        "audio_duration_sec": round(audio_duration_sec, 3),
        "pad_sec": float(pad_sec),
        "duration_sec": duration_sec,
        "tone": parsed.tone,
        "pacing_notes": parsed.pacing_notes,
        "acting_cues": parsed.acting_cues,
        "prompt": final_prompt,
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }
    prompt_path.write_text(
        json.dumps(output_payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(f"[DONE] {shot_id}: saved {prompt_path} (duration={duration_sec}s)")
    return {**output_payload, "status": "done"}


def main() -> int:
    if load_dotenv is not None:
        env_path = ROOT / ".env"
        if env_path.exists():
            load_dotenv(env_path)

    parser = argparse.ArgumentParser(
        description="Build audio-aware Omni video prompts by analyzing shot dialogue WAVs with Gemini."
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
        help=f"Gemini model for audio analysis and prompt building (default: {DEFAULT_MODEL})",
    )
    parser.add_argument(
        "--pad-sec",
        type=float,
        default=DEFAULT_PAD_SEC,
        help=f"Seconds of padding added to audio_duration before ceiling (default: {DEFAULT_PAD_SEC})",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Re-run even if <shot_id>_prompt.json already matches input_hash",
    )
    args = parser.parse_args()

    episode = resolve_episode(args.episode)
    manifest_path = Path(args.manifest) if args.manifest else episode.manifest_path
    outputs_dir = episode.outputs_dir
    if not manifest_path.exists():
        print(f"[ERR ] Manifest not found: {manifest_path}", file=sys.stderr)
        return 1

    manifest = load_effective_manifest(manifest_path)
    global_prompt_suffix = (manifest.get("global_prompt_suffix") or "").strip()
    voices = manifest.get("voices") if isinstance(manifest.get("voices"), dict) else {}
    shots = manifest.get("shots", [])
    if args.shot:
        shots = [s for s in shots if s.get("shot_id") == args.shot]
        if not shots:
            print(f"[ERR ] Shot '{args.shot}' not found in {manifest_path}", file=sys.stderr)
            return 1

    print(
        f"=== Prompt Builder [model={args.model}, pad_sec={args.pad_sec:g}s] | manifest={manifest_path} ==="
    )
    counts = {"done": 0, "skipped": 0, "missing_inputs": 0}
    for shot in shots:
        result = build_shot_prompt(
            shot=shot,
            outputs_dir=outputs_dir,
            model=args.model,
            pad_sec=args.pad_sec,
            global_prompt_suffix=global_prompt_suffix,
            voices=voices,
            force=args.force,
        )
        status = result.get("status", "")
        if status in counts:
            counts[status] += 1

    print(
        f"=== Summary: total_shots={len(shots)} | done={counts['done']} | "
        f"skipped={counts['skipped']} | missing_inputs={counts['missing_inputs']} ==="
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
