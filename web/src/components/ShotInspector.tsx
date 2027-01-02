import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  AlertCircle,
  ArrowRight,
  Check,
  ChevronLeft,
  ChevronRight,
  Code2,
  Copy,
  Film,
  ImageOff,
  Loader2,
  Lock,
  Play,
  RefreshCw,
  Save,
  Sliders,
  Terminal,
  X,
  Zap,
} from "lucide-react";
import {
  appendCacheBuster,
  approveShotTake,
  fetchShotFrames,
  fetchShotTakes,
  getAudioSource,
  getShotDisplayTitle,
  getShotTimecode,
  resolveMediaUrl,
  resolveShotVoiceInfo,
  runShotDryRun,
  runShotLive,
  selectShotFrameVersion,
  updateShot,
} from "../api";
import type {
  AppMode,
  DryRunResult,
  KeyframeSlot,
  RunMode,
  Shot,
  ShotFramesResponse,
  ShotTakesResponse,
} from "../types";
import { CleanFramePanel } from "./CleanFramePanel";
import { FrameHistoryStrip } from "./FrameHistoryStrip";
import { TakePromptPanel } from "./TakePromptPanel";
import { UpresButton } from "./UpresButton";

interface ShotInspectorProps {
  shot: Shot | null;
  mode: AppMode;
  voices?: Record<string, string>;
  globalPromptSuffix?: string;
  takesVersion?: number;
  hasPrev: boolean;
  hasNext: boolean;
  onClose: () => void;
  onPrev: () => void;
  onNext: () => void;
  onShotSaved: (updated: Shot) => void;
  onTakesUpdated?: (shotId: string) => void;
}

type InspectorTab = "inspector" | "json";

function FrameBox({
  label,
  assetPath,
  mode,
  cacheBuster,
}: {
  label: string;
  assetPath?: string | null;
  mode: AppMode;
  cacheBuster?: number;
}) {
  const url = appendCacheBuster(
    resolveMediaUrl(assetPath, mode),
    cacheBuster ?? 0
  );
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    setFailed(false);
  }, [url]);

  return (
    <div className="flex flex-col gap-1.5">
      <div className="flex items-center justify-between">
        <span className="font-mono text-[10px] font-semibold uppercase tracking-wider text-[#9BA3B8]">
          {label}
        </span>
        <span
          className={`font-mono text-[10px] ${
            assetPath ? "text-[#D4A351]" : "text-[#586075]"
          }`}
        >
          {assetPath ? "SET" : "NONE"}
        </span>
      </div>
      <div className="relative aspect-video w-full overflow-hidden rounded-lg border border-[#232836] bg-[#0A0C10]">
        {url && !failed ? (
          <img
            src={url}
            alt={label}
            onError={() => setFailed(true)}
            className="h-full w-full object-cover"
          />
        ) : (
          <div
            className="flex h-full w-full flex-col items-center justify-center gap-1 px-2 text-center"
            style={{
              backgroundImage:
                "linear-gradient(rgba(35,40,54,0.3) 1px, transparent 1px), linear-gradient(90deg, rgba(35,40,54,0.3) 1px, transparent 1px)",
              backgroundSize: "16px 16px",
            }}
          >
            <ImageOff className="h-4 w-4 text-[#4B5368]" />
            <span className="font-mono text-[10px] text-[#5E677D]">
              {assetPath ? "Asset unavailable" : "Unassigned"}
            </span>
          </div>
        )}
      </div>
      <span
        title={assetPath || "None"}
        className="truncate font-mono text-[10px] text-[#6E778E]"
      >
        {assetPath || "—"}
      </span>
    </div>
  );
}

/** Zero-dependency syntax highlighter for raw shot JSON */
function SyntaxHighlightedJson({ data }: { data: unknown }) {
  const lines = useMemo(() => {
    const pretty = JSON.stringify(data, null, 2);
    return pretty.split("\n");
  }, [data]);

  const tokenRegex =
    /("(?:\\u[a-fA-F0-9]{4}|\\[^u]|[^\\"])*"(\s*:)?|\b(?:true|false|null)\b|-?\d+(?:\.\d*)?(?:[eE][+-]?\d+)?)/g;

  return (
    <div className="overflow-x-auto rounded-lg border border-[#232836] bg-[#090B0F] p-3 font-mono text-xs leading-relaxed">
      {lines.map((line, lineIdx) => {
        const parts: React.ReactNode[] = [];
        let lastIndex = 0;
        let match: RegExpExecArray | null;
        tokenRegex.lastIndex = 0;

        while ((match = tokenRegex.exec(line)) !== null) {
          if (match.index > lastIndex) {
            parts.push(
              <span key={`p-${lastIndex}`} className="text-[#6B748B]">
                {line.slice(lastIndex, match.index)}
              </span>
            );
          }

          const token = match[0];
          let cls = "text-emerald-300"; // number
          if (token.startsWith('"')) {
            if (token.endsWith(":")) {
              cls = "text-sky-300"; // key
            } else {
              cls = "text-[#E7C27D]"; // string
            }
          } else if (token === "true" || token === "false") {
            cls = "text-violet-300";
          } else if (token === "null") {
            cls = "text-rose-300/90";
          }

          parts.push(
            <span key={`t-${match.index}`} className={cls}>
              {token}
            </span>
          );
          lastIndex = match.index + token.length;
        }

        if (lastIndex < line.length) {
          parts.push(
            <span key={`e-${lastIndex}`} className="text-[#6B748B]">
              {line.slice(lastIndex)}
            </span>
          );
        }

        return (
          <div key={lineIdx} className="flex gap-4 hover:bg-[#131722]/70">
            <span className="w-7 shrink-0 select-none text-right text-[11px] text-[#3F475C]">
              {lineIdx + 1}
            </span>
            <span className="whitespace-pre-wrap break-words">{parts}</span>
          </div>
        );
      })}
    </div>
  );
}

