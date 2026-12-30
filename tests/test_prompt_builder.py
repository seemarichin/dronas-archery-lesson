"""Unit tests for pipeline/prompt_builder.py voice_direction and prompt assembly."""

from __future__ import annotations

import json
from pathlib import Path

from pipeline.prompt_builder import (
    append_voice_direction,
    assemble_final_prompt,
    build_shot_prompt,
    compute_input_hash,
    resolve_voice_direction,
)


def test_append_voice_direction_with_speaker() -> None:
    base = "Static shot of Yudhishthira holding his bow."
    vd = "calm, warm 14-year-old boy's voice, gentle and measured cadence"
    result = append_voice_direction(base, speaker="Yudhishthira", voice_direction=vd)
    assert result == (
        "Static shot of Yudhishthira holding his bow. "
        "Yudhishthira voice: calm, warm 14-year-old boy's voice, gentle and measured cadence."
    )


def test_append_voice_direction_without_speaker_or_none_speaker() -> None:
    base = "Forest breeze through leaves."
    assert (
        append_voice_direction(base, speaker="", voice_direction="Warm storyteller tone")
        == "Forest breeze through leaves. Voice: Warm storyteller tone."
    )
    assert (
        append_voice_direction(base, speaker="None", voice_direction="SFX only (no dialogue).")
        == "Forest breeze through leaves. Voice: SFX only (no dialogue)."
    )


def test_append_voice_direction_avoids_double_period() -> None:
    base = "Guru Drona nods."
    result = append_voice_direction(
        base,
        speaker="Guru Drona",
        voice_direction="Calm, gentle elderly mentor voice.",
    )
    assert result == "Guru Drona nods. Guru Drona voice: Calm, gentle elderly mentor voice."
    assert not result.endswith("..")


def test_append_voice_direction_skips_empty_or_case_insensitive_duplicate() -> None:
    base = "Soundscape: soft birdsong, and a calm, warm 14-year-old boy's voice saying hello."
    assert append_voice_direction(base, speaker="Yudhishthira", voice_direction="   ") == base
    assert (
        append_voice_direction(
            base,
            speaker="Yudhishthira",
            voice_direction="CALM, WARM 14-YEAR-OLD BOY'S VOICE.",
        )
        == base
    )


def test_append_voice_direction_injects_inline_before_bare_saying_cue() -> None:
    base = "Soundscape: soft birdsong, rustling leaves, saying: 'I see the whole bird!'"
    vd = "Deep, husky, low-pitched, booming boy's voice with heavy chest resonance."
    result = append_voice_direction(base, speaker="Bhima", voice_direction=vd)
    assert result == (
        "Soundscape: soft birdsong, rustling leaves, and Bhima speaking aloud in "
        "a deep, husky, low-pitched, booming boy's voice with heavy chest resonance, "
        "saying: 'I see the whole bird!'"
    )


def test_append_voice_direction_injects_inline_before_speaker_saying_cue() -> None:
    base = "Soundscape: soft birdsong, rustling leaves, and Yudhishthira saying: 'I see the tree.'"
    vd = "calm, warm 14-year-old boy's voice, clear medium-high tenor pitch"
    result = append_voice_direction(base, speaker="Yudhishthira", voice_direction=vd)
    assert result == (
        "Soundscape: soft birdsong, rustling leaves, and Yudhishthira speaking aloud in "
        "a calm, warm 14-year-old boy's voice, clear medium-high tenor pitch, "
        "saying: 'I see the tree.'"
    )


def test_append_voice_direction_injects_dialogue_block_when_dialogue_missing_from_prompt() -> None:
    base = "Static locked-off close-up of Bhima raising his wooden bow."
    result = append_voice_direction(
        base,
        speaker="Bhima",
        voice_direction="Energetic, booming chest voice.",
        dialogue="I see the whole bird!",
    )
    assert result == (
        "Static locked-off close-up of Bhima raising his wooden bow. "
        "Dialogue & Voice: Bhima speaks aloud in an energetic, booming chest voice: 'I see the whole bird!'"
    )


def test_append_voice_direction_does_not_inject_ambient_direction_into_saying_cue() -> None:
    base = "Soundscape: soft birdsong, rustling leaves, saying: 'Lower your bow, Bhima.'"
    result = append_voice_direction(
        base,
        speaker="Guru Drona",
        voice_direction="Ambient only (footsteps, soft breeze).",
    )
    assert "speaking aloud in" not in result
    assert result.endswith("Guru Drona voice: Ambient only (footsteps, soft breeze).")


def test_resolve_voice_direction_uses_shot_override_then_manifest_voices_fallback() -> None:
    voices = {
        "Bhima": "Deep, husky, booming chest voice.",
        "Narrator": "Bright, upbeat storyteller voice.",
    }
    shot_with_override = {
        "speaker": "Bhima",
        "audio": {"voice_direction": "Whispered hearty voice."},
    }
    assert resolve_voice_direction(shot_with_override, voices) == "Whispered hearty voice."

    shot_using_profile = {"speaker": "Bhima", "audio": {"voice_direction": ""}}
    assert resolve_voice_direction(shot_using_profile, voices) == "Deep, husky, booming chest voice."

    narrator_variant = {"speaker": "Narrator (11-Year-Old Storyteller)", "audio": {}}
    assert resolve_voice_direction(narrator_variant, voices) == "Bright, upbeat storyteller voice."


