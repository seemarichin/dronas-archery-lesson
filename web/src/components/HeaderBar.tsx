import { ChevronDown, Film, Loader2, RefreshCw, Search, Wifi, WifiOff } from "lucide-react";
import type { AppMode, EpisodesResponse, ShotFilter } from "../types";

interface HeaderBarProps {
  mode: AppMode;
  fallbackReason?: string;
  totalCount: number;
  visibleCount: number;
  activeFilter: ShotFilter;
  filterCounts: Record<ShotFilter, number>;
  searchQuery: string;
  isLoading: boolean;
  episodes?: EpisodesResponse | null;
  switchingEpisode?: boolean;
  onEpisodeChange?: (episodeId: string) => void;
  onFilterChange: (filter: ShotFilter) => void;
  onSearchChange: (q: string) => void;
  onReload: () => void;
}

const FILTERS: { id: ShotFilter; label: string }[] = [
  { id: "all", label: "All" },
  { id: "title_cards", label: "Title Cards" },
  { id: "character_cards", label: "Character Cards" },
  { id: "dialogue", label: "Dialogue" },
  { id: "action", label: "Action" },
];

export function HeaderBar({
  mode,
  fallbackReason,
  totalCount,
  visibleCount,
  activeFilter,
  filterCounts,
  searchQuery,
  isLoading,
  episodes,
  switchingEpisode = false,
  onEpisodeChange,
  onFilterChange,
  onSearchChange,
  onReload,
}: HeaderBarProps) {
  const seriesTitle = episodes?.series_title || "Chronicles of Hastinapur";
  const episodeList = episodes?.episodes ?? [];
  const activeEpisode = episodeList.find((e) => e.id === episodes?.active);
  const episodeLabel = (e: { number?: number | null; title: string }) =>
    `${typeof e.number === "number" ? `Ep ${e.number}: ` : ""}${e.title}`;
  const canSwitch = mode === "live" && Boolean(onEpisodeChange) && episodeList.length > 0;

  return (
    <header className="sticky top-0 z-30 border-b border-[#232836] bg-[#0E1015]/95 backdrop-blur-md">
      <div className="mx-auto max-w-[1600px] px-4 py-3.5 sm:px-6 lg:px-8">
        {/* Top Row: Brand Title + Status Badges */}
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3.5">
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-[#D4A351]/35 bg-[#D4A351]/10 text-[#D4A351] shadow-[0_0_20px_rgba(212,163,81,0.12)]">
              <Film className="h-4 w-4" />
            </div>
            <div>
              <div className="flex flex-wrap items-baseline gap-2">
                <h1 className="text-sm font-semibold tracking-tight text-[#F3F4F8] sm:text-base">
                  {seriesTitle}
                </h1>
                <span className="hidden text-[#3E465B] sm:inline">—</span>
                {canSwitch ? (
                  <label className="relative inline-flex items-center">
                    <span className="sr-only">Episode</span>
                    <select
                      value={episodes?.active ?? ""}
                      disabled={switchingEpisode || isLoading}
                      onChange={(e) => onEpisodeChange?.(e.target.value)}
                      title="Switch episode (manifest, takes, frames, and runs)"
                      className="cursor-pointer appearance-none rounded border border-transparent bg-transparent py-0.5 pl-1 pr-5 text-xs font-medium text-[#D4A351] transition hover:border-[#D4A351]/40 focus:border-[#D4A351]/60 focus:outline-none disabled:opacity-60 sm:text-sm"
                    >
                      {!activeEpisode && <option value="">Select episode…</option>}
                      {episodeList.map((ep) => (
                        <option key={ep.id} value={ep.id} className="bg-[#151821] text-[#E6E8EE]">
                          {episodeLabel(ep)}
                        </option>
                      ))}
                    </select>
                    {switchingEpisode ? (
                      <Loader2 className="pointer-events-none absolute right-0.5 h-3 w-3 animate-spin text-[#D4A351]" />
                    ) : (
                      <ChevronDown className="pointer-events-none absolute right-0.5 h-3 w-3 text-[#D4A351]" />
                    )}
                  </label>
                ) : (
                  <span className="text-xs font-medium text-[#D4A351] sm:text-sm">
                    {activeEpisode ? episodeLabel(activeEpisode) : "Ep 1: The Eye of the Bird"}
                  </span>
                )}
              </div>
              <p className="font-mono text-[11px] tracking-wide text-[#7E879E]">
                SHOT PIPELINE INSPECTOR · GEMINI OMNI
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            {/* Live vs Static Mode Badge */}
            <div
              title={
                mode === "live"
                  ? "Connected to local FastAPI backend (read/write + dry-run enabled)"
                  : `Read-only fallback via /manifest.json (${fallbackReason || "API unreachable"})`
              }
              className={`inline-flex items-center gap-2 rounded-full border px-3 py-1 font-mono text-[11px] font-medium ${
                mode === "live"
                  ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-300"
                  : "border-[#D4A351]/35 bg-[#D4A351]/10 text-[#E5BD76]"
              }`}
            >
              {mode === "live" ? (
                <>
                  <span className="relative flex h-2 w-2">
                    <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald-400 opacity-60" />
                    <span className="relative inline-flex h-2 w-2 rounded-full bg-emerald-400" />
                  </span>
                  <Wifi className="h-3 w-3" />
                  <span>LIVE API</span>
                </>
              ) : (
                <>
                  <WifiOff className="h-3 w-3" />
                  <span>STATIC · READ-ONLY</span>
                </>
              )}
            </div>

            {/* Shot Count Pill */}
            <div className="inline-flex items-center gap-1.5 rounded-full border border-[#232836] bg-[#151821] px-3 py-1 font-mono text-[11px] text-[#B8C0D4]">
              <span className="text-[#D4A351] font-semibold">
                {visibleCount === totalCount
                  ? totalCount
                  : `${visibleCount}/${totalCount}`}
              </span>
              <span className="text-[#7E879E]">
                {totalCount === 1 ? "SHOT" : "SHOTS"}
              </span>
            </div>

            {/* Reload Button */}
            <button
              type="button"
              onClick={onReload}
              disabled={isLoading}
              title="Reload manifest from API"
              className="inline-flex items-center gap-1.5 rounded-lg border border-[#232836] bg-[#151821] px-2.5 py-1.5 text-xs font-medium text-[#B8C0D4] transition hover:border-[#D4A351]/50 hover:text-[#F3F4F8] disabled:opacity-50"
            >
              <RefreshCw
                className={`h-3.5 w-3.5 ${isLoading ? "animate-spin text-[#D4A351]" : ""}`}
              />
              <span className="hidden sm:inline">Sync</span>
            </button>
          </div>
        </div>

        {/* Bottom Row: Filter Pills + Search */}
        <div className="mt-3.5 flex flex-col gap-2.5 sm:flex-row sm:items-center sm:justify-between">
          <nav
            aria-label="Shot category filters"
            className="flex flex-wrap items-center gap-1.5"
          >
            {FILTERS.map((f) => {
              const isActive = activeFilter === f.id;
              const count = filterCounts[f.id] ?? 0;
              return (
                <button
                  key={f.id}
                  type="button"
                  onClick={() => onFilterChange(f.id)}
                  className={`inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1 text-xs font-medium transition ${
                    isActive
                      ? "border-[#D4A351] bg-[#D4A351]/15 text-[#F3D496] shadow-[0_0_12px_rgba(212,163,81,0.12)]"
                      : "border-[#232836] bg-[#151821] text-[#9BA3B8] hover:border-[#343C52] hover:text-[#E6E8EE]"
                  }`}
                >
                  <span>{f.label}</span>
                  <span
                    className={`rounded px-1 py-0.2 font-mono text-[10px] ${
                      isActive
                        ? "bg-[#D4A351]/25 text-[#F6DCA6]"
                        : "bg-[#0E1015] text-[#6B748B]"
                    }`}
                  >
                    {count}
                  </span>
                </button>
              );
            })}
          </nav>

          {/* Compact Search */}
          <div className="relative w-full sm:w-64">
            <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[#6B748B]" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => onSearchChange(e.target.value)}
              placeholder="Filter by ID, character, line..."
              className="w-full rounded-md border border-[#232836] bg-[#151821] py-1.5 pl-8 pr-3 text-xs text-[#E6E8EE] placeholder-[#616A80] transition focus:border-[#D4A351]/70 focus:outline-none"
            />
          </div>
        </div>
      </div>
    </header>
  );
}
