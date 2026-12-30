import { useCallback, useEffect, useRef, useState } from "react";
import {
  ArrowRight,
  Check,
  Clock,
  Film,
  ImageOff,
  Loader2,
  Mic,
  Play,
  Volume2,
  X,
} from "lucide-react";
import {
  appendCacheBuster,
  approveShotTake,
  fetchShotTakes,
  getAudioSource,
  getShotDisplayTitle,
  getShotTimecode,
  resolveMediaUrl,
} from "../api";
import type { AppMode, Shot, ShotTakeInfo } from "../types";
import { CleanFramePanel } from "./CleanFramePanel";
import { UpresButton } from "./UpresButton";

interface ShotCardProps {
  shot: Shot;
  mode: AppMode;
  isSelected: boolean;
  takesVersion?: number;
  onSelect: (shot: Shot) => void;
  onTakesUpdated?: (shotId: string) => void;
  onShotSaved?: (updated: Shot) => void;
}

function formatTakeSpecs(take: ShotTakeInfo): string {
  const parts: string[] = [];
  if (take.resolution) parts.push(take.resolution);
  if (take.duration_sec !== null && take.duration_sec !== undefined) {
    parts.push(`${take.duration_sec}s`);
  }
  return parts.join(" · ") || "—";
}

function formatTakeCost(cost: number | null | undefined): string | null {
  if (cost === null || cost === undefined || !Number.isFinite(cost)) {
    return null;
  }
  return `$${cost.toFixed(2)}`;
}