def test_assemble_final_prompt_preserves_background_action_voice_and_suffix() -> None:
    result = assemble_final_prompt(
        "Guru Drona speaks calmly.",
        background_action="The five princes listen attentively in the background.",
        speaker="Guru Drona",
        voice_direction="Warm elderly mentor voice",
        global_prompt_suffix="All characters have bare unmarked foreheads.",
        include_background_action=True,
    )
    assert result == (
        "Guru Drona speaks calmly. "
        "The five princes listen attentively in the background. "
        "Guru Drona voice: Warm elderly mentor voice. "
        "All characters have bare unmarked foreheads."
    )


def test_build_shot_prompt_omni_native_writes_and_caches(tmp_path: Path) -> None:
    shot = {
        "shot_id": "sh011",
        "speaker": "Yudhishthira",
        "dialogue": "I see the tree, the branches and the leaves.",
        "video": {
            "duration_sec": 5,
            "prompt": (
                "Medium close-up in sunlit forest. Soundscape: soft birdsong, "
                "and Yudhishthira saying: 'I see the tree, the branches and the leaves.'"
            ),
        },
        "audio": {
            "source": "omni_native",
            "voice_direction": "calm, warm 14-year-old boy's voice, clear medium-high tenor pitch",
        },
    }
    suffix = "All characters have completely smooth, plain, bare, unmarked foreheads with clear skin."

    first = build_shot_prompt(shot, tmp_path, global_prompt_suffix=suffix)
    assert first["status"] == "done"
    prompt_path = tmp_path / "sh011" / "video" / "sh011_prompt.json"
    assert prompt_path.exists()

    saved = json.loads(prompt_path.read_text(encoding="utf-8"))
    vd_lower = shot["audio"]["voice_direction"].lower()
    assert saved["prompt"].lower().count(vd_lower) == 1
    assert (
        "and Yudhishthira speaking aloud in a calm, warm 14-year-old boy's voice, "
        "clear medium-high tenor pitch, saying: 'I see the tree, the branches and the leaves.'"
        in saved["prompt"]
    )
    assert suffix in saved["prompt"]
    assert saved["duration_sec"] == 5

    # Second run with identical manifest inputs should skip via input_hash cache
    second = build_shot_prompt(shot, tmp_path, global_prompt_suffix=suffix)
    assert second["status"] == "skipped"

    # Editing audio.voice_direction must invalidate cache and rebuild
    shot["audio"]["voice_direction"] = "steady, earnest young prince voice"
    third = build_shot_prompt(shot, tmp_path, global_prompt_suffix=suffix)
    assert third["status"] == "done"
    assert (
        "and Yudhishthira speaking aloud in a steady, earnest young prince voice, saying:"
        in third["prompt"]
    )


def test_build_shot_prompt_falls_back_to_manifest_voices(tmp_path: Path) -> None:
    voices = {"Bhima": "Deep, husky, booming chest voice."}
    shot = {
        "shot_id": "sh013",
        "speaker": "Bhima",
        "dialogue": "I see the whole bird!",
        "video": {
            "duration_sec": 6,
            "prompt": "Medium close-up of Bhima. Soundscape: soft birdsong, saying: 'I see the whole bird!'",
        },
        "audio": {"source": "omni_native", "voice_direction": ""},
    }
    res = build_shot_prompt(shot, tmp_path, voices=voices)
    assert res["status"] == "done"
    assert (
        "and Bhima speaking aloud in a deep, husky, booming chest voice, saying: 'I see the whole bird!'"
        in res["prompt"]
    )


def test_build_shot_prompt_non_omni_native_still_warns_when_wav_missing(tmp_path: Path) -> None:
    shot = {
        "shot_id": "sh099",
        "speaker": "Arjuna",
        "dialogue": "Only the eye of the bird.",
        "video": {"duration_sec": 5, "prompt": "Close-up of Arjuna."},
        "audio": {"source": "f5_tts", "voice_direction": "Focused young prince voice."},
    }
    result = build_shot_prompt(shot, tmp_path)
    assert result["status"] == "missing_inputs"
    assert not (tmp_path / "sh099" / "video" / "sh099_prompt.json").exists()


def test_compute_input_hash_changes_with_voice_direction_and_speaker() -> None:
    h1 = compute_input_hash("abc", "prompt", "hi", "m", speaker="A", voice_direction="calm")
    h2 = compute_input_hash("abc", "prompt", "hi", "m", speaker="A", voice_direction="excited")
    h3 = compute_input_hash("abc", "prompt", "hi", "m", speaker="B", voice_direction="calm")
    assert h1 != h2
    assert h1 != h3


def test_api_update_shot_does_not_overwrite_predefined_voice_with_empty_string(
    tmp_path: Path, monkeypatch
) -> None:
    from fastapi.testclient import TestClient
    import server.app as server_app

    manifest_file = tmp_path / "manifest.json"
    manifest_file.write_text(
        json.dumps(
            {
                "project": "test",
                "voices": {"Bhima": "Warm chest voice."},
                "shots": [
                    {
                        "shot_id": "sh013",
                        "sequence_order": 1,
                        "speaker": "Bhima",
                        "dialogue": "Hello!",
                        "video": {"duration_sec": 5, "prompt": "Old prompt"},
                        "audio": {"source": "omni_native"},
                    }
                ],
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(server_app, "MANIFEST_PATH", manifest_file)

    client = TestClient(server_app.app)
    # 1. Saving only video.prompt leaves audio without voice_direction
    r1 = client.put("/api/shots/sh013", json={"video": {"prompt": "New prompt"}})
    assert r1.status_code == 200
    assert "voice_direction" not in r1.json()["audio"]

    # 2. Sending empty string for a speaker with predefined voice strips voice_direction
    r2 = client.put(
        "/api/shots/sh013",
        json={"video": {"prompt": "New prompt 2"}, "audio": {"voice_direction": ""}},
    )
    assert r2.status_code == 200
    assert "voice_direction" not in r2.json()["audio"]

