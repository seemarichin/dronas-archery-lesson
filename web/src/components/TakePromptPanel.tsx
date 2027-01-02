import { useEffect, useMemo, useState } from "react";
import {
  AlertTriangle,
  Check,
  Copy,
  CornerDownLeft,
  ExternalLink,
  GitCompare,
  ImageOff,
  Lock,
  Scissors,
} from "lucide-react";
import { resolveMediaUrl } from "../api";
import type { AppMode, ShotTakeInfo, TakeFrameSnapshot } from "../types";

interface TakePromptPanelProps {
  take: ShotTakeInfo;
  currentPrompt?: string | null;
  globalPromptSuffix?: string;
  mode: AppMode;
  onUsePrompt?: (prompt: string) => void;
}

type DiffPart = { text: string; kind: "same" | "removed" | "added" };

/** Word-level diff from the take's prompt to the current manifest prompt (LCS). */
export function diffWords(fromText: string, toText: string): DiffPart[] {
  const a = fromText.split(/\s+/).filter(Boolean);
  const b = toText.split(/\s+/).filter(Boolean);
  const n = a.length;
  const m = b.length;
  const dp: Uint16Array[] = Array.from({ length: n + 1 }, () => new Uint16Array(m + 1));
  for (let i = n - 1; i >= 0; i--) {
    for (let j = m - 1; j >= 0; j--) {
      dp[i][j] = a[i] === b[j] ? dp[i + 1][j + 1] + 1 : Math.max(dp[i + 1][j], dp[i][j + 1]);
    }
  }
  const parts: DiffPart[] = [];
  const push = (text: string, kind: DiffPart["kind"]) => {
    const last = parts[parts.length - 1];
    if (last && last.kind === kind) last.text += ` ${text}`;
    else parts.push({ text, kind });
  };
  let i = 0;
  let j = 0;
  while (i < n && j < m) {
    if (a[i] === b[j]) {
      push(a[i], "same");
      i++;
      j++;
    } else if (dp[i + 1][j] >= dp[i][j + 1]) {
      push(a[i++], "removed");
    } else {
      push(b[j++], "added");
    }
  }
  while (i < n) push(a[i++], "removed");
  while (j < m) push(b[j++], "added");
  return parts;
}

/** Remove the global suffix the pipeline appends, so copying back into the manifest doesn't duplicate it. */
function stripGlobalSuffix(prompt: string, suffix: string): string {
  const s = suffix.trim();
  const p = prompt.trim();
  if (s && p.toLowerCase().endsWith(s.toLowerCase())) {
    return p.slice(0, p.length - s.length).trim();
  }
  return p;
}

function formatDate(value?: string | null): string | null {
  if (!value) return null;
  const d = new Date(value);
  return Number.isNaN(d.getTime()) ? value : d.toLocaleString();
}

function FrameThumb({
  label,
  frame,
  mode,
}: {
  label: string;
  frame?: TakeFrameSnapshot | null;
  mode: AppMode;
}) {
  const url = frame?.path ? resolveMediaUrl(frame.path, mode) : null;
  const [failed, setFailed] = useState(false);
  useEffect(() => setFailed(false), [url]);

  return (
    <div className="flex min-w-0 flex-col gap-1">
      <span className="font-mono text-[9px] font-semibold uppercase tracking-wider text-[#7E879E]">
        {label}
      </span>
      <div className="relative aspect-video w-full overflow-hidden rounded border border-[#232836] bg-[#0A0C10]">
        {url && frame?.exists && !failed ? (
          <img
            src={url}
            alt={`${label} used for this take`}
            onError={() => setFailed(true)}
            className="h-full w-full object-cover"
          />
        ) : (
          <div className="flex h-full w-full flex-col items-center justify-center gap-0.5 text-center">
            <ImageOff className="h-3.5 w-3.5 text-[#4B5368]" />
            <span className="font-mono text-[9px] text-[#5E677D]">
              {frame?.path ? "File missing" : "None"}
            </span>
          </div>
        )}
      </div>
      {frame?.path && (
        <span title={frame.path} className="truncate font-mono text-[9px] text-[#6B748B]">
          {frame.path.split("/").pop()}
        </span>
      )}
      {frame?.changed_since_render && (
        <span className="flex items-start gap-1 font-mono text-[9px] leading-snug text-amber-300">
          <AlertTriangle className="mt-px h-2.5 w-2.5 shrink-0" />
          File changed since this take; image shown is the current one.
        </span>
      )}
    </div>
  );
}

