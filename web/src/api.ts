import type {
  AppMode,
  AssembleMode,
  AssembleResult,
  AudioSource,
  CleanFrameResult,
  DryRunResult,
  EpisodesResponse,
  KeyframeSlot,
  ManifestLoadResult,
  RawManifest,
  ResolvedVoiceDirectionInfo,
  SaveKeyframeResult,
  SelectFrameVersionResult,
  Shot,
  ShotFilter,
  ShotFramesResponse,
  ShotTakeInfo,
  ShotTakesResponse,
  ShotUpdatePayload,
  UpresResult,
} from "./types";

export const API_BASE = (
  import.meta.env.VITE_API_BASE || "http://localhost:8000"
).replace(/\/+$/, "");

function normalizeManifest(raw: RawManifest): {
  shots: Shot[];
  projectName: string;
  globalPromptSuffix: string;
  voices: Record<string, string>;
} {
  if (Array.isArray(raw)) {
    return {
      shots: raw,
      projectName: "Chronicles of Hastinapur",
      globalPromptSuffix: "",
      voices: {},
    };
  }
  if (raw && typeof raw === "object" && Array.isArray(raw.shots)) {
    const voices: Record<string, string> = {};
    if (raw.voices && typeof raw.voices === "object" && !Array.isArray(raw.voices)) {
      for (const [k, v] of Object.entries(raw.voices)) {
        if (typeof k === "string" && typeof v === "string" && k.trim() && v.trim()) {
          voices[k.trim()] = v.trim();
        }
      }
    }
    return {
      shots: raw.shots,
      projectName:
        typeof raw.project === "string" && raw.project.trim()
          ? raw.project
          : "Chronicles of Hastinapur",
      globalPromptSuffix:
        typeof raw.global_prompt_suffix === "string"
          ? raw.global_prompt_suffix
          : "",
      voices,
    };
  }
  throw new Error(
    "Invalid manifest.json format: expected an array or an object with a 'shots' array."
  );
}

const NON_VOCAL_PREFIXES = [
  "sfx",
  "ambient",
  "no dialogue",
  "music only",
  "score only",
  "instrumental",
];

const ARTICLE_PREFIXES = ["a ", "an ", "the ", "two ", "three ", "four ", "five "];

