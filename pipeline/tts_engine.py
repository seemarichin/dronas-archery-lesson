import hashlib
import json
import random
import re
from pathlib import Path

import numpy as np
import soundfile as sf
import torch
import torchaudio

# Monkey-patch torchaudio.load to avoid torchcodec dependency on Windows
def _soundfile_load(filepath, *args, **kwargs):
    data, sample_rate = sf.read(filepath, dtype="float32", always_2d=True)
    return torch.from_numpy(data.T.copy()), sample_rate

torchaudio.load = _soundfile_load

_f5tts_instance = None

def lock_all_seeds(seed: int) -> int:
    normalized = int(seed) % (2**32)
    random.seed(normalized)
    np.random.seed(normalized)
    torch.manual_seed(normalized)
    if torch.cuda.is_available():
        torch.cuda.manual_seed(normalized)
        torch.cuda.manual_seed_all(normalized)
    return normalized

def get_f5tts():
    global _f5tts_instance
    if _f5tts_instance is None:
        from f5_tts.api import F5TTS
        device = "cuda" if torch.cuda.is_available() else "cpu"
        _f5tts_instance = F5TTS(device=device)
    return _f5tts_instance

def apply_lexicon(text: str, lexicon: dict) -> str:
    """Case-insensitive whole-word replacement using lexicon.json."""
    out = text
    for word, phonetic in lexicon.items():
        pattern = re.compile(rf"\b{re.escape(word)}\b", re.IGNORECASE)
        out = pattern.sub(phonetic, out)
    return out

def compute_hash(payload: dict) -> str:
    encoded = json.dumps(payload, sort_keys=True).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()[:12]

def generate_shot_audio(
    shot: dict,
    preset: dict,
    voices_dir: Path,
    outputs_dir: Path,
    lexicon: dict,
    force: bool = False,
) -> dict:
    shot_id = shot["shot_id"]
    shot_dir = outputs_dir / shot_id / "audio"
    shot_dir.mkdir(parents=True, exist_ok=True)

    ref_wav = voices_dir / preset["ref_audio"]
    ref_text = preset["ref_text"]
    raw_text = shot["dialogue"]
    gen_text = apply_lexicon(raw_text, lexicon)

    seed = int(shot.get("seed", preset.get("seed", 42)))
    speed = float(shot.get("speed", preset.get("speed", 1.0)))
    nfe_step = int(shot.get("nfe_step", 16))
    cfg_strength = float(shot.get("cfg_strength", 2.0))

    meta_payload = {
        "shot_id": shot_id,
        "character": shot["character"],
        "ref_audio": str(ref_wav.name),
        "ref_text": ref_text,
        "raw_text": raw_text,
        "gen_text": gen_text,
        "seed": seed,
        "speed": speed,
        "nfe_step": nfe_step,
        "cfg_strength": cfg_strength,
    }
    input_hash = compute_hash(meta_payload)

    wav_path = shot_dir / f"{shot_id}_dialog.wav"
    meta_path = shot_dir / f"{shot_id}_dialog.json"

    if not force and wav_path.exists() and meta_path.exists():
        existing = json.loads(meta_path.read_text(encoding="utf-8"))
        if existing.get("input_hash") == input_hash:
            print(f"[SKIP] {shot_id}: unchanged (hash {input_hash})")
            return existing

    print(f"[RUN ] {shot_id}: '{gen_text}' (seed={seed}, speed={speed}, nfe={nfe_step})")
    lock_all_seeds(seed)
    model = get_f5tts()

    wav, sr, _ = model.infer(
        ref_file=str(ref_wav),
        ref_text=ref_text,
        gen_text=gen_text,
        speed=speed,
        nfe_step=nfe_step,
        cfg_strength=cfg_strength,
        seed=seed,
    )

    sf.write(str(wav_path), wav, sr)
    duration_sec = round(len(wav) / sr, 3)

    meta_payload.update({
        "input_hash": input_hash,
        "wav_path": str(wav_path),
        "sample_rate": sr,
        "duration_sec": duration_sec,
    })
    meta_path.write_text(json.dumps(meta_payload, indent=2), encoding="utf-8")
    print(f"[DONE] {shot_id}: {duration_sec}s -> {wav_path}")
    return meta_payload