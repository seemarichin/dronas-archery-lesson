# Drona's Archery Lesson — AI Animation Pipeline (`Shot Pipeline Studio`)

A lightweight, manifest-driven pipeline and review tool built to produce *Drona's Archery Lesson* (`The Eye of the Bird`), a 2-minute stylized 3D animated short using generative video and image models.

Instead of manually managing dozens of disconnected prompts and downloads in browser tabs, this tool treats each shot as a structured asset with versioned takes, locked voice directions, and explicit start/end frame continuity.

**Live Portfolio & Lookbook:** [https://seemarichin.github.io/dronas-archery-lesson/](https://seemarichin.github.io/dronas-archery-lesson/)

## Why I Built It
Generative video models are great for individual shots, but multi-shot storytelling breaks down quickly around **continuity, repeatability, and iteration speed**. I built this pipeline to solve four practical production problems:
* **Continuity:** Keeping character designs, eye-lines, and staging consistent across cuts by locking first/last frames directly from approved takes.
* **Determinism & State:** Keeping prompts, voice directions, and active take pointers in a single `manifest.json` file rather than scattered across spreadsheets or chat threads.
* **Artist Iteration Loop:** Giving myself a fast way to preview takes side-by-side, approve a winner, dry-run payloads without burning API credits, and re-run a single shot without rebuilding the sequence.
* **Cost & Reliability:** Separating `--dry-run` validation from `--live` API execution so prompt and file-path bugs are caught locally before hitting paid generation endpoints.

## High-Level Architecture
```text
manifest.json                 Single source of truth (prompts, voice locks, takes, frame refs)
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
Take Versioning & Assembly    Atomic take promotion (_v001.._v017 -> canonical) + FFmpeg master cut (pipeline/assemble.py)
```

## Core Pipeline Modules
* **`pipeline/manifest.json` & `pipeline/validate.py`** — Declarative shot ledger (`sequence_order`, reusable `voices` profiles, `first_frame`/`last_frame` continuity, prompts) validated with Pydantic v2 before any API run.
* **`pipeline/prompt_builder.py`** — Content-addressed (`SHA-256`) prompt assembler injecting locked character voice profiles and global continuity rules into `<shot_id>_prompt.json`.
* **`pipeline/omni_worker.py`** — Headless Gemini Omni 1.2 Flash worker defaulting to `--dry-run` with cost estimation, duration clamping, flushed `[UPLOAD]`/`[API]`/`[DOWN]` stage diagnostics, MP4 container metadata embedding, and versioned takes.
* **`pipeline/frame_upres.py` & `pipeline/comfy_worker.py`** — Keyframe extraction, cleanup/upscaling (Nano Banana Pro), and deterministic ComfyUI 4x UltraSharp 1080p video upscaling.
* **`pipeline/assemble.py`** — FFmpeg master & review-reel assembler normalizing clips to `1280x720` (`setsar=1`, `yuv420p`), EBU R128 `loudnorm`, and `0.12s` `xfade` + `acrossfade` transitions across cuts.
* **`server/app.py` & `web/`** — Local FastAPI backend + React/TypeScript/Vite `Shot Pipeline Studio` UI, plus `build_portfolio.py` for static GitHub Pages export and landscape `@media print` PDF lookbook generation.

## Quickstart (Local Studio & CLI)

1. **Configure API Key:**
   Create a `.env` file in the project root:
   ```env
   GEMINI_API_KEY=your_api_key_here
   ```

2. **Launch Shot Pipeline Studio (FastAPI `:8000` + Vite `:5173`):**
   ```powershell
   .\start_studio.bat
   ```

3. **Common CLI Workflows:**
   ```powershell
   # Validate manifest schema & local asset references
   python pipeline/validate.py

   # Build prompt + preview Omni payload & estimated cost (safe default, $0)
   python pipeline/prompt_builder.py --shot sh011
   python pipeline/omni_worker.py --shot sh011 --dry-run

   # Assemble final 720p master cut (or --mode review with burned-in timecode slates)
   python pipeline/assemble.py --mode master --res 1280x720

   # Export static read-only showcase to dist_portfolio/
   python build_portfolio.py
   ```

## Testing
Run the offline `pytest` suite (zero paid API calls):
```powershell
python -m pytest -v
```