function escapeRegExp(text: string): string {
  return text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

function isNonVocalDirection(vdCore: string): boolean {
  const lowered = vdCore.trim().toLowerCase();
  return NON_VOCAL_PREFIXES.some((prefix) => lowered.startsWith(prefix));
}

function formatInVoicePhrase(vdCore: string): string {
  let cleaned = vdCore.trim();
  if (!cleaned) return "";

  const firstWord = cleaned.split(/[\s,;:]+/, 1)[0] ?? "";
  if (firstWord && firstWord !== firstWord.toUpperCase() && cleaned.length > 1) {
    cleaned = cleaned[0].toLowerCase() + cleaned.slice(1);
  } else if (cleaned.length === 1) {
    cleaned = cleaned.toLowerCase();
  }

  const lowered = cleaned.toLowerCase();
  if (ARTICLE_PREFIXES.some((prefix) => lowered.startsWith(prefix))) {
    return cleaned;
  }

  if (
    "aeiou".includes(lowered[0]) &&
    !["uni", "use", "eu", "one"].some((exc) => lowered.startsWith(exc))
  ) {
    return `an ${cleaned}`;
  }
  return `a ${cleaned}`;
}

function lookupPredefinedVoice(
  speaker: string,
  voices: Record<string, string>
): { key: string | null; value: string } {
  const spk = speaker.trim();
  if (!spk || spk.toLowerCase() === "none") {
    return { key: null, value: "" };
  }

  const entries = Object.entries(voices);
  const direct = entries.find(
    ([k]) => k.trim().toLowerCase() === spk.toLowerCase()
  );
  if (direct) {
    return { key: direct[0], value: direct[1].trim() };
  }

  const baseSpeaker = spk.split("(", 1)[0].trim().toLowerCase();
  const baseMatch = entries.find(
    ([k]) => k.trim().toLowerCase() === baseSpeaker
  );
  if (baseMatch) {
    return { key: baseMatch[0], value: baseMatch[1].trim() };
  }

  return { key: null, value: "" };
}

function applyVoiceDirectionToPrompt(
  basePrompt: string,
  speaker: string,
  voiceDirection: string,
  dialogue: string
): string {
  const base = basePrompt.trim();
  const vd = voiceDirection.trim();
  if (!vd) return base;

  const vdCore = vd.replace(/[.!?]+$/, "").trim();
  if (!vdCore) return base;

  const baseLower = base.toLowerCase();
  if (baseLower.includes(vd.toLowerCase()) || baseLower.includes(vdCore.toLowerCase())) {
    return base;
  }

  const spk = speaker.trim().toLowerCase() === "none" ? "" : speaker.trim();

  if (!isNonVocalDirection(vdCore) && base) {
    const inVoice = formatInVoicePhrase(vdCore);

    if (spk) {
      const speakerCueRe = new RegExp(
        `(\\band\\s+)?${escapeRegExp(spk)}\\s+(saying|says)\\s*:`,
        "i"
      );
      const match = speakerCueRe.exec(base);
      if (match) {
        const andPrefix = match[1] ?? "";
        const verb = match[2];
        const replacement = `${andPrefix}${spk} speaking aloud in ${inVoice}, ${verb}:`;
        return base.slice(0, match.index) + replacement + base.slice(match.index + match[0].length);
      }
    }

    const bareCueRe = /,\s*(saying|says)\s*:/i;
    const bareMatch = bareCueRe.exec(base);
    if (bareMatch) {
      const verb = bareMatch[1];
      const replacement = spk
        ? `, and ${spk} speaking aloud in ${inVoice}, ${verb}:`
        : `, in ${inVoice}, ${verb}:`;
      return (
        base.slice(0, bareMatch.index) +
        replacement +
        base.slice(bareMatch.index + bareMatch[0].length)
      );
    }

    const dlg = dialogue.trim();
    if (dlg && !baseLower.includes(dlg.toLowerCase())) {
      const clause = spk
        ? `Dialogue & Voice: ${spk} speaks aloud in ${inVoice}: '${dlg}'`
        : `Dialogue & Voice: Spoken in ${inVoice}: '${dlg}'`;
      return `${base} ${clause}`;
    }
  }

  const terminal = /[.!?]$/.test(vd) ? "" : ".";
  const voiceClause = spk ? `${spk} voice: ${vd}${terminal}` : `Voice: ${vd}${terminal}`;
  return base ? `${base} ${voiceClause}` : voiceClause;
}

function stripTrailingStyleAndSuffix(text: string, globalPromptSuffix: string): string {
  let out = text.trim();
  const suffix = globalPromptSuffix.trim();
  if (suffix) {
    const idx = out.toLowerCase().indexOf(suffix.toLowerCase());
    if (idx >= 0) {
      out = out.slice(0, idx).trim();
    }
  }
  out = out
    .replace(/\s*Pixar-style 3D animated[\s\S]*$/i, "")
    .replace(/\s*Warm Pixar-style 3D animated[\s\S]*$/i, "")
    .trim();
  return out;
}

function extractCompletePromptVoiceText(
  assembledPrompt: string,
  effectiveVoice: string,
  speaker: string,
  globalPromptSuffix: string
): string {
  const prompt = assembledPrompt.trim();
  if (!prompt) return effectiveVoice;

  const soundscapeMatch = /(?:Subtle\s+)?Soundscape\s*(?:underneath)?\s*:/i.exec(prompt);
  if (soundscapeMatch) {
    const tail = prompt.slice(soundscapeMatch.index);
    const cleaned = stripTrailingStyleAndSuffix(tail, globalPromptSuffix);
    if (cleaned) return cleaned;
  }

  const dialogueVoiceMatch = /Dialogue\s*&\s*Voice\s*:/i.exec(prompt);
  if (dialogueVoiceMatch) {
    const tail = prompt.slice(dialogueVoiceMatch.index);
    const cleaned = stripTrailingStyleAndSuffix(tail, globalPromptSuffix);
    if (cleaned) return cleaned;
  }

  const spk = speaker.trim().toLowerCase() === "none" ? "" : speaker.trim();
  const parts: string[] = [];

  // Capture inline speaking sentence(s) from prose prompts (e.g. sh005, sh012, sh015)
  const sentences = prompt.split(/(?<=[.!?]["']?)\s+/);
  for (const sentence of sentences) {
    if (
      /\b(speaks?|speaking|voice|says?|saying|whispers?|whispering|chimes?\s+in)\b/i.test(sentence) &&
      (!globalPromptSuffix ||
        sentence.trim().toLowerCase() !== globalPromptSuffix.trim().toLowerCase())
    ) {
      const cleaned = stripTrailingStyleAndSuffix(sentence, globalPromptSuffix);
      if (cleaned) parts.push(cleaned);
    }
  }

  if (parts.length > 0) {
    const joined = parts.join(" ");
    if (
      effectiveVoice &&
      !joined.toLowerCase().includes(effectiveVoice.replace(/[.!?]+$/, "").trim().toLowerCase())
    ) {
      const terminal = /[.!?]$/.test(effectiveVoice) ? "" : ".";
      const prefix = spk ? `${spk} voice: ` : "Voice: ";
      return `${joined} ${prefix}${effectiveVoice}${terminal}`;
    }
    return joined;
  }

  return effectiveVoice;
}

export function resolveShotVoiceInfo(
  shot: Shot,
  promptText: string,
  voices: Record<string, string> = {},
  globalPromptSuffix = ""
): ResolvedVoiceDirectionInfo {
  const speaker = (shot.speaker || "").trim();
  const dialogue = (shot.dialogue || "").trim();
  const explicitOverride = (shot.audio?.voice_direction ?? "").trim();
  const predefined = lookupPredefinedVoice(speaker, voices);
  const effectiveVoice = explicitOverride || predefined.value;
  const isPredefinedLocked = Boolean(predefined.value) && !explicitOverride;

  const assembledPrompt = applyVoiceDirectionToPrompt(
    promptText,
    speaker,
    effectiveVoice,
    dialogue
  );
  const completePromptVoiceText = extractCompletePromptVoiceText(
    assembledPrompt,
    effectiveVoice,
    speaker,
    globalPromptSuffix
  );

  return {
    predefinedKey: predefined.key,
    predefinedVoice: predefined.value,
    effectiveVoice,
    isPredefinedLocked,
    completePromptVoiceText,
    assembledPrompt,
  };
}

async function fetchWithTimeout(
  url: string,
  init: RequestInit = {},
  timeoutMs = 2500
): Promise<Response> {
  const controller = new AbortController();
  const timer = window.setTimeout(() => controller.abort(), timeoutMs);
  try {
    return await fetch(url, { ...init, signal: controller.signal });
  } finally {
    window.clearTimeout(timer);
  }
}

export async function fetchManifest(): Promise<ManifestLoadResult> {
  // 1. Try Live FastAPI backend first
  try {
    const res = await fetchWithTimeout(`${API_BASE}/api/manifest`, {
      headers: { Accept: "application/json" },
    });
    if (res.ok) {
      const raw = (await res.json()) as RawManifest;
      const normalized = normalizeManifest(raw);
      return {
        raw,
        ...normalized,
        mode: "live",
      };
    }
    throw new Error(`API returned HTTP ${res.status}`);
  } catch (apiErr) {
    // 2. Automatically fall back to static public/manifest.json (read-only portfolio mode)
    const fallbackReason =
      apiErr instanceof Error ? apiErr.message : "FastAPI backend unreachable";
    const staticRes = await fetch("/manifest.json", {
      headers: { Accept: "application/json" },
    });
    if (!staticRes.ok) {
      throw new Error(
        `Backend unreachable (${fallbackReason}) and static /manifest.json returned HTTP ${staticRes.status}.`
      );
    }
    const raw = (await staticRes.json()) as RawManifest;
    const normalized = normalizeManifest(raw);
    return {
      raw,
      ...normalized,
      mode: "static",
      fallbackReason,
    };
  }
}

export async function updateShot(
  shotId: string,
  payload: ShotUpdatePayload
): Promise<Shot> {
  const res = await fetch(
    `${API_BASE}/api/shots/${encodeURIComponent(shotId)}`,
    {
      method: "PUT",
      headers: {
        "Content-Type": "application/json",
        Accept: "application/json",
      },
      body: JSON.stringify(payload),
    }
  );
  if (!res.ok) {
    const text = await res.text().catch(() => "");
    throw new Error(
      `Failed saving ${shotId} (HTTP ${res.status})${text ? `: ${text}` : ""}`
    );
  }
  return (await res.json()) as Shot;
}

async function formatApiError(prefix: string, res: Response): Promise<string> {
  const text = await res.text().catch(() => "");
  if (text) {
    try {
      const parsed = JSON.parse(text) as {
        detail?:
          | string
          | {
              message?: string;
              errors?: string[];
              warnings?: string[];
            };
      };
      const detail = parsed?.detail;
      if (detail && typeof detail === "object") {
        const lines: string[] = [
          `${prefix} (HTTP ${res.status}): ${detail.message || "Validation failed"}`,
        ];
        if (Array.isArray(detail.errors) && detail.errors.length > 0) {
          lines.push("Errors:");
          for (const err of detail.errors) {
            lines.push(`• ${err}`);
          }
        }
        if (Array.isArray(detail.warnings) && detail.warnings.length > 0) {
          lines.push("Warnings:");
          for (const warn of detail.warnings) {
            lines.push(`• ${warn}`);
          }
        }
        return lines.join("\n");
      }
      if (typeof detail === "string" && detail.trim()) {
        return `${prefix} (HTTP ${res.status}): ${detail}`;
      }
    } catch {
      // Fallback to raw text below
    }
  }
  return `${prefix} (HTTP ${res.status})${text ? `: ${text}` : ""}`;
}

export async function runShotDryRun(shotId: string): Promise<DryRunResult> {
  const res = await fetch(
    `${API_BASE}/api/shots/${encodeURIComponent(shotId)}/dry-run`,
    {
      method: "POST",
      headers: { Accept: "application/json" },
    }
  );
  if (!res.ok) {
    throw new Error(await formatApiError("Dry-run request failed", res));
  }
  return (await res.json()) as DryRunResult;
}

export async function runShotLive(shotId: string): Promise<DryRunResult> {
  const res = await fetch(
    `${API_BASE}/api/shots/${encodeURIComponent(shotId)}/dry-run`,
    {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Accept: "application/json",
      },
      body: JSON.stringify({ dry_run: false }),
    }
  );
  if (!res.ok) {
    throw new Error(await formatApiError("Live run request failed", res));
  }
  return (await res.json()) as DryRunResult;
}

export async function fetchShotTakes(
  shotId: string
): Promise<ShotTakesResponse> {
  const res = await fetch(
    `${API_BASE}/api/shots/${encodeURIComponent(shotId)}/takes`,
    {
      headers: { Accept: "application/json" },
    }
  );
  if (!res.ok) {
    throw new Error(
      await formatApiError(`Failed loading takes for ${shotId}`, res)
    );
  }
  return (await res.json()) as ShotTakesResponse;
}

export async function approveShotTake(
  shotId: string,
  take: string
): Promise<ShotTakeInfo> {
  const res = await fetch(
    `${API_BASE}/api/shots/${encodeURIComponent(shotId)}/takes/${encodeURIComponent(take)}/approve`,
    {
      method: "POST",
      headers: { Accept: "application/json" },
    }
  );
  if (!res.ok) {
    throw new Error(
      await formatApiError(`Failed approving ${take} for ${shotId}`, res)
    );
  }
  return (await res.json()) as ShotTakeInfo;
}

export async function assembleMovie(
  mode: AssembleMode,
  resolution: string
): Promise<AssembleResult> {
  const res = await fetch(`${API_BASE}/api/assemble`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Accept: "application/json",
    },
    body: JSON.stringify({ mode, resolution }),
  });
  if (!res.ok) {
    throw new Error(await formatApiError("Movie assembly failed", res));
  }
  return (await res.json()) as AssembleResult;
}

export async function upresShot(
  shotId: string,
  options?: { take?: string; force?: boolean }
): Promise<UpresResult> {
  const body: Record<string, unknown> = {};
  if (options?.take) body.take = options.take;
  if (options?.force !== undefined) body.force = options.force;

  const res = await fetch(
    `${API_BASE}/api/shots/${encodeURIComponent(shotId)}/upres`,
    {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Accept: "application/json",
      },
      body: JSON.stringify(body),
    }
  );
  if (!res.ok) {
    throw new Error(
      await formatApiError(
        `Upres failed for ${shotId}${options?.take ? ` (${options.take})` : ""}`,
        res
      )
    );
  }
  return (await res.json()) as UpresResult;
}

