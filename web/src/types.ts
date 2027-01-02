export type AppMode = "live" | "static";

export type ShotFilter =
  | "all"
  | "title_cards"
  | "character_cards"
  | "dialogue"
  | "action";

export type AudioSource = "omni_native" | "f5_tts";

export interface ShotVideoConfig {
  prompt?: string;
  background_action?: string;
  duration_sec?: number;
  resolution?: string;
  aspect_ratio?: string;
  strip_omni_vocals?: boolean;
  reference_images?: string[];
  first_frame?: string | null;
  last_frame?: string | null;
  [key: string]: unknown;
}

export interface ShotAudioConfig {
  source?: string;
  voice_direction?: string;
  notes?: string;
  [key: string]: unknown;
}

export interface Shot {
  shot_id: string;
  sequence_order?: number;
  title?: string;
  category?: string;
  type?: string;
  timecode?: string;
  speaker?: string;
  character?: string;
  dialogue?: string;
  speed?: number;
  seed?: number;
  cfg_strength?: number;
  nfe_step?: number;
  notes?: string;
  video?: ShotVideoConfig;
  audio?: ShotAudioConfig;
  [key: string]: unknown;
}

export interface ManifestObject {
  project?: string;
  episode?: string;
  global_prompt_suffix?: string;
  voices?: Record<string, string>;
  shots: Shot[];
  [key: string]: unknown;
}

export type RawManifest = ManifestObject | Shot[];

export interface ManifestLoadResult {
  raw: RawManifest;
  shots: Shot[];
  projectName: string;
  globalPromptSuffix: string;
  voices: Record<string, string>;
  mode: AppMode;
  fallbackReason?: string;
}

export interface ResolvedVoiceDirectionInfo {
  predefinedKey: string | null;
  predefinedVoice: string;
  effectiveVoice: string;
  isPredefinedLocked: boolean;
  completePromptVoiceText: string;
  assembledPrompt: string;
}

export interface ShotUpdatePayload {
  video?: {
    prompt?: string;
  };
  audio?: {
    voice_direction?: string;
  };
  notes?: string;
}

export type RunMode = "dry_run" | "live";

export interface DryRunResult {
  shot_id: string;
  mode?: RunMode;
  returncode: number;
  stdout: string;
  stderr: string;
}

export type TakeKind = "omni" | "edit" | "external";

export interface TakeFrameSnapshot {
  path: string;
  exists: boolean;
  sha256?: string | null;
  changed_since_render?: boolean | null;
}

export interface ShotTakeInfo {
  take: string;
  video_url: string;
  created_at?: string | null;
  generated_at?: string | null;
  duration_sec?: number | null;
  resolution?: string | null;
  estimated_cost_usd?: number | null;
  input_hash?: string | null;
  prompt?: string | null;
  prompt_matches_current?: boolean | null;
  kind?: TakeKind;
  model?: string | null;
  prompt_source?: string | null;
  external_prompt?: string | null;
  edit_prompt?: string | null;
  parent_take?: string | null;
  interaction_id?: string | null;
  first_frame?: TakeFrameSnapshot | null;
  last_frame?: TakeFrameSnapshot | null;
  is_active: boolean;
  approved?: boolean;
  approved_at?: string | null;
  is_upscaled?: boolean;
  upscaled_path?: string | null;
  canonical_video_url?: string | null;
}

export interface ShotTakesResponse {
  shot_id: string;
  active_take?: string | null;
  current_prompt?: string | null;
  is_upscaled?: boolean;
  upscaled_path?: string | null;
  latest_video_url: string | null;
  latest_meta: {
    take?: string;
    duration_sec?: number;
    resolution?: string;
    estimated_cost_usd?: number;
    generated_at?: string;
    approved?: boolean;
    approved_at?: string;
    input_hash?: string;
    [key: string]: unknown;
  } | null;
  takes: ShotTakeInfo[];
}

export type AssembleMode = "master" | "review";

export interface AssembleShotRecord {
  shot_id: string;
  sequence_order?: number | null;
  take: string;
  approved?: boolean;
  timecode?: string;
  start_sec: number;
  end_sec: number;
  duration_sec: number;
  had_audio?: boolean;
  source_video?: string;
}

export interface AssembleSummary {
  mode: AssembleMode;
  resolution: string;
  width: number;
  height: number;
  fps: number;
  output_path: string;
  video_url: string;
  shot_count: number;
  total_duration_sec: number;
  skipped_shots: string[];
  shots: AssembleShotRecord[];
  generated_at: string;
}

export interface AssembleResult {
  mode: AssembleMode;
  resolution: string;
  returncode: number;
  stdout: string;
  stderr: string;
  video_url: string | null;
  summary: AssembleSummary | null;
}

export interface UpresResult {
  shot_id: string;
  take?: string | null;
  status: "completed" | "skipped";
  path: string;
  prompt_id?: string;
  reason?: string;
}

export type KeyframeSlot = "first_frame" | "last_frame";

export interface CleanFrameResult {
  shot_id: string;
  preview_url: string;
  temp_path: string;
  prompt?: string;
  model?: string;
  timestamp_sec?: number | null;
  frame_index?: number | null;
  dimensions?: number[] | null;
}

export interface SaveKeyframeResult {
  shot_id: string;
  slot: KeyframeSlot;
  path: string;
  media_url: string;
  manifest_updated: boolean;
  version?: string;
  created?: boolean;
  owner_shot?: string;
  owner_slot?: KeyframeSlot;
  updated_slots?: string[];
  shot?: Shot;
  updated_shots?: Shot[];
}

export interface FrameVersionSource {
  type?: string;
  take?: string | null;
  take_path?: string | null;
  timestamp_sec?: number | null;
  frame_index?: number | null;
  prompt?: string | null;
  model?: string | null;
  original_path?: string | null;
  [key: string]: unknown;
}

export interface FrameVersionInfo {
  version: string;
  path: string;
  sha256?: string;
  created_at?: string | null;
  note?: string | null;
  dimensions?: number[] | null;
  parent_version?: string | null;
  source?: FrameVersionSource | null;
  is_current: boolean;
  used_by_takes: string[];
}

export interface FrameSlotHistory {
  current_path: string | null;
  in_store: boolean;
  link: string | null;
  owner: string;
  mirrored_by: string[];
  versions: FrameVersionInfo[];
}

export interface ShotFramesResponse {
  shot_id: string;
  first_frame: FrameSlotHistory;
  last_frame: FrameSlotHistory;
}

export interface SelectFrameVersionResult extends FrameVersionInfo {
  updated_slots: string[];
  shot: Shot;
  updated_shots: Shot[];
}

export interface EpisodeSummary {
  id: string;
  number?: number | null;
  title: string;
  shot_count: number;
}

export interface EpisodesResponse {
  active: string | null;
  legacy: boolean;
  series_title?: string | null;
  episodes: EpisodeSummary[];
}
