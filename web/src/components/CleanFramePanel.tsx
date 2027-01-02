import { useEffect, useRef, useState } from "react";
import {
  AlertCircle,
  Check,
  ImagePlus,
  Loader2,
  Sparkles,
  X,
} from "lucide-react";
import {
  appendCacheBuster,
  cleanShotFrame,
  resolveMediaUrl,
  saveShotKeyframe,
} from "../api";
import type {
  AppMode,
  CleanFrameResult,
  KeyframeSlot,
  SaveKeyframeResult,
} from "../types";

const UPRES_ONLY_PROMPT =
  "Upscale and sharpen the entire image cleanly to crisp 1920x1080 3D animated film quality " +
  "while keeping every single detail—including all painted dots, eye target markings, carvings, " +
  "feathers, props, facial features, expression, pose, clothing, lighting, and background—100% " +
  "unchanged and intact. Do not remove or alter any markings or details.";

interface CleanFramePanelProps {
  shotId: string;
  takePath: string;
  mode: AppMode;
  getCurrentTime: () => number;
  getDuration?: () => number | null;
  compact?: boolean;
  onKeyframeSaved?: (result: SaveKeyframeResult) => void;
}

export function CleanFramePanel({
  shotId,
  takePath,
  mode,
  getCurrentTime,
  getDuration,
  compact = false,
  onKeyframeSaved,
}: CleanFramePanelProps) {
  const [isCleaning, setIsCleaning] = useState(false);
  const [removeTilak, setRemoveTilak] = useState(true);
  const [savingSlot, setSavingSlot] = useState<KeyframeSlot | null>(null);
  const [preview, setPreview] = useState<CleanFrameResult | null>(null);
  const [previewToken, setPreviewToken] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [savedNotice, setSavedNotice] = useState<string | null>(null);

  const inFlightRef = useRef(false);

  // Clear stale preview when switching shots or takes
  useEffect(() => {
    setPreview(null);
    setError(null);
    setSavedNotice(null);
    setSavingSlot(null);
  }, [shotId, takePath]);

  const isBusy = isCleaning || savingSlot !== null;

  async function handleCleanFrame() {
    if (mode !== "live" || inFlightRef.current || isBusy) return;
    inFlightRef.current = true;
    setIsCleaning(true);
    setError(null);
    setSavedNotice(null);

    let timestampSec = Math.max(0, Number(getCurrentTime()) || 0);
    const rawDuration = getDuration?.();
    if (
      typeof rawDuration === "number" &&
      Number.isFinite(rawDuration) &&
      rawDuration > 0
    ) {
      const safeMax = Math.max(0, rawDuration - 0.1);
      if (timestampSec > safeMax) {
        timestampSec = safeMax;
      }
    }
    try {
      const res = await cleanShotFrame(shotId, {
        take_path: takePath,
        timestamp_sec: Number(timestampSec.toFixed(3)),
        prompt: removeTilak ? undefined : UPRES_ONLY_PROMPT,
      });
      setPreview(res);
      setPreviewToken(Date.now());
    } catch (err) {
      const msg =
        err instanceof Error ? err.message : "Failed to clean & upres frame";
      console.error(`[CleanFramePanel] ${shotId}:`, err);
      setError(msg);
    } finally {
      setIsCleaning(false);
      inFlightRef.current = false;
    }
  }

  async function handleSaveSlot(slot: KeyframeSlot) {
    if (!preview || mode !== "live" || inFlightRef.current || isBusy) return;
    inFlightRef.current = true;
    setSavingSlot(slot);
    setError(null);
    setSavedNotice(null);

    try {
      const saved = await saveShotKeyframe(shotId, {
        temp_path: preview.temp_path,
        slot,
        update_manifest: true,
      });
      const label = slot === "first_frame" ? "First Frame" : "Last Frame";
      const versionText = saved.version
        ? saved.created === false
          ? `${saved.version} (identical image already stored)`
          : `new version ${saved.version}`
        : saved.path;
      const others = (saved.updated_slots ?? []).filter(
        (ref) => ref !== `${shotId}.${slot}`
      );
      const sharedText = others.length
        ? ` · also updated ${others
            .map((ref) => {
              const [s, sl] = ref.split(".");
              return `${s} ${sl === "first_frame" ? "start" : "end"}`;
            })
            .join(", ")}`
        : "";
      setSavedNotice(`Saved ${label} as ${versionText}${sharedText}`);
      onKeyframeSaved?.(saved);
    } catch (err) {
      const msg =
        err instanceof Error ? err.message : `Failed saving ${slot}`;
      console.error(`[CleanFramePanel] save ${slot} (${shotId}):`, err);
      setError(msg);
    } finally {
      setSavingSlot(null);
      inFlightRef.current = false;
    }
  }

  const previewImgUrl = preview?.preview_url
    ? appendCacheBuster(resolveMediaUrl(preview.preview_url, mode), previewToken)
    : null;

  return (
    <div className={compact ? "space-y-2" : "space-y-2.5"}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={(e) => {
              e.stopPropagation();
              void handleCleanFrame();
            }}
            disabled={mode !== "live" || isBusy}
            title={
              removeTilak
                ? "Capture current video frame, remove tilak on human foreheads only (preserving bird/prop details), and upscale via Nano Banana Pro"
                : "Capture current video frame and upscale via Nano Banana Pro without removing any markings or details"
            }
            className={`inline-flex items-center gap-1.5 rounded-md border border-[#D4A351]/60 bg-[#D4A351]/15 font-mono font-semibold text-[#F3D496] transition hover:border-[#D4A351] hover:bg-[#D4A351]/25 disabled:cursor-not-allowed disabled:opacity-50 ${
              compact ? "px-2 py-1 text-[10px]" : "px-2.5 py-1.5 text-[11px]"
            }`}
          >
            {isCleaning ? (
              <Loader2 className="h-3 w-3 animate-spin" />
            ) : (
              <Sparkles className="h-3 w-3" />
            )}
            {isCleaning
              ? removeTilak
                ? "Cleaning & Upresing…"
                : "Upresing…"
              : removeTilak
                ? "Clean & Upres Frame"
                : "Upres Frame Only"}
          </button>

          <label
            onClick={(e) => e.stopPropagation()}
            title="When checked, removes tilak strictly on human character foreheads while preserving bird/prop painted dots. Uncheck for pure detail-preserving upscale."
            className="inline-flex cursor-pointer select-none items-center gap-1.5 font-mono text-[10px] text-[#9BA3B8]"
          >
            <input
              type="checkbox"
              checked={removeTilak}
              disabled={mode !== "live" || isBusy}
              onChange={(e) => setRemoveTilak(e.target.checked)}
              className="h-3 w-3 rounded border-[#2F374C] bg-[#0E1015] accent-[#D4A351]"
            />
            <span>Remove tilak (humans only)</span>
          </label>
        </div>

        {!compact && (
          <span className="font-mono text-[10px] text-[#6B748B]">
            Nano Banana Pro · grabs current video time
          </span>
        )}
      </div>

      {error && (
        <div className="flex items-start gap-1.5 rounded-md border border-rose-500/40 bg-rose-950/35 px-2.5 py-2 font-mono text-[10px] text-rose-200">
          <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-rose-400" />
          <span className="whitespace-pre-wrap break-words">{error}</span>
        </div>
      )}

      {savedNotice && (
        <div className="flex items-center gap-1.5 rounded-md border border-emerald-500/40 bg-emerald-950/35 px-2.5 py-1.5 font-mono text-[10px] text-emerald-300">
          <Check className="h-3.5 w-3.5 shrink-0" />
          <span className="break-all">{savedNotice}</span>
        </div>
      )}

      {preview && previewImgUrl && (
        <div className="overflow-hidden rounded-lg border border-[#D4A351]/45 bg-[#0E1015] p-2.5">
          <div className="mb-2 flex items-center justify-between gap-2">
            <div className="flex items-center gap-1.5 font-mono text-[10px] text-[#F3D496]">
              <ImagePlus className="h-3 w-3 text-[#D4A351]" />
              <span>Cleaned Preview</span>
              {preview.timestamp_sec !== null &&
                preview.timestamp_sec !== undefined && (
                  <span className="rounded bg-[#1B1F2B] px-1.5 py-0.5 text-[#9BA3B8]">
                    @ {preview.timestamp_sec.toFixed(2)}s
                  </span>
                )}
            </div>
            <button
              type="button"
              onClick={() => {
                setPreview(null);
                setSavedNotice(null);
              }}
              title="Dismiss preview"
              className="rounded p-0.5 text-[#7E879E] hover:bg-[#1B1F2B] hover:text-[#E6E8EE]"
            >
              <X className="h-3 w-3" />
            </button>
          </div>

          <div className="overflow-hidden rounded-md border border-[#232836] bg-black">
            <img
              src={previewImgUrl}
              alt={`Cleaned frame preview for ${shotId}`}
              className="aspect-video w-full object-contain"
            />
          </div>

          <div className="mt-2.5 flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => void handleSaveSlot("first_frame")}
              disabled={isBusy}
              title="Save as a new start-frame version (older versions are kept) and use it for video.first_frame"
              className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-md border border-[#D4A351] bg-[#D4A351] px-2.5 py-1.5 font-mono text-[10px] font-semibold text-[#0E1015] transition hover:bg-[#E1B464] disabled:cursor-not-allowed disabled:opacity-50"
            >
              {savingSlot === "first_frame" ? (
                <Loader2 className="h-3 w-3 animate-spin" />
              ) : (
                <Check className="h-3 w-3" />
              )}
              Save as First Frame
            </button>

            <button
              type="button"
              onClick={() => void handleSaveSlot("last_frame")}
              disabled={isBusy}
              title="Save as a new end-frame version (older versions are kept) and use it for video.last_frame"
              className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-md border border-amber-500/65 bg-amber-500/15 px-2.5 py-1.5 font-mono text-[10px] font-semibold text-amber-200 transition hover:border-amber-400 hover:bg-amber-500/25 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {savingSlot === "last_frame" ? (
                <Loader2 className="h-3 w-3 animate-spin" />
              ) : (
                <Check className="h-3 w-3" />
              )}
              Save as Last Frame
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