export async function cleanShotFrame(
  shotId: string,
  payload: {
    take_path: string;
    timestamp_sec: number;
    prompt?: string;
  }
): Promise<CleanFrameResult> {
  const res = await fetch(
    `${API_BASE}/api/shots/${encodeURIComponent(shotId)}/clean-frame`,
    {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Accept: "application/json",
      },
      body: JSON.stringify(payload),
    }
  );
  if (!res.ok) {
    throw new Error(
      await formatApiError(`Clean & Upres Frame failed for ${shotId}`, res)
    );
  }
  return (await res.json()) as CleanFrameResult;
}

export async function saveShotKeyframe(
  shotId: string,
  payload: {
    temp_path: string;
    slot: KeyframeSlot;
    update_manifest?: boolean;
  }
): Promise<SaveKeyframeResult> {
  const res = await fetch(
    `${API_BASE}/api/shots/${encodeURIComponent(shotId)}/save-keyframe`,
    {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Accept: "application/json",
      },
      body: JSON.stringify(payload),
    }
  );
  if (!res.ok) {
    throw new Error(
      await formatApiError(`Failed saving ${payload.slot} for ${shotId}`, res)
    );
  }
  return (await res.json()) as SaveKeyframeResult;
}

export async function fetchShotFrames(shotId: string): Promise<ShotFramesResponse> {
  const res = await fetch(
    `${API_BASE}/api/shots/${encodeURIComponent(shotId)}/frames`,
    { headers: { Accept: "application/json" } }
  );
  if (!res.ok) {
    throw new Error(await formatApiError(`Failed loading frame history for ${shotId}`, res));
  }
  return (await res.json()) as ShotFramesResponse;
}