export function TakePromptPanel({
  take,
  currentPrompt,
  globalPromptSuffix = "",
  mode,
  onUsePrompt,
}: TakePromptPanelProps) {
  const [showDiff, setShowDiff] = useState(false);
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    setShowDiff(false);
    setCopied(false);
  }, [take.take]);

  const prompt = (take.prompt ?? "").trim();
  const kind = take.kind ?? "omni";
  const hasPrompt = prompt.length > 0;
  const differs = take.prompt_matches_current === false;
  const canDiff = hasPrompt && differs && Boolean(currentPrompt?.trim());

  const diffParts = useMemo(
    () => (showDiff && canDiff ? diffWords(prompt, currentPrompt ?? "") : []),
    [showDiff, canDiff, prompt, currentPrompt]
  );

  const meta = [
    take.model,
    take.duration_sec != null ? `${take.duration_sec}s` : null,
    take.resolution,
    take.estimated_cost_usd != null ? `$${Number(take.estimated_cost_usd).toFixed(2)}` : null,
    formatDate(take.generated_at ?? take.created_at),
  ].filter(Boolean);

  function handleCopy() {
    if (!hasPrompt) return;
    void navigator.clipboard.writeText(prompt);
    setCopied(true);
    window.setTimeout(() => setCopied(false), 1600);
  }

  return (
    <div className="space-y-2.5 rounded-md border border-[#232836] bg-[#0E1015] p-3">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-1.5">
          <Lock className="h-3 w-3 text-[#7E879E]" />
          <span className="font-mono text-[10px] font-semibold uppercase tracking-wider text-[#B8C0D4]">
            Prompt used for {take.take}
          </span>
          {kind === "edit" && (
            <span className="inline-flex items-center gap-1 rounded border border-sky-500/40 bg-sky-500/10 px-1.5 py-0.5 font-mono text-[9px] font-semibold uppercase text-sky-300">
              <Scissors className="h-2.5 w-2.5" />
              Video edit{take.parent_take ? ` of ${take.parent_take}` : ""}
            </span>
          )}
          {kind === "external" && (
            <span className="inline-flex items-center gap-1 rounded border border-violet-500/40 bg-violet-500/10 px-1.5 py-0.5 font-mono text-[9px] font-semibold uppercase text-violet-300">
              <ExternalLink className="h-2.5 w-2.5" />
              External{take.model ? ` · ${take.model}` : ""}
            </span>
          )}
          {hasPrompt && take.prompt_matches_current === true && (
            <span className="rounded border border-emerald-500/35 bg-emerald-500/10 px-1.5 py-0.5 font-mono text-[9px] font-semibold uppercase text-emerald-300">
              Same as current manifest
            </span>
          )}
          {hasPrompt && differs && (
            <span className="rounded border border-amber-500/35 bg-amber-500/10 px-1.5 py-0.5 font-mono text-[9px] font-semibold uppercase text-amber-300">
              Differs from current manifest
            </span>
          )}
        </div>
        <div className="flex items-center gap-1.5">
          {canDiff && (
            <button
              type="button"
              onClick={() => setShowDiff((v) => !v)}
              aria-pressed={showDiff}
              className={`inline-flex items-center gap-1 rounded border px-2 py-0.5 font-mono text-[10px] transition ${
                showDiff
                  ? "border-[#D4A351] bg-[#D4A351]/15 text-[#F3D496]"
                  : "border-[#232836] text-[#9BA3B8] hover:border-[#D4A351]/50 hover:text-[#F3F4F8]"
              }`}
            >
              <GitCompare className="h-3 w-3" />
              {showDiff ? "Hide changes" : "Show changes"}
            </button>
          )}
          <button
            type="button"
            onClick={handleCopy}
            disabled={!hasPrompt}
            className="inline-flex items-center gap-1 rounded border border-[#232836] px-2 py-0.5 font-mono text-[10px] text-[#9BA3B8] transition hover:border-[#D4A351]/50 hover:text-[#F3F4F8] disabled:opacity-40"
          >
            {copied ? <Check className="h-3 w-3 text-emerald-400" /> : <Copy className="h-3 w-3" />}
            {copied ? "Copied" : "Copy"}
          </button>
        </div>
      </div>

      {/* Edit instruction / external note */}
      {kind === "edit" && take.edit_prompt && (
        <div className="rounded border border-sky-500/25 bg-sky-950/20 px-2.5 py-2">
          <div className="mb-1 font-mono text-[9px] font-semibold uppercase tracking-wider text-sky-300/90">
            Edit instruction
          </div>
          <p className="select-text font-mono text-[11px] leading-relaxed text-[#D6DCEA]">
            {take.edit_prompt}
          </p>
          <p className="mt-1.5 font-mono text-[9px] text-[#7E879E]">
            The prompt below is the original generation prompt
            {take.parent_take ? ` from ${take.parent_take}` : ""}.
          </p>
        </div>
      )}
      {kind === "external" && (
        <div className="rounded border border-violet-500/25 bg-violet-950/20 px-2.5 py-2 font-mono text-[10px] leading-relaxed text-violet-200/90">
          {take.external_prompt ? (
            <>
              <div className="mb-1 text-[9px] font-semibold uppercase tracking-wider text-violet-300/90">
                Prompt used in {take.model || "external tool"}
              </div>
              <p className="select-text text-[11px] text-[#D6DCEA]">{take.external_prompt}</p>
            </>
          ) : (
            <>
              Rendered outside the pipeline{take.model ? ` in ${take.model}` : ""}. The prompt below is
              the manifest text recorded at import, which may not match what was typed into the external tool.
            </>
          )}
        </div>
      )}

      {/* Prompt text (read-only) */}
      {hasPrompt ? (
        <div className="max-h-56 overflow-y-auto rounded border border-[#1C2130] bg-[#0A0C10] px-2.5 py-2">
          {showDiff && canDiff ? (
            <p className="select-text whitespace-pre-wrap font-mono text-[11px] leading-relaxed text-[#C4CADB]">
              {diffParts.map((part, idx) => (
                <span
                  key={idx}
                  className={
                    part.kind === "removed"
                      ? "rounded-sm bg-rose-500/15 text-rose-300 line-through decoration-rose-400/70"
                      : part.kind === "added"
                        ? "rounded-sm bg-emerald-500/15 text-emerald-300"
                        : undefined
                  }
                >
                  {part.text}{" "}
                </span>
              ))}
            </p>
          ) : (
            <p className="select-text whitespace-pre-wrap font-mono text-[11px] leading-relaxed text-[#C4CADB]">
              {prompt}
            </p>
          )}
        </div>
      ) : (
        <div className="rounded border border-dashed border-[#232836] px-2.5 py-2 font-mono text-[10px] text-[#6B748B]">
          Prompt not recorded for this take.
        </div>
      )}
      {showDiff && canDiff && (
        <div className="flex flex-wrap gap-3 font-mono text-[9px] text-[#7E879E]">
          <span>
            <span className="rounded-sm bg-rose-500/15 px-1 text-rose-300 line-through">red</span> only in{" "}
            {take.take}
          </span>
          <span>
            <span className="rounded-sm bg-emerald-500/15 px-1 text-emerald-300">green</span> only in current
            manifest
          </span>
        </div>
      )}

      {/* Keyframes used */}
      {(take.first_frame || take.last_frame) && (
        <div className="grid grid-cols-2 gap-2.5">
          <FrameThumb label="Start frame" frame={take.first_frame} mode={mode} />
          <FrameThumb label="End frame" frame={take.last_frame} mode={mode} />
        </div>
      )}

      {/* Footer */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[#1C2130] pt-2">
        <span className="font-mono text-[9px] text-[#6B748B]">{meta.join(" · ") || "—"}</span>
        {onUsePrompt && hasPrompt && differs && (
          <button
            type="button"
            onClick={() => onUsePrompt(stripGlobalSuffix(prompt, globalPromptSuffix))}
            title="Copies this prompt into the editable manifest prompt field. Nothing is saved until you click Save."
            className="inline-flex items-center gap-1 rounded border border-[#D4A351]/50 bg-[#D4A351]/10 px-2 py-0.5 font-mono text-[10px] font-semibold text-[#F3D496] transition hover:border-[#D4A351] hover:bg-[#D4A351]/20"
          >
            <CornerDownLeft className="h-3 w-3" />
            Use this prompt
          </button>
        )}
      </div>
    </div>
  );
}
