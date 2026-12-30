# ComfyUI API Workflows

Drop exported ComfyUI **API-format** JSON workflows here so `pipeline/comfy_worker.py` and the FastAPI endpoint (`POST /api/tools/comfy`) can run them headlessly without opening the ComfyUI GUI.

## Exporting from ComfyUI

1. Open ComfyUI Settings (gear icon) and enable **Enable Dev mode Options**.
2. Click **Save (API Format)** (not the regular *Save* button) and save the `.json` file into this folder, e.g.:
   - `pipeline/workflows/upres_api.json` — local 4× upscaler workflow
   - `pipeline/workflows/clean_tilak_api.json` — deterministic tilak removal / inpainting workflow

## Automatic Node Patching

When `pipeline/comfy_worker.py` runs a workflow, it automatically:
- Uploads `--input` to ComfyUI's `/upload/image` endpoint and sets `inputs.image` on every `LoadImage` node.
- Injects `--seed` (default `42`) into every `KSampler` (`inputs.seed`) and `KSamplerAdvanced` (`inputs.noise_seed`) node.

## Example Usage

```bash
# Validate workflow + input and inspect patched nodes without calling ComfyUI
python pipeline/comfy_worker.py --workflow pipeline/workflows/upres_api.json --input refs/shots/sh003_last.jpeg --shot sh003 --dry-run

# Execute against local ComfyUI (reads COMFYUI_URL or defaults to http://127.0.0.1:8188)
python pipeline/comfy_worker.py --workflow pipeline/workflows/upres_api.json --input refs/shots/sh003_last.jpeg --shot sh003 --seed 42
```
