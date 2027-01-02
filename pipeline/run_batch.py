import argparse
import json
import sys
from pathlib import Path

from tts_engine import generate_shot_audio

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pipeline.episode import add_episode_argument, load_effective_manifest, resolve_episode  # noqa: E402

VOICES_DIR = ROOT / "voices"
PIPELINE_DIR = ROOT / "pipeline"

def main():
    parser = argparse.ArgumentParser(description="Headless F5-TTS batch runner")
    parser.add_argument("--manifest", default=None, help="Path to manifest.json (default: the selected episode's manifest)")
    add_episode_argument(parser)
    parser.add_argument("--lexicon", default=str(PIPELINE_DIR / "lexicon.json"))
    parser.add_argument("--presets", default=str(VOICES_DIR / "presets.json"))
    parser.add_argument("--shot", help="Optional single shot_id to run")
    parser.add_argument("--force", action="store_true", help="Re-run even if unchanged")
    args = parser.parse_args()

    episode = resolve_episode(args.episode)
    manifest = load_effective_manifest(Path(args.manifest) if args.manifest else episode.manifest_path)
    lexicon = json.loads(Path(args.lexicon).read_text(encoding="utf-8"))
    presets = json.loads(Path(args.presets).read_text(encoding="utf-8"))

    for shot in manifest["shots"]:
        if args.shot and shot["shot_id"] != args.shot:
            continue
        char = shot["character"]
        if char not in presets:
            print(f"[WARN] {shot['shot_id']}: preset '{char}' not found in presets.json")
            continue
        generate_shot_audio(
            shot=shot,
            preset=presets[char],
            voices_dir=VOICES_DIR,
            outputs_dir=episode.outputs_dir,
            lexicon=lexicon,
            force=args.force,
        )

if __name__ == "__main__":
    main()