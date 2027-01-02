import { useState } from "react";
import { Check, History, Link2, Loader2, Share2 } from "lucide-react";
import { appendCacheBuster, resolveMediaUrl } from "../api";
import type { AppMode, FrameSlotHistory, FrameVersionInfo, KeyframeSlot } from "../types";

interface FrameHistoryStripProps {
  slot: KeyframeSlot;
  history: FrameSlotHistory | null | undefined;
  mode: AppMode;
  cacheBuster?: number;
  busy?: boolean;
  onSelectVersion?: (slot: KeyframeSlot, version: string) => void;
}

function slotLabel(ref: string): string {
  const [shot, slot] = ref.split(".");
  return `${shot} ${slot === "first_frame" ? "start" : "end"}`;
}

function describeSource(v: FrameVersionInfo): string {
  const src = v.source ?? {};
  switch (src.type) {
    case "clean_upres": {
      const at =
        typeof src.timestamp_sec === "number"
          ? ` at ${src.timestamp_sec.toFixed(2)}s`
          : typeof src.frame_index === "number"
            ? ` frame ${src.frame_index}`
            : "";
      return `Clean & Upres${src.take ? ` from ${src.take}` : ""}${at}`;
    }
    case "migrated":
      return `Imported from ${String(src.original_path ?? "").split("/").pop() || "earlier file"}`;
    case "frame_upres_cli":
      return `Frame upres CLI${src.from_shot ? ` from ${String(src.from_shot)}` : ""}`;
    default:
      return src.type ? String(src.type) : "Manual";
  }
}

export function FrameHistoryStrip({
  slot,
  history,
  mode,
  cacheBuster = 0,
  busy = false,
  onSelectVersion,
}: FrameHistoryStripProps) {
  const [focused, setFocused] = useState<string | null>(null);

  if (!history) return null;
  const versions = history.versions ?? [];
  const isMirror = Boolean(history.link);
  const focusedVersion =
    versions.find((v) => v.version === focused) ?? versions.find((v) => v.is_current) ?? null;

  return (
    <div className="mt-1.5 space-y-1.5">
      {isMirror && (
        <div className="flex items-center gap-1 font-mono text-[9px] text-sky-300/90">
          <Link2 className="h-2.5 w-2.5" />
          Shared with {slotLabel(history.link as string)}; change it there
        </div>
      )}
      {!isMirror && history.mirrored_by.length > 0 && (
        <div className="flex items-center gap-1 font-mono text-[9px] text-sky-300/90">
          <Share2 className="h-2.5 w-2.5" />
          Also used as {history.mirrored_by.map(slotLabel).join(", ")}
        </div>
      )}

      {versions.length === 0 ? (
        <div className="font-mono text-[9px] text-[#5E677D]">
          {history.current_path ? "Not versioned yet (run migrate_frames.py)" : "No versions yet"}
        </div>
      ) : (
        <>
          <div className="flex items-center gap-1 font-mono text-[9px] uppercase tracking-wider text-[#6B748B]">
            <History className="h-2.5 w-2.5" />
            {versions.length} version{versions.length === 1 ? "" : "s"}
          </div>
          <div className="flex gap-1 overflow-x-auto pb-0.5">
            {versions.map((v) => {
              const url = appendCacheBuster(resolveMediaUrl(v.path, mode), cacheBuster);
              const isFocused = focusedVersion?.version === v.version;
              return (
                <button
                  key={v.version}
                  type="button"
                  onClick={() => setFocused(v.version)}
                  title={`${v.version} · ${describeSource(v)}`}
                  className={`relative h-9 w-16 shrink-0 overflow-hidden rounded border transition ${
                    v.is_current
                      ? "border-emerald-400/80"
                      : isFocused
                        ? "border-[#D4A351]"
                        : "border-[#232836] hover:border-[#343C52]"
                  }`}
                >
                  {url && <img src={url} alt={v.version} className="h-full w-full object-cover" />}
                  <span className="absolute bottom-0 left-0 rounded-tr bg-black/70 px-1 font-mono text-[8px] text-[#E6E8EE]">
                    {v.version}
                  </span>
                </button>
              );
            })}
          </div>
          {focusedVersion && (
            <div className="flex flex-wrap items-center justify-between gap-1.5 rounded border border-[#1C2130] bg-[#0A0C10] px-2 py-1.5">
              <div className="min-w-0 font-mono text-[9px] leading-snug text-[#8B94AB]">
                <span className="font-semibold text-[#E6E8EE]">{focusedVersion.version}</span>
                {" · "}
                {describeSource(focusedVersion)}
                {focusedVersion.used_by_takes.length > 0 && (
                  <> · used by {focusedVersion.used_by_takes.join(", ")}</>
                )}
              </div>
              {focusedVersion.is_current ? (
                <span className="inline-flex items-center gap-1 font-mono text-[9px] font-semibold uppercase text-emerald-300">
                  <Check className="h-2.5 w-2.5" />
                  Current
                </span>
              ) : (
                onSelectVersion &&
                !isMirror && (
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => onSelectVersion(slot, focusedVersion.version)}
                    className="inline-flex items-center gap-1 rounded border border-[#D4A351]/60 bg-[#D4A351]/15 px-1.5 py-0.5 font-mono text-[9px] font-semibold text-[#F3D496] transition hover:bg-[#D4A351] hover:text-[#0E1015] disabled:opacity-50"
                  >
                    {busy ? <Loader2 className="h-2.5 w-2.5 animate-spin" /> : <Check className="h-2.5 w-2.5" />}
                    Use this version
                  </button>
                )
              )}
            </div>
          )}
        </>
      )}
    </div>
  );
}