export async function fetchEpisodes(): Promise<EpisodesResponse> {
  const res = await fetchWithTimeout(`${API_BASE}/api/episodes`, {
    headers: { Accept: "application/json" },
  });
  if (!res.ok) {
    throw new Error(await formatApiError("Failed loading episodes", res));
  }
  return (await res.json()) as EpisodesResponse;
}

export async function setActiveEpisode(episode: string): Promise<EpisodesResponse> {
  const res = await fetch(`${API_BASE}/api/episodes/active`, {
    method: "POST",
    headers: { "Content-Type": "application/json", Accept: "application/json" },
    body: JSON.stringify({ episode }),
  });
  if (!res.ok) {
    throw new Error(await formatApiError(`Failed switching to episode ${episode}`, res));
  }
  return (await res.json()) as EpisodesResponse;
}

export async function selectShotFrameVersion(
  shotId: string,
  slot: KeyframeSlot,
  version: string
): Promise<SelectFrameVersionResult> {
  const res = await fetch(
    `${API_BASE}/api/shots/${encodeURIComponent(shotId)}/frames/${slot}/select`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify({ version }),
    }
  );
  if (!res.ok) {
    throw new Error(await formatApiError(`Failed switching ${slot} to ${version} for ${shotId}`, res));
  }
  return (await res.json()) as SelectFrameVersionResult;
}

