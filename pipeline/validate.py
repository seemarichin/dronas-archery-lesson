"""Lightweight Pydantic v2 schema and asset validator for pipeline/manifest.json."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictInt, ValidationError, field_validator, model_validator

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pipeline.frame_store import LINK_FIELDS, parse_link  # noqa: E402
from pipeline.episode import add_episode_argument, default_episode_safe, resolve_episode  # noqa: E402

DEFAULT_MANIFEST_PATH = default_episode_safe().manifest_path

VALID_ASPECT_RATIOS = ("16:9", "9:16")
VALID_RESOLUTIONS = ("360p", "720p", "1080p", "4k")
MIN_DURATION_SEC = 3
MAX_DURATION_SEC = 15
TWO_FRAME_MAX_DURATION_SEC = 10


def is_gemini_file_uri(ref: str) -> bool:
    """Return True if ref points to a Gemini Files API URI rather than a local path."""
    cleaned = ref.strip()
    return "files/" in cleaned and (
        "generativelanguage.googleapis.com" in cleaned or cleaned.startswith("files/")
    )


def resolve_local_asset(ref: str, repo_root: Path = ROOT) -> Path:
    """Resolve an asset reference relative to repo_root unless already absolute."""
    path = Path(ref)
    if path.is_absolute():
        return path
    return (repo_root / path).resolve()


class VideoSchema(BaseModel):
    model_config = ConfigDict(extra="allow")

    duration_sec: int | float | None = None
    aspect_ratio: Literal["16:9", "9:16"] | None = None
    resolution: Literal["360p", "720p", "1080p", "4k"] | None = None
    first_frame: str | None = None
    last_frame: str | None = None
    reference_images: list[str] = Field(default_factory=list)

    @field_validator("duration_sec", mode="before")
    @classmethod
    def _validate_duration_numeric(cls, value: Any) -> int | float | None:
        if value is None or (isinstance(value, str) and value.strip() == ""):
            return None
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"must be numeric (int or float), got {type(value).__name__} ({value!r})")
        if value <= 0:
            raise ValueError(f"must be greater than 0 (got {value})")
        return value

    @field_validator("aspect_ratio", mode="before")
    @classmethod
    def _normalize_aspect_ratio(cls, value: Any) -> Any:
        if value is None or (isinstance(value, str) and value.strip() == ""):
            return None
        if isinstance(value, str):
            return value.strip()
        return value

    @field_validator("resolution", mode="before")
    @classmethod
    def _normalize_resolution(cls, value: Any) -> Any:
        if value is None or (isinstance(value, str) and value.strip() == ""):
            return None
        if isinstance(value, str):
            return value.strip()
        return value

    @field_validator("reference_images", mode="before")
    @classmethod
    def _normalize_reference_images(cls, value: Any) -> Any:
        if value is None:
            return []
        return value

    @model_validator(mode="after")
    def _validate_frame_pair(self) -> "VideoSchema":
        has_first = bool(self.first_frame and self.first_frame.strip())
        has_last = bool(self.last_frame and self.last_frame.strip())
        if has_last and not has_first:
            raise ValueError("last_frame cannot be set without first_frame")
        return self


class ShotHeaderSchema(BaseModel):
    """Validates required top-level shot identity fields independently of video."""

    model_config = ConfigDict(extra="allow")

    shot_id: str
    sequence_order: StrictInt

    @field_validator("shot_id", mode="before")
    @classmethod
    def _validate_shot_id(cls, value: Any) -> str:
        if not isinstance(value, str) or not value.strip():
            raise ValueError("must be a non-empty string")
        return value.strip()


def _format_pydantic_errors(prefix: str, exc: ValidationError, field_prefix: str = "") -> list[str]:
    messages: list[str] = []
    for err in exc.errors():
        loc_parts = [str(part) for part in err.get("loc", ()) if part != "__root__"]
        if field_prefix:
            loc_str = ".".join([field_prefix, *loc_parts]) if loc_parts else field_prefix
        else:
            loc_str = ".".join(loc_parts)
        msg = err.get("msg", "invalid value")
        if msg.startswith("Value error, "):
            msg = msg[len("Value error, "):]
        if loc_str:
            messages.append(f"{prefix}: {loc_str}: {msg}")
        else:
            messages.append(f"{prefix}: {msg}")
    return messages


def _check_asset_ref(
    *,
    label: str,
    field_name: str,
    ref: Any,
    repo_root: Path,
    errors: list[str],
) -> None:
    if ref is None:
        return
    if not isinstance(ref, str):
        return  # Type error already reported by VideoSchema
    cleaned = ref.strip()
    if not cleaned or is_gemini_file_uri(cleaned):
        return
    resolved = resolve_local_asset(cleaned, repo_root=repo_root)
    if not (resolved.exists() and resolved.is_file()):
        errors.append(f"{label}: missing asset for video.{field_name}: '{cleaned}' (expected at {resolved})")


def validate_manifest(
    manifest_path: Path | str = DEFAULT_MANIFEST_PATH,
    *,
    check_assets: bool = True,
    repo_root: Path | None = None,
) -> dict[str, Any]:
    """Validate pipeline/manifest.json and return {'valid', 'errors', 'warnings'}."""
    path = Path(manifest_path)
    root = repo_root if repo_root is not None else ROOT
    errors: list[str] = []
    warnings: list[str] = []

    if not path.exists():
        errors.append(f"Manifest file not found: {path}")
        return {"valid": False, "errors": errors, "warnings": warnings}

    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        errors.append(f"Failed to read/parse manifest JSON at {path}: {exc}")
        return {"valid": False, "errors": errors, "warnings": warnings}

    if not isinstance(raw, dict):
        errors.append("Top-level manifest must be a JSON object with a non-empty 'shots' list.")
        return {"valid": False, "errors": errors, "warnings": warnings}

    shots = raw.get("shots")
    if not isinstance(shots, list) or len(shots) == 0:
        errors.append("Top-level 'shots' list must exist and be non-empty.")
        return {"valid": False, "errors": errors, "warnings": warnings}

    seen_shot_ids: dict[str, int] = {}

    for idx, raw_shot in enumerate(shots):
        if not isinstance(raw_shot, dict):
            errors.append(f"shots[{idx}]: expected shot object (dict), got {type(raw_shot).__name__}")
            continue

        raw_id = raw_shot.get("shot_id")
        shot_id_clean = raw_id.strip() if isinstance(raw_id, str) and raw_id.strip() else None
        label = f"shots[{idx}] ({shot_id_clean})" if shot_id_clean else f"shots[{idx}]"

        # 1. Validate shot_id & sequence_order via Pydantic v2
        try:
            ShotHeaderSchema.model_validate(raw_shot)
        except ValidationError as exc:
            errors.extend(_format_pydantic_errors(label, exc))

        # 2. Enforce shot_id uniqueness across the manifest
        if shot_id_clean is not None:
            if shot_id_clean in seen_shot_ids:
                errors.append(
                    f"{label}: duplicate shot_id '{shot_id_clean}' (already defined at shots[{seen_shot_ids[shot_id_clean]}])"
                )
            else:
                seen_shot_ids[shot_id_clean] = idx

        # 3. Validate video dict via Pydantic v2
        raw_video = raw_shot.get("video")
        if not isinstance(raw_video, dict):
            errors.append(f"{label}: missing or invalid 'video' dict")
            continue

        try:
            VideoSchema.model_validate(raw_video)
        except ValidationError as exc:
            errors.extend(_format_pydantic_errors(label, exc, field_prefix="video"))

        # 4. Duration presence & Omni clamp/limit warnings
        first_frame = raw_video.get("first_frame")
        last_frame = raw_video.get("last_frame")
        has_first = isinstance(first_frame, str) and bool(first_frame.strip())
        has_last = isinstance(last_frame, str) and bool(last_frame.strip())
        has_two_frames = has_first and has_last

        dur = raw_video.get("duration_sec")
        if dur is None or (isinstance(dur, str) and dur.strip() == ""):
            warnings.append(
                f"{label}: video.duration_sec is missing (omni_worker will default to 10s)"
            )
        elif not isinstance(dur, bool) and isinstance(dur, (int, float)) and dur > 0:
            if dur < MIN_DURATION_SEC:
                warnings.append(
                    f"{label}: video.duration_sec ({dur}s) is below minimum {MIN_DURATION_SEC}s "
                    f"(omni_worker will clamp to {MIN_DURATION_SEC}s)"
                )
            max_dur = TWO_FRAME_MAX_DURATION_SEC if has_two_frames else MAX_DURATION_SEC
            if dur > max_dur:
                if has_two_frames:
                    warnings.append(
                        f"{label}: video.duration_sec ({dur}s) exceeds {TWO_FRAME_MAX_DURATION_SEC}s limit "
                        f"when both first_frame and last_frame are set (omni_worker will clamp to {TWO_FRAME_MAX_DURATION_SEC}s)"
                    )
                else:
                    warnings.append(
                        f"{label}: video.duration_sec ({dur}s) exceeds {MAX_DURATION_SEC}s limit "
                        f"(omni_worker will clamp to {MAX_DURATION_SEC}s)"
                    )

        # 5. Local asset file existence checks
        if check_assets:
            _check_asset_ref(
                label=label,
                field_name="first_frame",
                ref=first_frame,
                repo_root=root,
                errors=errors,
            )
            _check_asset_ref(
                label=label,
                field_name="last_frame",
                ref=last_frame,
                repo_root=root,
                errors=errors,
            )
            ref_images = raw_video.get("reference_images")
            if isinstance(ref_images, list):
                for ref_idx, ref_item in enumerate(ref_images):
                    _check_asset_ref(
                        label=label,
                        field_name=f"reference_images[{ref_idx}]",
                        ref=ref_item,
                        repo_root=root,
                        errors=errors,
                    )

    _check_frame_links(shots, errors, warnings)

    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
    }


def _check_frame_links(shots: list[Any], errors: list[str], warnings: list[str]) -> None:
    """Validate video.first_frame_from / last_frame_from links between shots.

    A link like `"first_frame_from": "sh018_5.last_frame"` declares that this slot shares its
    image with another shot. Bad syntax or unknown targets are errors; a link whose paths no
    longer match (someone edited one side by hand) is a warning.
    """
    by_id = {
        s.get("shot_id"): s for s in shots if isinstance(s, dict) and isinstance(s.get("shot_id"), str)
    }
    for idx, shot in enumerate(shots):
        if not isinstance(shot, dict) or not isinstance(shot.get("video"), dict):
            continue
        video = shot["video"]
        label = f"shots[{idx}] ({shot.get('shot_id')})"
        for slot, field in LINK_FIELDS.items():
            if field not in video:
                continue
            try:
                link = parse_link(video.get(field))
            except ValueError as exc:
                errors.append(f"{label}: video.{field}: {exc}")
                continue
            if link is None:
                continue
            target_shot, target_slot = link
            if (target_shot, target_slot) == (shot.get("shot_id"), slot):
                errors.append(f"{label}: video.{field} links the slot to itself")
                continue
            target = by_id.get(target_shot)
            if target is None:
                errors.append(f"{label}: video.{field} points to unknown shot '{target_shot}'")
                continue
            target_video = target.get("video") if isinstance(target.get("video"), dict) else {}
            mine = str(video.get(slot) or "").strip()
            theirs = str(target_video.get(target_slot) or "").strip()
            if mine != theirs:
                warnings.append(
                    f"{label}: video.{slot} is linked to {target_shot}.{target_slot} but points to a different "
                    f"image ('{mine or 'none'}' vs '{theirs or 'none'}')"
                )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Validate pipeline/manifest.json schema and referenced local assets."
    )
    parser.add_argument(
        "--manifest",
        default=None,
        help=f"Path to manifest.json (default: the episode's manifest, currently {DEFAULT_MANIFEST_PATH})",
    )
    add_episode_argument(parser)
    parser.add_argument(
        "--no-check-assets",
        action="store_true",
        help="Skip checking that local first_frame/last_frame/reference_images files exist on disk",
    )
    parser.add_argument(
        "--json",
        dest="as_json",
        action="store_true",
        help="Print structured JSON result instead of human-readable text",
    )
    args = parser.parse_args()
    manifest_path = Path(args.manifest) if args.manifest else resolve_episode(args.episode).manifest_path

    result = validate_manifest(
        manifest_path,
        check_assets=not args.no_check_assets,
    )

    if args.as_json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        status = "VALID" if result["valid"] else "INVALID"
        print(
            f"=== Manifest Validation [{status}] | {manifest_path} "
            f"(errors={len(result['errors'])}, warnings={len(result['warnings'])}) ==="
        )
        for err in result["errors"]:
            print(f"[ERR ] {err}")
        for warn in result["warnings"]:
            print(f"[WARN] {warn}")
        if result["valid"] and not result["warnings"]:
            print("All shots and referenced assets passed validation.")

    return 0 if result["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