export function ShotCard({
  shot,
  mode,
  isSelected,
  takesVersion = 0,
  onSelect,
  onTakesUpdated,
  onShotSaved,
}: ShotCardProps) {
  const [cacheToken, setCacheToken] = useState<number>(0);
  const thumbUrl = appendCacheBuster(
    resolveMediaUrl(shot.video?.first_frame, mode),
    cacheToken
  );
  const [imgFailed, setImgFailed] = useState(false);
  const cardVideoRef = useRef<HTMLVideoElement | null>(null);

  const [takes, setTakes] = useState<ShotTakeInfo[]>([]);
  const [previewTakeLabel, setPreviewTakeLabel] = useState<string | null>(null);
  const [approvingTake, setApprovingTake] = useState<string | null>(null);
  const [takeError, setTakeError] = useState<string | null>(null);

  useEffect(() => {
    setImgFailed(false);
  }, [thumbUrl]);

  const loadTakes = useCallback(async () => {
    if (mode !== "live") {
      setTakes([]);
      return;
    }
    try {
      const res = await fetchShotTakes(shot.shot_id);
      setTakes(res.takes);
      setTakeError(null);
    } catch {
      // Silently ignore if backend is unavailable or shot has no takes
    }
  }, [mode, shot.shot_id]);

  useEffect(() => {
    void loadTakes();
  }, [loadTakes, takesVersion]);

  const previewTake = previewTakeLabel
    ? takes.find((t) => t.take === previewTakeLabel) ?? null
    : null;

  async function handleApproveTake(takeLabel: string) {
    if (mode !== "live" || approvingTake) return;
    setApprovingTake(takeLabel);
    setTakeError(null);
    try {
      await approveShotTake(shot.shot_id, takeLabel);
      await loadTakes();
      setCacheToken(Date.now());
      onTakesUpdated?.(shot.shot_id);
    } catch (err) {
      setTakeError(
        err instanceof Error ? err.message : `Failed approving ${takeLabel}`
      );
    } finally {
      setApprovingTake(null);
    }
  }

  const audioSource = getAudioSource(shot);
  const title = getShotDisplayTitle(shot);
  const timecode = getShotTimecode(shot);
  const speaker = (shot.character || shot.speaker || "").trim();
  const hasInterpolation = Boolean(
    shot.video?.first_frame && shot.video?.last_frame
  );

  const previewVideoUrl = previewTake
    ? appendCacheBuster(resolveMediaUrl(previewTake.video_url, mode), cacheToken)
    : null;

  return (
    <article
      className={`group flex w-full flex-col overflow-hidden rounded-xl border text-left transition-all duration-150 ${
        isSelected
          ? "border-[#D4A351] bg-[#181C27] shadow-[0_0_0_1px_rgba(212,163,81,0.55),0_12px_32px_rgba(0,0,0,0.45)]"
          : "border-[#232836] bg-[#151821] hover:-translate-y-0.5 hover:border-[#D4A351]/55 hover:bg-[#181C27] hover:shadow-[0_12px_28px_rgba(0,0,0,0.4)]"
      }`}
    >
      {/* 16:9 Viewport: Inline Take Video Preview OR First-Frame Thumbnail */}
      <div className="relative aspect-video w-full overflow-hidden border-b border-[#232836] bg-[#0B0D12]">
        {previewTake && previewVideoUrl ? (
          <>
            <video
              ref={cardVideoRef}
              key={`${previewTake.take}-${cacheToken}`}
              src={previewVideoUrl}
              controls
              playsInline
              autoPlay
              className="h-full w-full bg-black object-contain"
            />
            <div className="pointer-events-none absolute inset-x-0 top-0 flex items-center justify-between bg-gradient-to-b from-black/80 via-black/35 to-transparent px-2.5 py-2">
              <div className="flex items-center gap-1.5">
                <span className="rounded border border-amber-400/60 bg-[#0E1015]/90 px-1.5 py-0.5 font-mono text-[10px] font-semibold text-amber-200 backdrop-blur-sm">
                  {previewTake.take}
                </span>
                {previewTake.is_active && (
                  <span className="inline-flex items-center gap-0.5 rounded border border-emerald-500/50 bg-emerald-950/90 px-1.5 py-0.5 font-mono text-[10px] font-semibold text-emerald-300 backdrop-blur-sm">
                    <Check className="h-2.5 w-2.5" />
                    Active
                  </span>
                )}
              </div>
              <button
                type="button"
                onClick={() => setPreviewTakeLabel(null)}
                title="Close video preview and show keyframe"
                className="pointer-events-auto inline-flex items-center gap-1 rounded border border-[#2C3346] bg-[#0E1015]/90 px-1.5 py-0.5 font-mono text-[10px] text-[#C8CFDF] transition hover:border-[#D4A351] hover:text-[#F3D496]"
              >
                <X className="h-2.5 w-2.5" />
                Frame
              </button>
            </div>
          </>
        ) : (
          <button
            type="button"
            onClick={() => onSelect(shot)}
            className="relative block h-full w-full text-left focus:outline-none"
          >
            {thumbUrl && !imgFailed ? (
              <img
                src={thumbUrl}
                alt={`${shot.shot_id} first frame`}
                loading="lazy"
                onError={() => setImgFailed(true)}
                className="h-full w-full object-cover transition-transform duration-300 group-hover:scale-[1.03]"
              />
            ) : (
              <div
                className="flex h-full w-full flex-col items-center justify-center gap-1.5 px-4 text-center"
                style={{
                  backgroundImage:
                    "linear-gradient(rgba(35,40,54,0.35) 1px, transparent 1px), linear-gradient(90deg, rgba(35,40,54,0.35) 1px, transparent 1px)",
                  backgroundSize: "20px 20px",
                }}
              >
                <div className="flex h-8 w-8 items-center justify-center rounded-md border border-[#232836] bg-[#151821]/90 text-[#5C647A]">
                  <ImageOff className="h-4 w-4" />
                </div>
                <span className="font-mono text-[10px] uppercase tracking-wider text-[#6B748B]">
                  No Frame Preview
                </span>
                {shot.video?.first_frame && (
                  <span className="max-w-full truncate font-mono text-[10px] text-[#4C5368]">
                    {shot.video.first_frame}
                  </span>
                )}
              </div>
            )}

            {/* Top gradient scrim for crisp badge legibility */}
            <div className="pointer-events-none absolute inset-x-0 top-0 h-14 bg-gradient-to-b from-black/75 via-black/30 to-transparent" />
            <div className="pointer-events-none absolute inset-x-0 bottom-0 h-10 bg-gradient-to-t from-black/65 to-transparent" />

            {/* Top-Left: shot_id Pill */}
            <div className="absolute left-2.5 top-2.5 flex items-center gap-1.5">
              <span className="rounded border border-[#D4A351]/50 bg-[#0E1015]/90 px-2 py-0.5 font-mono text-[11px] font-semibold tracking-wider text-[#E8BE74] backdrop-blur-sm">
                {shot.shot_id}
              </span>
            </div>

            {/* Top-Right: Timecode Badge */}
            <div className="absolute right-2.5 top-2.5">
              <span className="inline-flex items-center gap-1 rounded border border-[#2C3346] bg-[#0E1015]/85 px-2 py-0.5 font-mono text-[10px] font-medium text-[#C8CFDF] backdrop-blur-sm">
                <Clock className="h-2.5 w-2.5 text-[#8D96AD]" />
                {timecode}
              </span>
            </div>

            {/* Bottom-Left: Audio Source Tag */}
            <div className="absolute bottom-2 left-2.5 flex items-center gap-1.5">
              <span
                className={`inline-flex items-center gap-1 rounded border px-1.5 py-0.5 font-mono text-[10px] font-medium backdrop-blur-sm ${
                  audioSource === "omni_native"
                    ? "border-[#D4A351]/40 bg-[#1F1A11]/85 text-[#E5BD76]"
                    : "border-sky-500/35 bg-sky-950/80 text-sky-300"
                }`}
              >
                {audioSource === "omni_native" ? (
                  <Volume2 className="h-2.5 w-2.5" />
                ) : (
                  <Mic className="h-2.5 w-2.5" />
                )}
                {audioSource}
              </span>

              {hasInterpolation && (
                <span className="inline-flex items-center gap-0.5 rounded border border-[#2C3346] bg-[#0E1015]/85 px-1.5 py-0.5 font-mono text-[10px] text-[#9BA3B8] backdrop-blur-sm">
                  A<ArrowRight className="h-2.5 w-2.5 text-[#D4A351]" />B
                </span>
              )}
            </div>

            {/* Bottom-Right: Resolution pill if set */}
            {shot.video?.resolution && (
              <div className="absolute bottom-2 right-2.5">
                <span className="rounded border border-[#2C3346] bg-[#0E1015]/85 px-1.5 py-0.5 font-mono text-[10px] uppercase text-[#9BA3B8] backdrop-blur-sm">
                  {shot.video.resolution}
                </span>
              </div>
            )}
          </button>
        )}
      </div>

      {/* Card Body */}
      <div className="flex flex-1 flex-col justify-between gap-2.5 p-3.5">
        <button
          type="button"
          onClick={() => onSelect(shot)}
          className="block w-full text-left focus:outline-none"
        >
          <div className="flex items-start justify-between gap-2">
            <h2 className="line-clamp-1 text-[13px] font-semibold text-[#EEF0F6] transition-colors group-hover:text-[#F6DCA6]">
              {title}
            </h2>
          </div>

          {shot.dialogue && shot.dialogue.trim() ? (
            <p className="mt-1.5 line-clamp-2 text-xs leading-relaxed text-[#9BA3B8]">
              <span className="text-[#D4A351]/70">“</span>
              {shot.dialogue.trim()}
              <span className="text-[#D4A351]/70">”</span>
            </p>
          ) : (
            <p className="mt-1.5 line-clamp-2 text-xs italic text-[#5B6378]">
              No dialogue — visual/action beat
            </p>
          )}
        </button>

        {/* Clean & Upres Frame Controls when previewing a take in the card */}
        {previewTake && mode === "live" && (
          <CleanFramePanel
            shotId={shot.shot_id}
            takePath={previewTake.video_url}
            mode={mode}
            compact
            getCurrentTime={() => cardVideoRef.current?.currentTime ?? 0}
            getDuration={() => cardVideoRef.current?.duration ?? null}
            onKeyframeSaved={(saved) => {
              setCacheToken(Date.now());
              if (saved.shot) {
                onShotSaved?.(saved.shot);
              }
            }}
          />
        )}

        {/* Compact Takes Picker + Approve Workflow */}
        {takes.length > 0 && (
          <div className="rounded-lg border border-[#232836] bg-[#0E1015]/85 p-2">
            <div className="mb-1.5 flex items-center justify-between px-0.5">
              <span className="inline-flex items-center gap-1 font-mono text-[10px] font-semibold uppercase tracking-wider text-[#9BA3B8]">
                <Film className="h-3 w-3 text-[#D4A351]" />
                Takes ({takes.length})
              </span>
              {previewTake && (
                <span className="font-mono text-[10px] text-amber-300">
                  Playing {previewTake.take}
                </span>
              )}
            </div>

            {takeError && (
              <div className="mb-1.5 rounded border border-rose-500/40 bg-rose-950/40 px-2 py-1 font-mono text-[10px] text-rose-200">
                {takeError}
              </div>
            )}

            <div className="max-h-32 space-y-1 overflow-y-auto pr-0.5">
              {takes.map((take) => {
                const isPreviewing = previewTakeLabel === take.take;
                const costText = formatTakeCost(take.estimated_cost_usd);
                const isApprovingThis = approvingTake === take.take;

                return (
                  <div
                    key={take.take}
                    className={`flex flex-wrap items-center justify-between gap-1.5 rounded-md border px-2 py-1 transition ${
                      isPreviewing
                        ? "border-amber-400/70 bg-amber-500/10"
                        : take.is_active
                          ? "border-emerald-500/35 bg-emerald-500/5"
                          : "border-[#1F2432] bg-[#151821]/80 hover:border-[#2F374C]"
                    }`}
                  >
                    <button
                      type="button"
                      onClick={() =>
                        setPreviewTakeLabel(isPreviewing ? null : take.take)
                      }
                      title={`Preview ${take.take} in card player`}
                      className="flex min-w-[110px] flex-1 items-center gap-1.5 text-left focus:outline-none"
                    >
                      <Play
                        className={`h-2.5 w-2.5 shrink-0 ${
                          isPreviewing
                            ? "fill-amber-300 text-amber-300"
                            : "text-[#7E879E]"
                        }`}
                      />
                      <span className="font-mono text-[11px] font-semibold text-[#EEF0F6]">
                        {take.take}
                      </span>
                      <span className="truncate font-mono text-[10px] text-[#8B94AB]">
                        {formatTakeSpecs(take)}
                        {costText ? ` · ${costText}` : ""}
                      </span>
                    </button>

                    <div className="flex shrink-0 items-center gap-1">
                      <UpresButton
                        shotId={shot.shot_id}
                        take={take.take}
                        isUpscaled={Boolean(take.is_upscaled)}
                        upscaledPath={take.upscaled_path ?? null}
                        compact
                        onSuccess={() => {
                          setTakeError(null);
                          void loadTakes();
                          onTakesUpdated?.(shot.shot_id);
                        }}
                        onError={(msg) => setTakeError(msg)}
                      />

                      {take.is_active ? (
                        <span
                          title={
                            take.approved_at
                              ? `Approved at ${take.approved_at}`
                              : "Current canonical take"
                          }
                          className="inline-flex shrink-0 items-center gap-0.5 rounded border border-emerald-500/45 bg-emerald-500/15 px-1.5 py-0.5 font-mono text-[9px] font-semibold uppercase tracking-wide text-emerald-300"
                        >
                          <Check className="h-2.5 w-2.5" />
                          Active
                        </span>
                      ) : (
                        <button
                          type="button"
                          onClick={() => void handleApproveTake(take.take)}
                          disabled={approvingTake !== null}
                          title={`Promote ${take.take} to canonical ${shot.shot_id}_omni.mp4`}
                          className="inline-flex shrink-0 items-center gap-1 rounded border border-[#D4A351]/55 bg-[#D4A351]/15 px-1.5 py-0.5 font-mono text-[9px] font-semibold text-[#F3D496] transition hover:border-[#D4A351] hover:bg-[#D4A351] hover:text-[#0E1015] disabled:cursor-not-allowed disabled:opacity-45"
                        >
                          {isApprovingThis ? (
                            <Loader2 className="h-2.5 w-2.5 animate-spin" />
                          ) : (
                            <Check className="h-2.5 w-2.5" />
                          )}
                          Approve Take
                        </button>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        )}

        {/* Micro metadata footer */}
        <button
          type="button"
          onClick={() => onSelect(shot)}
          className="flex w-full items-center justify-between border-t border-[#1F2432] pt-2 font-mono text-[10px] text-[#6E778E] focus:outline-none"
        >
          <span className="truncate">{speaker || "Unassigned"}</span>
          <span className="shrink-0 text-[#8D96AD] transition-colors group-hover:text-[#D4A351]">
            Inspect →
          </span>
        </button>
      </div>
    </article>
  );
}