export function ShotInspector({
  shot,
  mode,
  voices = {},
  globalPromptSuffix = "",
  takesVersion = 0,
  hasPrev,
  hasNext,
  onClose,
  onPrev,
  onNext,
  onShotSaved,
  onTakesUpdated,
}: ShotInspectorProps) {
  const [activeTab, setActiveTab] = useState<InspectorTab>("inspector");
  const [promptVal, setPromptVal] = useState("");
  const [voiceDirVal, setVoiceDirVal] = useState("");
  const [notesVal, setNotesVal] = useState("");

  const [isSaving, setIsSaving] = useState(false);
  const [saveMessage, setSaveMessage] = useState<{
    type: "ok" | "err";
    text: string;
  } | null>(null);

  const [runningMode, setRunningMode] = useState<RunMode | null>(null);
  const [dryRunResult, setDryRunResult] = useState<DryRunResult | null>(null);
  const [dryRunError, setDryRunError] = useState<string | null>(null);

  const [takesData, setTakesData] = useState<ShotTakesResponse | null>(null);
  const [isLoadingTakes, setIsLoadingTakes] = useState(false);
  const [selectedTakeUrl, setSelectedTakeUrl] = useState<string | null>(null);
  const [approvingTake, setApprovingTake] = useState<string | null>(null);
  const [approveError, setApproveError] = useState<string | null>(null);
  const [mediaRefreshToken, setMediaRefreshToken] = useState<number>(0);

  const [framesData, setFramesData] = useState<ShotFramesResponse | null>(null);
  const [selectingFrame, setSelectingFrame] = useState(false);
  const [framesError, setFramesError] = useState<string | null>(null);

  const [copiedJson, setCopiedJson] = useState(false);
  const [copiedTerm, setCopiedTerm] = useState(false);

  const activeShotIdRef = useRef<string | null>(shot?.shot_id ?? null);
  activeShotIdRef.current = shot?.shot_id ?? null;
  const previewVideoRef = useRef<HTMLVideoElement | null>(null);

  const isReadOnly = mode === "static";

  const loadTakes = useCallback(
    async (shotId: string, bustCache = false) => {
      if (mode !== "live") {
        setTakesData(null);
        setSelectedTakeUrl(null);
        return;
      }
      setIsLoadingTakes(true);
      try {
        const data = await fetchShotTakes(shotId);
        if (activeShotIdRef.current !== shotId) return;
        setTakesData(data);
        setSelectedTakeUrl(
          data.latest_video_url ?? data.takes[0]?.video_url ?? null
        );
        if (bustCache) {
          setMediaRefreshToken(Date.now());
        }
      } catch {
        if (activeShotIdRef.current !== shotId) return;
        setTakesData(null);
        setSelectedTakeUrl(null);
      } finally {
        if (activeShotIdRef.current === shotId) {
          setIsLoadingTakes(false);
        }
      }
    },
    [mode]
  );

  const loadFrames = useCallback(
    async (shotId: string) => {
      if (mode !== "live") {
        setFramesData(null);
        return;
      }
      try {
        const data = await fetchShotFrames(shotId);
        if (activeShotIdRef.current !== shotId) return;
        setFramesData(data);
        setFramesError(null);
      } catch (err) {
        if (activeShotIdRef.current !== shotId) return;
        setFramesData(null);
        setFramesError(err instanceof Error ? err.message : "Failed loading frame history");
      }
    },
    [mode]
  );

  // Reset form state whenever the selected shot changes
  useEffect(() => {
    if (!shot) return;
    setPromptVal(shot.video?.prompt ?? "");
    setVoiceDirVal(shot.audio?.voice_direction ?? "");
    setNotesVal(shot.notes ?? "");
    setSaveMessage(null);
    setRunningMode(null);
    setDryRunResult(null);
    setDryRunError(null);
    setApproveError(null);
    setApprovingTake(null);
    setCopiedJson(false);
    setCopiedTerm(false);
    setMediaRefreshToken(0);
    setFramesError(null);
    void loadTakes(shot.shot_id, false);
    void loadFrames(shot.shot_id);
  }, [shot?.shot_id, loadTakes, loadFrames]);

  // Keep inspector takes in sync when approved from a ShotCard
  useEffect(() => {
    if (!shot || takesVersion === 0) return;
    void loadTakes(shot.shot_id, true);
  }, [shot?.shot_id, takesVersion, loadTakes]);

  // Close drawer on Escape key
  useEffect(() => {
    if (!shot) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [shot, onClose]);

  const voiceInfo = useMemo(() => {
    if (!shot) return null;
    const effectiveShot: Shot = {
      ...shot,
      audio: {
        ...shot.audio,
        voice_direction: voiceDirVal || shot.audio?.voice_direction,
      },
    };
    return resolveShotVoiceInfo(
      effectiveShot,
      promptVal,
      voices,
      globalPromptSuffix
    );
  }, [shot, promptVal, voiceDirVal, voices, globalPromptSuffix]);

  if (!shot || !voiceInfo) return null;

  const isVoicePredefinedLocked = voiceInfo.isPredefinedLocked;

  const isDirty =
    promptVal !== (shot.video?.prompt ?? "") ||
    (!isVoicePredefinedLocked &&
      voiceDirVal !== (shot.audio?.voice_direction ?? "")) ||
    notesVal !== (shot.notes ?? "");

  const audioSource = getAudioSource(shot);
  const isRunning = runningMode !== null;
  const isDryRunning = runningMode === "dry_run";
  const isLiveRunning = runningMode === "live";

  const selectedTake =
    takesData?.takes.find((t) => t.video_url === selectedTakeUrl) ??
    (selectedTakeUrl && selectedTakeUrl === takesData?.latest_video_url
      ? takesData?.takes.find((t) => t.is_active)
      : undefined) ??
    null;

  function handleUseTakePrompt(text: string) {
    if (isReadOnly) return;
    setPromptVal(text);
    setSaveMessage({
      type: "ok",
      text: "Loaded the take's prompt into the editor. Click Save to keep it.",
    });
    window.setTimeout(() => {
      const el = document.getElementById("shot-video-prompt");
      el?.scrollIntoView({ behavior: "smooth", block: "center" });
      (el as HTMLTextAreaElement | null)?.focus();
    }, 0);
  }

  async function handleSave() {
    if (!shot || isReadOnly) return;
    setIsSaving(true);
    setSaveMessage(null);
    try {
      const updatePayload: Parameters<typeof updateShot>[1] = {
        video: { prompt: promptVal },
        notes: notesVal,
      };
      if (
        !isVoicePredefinedLocked &&
        voiceDirVal !== (shot.audio?.voice_direction ?? "")
      ) {
        updatePayload.audio = { voice_direction: voiceDirVal };
      }
      const updated = await updateShot(shot.shot_id, updatePayload);
      onShotSaved(updated);
      setSaveMessage({
        type: "ok",
        text: `Saved ${shot.shot_id} to pipeline/manifest.json`,
      });
    } catch (err) {
      setSaveMessage({
        type: "err",
        text: err instanceof Error ? err.message : "Failed to save shot",
      });
    } finally {
      setIsSaving(false);
    }
  }

  async function handleDryRun() {
    if (!shot || isReadOnly || isRunning) return;
    const targetShotId = shot.shot_id;
    setRunningMode("dry_run");
    setDryRunError(null);
    try {
      const res = await runShotDryRun(targetShotId);
      if (activeShotIdRef.current !== targetShotId) return;
      setDryRunResult(res);
    } catch (err) {
      if (activeShotIdRef.current !== targetShotId) return;
      setDryRunError(
        err instanceof Error ? err.message : "Failed to run omni_worker dry-run"
      );
    } finally {
      if (activeShotIdRef.current === targetShotId) {
        setRunningMode(null);
      }
    }
  }

  async function handleLiveRun() {
    if (!shot || isReadOnly || isRunning) return;
    const targetShotId = shot.shot_id;
    const confirmed = window.confirm(
      `Run LIVE Omni generation for ${targetShotId}?\n\nThis will make a live Gemini Omni API call and use API credits.`
    );
    if (!confirmed) return;

    setRunningMode("live");
    setDryRunError(null);
    try {
      const res = await runShotLive(targetShotId);
      if (activeShotIdRef.current !== targetShotId) return;
      setDryRunResult(res);
      if (res.returncode === 0) {
        await loadTakes(targetShotId, true);
        onTakesUpdated?.(targetShotId);
      }
    } catch (err) {
      if (activeShotIdRef.current !== targetShotId) return;
      setDryRunError(
        err instanceof Error ? err.message : "Failed to run omni_worker live"
      );
    } finally {
      if (activeShotIdRef.current === targetShotId) {
        setRunningMode(null);
      }
    }
  }

  async function handleSelectFrameVersion(slot: KeyframeSlot, version: string) {
    if (!shot || isReadOnly || selectingFrame) return;
    const targetShotId = shot.shot_id;
    setSelectingFrame(true);
    setFramesError(null);
    try {
      const result = await selectShotFrameVersion(targetShotId, slot, version);
      for (const updated of result.updated_shots ?? []) {
        onShotSaved(updated);
      }
      if (result.shot) onShotSaved(result.shot);
      if (activeShotIdRef.current !== targetShotId) return;
      setMediaRefreshToken(Date.now());
      await loadFrames(targetShotId);
    } catch (err) {
      if (activeShotIdRef.current !== targetShotId) return;
      setFramesError(err instanceof Error ? err.message : `Failed switching to ${version}`);
    } finally {
      if (activeShotIdRef.current === targetShotId) setSelectingFrame(false);
    }
  }

  async function handleApproveTake(takeLabel: string) {
    if (!shot || isReadOnly || approvingTake) return;
    const targetShotId = shot.shot_id;
    setApprovingTake(takeLabel);
    setApproveError(null);
    try {
      await approveShotTake(targetShotId, takeLabel);
      if (activeShotIdRef.current !== targetShotId) return;
      await loadTakes(targetShotId, true);
      onTakesUpdated?.(targetShotId);
    } catch (err) {
      if (activeShotIdRef.current !== targetShotId) return;
      setApproveError(
        err instanceof Error ? err.message : `Failed approving ${takeLabel}`
      );
    } finally {
      if (activeShotIdRef.current === targetShotId) {
        setApprovingTake(null);
      }
    }
  }

  function handleCopyJson() {
    if (!shot) return;
    navigator.clipboard.writeText(JSON.stringify(shot, null, 2));
    setCopiedJson(true);
    window.setTimeout(() => setCopiedJson(false), 1800);
  }

  function handleCopyTerminal() {
    if (!dryRunResult) return;
    const combined = [dryRunResult.stdout, dryRunResult.stderr]
      .filter(Boolean)
      .join("\n");
    navigator.clipboard.writeText(combined);
    setCopiedTerm(true);
    window.setTimeout(() => setCopiedTerm(false), 1800);
  }

  return (
    <div
      className="fixed inset-0 z-50 flex justify-end"
      role="dialog"
      aria-modal="true"
      aria-label={`Shot Inspector ${shot.shot_id}`}
    >
      {/* Translucent Backdrop */}
      <div
        className="fixed inset-0 bg-black/65 backdrop-blur-[2px] transition-opacity"
        onClick={onClose}
      />

      {/* Slide-Over Panel */}
      <aside className="relative z-10 flex h-full w-full max-w-2xl flex-col border-l border-[#232836] bg-[#12151D] shadow-2xl">
        {/* Drawer Header */}
        <div className="flex items-start justify-between gap-3 border-b border-[#232836] bg-[#151821] px-5 py-4">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <span className="rounded border border-[#D4A351]/55 bg-[#D4A351]/15 px-2 py-0.5 font-mono text-xs font-semibold text-[#F3D496]">
                {shot.shot_id}
              </span>
              <span className="rounded border border-[#232836] bg-[#0E1015] px-2 py-0.5 font-mono text-[11px] text-[#9BA3B8]">
                {getShotTimecode(shot)}
              </span>
              <span
                className={`rounded border px-2 py-0.5 font-mono text-[11px] ${
                  audioSource === "omni_native"
                    ? "border-[#D4A351]/35 bg-[#D4A351]/10 text-[#E5BD76]"
                    : "border-sky-500/35 bg-sky-500/10 text-sky-300"
                }`}
              >
                {audioSource}
              </span>
            </div>
            <h2 className="mt-2 truncate text-base font-semibold text-[#F3F4F8]">
              {getShotDisplayTitle(shot)}
            </h2>
          </div>

          <div className="flex shrink-0 items-center gap-1">
            <button
              type="button"
              onClick={onPrev}
              disabled={!hasPrev}
              title="Previous shot"
              className="rounded-md border border-[#232836] bg-[#0E1015] p-1.5 text-[#9BA3B8] transition hover:border-[#D4A351]/50 hover:text-[#F3F4F8] disabled:opacity-35"
            >
              <ChevronLeft className="h-4 w-4" />
            </button>
            <button
              type="button"
              onClick={onNext}
              disabled={!hasNext}
              title="Next shot"
              className="rounded-md border border-[#232836] bg-[#0E1015] p-1.5 text-[#9BA3B8] transition hover:border-[#D4A351]/50 hover:text-[#F3F4F8] disabled:opacity-35"
            >
              <ChevronRight className="h-4 w-4" />
            </button>
            <button
              type="button"
              onClick={onClose}
              title="Close inspector (Esc)"
              className="ml-1 rounded-md border border-[#232836] bg-[#0E1015] p-1.5 text-[#9BA3B8] transition hover:border-rose-500/50 hover:text-rose-300"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>

        {/* Tab Strip */}
        <div className="flex items-center justify-between border-b border-[#232836] bg-[#151821]/60 px-5">
          <div className="flex gap-1">
            <button
              type="button"
              onClick={() => setActiveTab("inspector")}
              className={`inline-flex items-center gap-1.5 border-b-2 px-3 py-2.5 text-xs font-medium transition ${
                activeTab === "inspector"
                  ? "border-[#D4A351] text-[#F3D496]"
                  : "border-transparent text-[#8B94AB] hover:text-[#E6E8EE]"
              }`}
            >
              <Sliders className="h-3.5 w-3.5" />
              Shot Inspector
            </button>
            <button
              type="button"
              onClick={() => setActiveTab("json")}
              className={`inline-flex items-center gap-1.5 border-b-2 px-3 py-2.5 text-xs font-medium transition ${
                activeTab === "json"
                  ? "border-[#D4A351] text-[#F3D496]"
                  : "border-transparent text-[#8B94AB] hover:text-[#E6E8EE]"
              }`}
            >
              <Code2 className="h-3.5 w-3.5" />
              Inspect JSON
            </button>
          </div>

          {isReadOnly && (
            <span className="inline-flex items-center gap-1 font-mono text-[10px] text-[#D4A351]">
              <Lock className="h-3 w-3" />
              READ-ONLY MODE
            </span>
          )}
        </div>

        {/* Scrollable Content */}
        <div className="flex-1 overflow-y-auto px-5 py-5">
          {activeTab === "inspector" ? (
            <div className="space-y-6">
              {/* Side-by-Side First Frame -> Last Frame Preview */}
              <section>
                <div className="mb-2.5 flex items-center justify-between">
                  <h3 className="font-mono text-[11px] font-semibold uppercase tracking-wider text-[#9BA3B8]">
                    Keyframe Continuity
                  </h3>
                  <span className="font-mono text-[10px] text-[#6B748B]">
                    first_frame → last_frame
                  </span>
                </div>
                <div className="grid grid-cols-1 items-start gap-3 sm:grid-cols-[1fr_auto_1fr]">
                  <div className="min-w-0">
                    <FrameBox
                      label="First Frame"
                      assetPath={shot.video?.first_frame}
                      mode={mode}
                      cacheBuster={mediaRefreshToken}
                    />
                    {!isReadOnly && (
                      <FrameHistoryStrip
                        slot="first_frame"
                        history={framesData?.first_frame}
                        mode={mode}
                        cacheBuster={mediaRefreshToken}
                        busy={selectingFrame}
                        onSelectVersion={(slot, version) => void handleSelectFrameVersion(slot, version)}
                      />
                    )}
                  </div>
                  <div className="hidden items-center justify-center self-center sm:flex">
                    <div className="flex h-7 w-7 items-center justify-center rounded-full border border-[#232836] bg-[#151821] text-[#D4A351]">
                      <ArrowRight className="h-3.5 w-3.5" />
                    </div>
                  </div>
                  <div className="min-w-0">
                    <FrameBox
                      label="Last Frame"
                      assetPath={shot.video?.last_frame}
                      mode={mode}
                      cacheBuster={mediaRefreshToken}
                    />
                    {!isReadOnly && (
                      <FrameHistoryStrip
                        slot="last_frame"
                        history={framesData?.last_frame}
                        mode={mode}
                        cacheBuster={mediaRefreshToken}
                        busy={selectingFrame}
                        onSelectVersion={(slot, version) => void handleSelectFrameVersion(slot, version)}
                      />
                    )}
                  </div>
                </div>
                {framesError && (
                  <div className="mt-2 rounded border border-rose-500/40 bg-rose-950/35 px-2.5 py-1.5 font-mono text-[10px] text-rose-200">
                    {framesError}
                  </div>
                )}
                {(shot.video?.first_frame || shot.video?.last_frame) &&
                  Array.isArray(shot.video?.reference_images) &&
                  shot.video.reference_images.filter(Boolean).length > 0 && (
                    <div className="mt-2.5 flex items-start gap-2 rounded-md border border-amber-500/30 bg-amber-950/20 px-2.5 py-2 font-mono text-[10px] leading-relaxed text-amber-200/90">
                      <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-400" />
                      <span>
                        {shot.video.reference_images.filter(Boolean).length}{" "}
                        reference image
                        {shot.video.reference_images.filter(Boolean).length ===
                        1
                          ? ""
                          : "s"}{" "}
                        on this shot will be ignored by Omni while{" "}
                        <code>first_frame</code>/<code>last_frame</code>{" "}
                        keyframes are active.
                      </span>
                    </div>
                  )}
              </section>

              {/* Rendered Take / Media Preview */}
              {!isReadOnly && (
                <section className="rounded-lg border border-[#232836] bg-[#151821] p-3.5">
                  <div className="mb-2.5 flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <Film className="h-3.5 w-3.5 text-[#D4A351]" />
                      <h3 className="font-mono text-[11px] font-semibold uppercase tracking-wider text-[#B8C0D4]">
                        Rendered Take Preview
                      </h3>
                      {takesData?.latest_meta?.take && (
                        <span className="rounded border border-amber-500/35 bg-amber-500/10 px-1.5 py-0.5 font-mono text-[10px] font-semibold text-amber-300">
                          Latest: {takesData.latest_meta.take}
                        </span>
                      )}
                    </div>
                    <button
                      type="button"
                      onClick={() => void loadTakes(shot.shot_id, true)}
                      disabled={isLoadingTakes}
                      title="Refresh rendered media preview"
                      className="inline-flex items-center gap-1 rounded border border-[#232836] bg-[#0E1015] px-2 py-1 font-mono text-[10px] text-[#9BA3B8] transition hover:border-[#D4A351]/50 hover:text-[#F3F4F8] disabled:opacity-50"
                    >
                      <RefreshCw
                        className={`h-3 w-3 ${isLoadingTakes ? "animate-spin text-[#D4A351]" : ""}`}
                      />
                      Refresh
                    </button>
                  </div>

                  {selectedTakeUrl ? (
                    <div className="space-y-2.5">
                      <div className="overflow-hidden rounded-lg border border-[#232836] bg-black">
                        <video
                          ref={previewVideoRef}
                          key={`${selectedTakeUrl}-${mediaRefreshToken}`}
                          src={
                            appendCacheBuster(
                              resolveMediaUrl(selectedTakeUrl, mode),
                              mediaRefreshToken
                            ) ?? undefined
                          }
                          controls
                          playsInline
                          className="aspect-video w-full bg-black"
                        />
                      </div>

                      <CleanFramePanel
                        shotId={shot.shot_id}
                        takePath={selectedTakeUrl}
                        mode={mode}
                        getCurrentTime={() =>
                          previewVideoRef.current?.currentTime ?? 0
                        }
                        getDuration={() =>
                          previewVideoRef.current?.duration ?? null
                        }
                        onKeyframeSaved={(saved) => {
                          setMediaRefreshToken(Date.now());
                          for (const updated of saved.updated_shots ?? []) {
                            onShotSaved(updated);
                          }
                          if (saved.shot) {
                            onShotSaved(saved.shot);
                          }
                          void loadFrames(shot.shot_id);
                        }}
                      />

                      {takesData && takesData.takes.length > 0 && (
                        <div className="space-y-1.5">
                          {approveError && (
                            <div className="rounded border border-rose-500/40 bg-rose-950/35 px-2.5 py-1.5 font-mono text-[10px] text-rose-200">
                              {approveError}
                            </div>
                          )}
                          <div className="space-y-1">
                            {takesData.takes.map((take) => {
                              const isPreviewing =
                                selectedTakeUrl === take.video_url ||
                                (take.is_active &&
                                  selectedTakeUrl === takesData.latest_video_url);
                              const specs = [
                                take.resolution,
                                take.duration_sec !== null &&
                                take.duration_sec !== undefined
                                  ? `${take.duration_sec}s`
                                  : null,
                                take.estimated_cost_usd !== null &&
                                take.estimated_cost_usd !== undefined
                                  ? `$${Number(take.estimated_cost_usd).toFixed(4)}`
                                  : null,
                              ]
                                .filter(Boolean)
                                .join(" · ");

                              return (
                                <div
                                  key={take.take}
                                  className={`flex items-center justify-between gap-2 rounded-md border px-2.5 py-1.5 transition ${
                                    isPreviewing
                                      ? "border-amber-400/75 bg-amber-500/10"
                                      : take.is_active
                                        ? "border-emerald-500/35 bg-emerald-500/5"
                                        : "border-[#232836] bg-[#0E1015] hover:border-[#343C52]"
                                  }`}
                                >
                                  <button
                                    type="button"
                                    onClick={() =>
                                      setSelectedTakeUrl(take.video_url)
                                    }
                                    className="flex min-w-0 flex-1 items-center gap-2 text-left"
                                  >
                                    <Play
                                      className={`h-3 w-3 shrink-0 ${
                                        isPreviewing
                                          ? "fill-amber-300 text-amber-300"
                                          : "text-[#7E879E]"
                                      }`}
                                    />
                                    <span className="font-mono text-xs font-semibold text-[#F3F4F8]">
                                      {take.take}
                                    </span>
                                    <span className="truncate font-mono text-[10px] text-[#8B94AB]">
                                      {specs || "—"}
                                    </span>
                                  </button>

                                  <div className="flex shrink-0 items-center gap-1.5">
                                    <UpresButton
                                      shotId={shot.shot_id}
                                      take={take.take}
                                      isUpscaled={Boolean(take.is_upscaled)}
                                      upscaledPath={take.upscaled_path ?? null}
                                      compact={false}
                                      onSuccess={() => {
                                        setApproveError(null);
                                        void loadTakes(shot.shot_id, true);
                                        onTakesUpdated?.(shot.shot_id);
                                      }}
                                      onError={(msg) => setApproveError(msg)}
                                    />

                                    {take.is_active ? (
                                      <span
                                        title={
                                          take.approved_at
                                            ? `Approved at ${take.approved_at}`
                                            : "Active canonical take"
                                        }
                                        className="inline-flex shrink-0 items-center gap-1 rounded border border-emerald-500/45 bg-emerald-500/15 px-2 py-0.5 font-mono text-[10px] font-semibold uppercase text-emerald-300"
                                      >
                                        <Check className="h-3 w-3" />
                                        Active
                                      </span>
                                    ) : (
                                      <button
                                        type="button"
                                        onClick={() =>
                                          void handleApproveTake(take.take)
                                        }
                                        disabled={approvingTake !== null}
                                        className="inline-flex shrink-0 items-center gap-1 rounded border border-[#D4A351]/60 bg-[#D4A351]/15 px-2 py-0.5 font-mono text-[10px] font-semibold text-[#F3D496] transition hover:border-[#D4A351] hover:bg-[#D4A351] hover:text-[#0E1015] disabled:cursor-not-allowed disabled:opacity-45"
                                      >
                                        {approvingTake === take.take ? (
                                          <Loader2 className="h-3 w-3 animate-spin" />
                                        ) : (
                                          <Check className="h-3 w-3" />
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

                      {selectedTake && (
                        <TakePromptPanel
                          take={selectedTake}
                          currentPrompt={takesData?.current_prompt}
                          globalPromptSuffix={globalPromptSuffix}
                          mode={mode}
                          onUsePrompt={isReadOnly ? undefined : handleUseTakePrompt}
                        />
                      )}

                      {takesData?.latest_meta && (
                        <div className="flex flex-wrap items-center gap-x-3 gap-y-1 font-mono text-[10px] text-[#7E879E]">
                          {takesData.latest_meta.resolution && (
                            <span>{takesData.latest_meta.resolution}</span>
                          )}
                          {takesData.latest_meta.duration_sec !== undefined && (
                            <span>{takesData.latest_meta.duration_sec}s</span>
                          )}
                          {takesData.latest_meta.estimated_cost_usd !==
                            undefined && (
                            <span>
                              est. $
                              {Number(
                                takesData.latest_meta.estimated_cost_usd
                              ).toFixed(4)}
                            </span>
                          )}
                          {takesData.latest_meta.input_hash && (
                            <span>hash {takesData.latest_meta.input_hash}</span>
                          )}
                        </div>
                      )}
                    </div>
                  ) : (
                    <div className="flex items-center justify-between rounded-lg border border-dashed border-[#232836] bg-[#0E1015]/70 px-3 py-3 font-mono text-[11px] text-[#6B748B]">
                      <span>
                        {isLoadingTakes
                          ? "Checking rendered takes..."
                          : "No rendered take yet for this shot."}
                      </span>
                    </div>
                  )}
                </section>
              )}

              {/* Technical Spec Strip */}
              <section className="grid grid-cols-2 gap-2 rounded-lg border border-[#232836] bg-[#151821] p-3 sm:grid-cols-4">
                <div>
                  <div className="font-mono text-[10px] uppercase text-[#6B748B]">
                    Speaker
                  </div>
                  <div className="mt-0.5 truncate text-xs font-medium text-[#E6E8EE]">
                    {shot.character || shot.speaker || "—"}
                  </div>
                </div>
                <div>
                  <div className="font-mono text-[10px] uppercase text-[#6B748B]">
                    Resolution
                  </div>
                  <div className="mt-0.5 font-mono text-xs text-[#E6E8EE]">
                    {shot.video?.resolution || "720p"} ·{" "}
                    {shot.video?.aspect_ratio || "16:9"}
                  </div>
                </div>
                <div>
                  <div className="font-mono text-[10px] uppercase text-[#6B748B]">
                    Duration
                  </div>
                  <div className="mt-0.5 font-mono text-xs text-[#E6E8EE]">
                    {shot.video?.duration_sec
                      ? `${shot.video.duration_sec}s`
                      : shot.timecode || "default"}
                  </div>
                </div>
                <div>
                  <div className="font-mono text-[10px] uppercase text-[#6B748B]">
                    Seed / Speed
                  </div>
                  <div className="mt-0.5 font-mono text-xs text-[#E6E8EE]">
                    {shot.seed !== undefined ? `#${shot.seed}` : "—"} /{" "}
                    {shot.speed !== undefined ? `${shot.speed}x` : "—"}
                  </div>
                </div>
              </section>

              {/* Dialogue Line Preview */}
              {shot.dialogue && (
                <section className="rounded-lg border border-[#D4A351]/25 bg-[#D4A351]/5 px-3.5 py-2.5">
                  <div className="font-mono text-[10px] uppercase tracking-wider text-[#D4A351]">
                    Dialogue Line
                  </div>
                  <p className="mt-1 text-sm text-[#F3F4F8]">
                    “{shot.dialogue}”
                  </p>
                </section>
              )}

              {/* Editable Prompt, Voice Direction, Notes */}
              <section className="space-y-4">
                <div>
                  <div className="mb-1.5 flex items-center justify-between">
                    <label
                      htmlFor="shot-video-prompt"
                      className="font-mono text-[11px] font-semibold uppercase tracking-wider text-[#B8C0D4]"
                    >
                      Video Prompt (video.prompt)
                    </label>
                    <span className="font-mono text-[10px] text-[#6B748B]">
                      {promptVal.length} chars
                    </span>
                  </div>
                  <textarea
                    id="shot-video-prompt"
                    rows={6}
                    value={promptVal}
                    disabled={isReadOnly}
                    onChange={(e) => setPromptVal(e.target.value)}
                    placeholder="Describe camera motion, framing, lighting, acting, and soundscape..."
                    className="w-full rounded-lg border border-[#232836] bg-[#0E1015] p-3 text-xs leading-relaxed text-[#E6E8EE] placeholder-[#525A70] transition focus:border-[#D4A351] focus:outline-none disabled:cursor-not-allowed disabled:opacity-70"
                  />
                </div>

                <div>
                  <div className="mb-1.5 flex flex-wrap items-center justify-between gap-2">
                    <label
                      htmlFor="shot-voice-direction"
                      className="font-mono text-[11px] font-semibold uppercase tracking-wider text-[#B8C0D4]"
                    >
                      Voice Direction (from prompt)
                    </label>
                    {isVoicePredefinedLocked && voiceInfo.predefinedKey ? (
                      <span
                        title={`Locked to predefined manifest.voices.${voiceInfo.predefinedKey}`}
                        className="inline-flex items-center gap-1 rounded border border-[#D4A351]/40 bg-[#D4A351]/10 px-2 py-0.5 font-mono text-[10px] font-medium text-[#E8BE74]"
                      >
                        <Lock className="h-2.5 w-2.5" />
                        Predefined · voices.{voiceInfo.predefinedKey} (Read-Only)
                      </span>
                    ) : (
                      <span className="font-mono text-[10px] text-[#6B748B]">
                        Custom / Per-Shot
                      </span>
                    )}
                  </div>

                  {isVoicePredefinedLocked ? (
                    <>
                      <textarea
                        id="shot-voice-direction"
                        rows={4}
                        value={
                          voiceInfo.completePromptVoiceText ||
                          voiceInfo.predefinedVoice
                        }
                        readOnly
                        disabled
                        aria-readonly="true"
                        className="w-full cursor-not-allowed rounded-lg border border-[#232836] bg-[#0B0D12] p-3 text-xs leading-relaxed text-[#C9D0E0] opacity-85 focus:outline-none"
                      />
                      <p className="mt-1.5 font-mono text-[10px] leading-relaxed text-[#7D869E]">
                        Locked to predefined{" "}
                        <span className="text-[#D4A351]">
                          manifest.voices.{voiceInfo.predefinedKey}
                        </span>
                        : “{voiceInfo.predefinedVoice}” — edit top-level{" "}
                        <span className="text-[#AEB6CA]">voices</span> in{" "}
                        <span className="text-[#AEB6CA]">manifest.json</span> to
                        update all {voiceInfo.predefinedKey} shots.
                      </p>
                    </>
                  ) : (
                    <div className="space-y-2">
                      {voiceInfo.completePromptVoiceText && (
                        <div className="rounded-lg border border-[#232836] bg-[#0B0D12] p-3">
                          <div className="mb-1 flex items-center justify-between">
                            <span className="font-mono text-[10px] uppercase tracking-wider text-[#7D869E]">
                              Complete Prompt Voice / Soundscape
                            </span>
                          </div>
                          <p className="text-xs leading-relaxed text-[#D8DFEE]">
                            {voiceInfo.completePromptVoiceText}
                          </p>
                        </div>
                      )}
                      <textarea
                        id="shot-voice-direction"
                        rows={2}
                        value={voiceDirVal}
                        disabled={isReadOnly}
                        onChange={(e) => setVoiceDirVal(e.target.value)}
                        placeholder="Optional per-shot voice direction override (audio.voice_direction)..."
                        className="w-full rounded-lg border border-[#232836] bg-[#0E1015] p-3 text-xs leading-relaxed text-[#E6E8EE] placeholder-[#525A70] transition focus:border-[#D4A351] focus:outline-none disabled:cursor-not-allowed disabled:opacity-70"
                      />
                    </div>
                  )}
                </div>

                <div>
                  <label
                    htmlFor="shot-notes"
                    className="mb-1.5 block font-mono text-[11px] font-semibold uppercase tracking-wider text-[#B8C0D4]"
                  >
                    Production Notes (notes)
                  </label>
                  <textarea
                    id="shot-notes"
                    rows={2}
                    value={notesVal}
                    disabled={isReadOnly}
                    onChange={(e) => setNotesVal(e.target.value)}
                    placeholder="Continuity notes, interpolation details, or editorial reminders..."
                    className="w-full rounded-lg border border-[#232836] bg-[#0E1015] p-3 text-xs leading-relaxed text-[#E6E8EE] placeholder-[#525A70] transition focus:border-[#D4A351] focus:outline-none disabled:cursor-not-allowed disabled:opacity-70"
                  />
                </div>

                {/* Save Action Bar */}
                <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
                  <div className="flex items-center gap-2 text-xs">
                    {saveMessage && (
                      <span
                        className={`inline-flex items-center gap-1.5 ${
                          saveMessage.type === "ok"
                            ? "text-emerald-300"
                            : "text-rose-300"
                        }`}
                      >
                        {saveMessage.type === "ok" ? (
                          <Check className="h-3.5 w-3.5" />
                        ) : (
                          <AlertCircle className="h-3.5 w-3.5" />
                        )}
                        {saveMessage.text}
                      </span>
                    )}
                    {!saveMessage && isDirty && !isReadOnly && (
                      <span className="font-mono text-[11px] text-[#D4A351]">
                        ● Unsaved changes
                      </span>
                    )}
                    {isReadOnly && (
                      <span className="text-[11px] text-[#8B94AB]">
                        Start FastAPI on{" "}
                        <code className="font-mono text-[#D4A351]">:8000</code>{" "}
                        to save edits.
                      </span>
                    )}
                  </div>

                  <button
                    type="button"
                    onClick={handleSave}
                    disabled={isReadOnly || isSaving || !isDirty}
                    className="inline-flex items-center gap-2 rounded-lg border border-[#D4A351] bg-[#D4A351] px-4 py-2 text-xs font-semibold text-[#0E1015] transition hover:bg-[#E1B464] disabled:cursor-not-allowed disabled:border-[#2C3346] disabled:bg-[#1B1F2B] disabled:text-[#6B748B]"
                  >
                    {isSaving ? (
                      <Loader2 className="h-3.5 w-3.5 animate-spin" />
                    ) : (
                      <Save className="h-3.5 w-3.5" />
                    )}
                    Save to Manifest
                  </button>
                </div>
              </section>

              {/* Omni Worker Runner (Dry-Run + Live Run) + Terminal Output */}
              <section className="border-t border-[#232836] pt-5">
                <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h3 className="flex items-center gap-1.5 font-mono text-[11px] font-semibold uppercase tracking-wider text-[#B8C0D4]">
                      <Terminal className="h-3.5 w-3.5 text-[#D4A351]" />
                      Omni Worker Runner
                    </h3>
                    <p className="mt-0.5 font-mono text-[10px] text-[#6B748B]">
                      python pipeline/omni_worker.py --shot {shot.shot_id}
                      {runningMode === "live" ? " --live" : ""}
                    </p>
                  </div>

                  <div className="flex flex-wrap items-center gap-2">
                    <button
                      type="button"
                      onClick={handleDryRun}
                      disabled={isReadOnly || isRunning}
                      className="inline-flex items-center gap-2 rounded-lg border border-[#2F374C] bg-[#1B1F2B] px-3.5 py-2 text-xs font-semibold text-[#F3F4F8] transition hover:border-[#D4A351] hover:text-[#F3D496] disabled:cursor-not-allowed disabled:opacity-45"
                    >
                      {isDryRunning ? (
                        <Loader2 className="h-3.5 w-3.5 animate-spin text-[#D4A351]" />
                      ) : (
                        <Play className="h-3.5 w-3.5 text-[#D4A351]" />
                      )}
                      Run Dry-Run
                    </button>

                    <button
                      type="button"
                      onClick={handleLiveRun}
                      disabled={isReadOnly || isRunning}
                      title="Make a live Gemini Omni API call (uses credits)"
                      className="inline-flex items-center gap-2 rounded-lg border border-amber-500/75 bg-amber-500/20 px-3.5 py-2 text-xs font-semibold text-amber-200 shadow-[0_0_16px_rgba(245,158,11,0.12)] transition hover:border-amber-400 hover:bg-amber-500/30 hover:text-amber-50 disabled:cursor-not-allowed disabled:opacity-45"
                    >
                      {isLiveRunning ? (
                        <Loader2 className="h-3.5 w-3.5 animate-spin text-amber-300" />
                      ) : (
                        <Zap className="h-3.5 w-3.5 text-amber-300" />
                      )}
                      {isLiveRunning ? "Running Live..." : "Live Run"}
                    </button>
                  </div>
                </div>

                {dryRunError && (
                  <div className="mb-3 flex items-start gap-2 rounded-lg border border-rose-500/35 bg-rose-950/30 p-3 text-xs text-rose-200">
                    <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-400" />
                    <span className="whitespace-pre-wrap break-words font-mono text-[11px] leading-relaxed">
                      {dryRunError}
                    </span>
                  </div>
                )}

                <div className="overflow-hidden rounded-lg border border-[#232836] bg-[#090B0F]">
                  <div className="flex items-center justify-between border-b border-[#1D2230] bg-[#10131B] px-3 py-1.5">
                    <div className="flex items-center gap-2">
                      <span
                        className={`h-2 w-2 rounded-full ${
                          runningMode === "live"
                            ? "animate-pulse bg-amber-400"
                            : "bg-[#3A4258]"
                        }`}
                      />
                      <span className="font-mono text-[10px] text-[#7E879E]">
                        TERMINAL OUTPUT
                      </span>
                      {dryRunResult?.mode && (
                        <span
                          className={`rounded px-1.5 py-0.5 font-mono text-[10px] font-semibold uppercase ${
                            dryRunResult.mode === "live"
                              ? "bg-amber-500/20 text-amber-300"
                              : "bg-[#232836] text-[#B8C0D4]"
                          }`}
                        >
                          {dryRunResult.mode === "live" ? "LIVE" : "DRY-RUN"}
                        </span>
                      )}
                      {dryRunResult && (
                        <span
                          className={`rounded px-1.5 py-0.5 font-mono text-[10px] font-semibold ${
                            dryRunResult.returncode === 0
                              ? "bg-emerald-500/15 text-emerald-300"
                              : "bg-rose-500/15 text-rose-300"
                          }`}
                        >
                          EXIT {dryRunResult.returncode}
                        </span>
                      )}
                    </div>
                    {dryRunResult && (
                      <button
                        type="button"
                        onClick={handleCopyTerminal}
                        className="inline-flex items-center gap-1 rounded px-1.5 py-0.5 font-mono text-[10px] text-[#8B94AB] transition hover:bg-[#1B1F2B] hover:text-[#E6E8EE]"
                      >
                        {copiedTerm ? (
                          <Check className="h-3 w-3 text-emerald-400" />
                        ) : (
                          <Copy className="h-3 w-3" />
                        )}
                        {copiedTerm ? "Copied" : "Copy"}
                      </button>
                    )}
                  </div>

                  <div className="max-h-64 overflow-auto p-3 font-mono text-[11px] leading-relaxed">
                    {isRunning ? (
                      <div className="flex items-center gap-2 text-[#8B94AB]">
                        <Loader2
                          className={`h-3.5 w-3.5 animate-spin ${
                            isLiveRunning ? "text-amber-300" : "text-[#D4A351]"
                          }`}
                        />
                        {isLiveRunning
                          ? `Executing omni_worker.py --shot ${shot.shot_id} --live (calling Gemini Omni API)...`
                          : `Executing omni_worker.py --shot ${shot.shot_id}...`}
                      </div>
                    ) : dryRunResult ? (
                      <div className="space-y-2">
                        {dryRunResult.stdout && (
                          <pre className="whitespace-pre-wrap break-words text-[#CBD3E6]">
                            {dryRunResult.stdout}
                          </pre>
                        )}
                        {dryRunResult.stderr && (
                          <pre className="whitespace-pre-wrap break-words border-t border-[#1F2432] pt-2 text-rose-300">
                            {dryRunResult.stderr}
                          </pre>
                        )}
                        {!dryRunResult.stdout && !dryRunResult.stderr && (
                          <span className="text-[#5E677D]">
                            (Command finished with empty output)
                          </span>
                        )}
                      </div>
                    ) : (
                      <span className="text-[#565E74]">
                        Click “Run Dry-Run” to inspect cost estimate, hashes,
                        and frame checks safely, or click “Live Run” to
                        generate a new take via the Gemini Omni API.
                      </span>
                    )}
                  </div>
                </div>
              </section>
            </div>
          ) : (
            /* Inspect JSON Tab */
            <div className="space-y-3">
              <div className="flex items-center justify-between">
                <span className="font-mono text-[11px] text-[#8B94AB]">
                  Raw shot object from{" "}
                  <code className="text-[#D4A351]">pipeline/manifest.json</code>
                </span>
                <button
                  type="button"
                  onClick={handleCopyJson}
                  className="inline-flex items-center gap-1.5 rounded-md border border-[#232836] bg-[#151821] px-2.5 py-1 font-mono text-[11px] text-[#B8C0D4] transition hover:border-[#D4A351]/60 hover:text-[#F3F4F8]"
                >
                  {copiedJson ? (
                    <Check className="h-3.5 w-3.5 text-emerald-400" />
                  ) : (
                    <Copy className="h-3.5 w-3.5" />
                  )}
                  {copiedJson ? "Copied JSON" : "Copy JSON"}
                </button>
              </div>
              <SyntaxHighlightedJson data={shot} />
            </div>
          )}
        </div>
      </aside>
    </div>
  );
}