export function appendCacheBuster(
  url: string | null,
  token: number
): string | null {
  if (!url || !token) return url;
  const sep = url.includes("?") ? "&" : "?";
  return `${url}${sep}v=${token}`;
}

/**
 * Map a repo-relative media path (e.g. `refs/shots/sh010_start.jpeg` or
 * `outputs/sh010/video/sh010_omni.mp4`) to the FastAPI StaticFiles mount
 * `/media/refs/...` or `/media/outputs/...`.
 */
export function resolveMediaUrl(
  assetPath: string | null | undefined,
  mode: AppMode
): string | null {
  if (!assetPath) return null;
  const trimmed = assetPath.trim();
  if (!trimmed) return null;
  if (/^https?:\/\//i.test(trimmed)) return trimmed;

  const normalized = trimmed.replace(/\\/g, "/").replace(/^\/+/, "");
  const base = mode === "live" ? API_BASE : "";

  if (normalized.startsWith("media/")) {
    return `${base}/${normalized}`;
  }
  if (normalized.startsWith("refs/")) {
    return `${base}/media/${normalized}`;
  }
  if (normalized.startsWith("outputs/")) {
    return `${base}/media/${normalized}`;
  }
  return `${base}/media/refs/${normalized}`;
}

export function getAudioSource(shot: Shot): AudioSource {
  const explicit = shot.audio?.source?.toLowerCase().trim();
  if (explicit === "omni_native") return "omni_native";
  if (explicit === "f5_tts") return "f5_tts";

  // Infer cleanly for F5-TTS shots that omit explicit audio.source
  if (
    shot.seed !== undefined ||
    shot.cfg_strength !== undefined ||
    shot.nfe_step !== undefined
  ) {
    return "f5_tts";
  }
  return "omni_native";
}

export function getShotDisplayTitle(shot: Shot): string {
  if (shot.title && shot.title.trim()) return shot.title.trim();
  const who = (shot.character || shot.speaker || "").trim();
  if (who) return `${who} — ${shot.shot_id.toUpperCase()}`;
  return `Shot ${shot.shot_id.toUpperCase()}`;
}

export function getShotTimecode(shot: Shot): string {
  if (shot.timecode && shot.timecode.trim()) return shot.timecode.trim();
  const dur = shot.video?.duration_sec;
  if (typeof dur === "number" && Number.isFinite(dur)) {
    return `${dur}s`;
  }
  return "—";
}

export function categorizeShot(shot: Shot): Exclude<ShotFilter, "all"> {
  const explicit = (shot.category || shot.type || "").toLowerCase().trim();
  if (explicit.includes("title")) return "title_cards";
  if (explicit.includes("character") || explicit.includes("turnaround")) {
    return "character_cards";
  }
  if (explicit.includes("action")) return "action";
  if (explicit.includes("dialogue") || explicit.includes("dialog")) {
    return "dialogue";
  }

  const title = (shot.title || "").toLowerCase();
  const firstFrame = (shot.video?.first_frame || "").toLowerCase();
  const lastFrame = (shot.video?.last_frame || "").toLowerCase();

  if (
    title.includes("title") ||
    title.includes("intro") ||
    title.includes("outro") ||
    title.includes("end card") ||
    title.includes("credits") ||
    firstFrame.includes("motion_graphics") ||
    lastFrame.includes("motion_graphics")
  ) {
    return "title_cards";
  }

  if (
    title.includes("character card") ||
    title.includes("turnaround") ||
    title.includes("meet ") ||
    firstFrame.includes("refs/characters/")
  ) {
    return "character_cards";
  }

  if (shot.dialogue && shot.dialogue.trim().length > 0) {
    return "dialogue";
  }

  return "action";
}
