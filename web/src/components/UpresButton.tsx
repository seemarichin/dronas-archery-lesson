import { useEffect, useRef, useState } from "react";
import { Check, Loader2, RotateCcw, Sparkles } from "lucide-react";
import { upresShot } from "../api";
import type { UpresResult } from "../types";

type UpresState = "idle" | "loading" | "ready" | "error";

interface UpresButtonProps {
  shotId: string;
  take?: string;
  isUpscaled?: boolean;
  upscaledPath?: string | null;
  compact?: boolean;
  onSuccess?: (result: UpresResult) => void;
  onError?: (message: string) => void;
}

export function UpresButton({
  shotId,
  take,
  isUpscaled = false,
  upscaledPath = null,
  compact = true,
  onSuccess,
  onError,
}: UpresButtonProps) {
  const [state, setState] = useState<UpresState>(isUpscaled ? "ready" : "idle");
  const [outputPath, setOutputPath] = useState<string>(upscaledPath ?? "");
  const inFlightRef = useRef(false);

  useEffect(() => {
    if (isUpscaled) {
      setState("ready");
      if (upscaledPath) {
        setOutputPath(upscaledPath);
      }
    } else if (!inFlightRef.current) {
      setState((prev) => (prev === "ready" ? "idle" : prev));
    }
  }, [isUpscaled, upscaledPath, shotId, take]);

  async function handleClick() {
    if (inFlightRef.current || state === "loading" || state === "ready") {
      return;
    }
    inFlightRef.current = true;
    setState("loading");
    try {
      const result = await upresShot(shotId, take ? { take } : undefined);
      if (result.status === "completed" || result.status === "skipped") {
        setOutputPath(result.path || "");
        setState("ready");
        onSuccess?.(result);
      } else {
        throw new Error(`Unexpected upres status: ${String(result.status)}`);
      }
    } catch (err) {
      const msg =
        err instanceof Error ? err.message : `Upres failed for ${shotId}`;
      console.error(
        `[UpresButton] Failed upscaling ${shotId}${take ? ` (${take})` : ""}:`,
        err
      );
      setState("error");
      onError?.(msg);
    } finally {
      inFlightRef.current = false;
    }
  }

  const isDisabled = state === "loading" || state === "ready";
  const label =
    state === "loading"
      ? "Upresing…"
      : state === "ready"
        ? "1080p Ready"
        : state === "error"
          ? "Retry Upres"
          : "Upres to 1080p";

  const sizeClass = compact
    ? "px-1.5 py-0.5 text-[9px]"
    : "px-2 py-0.5 text-[10px]";

  const colorClass =
    state === "ready"
      ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-300"
      : state === "loading"
        ? "border-sky-500/45 bg-sky-500/15 text-sky-200"
        : state === "error"
          ? "border-rose-500/60 bg-rose-500/15 text-rose-200 hover:border-rose-400 hover:bg-rose-500/25"
          : "border-sky-500/50 bg-sky-500/10 text-sky-200 hover:border-sky-400 hover:bg-sky-500/20 hover:text-sky-100";

  return (
    <button
      type="button"
      onClick={(e) => {
        e.stopPropagation();
        void handleClick();
      }}
      disabled={isDisabled}
      data-output-path={state === "ready" ? outputPath : undefined}
      title={
        state === "ready"
          ? outputPath
            ? `1080p ready: ${outputPath}`
            : "1080p Ready"
          : state === "error"
            ? "Upres failed — click to retry"
            : "Upscale to 1920x1080 via ComfyUI UltraSharp"
      }
      className={`inline-flex shrink-0 items-center gap-1 rounded border font-mono font-semibold transition disabled:cursor-not-allowed ${sizeClass} ${colorClass}`}
    >
      {state === "loading" ? (
        <Loader2 className="h-2.5 w-2.5 animate-spin" />
      ) : state === "ready" ? (
        <Check className="h-2.5 w-2.5" />
      ) : state === "error" ? (
        <RotateCcw className="h-2.5 w-2.5" />
      ) : (
        <Sparkles className="h-2.5 w-2.5" />
      )}
      {label}
    </button>
  );
}
