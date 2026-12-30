import { useState } from "react";
import {
  AlertCircle,
  ChevronDown,
  ChevronUp,
  Clapperboard,
  Eye,
  Film,
  Loader2,
  Terminal,
  X,
} from "lucide-react";
import { appendCacheBuster, assembleMovie, resolveMediaUrl } from "../api";
import type { AppMode, AssembleMode, AssembleResult } from "../types";

interface AssembleBarProps {
  mode: AppMode;
}

const RESOLUTIONS = [
  { value: "1280x720", label: "720p (1280×720)" },
  { value: "1920x1080", label: "1080p (1920×1080)" },
  { value: "3840x2160", label: "4K (3840×2160)" },
];

export function AssembleBar({ mode }: AssembleBarProps) {
  const [cutMode, setCutMode] = useState<AssembleMode>("master");
  const [resolution, setResolution] = useState("1280x720");
  const [isAssembling, setIsAssembling] = useState(false);
  const [result, setResult] = useState<AssembleResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [previewOpen, setPreviewOpen] = useState(false);
  const [logsOpen, setLogsOpen] = useState(false);
  const [cacheToken, setCacheToken] = useState(0);

  const isReadOnly = mode === "static";

  async function handleAssemble() {
    if (isReadOnly || isAssembling) return;
    setIsAssembling(true);
    setError(null);
    try {
      const res = await assembleMovie(cutMode, resolution);
      setResult(res);
      setCacheToken(Date.now());
      setPreviewOpen(true);
      if (res.returncode !== 0) {
        setLogsOpen(true);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to assemble movie");
      setPreviewOpen(true);
    } finally {
      setIsAssembling(false);
    }
  }

  const resolvedVideoUrl = result?.video_url
    ? appendCacheBuster(resolveMediaUrl(result.video_url, mode), cacheToken)
    : null;

  return (
    <section className="mb-5 overflow-hidden rounded-xl border border-[#232836] bg-[#151821]">
      {/* Compact Top Control Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3 px-4 py-2.5">
        <div className="flex items-center gap-2.5">
          <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-md border border-[#D4A351]/35 bg-[#D4A351]/10 text-[#D4A351]">
            <Clapperboard className="h-3.5 w-3.5" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <span className="text-xs font-semibold text-[#F3F4F8]">
                Assemble Movie
              </span>
              {result?.summary && (
                <span className="rounded border border-emerald-500/35 bg-emerald-500/10 px-1.5 py-0.5 font-mono text-[10px] text-emerald-300">
                  {result.summary.shot_count} shots ·{" "}
                  {result.summary.total_duration_sec.toFixed(1)}s
                </span>
              )}
            </div>
            <p className="font-mono text-[10px] text-[#7E879E]">
              Concatenate canonical takes in sequence_order (24fps · loudnorm)
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {/* Master vs Review Reel Segmented Toggle */}
          <div
            role="group"
            aria-label="Assembly output mode"
            className="inline-flex rounded-lg border border-[#232836] bg-[#0E1015] p-0.5"
          >
            <button
              type="button"
              onClick={() => setCutMode("master")}
              disabled={isAssembling}
              className={`inline-flex items-center gap-1 rounded-md px-2.5 py-1 text-[11px] font-medium transition ${
                cutMode === "master"
                  ? "bg-[#D4A351]/20 text-[#F3D496]"
                  : "text-[#8B94AB] hover:text-[#E6E8EE]"
              }`}
            >
              <Film className="h-3 w-3" />
              Master
            </button>
            <button
              type="button"
              onClick={() => setCutMode("review")}
              disabled={isAssembling}
              className={`inline-flex items-center gap-1 rounded-md px-2.5 py-1 text-[11px] font-medium transition ${
                cutMode === "review"
                  ? "bg-amber-500/20 text-amber-200"
                  : "text-[#8B94AB] hover:text-[#E6E8EE]"
              }`}
            >
              <Eye className="h-3 w-3" />
              Review Reel
            </button>
          </div>

          {/* Resolution Selector */}
          <select
            aria-label="Assembly target resolution"
            value={resolution}
            disabled={isAssembling || isReadOnly}
            onChange={(e) => setResolution(e.target.value)}
            className="rounded-lg border border-[#232836] bg-[#0E1015] px-2.5 py-1.5 font-mono text-[11px] text-[#C8CFDF] focus:border-[#D4A351] focus:outline-none disabled:opacity-50"
          >
            {RESOLUTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </select>

          {/* Assemble Button */}
          <button
            type="button"
            onClick={() => void handleAssemble()}
            disabled={isReadOnly || isAssembling}
            title={
              isReadOnly
                ? "Connect to local FastAPI backend to assemble cuts"
                : `Build ${cutMode} cut at ${resolution}`
            }
            className="inline-flex items-center gap-1.5 rounded-lg border border-[#D4A351] bg-[#D4A351] px-3 py-1.5 text-xs font-semibold text-[#0E1015] transition hover:bg-[#E1B464] disabled:cursor-not-allowed disabled:border-[#2C3346] disabled:bg-[#1B1F2B] disabled:text-[#6B748B]"
          >
            {isAssembling ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <Clapperboard className="h-3.5 w-3.5" />
            )}
            {isAssembling
              ? "Assembling..."
              : cutMode === "master"
                ? "Assemble Master"
                : "Assemble Review"}
          </button>

          {/* Toggle Preview Drawer if a result exists */}
          {(result || error) && (
            <button
              type="button"
              onClick={() => setPreviewOpen((v) => !v)}
              className="inline-flex items-center gap-1 rounded-lg border border-[#232836] bg-[#0E1015] px-2 py-1.5 font-mono text-[10px] text-[#9BA3B8] transition hover:border-[#D4A351]/50 hover:text-[#F3F4F8]"
            >
              {previewOpen ? (
                <ChevronUp className="h-3.5 w-3.5" />
              ) : (
                <ChevronDown className="h-3.5 w-3.5" />
              )}
              {previewOpen ? "Hide" : "Preview"}
            </button>
          )}
        </div>
      </div>

      {/* Inline Preview & Summary Panel */}
      {previewOpen && (result || error) && (
        <div className="border-t border-[#232836] bg-[#0E1015]/80 p-4">
          {error && (
            <div className="mb-3 flex items-start justify-between gap-2 rounded-lg border border-rose-500/40 bg-rose-950/35 p-3 text-xs text-rose-200">
              <div className="flex items-start gap-2">
                <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-400" />
                <span className="whitespace-pre-wrap font-mono text-[11px]">
                  {error}
                </span>
              </div>
              <button
                type="button"
                onClick={() => setError(null)}
                className="text-rose-300 hover:text-rose-100"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            </div>
          )}

          {result && (
            <div className="space-y-3">
              {result.returncode !== 0 ? (
                <div className="flex items-start gap-2 rounded-lg border border-rose-500/40 bg-rose-950/35 p-3 text-xs text-rose-200">
                  <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-400" />
                  <div>
                    <div className="font-semibold">
                      Assembly exited with code {result.returncode}
                    </div>
                    {result.stderr && (
                      <pre className="mt-1 whitespace-pre-wrap font-mono text-[11px] text-rose-300">
                        {result.stderr}
                      </pre>
                    )}
                  </div>
                </div>
              ) : (
                <div className="grid grid-cols-1 gap-4 lg:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)]">
                  {/* Inline Video Player */}
                  <div className="overflow-hidden rounded-lg border border-[#232836] bg-black">
                    {resolvedVideoUrl ? (
                      <video
                        key={`${resolvedVideoUrl}-${cacheToken}`}
                        src={resolvedVideoUrl}
                        controls
                        playsInline
                        className="aspect-video w-full bg-black"
                      />
                    ) : (
                      <div className="flex aspect-video items-center justify-center font-mono text-xs text-[#6B748B]">
                        Output video unavailable
                      </div>
                    )}
                  </div>

                  {/* Cut Summary & Included Takes */}
                  <div className="flex flex-col justify-between gap-3 rounded-lg border border-[#232836] bg-[#151821] p-3.5">
                    <div className="space-y-2.5">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex items-center gap-1.5">
                          <span
                            className={`rounded border px-2 py-0.5 font-mono text-[10px] font-semibold uppercase ${
                              result.mode === "review"
                                ? "border-amber-500/45 bg-amber-500/15 text-amber-200"
                                : "border-[#D4A351]/45 bg-[#D4A351]/15 text-[#F3D496]"
                            }`}
                          >
                            {result.mode === "review"
                              ? "REVIEW REEL"
                              : "MASTER CUT"}
                          </span>
                          <span className="rounded border border-[#232836] bg-[#0E1015] px-2 py-0.5 font-mono text-[10px] text-[#B8C0D4]">
                            {result.resolution} · {result.summary?.fps ?? 24}fps
                          </span>
                        </div>
                        <button
                          type="button"
                          onClick={() => setPreviewOpen(false)}
                          title="Collapse preview"
                          className="rounded p-1 text-[#7E879E] hover:bg-[#1B1F2B] hover:text-[#E6E8EE]"
                        >
                          <X className="h-3.5 w-3.5" />
                        </button>
                      </div>

                      {result.summary && (
                        <>
                          <div className="grid grid-cols-2 gap-2 rounded-md border border-[#232836] bg-[#0E1015] p-2.5 font-mono text-[11px]">
                            <div>
                              <div className="text-[10px] text-[#6B748B]">
                                SHOTS INCLUDED
                              </div>
                              <div className="font-semibold text-[#F3F4F8]">
                                {result.summary.shot_count}
                              </div>
                            </div>
                            <div>
                              <div className="text-[10px] text-[#6B748B]">
                                TOTAL RUNTIME
                              </div>
                              <div className="font-semibold text-[#F3F4F8]">
                                {result.summary.total_duration_sec.toFixed(2)}s
                              </div>
                            </div>
                          </div>

                          {/* Shot Sequence List */}
                          <div className="max-h-40 space-y-1 overflow-y-auto pr-0.5">
                            {result.summary.shots.map((s) => (
                              <div
                                key={s.shot_id}
                                className="flex items-center justify-between rounded border border-[#1F2432] bg-[#0E1015]/80 px-2.5 py-1 font-mono text-[10px]"
                              >
                                <div className="flex items-center gap-2">
                                  <span className="font-semibold text-[#E8BE74]">
                                    {s.shot_id}
                                  </span>
                                  <span className="rounded bg-[#1B1F2B] px-1.5 py-0.5 text-[#B8C0D4]">
                                    {s.take}
                                  </span>
                                </div>
                                <span className="text-[#8B94AB]">
                                  {s.duration_sec.toFixed(2)}s
                                </span>
                              </div>
                            ))}
                          </div>

                          {result.summary.skipped_shots.length > 0 && (
                            <div className="rounded border border-amber-500/35 bg-amber-950/25 px-2.5 py-1.5 font-mono text-[10px] text-amber-200">
                              Skipped missing clips:{" "}
                              {result.summary.skipped_shots.join(", ")}
                            </div>
                          )}
                        </>
                      )}
                    </div>

                    <button
                      type="button"
                      onClick={() => setLogsOpen((v) => !v)}
                      className="inline-flex w-full items-center justify-center gap-1.5 rounded-md border border-[#232836] bg-[#0E1015] px-2.5 py-1.5 font-mono text-[10px] text-[#9BA3B8] transition hover:border-[#D4A351]/50 hover:text-[#E6E8EE]"
                    >
                      <Terminal className="h-3 w-3 text-[#D4A351]" />
                      {logsOpen ? "Hide Assembly Log" : "Show Assembly Log"}
                    </button>
                  </div>
                </div>
              )}

              {/* Collapsible Log Output */}
              {logsOpen && (result.stdout || result.stderr) && (
                <div className="max-h-48 overflow-auto rounded-lg border border-[#232836] bg-[#090B0F] p-3 font-mono text-[11px] leading-relaxed">
                  {result.stdout && (
                    <pre className="whitespace-pre-wrap break-words text-[#CBD3E6]">
                      {result.stdout}
                    </pre>
                  )}
                  {result.stderr && (
                    <pre className="mt-2 whitespace-pre-wrap break-words border-t border-[#1F2432] pt-2 text-rose-300">
                      {result.stderr}
                    </pre>
                  )}
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </section>
  );
}
