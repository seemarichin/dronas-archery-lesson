# Drona's Archery Lesson — AI Animation Pipeline (`Shot Pipeline Studio`)

A lightweight, manifest-driven pipeline and review tool built to produce *Drona's Archery Lesson* (`The Eye of the Bird`), a 2-minute stylized 3D animated short (20 sequenced shots) using generative video and image models.

Instead of manually managing dozens of disconnected prompts and downloads in browser tabs, this tool treats each shot as a structured asset with versioned takes, locked voice directions, and explicit start/end frame continuity.

**Live Portfolio, Final Cut & UI Walkthrough:** [https://seemarichin.github.io/dronas-archery-lesson/](https://seemarichin.github.io/dronas-archery-lesson/)

[![Shot Pipeline Studio — UI & Storyboard Showcase](./assets/video/pipeline_studio_demo_poster.webp)](https://seemarichin.github.io/dronas-archery-lesson/)

## Why I Built It
Generative video models are great for individual shots, but multi-shot storytelling breaks down quickly around **continuity, repeatability, and iteration speed**. I built this pipeline to solve four practical production problems:
* **Continuity:** Keeping character designs, eye-lines, and staging consistent across cuts by locking first/last frames directly from approved takes.
* **Determinism & State:** Keeping prompts, voice directions, and active take pointers in one `manifest.json` per episode rather than scattered across spreadsheets or chat threads.
* **Artist Iteration Loop:** Giving myself a fast way to preview takes side-by-side, approve a winner, dry-run payloads without burning API credits, and re-run a single shot without rebuilding the sequence.
* **Cost & Reliability:** Separating `--dry-run` validation from `--live` API execution so prompt and file-path bugs are caught locally before hitting paid generation endpoints.

## Why Gemini Omni 1.2 Flash (Trade-offs & Audio Strategy)
While models like **Seedance** (or Veo / Kling) offer stronger raw motion complexity and camera control, I intentionally chose **Gemini Omni 1.2 Flash (`gemini-omni-1.2-flash`)** as the primary engine for this 20-shot short because multi-shot directing depends heavily on **iteration budget and turnaround speed**:
* **Native Joint Video + Voice/Foley Quality:** Omni generates visuals, lip-synced character dialogue, ambient forest soundscapes, and diegetic foley (bowstring creaks, footsteps, arrow whooshes) together in a single pass—eliminating separate lip-sync passes.
* **Fast & Affordable Iteration (~$0.07/s at 720p):** Low per-second cost and ~45–90s render times made it practical to roll 15–20+ takes on subtle acting beats (`sh011`–`sh014`) and pick the best performance, rather than settling for 1–2 expensive generations.
* **First/Last Keyframe Pinning & Clean SDK:** Native two-frame (`first_frame` → `last_frame`) interpolation plus first-party `google-genai` Files & Interactions APIs made deterministic CLI/FastAPI automation clean and reliable.
* **Modular Audio Fallback (Built-In, Kept on Standby):** I also built a local F5-TTS voice engine (`pipeline/tts_engine.py`), a multimodal **voice-to-prompt converter** (`pipeline/prompt_builder.py`, which analyzes a dialogue WAV to extract pacing/acting cues into the video prompt), and local `demucs` stem separation (`pipeline/isolate_voices.py` / `pipeline/stem_separator.py`) as a backup audio pipeline. Once I locked reusable acoustic character profiles in `series.json` (`voices`) and injected them inline right before spoken lines, Omni's native voice quality and lip-sync were strong enough that I used **Omni-native audio end-to-end** for the final cut—while keeping the TTS + voice-to-prompt modules ready whenever strict voice cloning is needed.
* **Selective Seedance Fallback for 6-Character Wide Shots (`sh008_5` — `v006` vs. `v007`):** Omni handled 19 of the 20 single- and two-character shots cleanly, but on the wide ensemble clearing shot (`sh008_5`, six seated characters in frame simultaneously), small-scale faces drifted toward flatter 2D-like shading and subtle eye/mouth distortion (`v006`). Because `Shot Pipeline Studio` treats takes as model-agnostic versioned assets (`v001+`), I generated that ensemble beat in **Seedance**, dropped it into the shot's take history as **`v007`**, and promoted it to the active canonical clip—flowing straight through `assemble.py` with zero pipeline changes:

| Take `v006` — Gemini Omni 1.2 Flash | Take `v007` — Seedance *(Approved Active Take)* |
| :---: | :---: |
| [![sh008_5 Take v006 (Gemini Omni)](./assets/video/comparisons/sh008_5_v006_omni_poster.webp)](./assets/video/comparisons/sh008_5_v006_omni.mp4) | [![sh008_5 Take v007 (Seedance)](./assets/video/comparisons/sh008_5_v007_seedance_poster.webp)](./assets/video/comparisons/sh008_5_v007_seedance.mp4) |
| Six small simultaneous faces shift toward flatter shading and subtle eye/mouth drift on the listening princes. ([Watch `v006` MP4](./assets/video/comparisons/sh008_5_v006_omni.mp4)) | Preserves consistent 3D volumetric facial proportions, natural eye-lines, and sunbeam depth across all six characters. ([Watch `v007` MP4](./assets/video/comparisons/sh008_5_v007_seedance.mp4)) |

* **Surgical Video-to-Video Cleanup When Keyframes Cannot Constrain an Off-Screen Entrance (`sh011` — `v024` vs. `v025`):** For most shots, `Clean & Upres Frame` removes unwanted forehead markings on `first_frame` and `last_frame` before generation. On `sh011` (`v024`), however, Guru Drona starts completely off-screen in `first_frame` and turns into side profile in `last_frame` with the center of his forehead hidden from camera—so keyframe cleanup could not constrain his entrance, and Omni hallucinated a tilak as he walked in at `0:01`–`0:05`. Rather than discarding a great 8-second two-character performance, we ran a turn-by-turn Gemini Omni video edit via `previous_interaction_id` (~$0.56 at 720p) to remove the forehead marking in-place and losslessly muxed `v024`'s original dialogue audio onto take **`v025`**:

| Take `v024` — Before (Hallucinated Entrance Tilak) | Take `v025` — After Omni Video Edit *(Approved Active Take)* |
| :---: | :---: |
| [![sh011 Take v024 (Before Edit)](./assets/video/comparisons/sh011_v024_before_edit_poster.webp)](./assets/video/comparisons/sh011_v024_before_edit.mp4) | [![sh011 Take v025 (After Omni Edit)](./assets/video/comparisons/sh011_v025_omni_edit_poster.webp)](./assets/video/comparisons/sh011_v025_omni_edit.mp4) |
| Guru Drona enters from off-screen left at `0:01` with a hallucinated forehead tilak, then turns into side profile by `last_frame`. ([Watch `v024` MP4](./assets/video/comparisons/sh011_v024_before_edit.mp4)) | Turn-by-turn Gemini Omni video edit cleanly removes the forehead marking while preserving exact acting, push-in, and lossless `v024` audio. ([Watch `v025` MP4](./assets/video/comparisons/sh011_v025_omni_edit.mp4)) |

* **Biomechanics-Driven Motion Prompting from Live-Action Reference (`sh019` — Reference GIF vs. Take `v023`):** To avoid generic AI motion on Arjuna's arrow release (`sh019`), I studied live-action archery reference footage to break down the physical timing—crisp finger release, locked bow arm, straight-back jawline recoil, and the face relaxing as the arrow clears—and translated those beats directly into the shot prompt. Take `v023` tightens the match to the reference: an immediate release from the anchor and only a subtle temple-hair flutter instead of an exaggerated hair ripple:

| Live-Action Archery Reference *(Motion Timing Study)* | Take `v023` — Gemini Omni 1.2 Flash *(Approved Active Take)* |
| :---: | :---: |
| ![sh019 Live-Action Archery Reference GIF](./assets/video/comparisons/sh019_archer_ref.gif) | [![sh019 Take v023 (Gemini Omni)](./assets/video/comparisons/sh019_v023_omni_poster.webp)](./assets/video/comparisons/sh019_v023_omni.mp4) |
| Isolates the physical release beats: squinted anchor, crisp finger release, locked bow arm, straight-back jawline follow-through, and the face relaxing as the arrow clears. | Pinned between `sh019_start.png` and `sh019_end.png`, Omni releases straight from the squinted anchor, recoils the drawing hand along the jaw, relaxes the face, and keeps the bow arm locked, with native bowstring twang foley. ([Watch `v023` MP4](./assets/video/comparisons/sh019_v023_omni.mp4)) |

<details>
<summary><strong>View translated <code>sh019</code> motion prompt (<code>episodes/ep01_eye_of_the_bird/manifest.json</code>)</strong></summary>

> *"Static locked-off tight medium close-up animating the exact scene from the starting image. No camera movement, no zoom, no pan. Starting directly from his locked, squinted full-draw pose, Arjuna releases immediately: with a sudden, crisp motion, his drawing fingers snap open cleanly; the bowstring snaps forward with a brief vibration, and the arrow fires straight off the upper-right edge of the frame at full speed, leaving the bow completely empty and the frame clear of the arrow. As his right drawing hand recoils naturally straight back along his jawline into a clean follow-through, his entire face relaxes right away—his squinted eyes, tense brow, and set jaw smoothly softening into a calm, open, steady gaze watching the shot fly. His left arm and empty wooden bow hold completely rock-steady and his head remains steady on the target. At the moment of release, only the fine loose strands at his temples and forehead give a very slight, brief flutter from the string snap; his topknot and the dark hair behind his ears and neck remain almost completely still. Golden dust motes disturb slightly in the morning sunbeam. Soundscape: a crisp taut bowstring twang and a sharp arrow whoosh disappearing off-screen, fading into quiet forest stillness. Stylized 3D feature animation aesthetic, smooth volumetric shading, warm subsurface skin scattering, rich warm lighting, consistent character face."*

</details>

## High-Level Architecture
```text
series.json + episodes/<ep>/  Shared voices & prompt suffix + one shot manifest per episode (prompts, frame refs)
    │
    ▼
Shot Pipeline Studio (UI)     React + Vite frontend (localhost:5173) for shot grid, inspector & take approval
    │
    ▼
Hastinapur API                FastAPI + Uvicorn backend (localhost:8000) serving media & shot routes
    │
    ▼
pipeline/omni_worker.py       Python worker (--dry-run / --live) calling the Gemini Omni API & saving versioned takes
    │
    ▼
Take Versioning & Assembly    HTTP 206 byte-range streaming, atomic take promotion (v001+), & FFmpeg master cut (assemble.py)
```

## Repository Layout
```text
├── pipeline/          # Validator, prompt builder, Omni/Comfy workers, frame store, episode paths & FFmpeg assembler
├── episodes/          # One folder per episode: manifest.json (shots) + portfolio.json (page text & case studies)
├── series.json        # Shared series settings: title, default episode, character voices, prompt suffix
├── server/            # FastAPI backend (shot CRUD, take approval, dry/live runner, HTTP 206 media serving)
├── web/               # React + TypeScript + Vite "Shot Pipeline Studio" UI
├── tests/             # 130 offline pytest unit & API tests (zero paid API calls)
├── scripts/           # Playwright UI demo recorder & FFmpeg multi-segment demo compiler
├── build_portfolio.py # Static GitHub Pages showcase & landscape @media print PDF lookbook exporter
└── index.html         # Live static portfolio showcase (served by GitHub Pages alongside assets/ & data/)
```

## Core Pipeline Modules
* **`episodes/<ep>/manifest.json`, `series.json` & `pipeline/validate.py`** — Declarative per-episode shot ledger (`sequence_order`, `first_frame`/`last_frame` continuity, shared-frame links, prompts) plus series-level `voices`, validated with Pydantic v2 before any API run.
* **`pipeline/episode.py`** — One place that resolves every episode folder (manifest, outputs, keyframes, audio) from `--episode`, the `HASTINAPUR_EPISODE` env var, or `series.json`'s `default_episode`, and merges series voices / prompt suffix into each episode.
* **`pipeline/frame_store.py`** — Append-only keyframe versions (`refs/frames/<ep>/<shot>/start|end/<shot>_start_v003.png`) with a provenance record per version (source take, timestamp, cleanup prompt) and shared-frame links between shots.
* **`pipeline/prompt_builder.py`** — Content-addressed (`SHA-256`) prompt assembler injecting locked character voice profiles inline before dialogue cues and appending global continuity rules into `<shot_id>_prompt.json`.
* **`pipeline/omni_worker.py`** — Headless Gemini Omni 1.2 Flash worker defaulting to `--dry-run` with per-second cost estimation, duration clamping, flushed `[UPLOAD]`/`[API]`/`[DOWN]` stage diagnostics, MP4 container metadata embedding, and versioned takes.
* **`pipeline/frame_upres.py` & `pipeline/comfy_worker.py`** — Lossless frame extraction, targeted cleanup/upscaling (Nano Banana Pro), and idempotent ComfyUI 4x UltraSharp 1080p video upscaling.
* **`pipeline/assemble.py`** — FFmpeg master & review-reel assembler normalizing mixed-resolution takes to `1280x720` (`setsar=1`, `yuv420p`), EBU R128 `loudnorm`, and sample-accurate `0.12s` `xfade` + `acrossfade` transitions.

## Pipeline Notes
* **Multi-Episode Layout:** Each episode has its own folder under `episodes/` (shots + portfolio settings), with media kept under `outputs/<ep>/`, `refs/frames/<ep>/`, and `refs/audio/<ep>/`, so shot IDs can restart at `sh001` in every episode without collisions. Character, prop, and environment turnarounds stay shared in `refs/`. The studio header switches episodes, and every CLI script accepts `--episode`.
* **Versioned Keyframes:** Start/end frames are never overwritten. Each Clean & Upres save adds a new version with a record of where it came from, the Shot Inspector shows a version strip with "used by" take links, and shots that share a frame (`sh019` starts on `sh018_5`'s end frame) are declared with `first_frame_from` so changing one updates both.
* **Per-Take Prompt History:** Every take stores the exact prompt it was rendered from. The Shot Inspector shows it read-only next to the take, highlights what changed against the current manifest, shows the keyframes it used, and labels video edits and external (e.g. Seedance) takes.
* **Prompt Hygiene:** Shorthand aesthetic anchors referencing well-known 3D feature animation styles were used during early look-dev prototyping, and were replaced with descriptive lighting and shading terms (`smooth volumetric shading`, `warm subsurface skin scattering`, golden-hour rim light) in the published portfolio manifest to keep the pipeline IP-neutral and production-ready.

## Production Lessons & What I'd Build Next
* **Spatial Prompt Control:** Replaced vague camera verbs (*"zoom in"*, *"scale by 20%"*) with explicit framing rules (*"crop top and left side, maintain aspect ratio"*) for reliable start-to-end keyframe transitions.
* **Timing Reactions Around Dialogue:** Added explicit hold clauses so listening characters hold their expression until a spoken line finishes instead of reacting early.
* **Preventing Silent UI Hangs:** Because live video calls take 1–4 minutes, running the worker synchronously inside a single HTTP request left the UI waiting with no progress output. Added `[UPLOAD]` / `[API]` / `[DOWN]` stage timing logs and strict timeouts so stalled requests fail fast and report exactly where they stopped.
* **Clean Look-Dev Prompting:** Replaced studio-name shorthand with direct lighting and material cues (volumetric sunbeams, soft skin shading, and golden-hour rim light).
* **What I'd Build Next:**
  * **Background jobs & live terminal streaming:** Run generations in the background instead of holding open one HTTP request, streaming terminal lines live to the UI so you can switch shots or refresh the page mid-render.
  * **Automatic retries & take recovery:** Automatically retry temporary API timeouts (waiting progressively longer between attempts) and recover already-finished renders using their saved `interaction_id` if a connection drops, avoiding wasted credits.
  * **Automatic cut-point lighting match:** Compare the last frame of one shot against the first frame of the next inside `assemble.py` to smooth out small brightness or warmth shifts across cuts without spending extra generation credits.
  * **Final 1080p production master pass:** The current master cut is rendered at `1280×720` for rapid iteration and lightweight GitHub Pages streaming, with an optional generative upres / ComfyUI `1080p` UltraSharp pass (`pipeline/comfy_worker.py`) reserved as the final finishing stage once picture lock is complete.

## Quickstart (Local Studio & CLI)

### Prerequisites
* **Python 3.10+**
* **Node.js 18+** & `npm`
* **FFmpeg** & **FFprobe** available on `PATH`

### 1. Install Dependencies & Configure API Key
```powershell
pip install -r server/requirements.txt -r requirements-dev.txt
npm install --prefix web
```

Create a `.env` file in the project root:
```env
GEMINI_API_KEY=your_api_key_here
```

### 2. Launch Shot Pipeline Studio (FastAPI `:8000` + Vite `:5173`)
```powershell
.\start_studio.bat
```

### 3. Common CLI Workflows
```powershell
# Validate manifest schema & local asset references
python pipeline/validate.py

# Every script defaults to series.json's default_episode; pass --episode to pick another
python pipeline/omni_worker.py --episode ep01_eye_of_the_bird --shot sh011 --dry-run

# Build prompt + preview Omni payload & estimated cost (safe default, $0)
python pipeline/prompt_builder.py --shot sh011
python pipeline/omni_worker.py --shot sh011 --dry-run

# Assemble final 720p master cut (or --mode review with burned-in timecode slates)
python pipeline/assemble.py --mode master --res 1280x720

# Export static read-only showcase to dist_portfolio/
python build_portfolio.py
```

### 4. Starting a New Episode
1. Create `episodes/ep02_<name>/manifest.json` with `episode_number`, `episode_title`, and a `shots` list (shot IDs can restart at `sh001`).
2. Optionally add `episodes/ep02_<name>/portfolio.json` for that episode's portfolio page text and case studies.
3. Pick the episode in the studio header, or pass `--episode ep02_<name>` to any script. Output and keyframe folders are created automatically.

## Testing
Run the offline `pytest` suite (`130` tests, zero paid API calls):
```powershell
python -m pytest tests -v
```

## Development Workflow
Designed and directed around real shot-production bottlenecks, using **Google Antigravity** to accelerate FastAPI/React scaffolding and `pytest` coverage while keeping manifest architecture, `--dry-run` cost guards, FFmpeg assembly rules, and shot-to-shot continuity under direct manual control.
