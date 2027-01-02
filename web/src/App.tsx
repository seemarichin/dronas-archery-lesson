import { useCallback, useEffect, useMemo, useState } from "react";
import { AlertTriangle, Clapperboard, RefreshCw, Sparkles } from "lucide-react";
import { categorizeShot, fetchEpisodes, fetchManifest, setActiveEpisode } from "./api";
import { AssembleBar } from "./components/AssembleBar";
import { HeaderBar } from "./components/HeaderBar";
import { ShotCard } from "./components/ShotCard";
import { ShotInspector } from "./components/ShotInspector";
import type { AppMode, EpisodesResponse, Shot, ShotFilter } from "./types";

function LoadingGrid() {
  return (
    <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
      {Array.from({ length: 8 }).map((_, idx) => (
        <div
          key={idx}
          className="overflow-hidden rounded-xl border border-[#232836] bg-[#151821]"
        >
          <div className="aspect-video w-full animate-pulse bg-[#1B1F2B]" />
          <div className="space-y-2.5 p-3.5">
            <div className="h-4 w-2/3 animate-pulse rounded bg-[#1F2433]" />
            <div className="h-3 w-full animate-pulse rounded bg-[#1B1F2B]" />
            <div className="h-3 w-4/5 animate-pulse rounded bg-[#1B1F2B]" />
          </div>
        </div>
      ))}
    </div>
  );
}

export function App() {
  const [shots, setShots] = useState<Shot[]>([]);
  const [mode, setMode] = useState<AppMode>("live");
  const [fallbackReason, setFallbackReason] = useState<string | undefined>();
  const [globalPromptSuffix, setGlobalPromptSuffix] = useState("");
  const [voices, setVoices] = useState<Record<string, string>>({});
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [episodes, setEpisodes] = useState<EpisodesResponse | null>(null);
  const [switchingEpisode, setSwitchingEpisode] = useState(false);

  const [activeFilter, setActiveFilter] = useState<ShotFilter>("all");
  const [searchQuery, setSearchQuery] = useState("");
  const [selectedShotId, setSelectedShotId] = useState<string | null>(null);
  const [takesVersionByShot, setTakesVersionByShot] = useState<
    Record<string, number>
  >({});

  const handleTakesUpdated = useCallback((shotId: string) => {
    setTakesVersionByShot((prev) => ({
      ...prev,
      [shotId]: (prev[shotId] ?? 0) + 1,
    }));
  }, []);

  const loadData = useCallback(async () => {
    setIsLoading(true);
    setError(null);
    try {
      const result = await fetchManifest();
      setShots(result.shots);
      setMode(result.mode);
      setFallbackReason(result.fallbackReason);
      setGlobalPromptSuffix(result.globalPromptSuffix);
      setVoices(result.voices);
      if (result.mode === "live") {
        try {
          setEpisodes(await fetchEpisodes());
        } catch {
          setEpisodes(null);
        }
      }
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load shot manifest."
      );
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  async function handleEpisodeChange(episodeId: string) {
    if (!episodeId || episodeId === episodes?.active) return;
    setSwitchingEpisode(true);
    try {
      setEpisodes(await setActiveEpisode(episodeId));
      setSelectedShotId(null);
      setTakesVersionByShot({});
      setActiveFilter("all");
      setSearchQuery("");
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : `Failed switching to ${episodeId}`);
    } finally {
      setSwitchingEpisode(false);
    }
  }

  const filterCounts = useMemo<Record<ShotFilter, number>>(() => {
    const counts: Record<ShotFilter, number> = {
      all: shots.length,
      title_cards: 0,
      character_cards: 0,
      dialogue: 0,
      action: 0,
    };
    for (const shot of shots) {
      counts[categorizeShot(shot)] += 1;
    }
    return counts;
  }, [shots]);

  const filteredShots = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return shots.filter((shot) => {
      if (activeFilter !== "all" && categorizeShot(shot) !== activeFilter) {
        return false;
      }
      if (!q) return true;
      const haystack = [
        shot.shot_id,
        shot.title,
        shot.character,
        shot.speaker,
        shot.dialogue,
        shot.notes,
      ]
        .filter(Boolean)
        .join(" ")
        .toLowerCase();
      return haystack.includes(q);
    });
  }, [shots, activeFilter, searchQuery]);

  const selectedIndex = useMemo(() => {
    if (!selectedShotId) return -1;
    return filteredShots.findIndex((s) => s.shot_id === selectedShotId);
  }, [filteredShots, selectedShotId]);

  const selectedShot = useMemo(() => {
    if (!selectedShotId) return null;
    return shots.find((s) => s.shot_id === selectedShotId) ?? null;
  }, [shots, selectedShotId]);

  function handleShotSaved(updated: Shot) {
    setShots((prev) =>
      prev.map((s) => (s.shot_id === updated.shot_id ? updated : s))
    );
  }

  return (
    <div className="min-h-screen bg-[#0E1015] text-[#E6E8EE]">
      <HeaderBar
        mode={mode}
        fallbackReason={fallbackReason}
        totalCount={shots.length}
        visibleCount={filteredShots.length}
        activeFilter={activeFilter}
        filterCounts={filterCounts}
        searchQuery={searchQuery}
        isLoading={isLoading}
        episodes={episodes}
        switchingEpisode={switchingEpisode}
        onEpisodeChange={(id) => void handleEpisodeChange(id)}
        onFilterChange={setActiveFilter}
        onSearchChange={setSearchQuery}
        onReload={loadData}
      />

      <main className="mx-auto max-w-[1600px] px-4 py-6 sm:px-6 lg:px-8">
        {/* Compact Assemble Movie Bar */}
        {!isLoading && !error && <AssembleBar mode={mode} />}

        {/* Global Prompt Suffix Strip */}
        {!isLoading && !error && globalPromptSuffix && (
          <div className="mb-5 flex items-start gap-2.5 rounded-lg border border-[#232836] bg-[#151821]/80 px-3.5 py-2.5 text-xs">
            <Sparkles className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[#D4A351]" />
            <div className="min-w-0">
              <span className="mr-2 font-mono text-[10px] font-semibold uppercase tracking-wider text-[#D4A351]">
                Global Prompt Suffix
              </span>
              <span className="text-[#9BA3B8]">{globalPromptSuffix}</span>
            </div>
          </div>
        )}

        {/* Loading State */}
        {isLoading ? (
          <LoadingGrid />
        ) : error ? (
          /* Error State */
          <div className="mx-auto my-16 flex max-w-lg flex-col items-center rounded-xl border border-rose-500/30 bg-[#151821] p-8 text-center">
            <div className="flex h-11 w-11 items-center justify-center rounded-full border border-rose-500/30 bg-rose-500/10 text-rose-400">
              <AlertTriangle className="h-5 w-5" />
            </div>
            <h2 className="mt-4 text-base font-semibold text-[#F3F4F8]">
              Unable to Load Pipeline Manifest
            </h2>
            <p className="mt-2 font-mono text-xs leading-relaxed text-[#9BA3B8]">
              {error}
            </p>
            <button
              type="button"
              onClick={loadData}
              className="mt-5 inline-flex items-center gap-2 rounded-lg border border-[#D4A351] bg-[#D4A351] px-4 py-2 text-xs font-semibold text-[#0E1015] transition hover:bg-[#E1B464]"
            >
              <RefreshCw className="h-3.5 w-3.5" />
              Retry Connection
            </button>
          </div>
        ) : filteredShots.length === 0 ? (
          /* Empty State */
          <div className="mx-auto my-16 flex max-w-md flex-col items-center rounded-xl border border-[#232836] bg-[#151821] p-8 text-center">
            <div className="flex h-11 w-11 items-center justify-center rounded-full border border-[#232836] bg-[#0E1015] text-[#D4A351]">
              <Clapperboard className="h-5 w-5" />
            </div>
            <h2 className="mt-4 text-sm font-semibold text-[#F3F4F8]">
              {shots.length === 0
                ? "No shots in manifest.json"
                : "No shots match your current filter"}
            </h2>
            <p className="mt-1.5 text-xs text-[#8B94AB]">
              {shots.length === 0
                ? "Add shot entries to this episode's manifest.json and click Sync."
                : "Try clearing the search query or switching back to All shots."}
            </p>
            {(activeFilter !== "all" || searchQuery.trim()) && (
              <button
                type="button"
                onClick={() => {
                  setActiveFilter("all");
                  setSearchQuery("");
                }}
                className="mt-4 rounded-lg border border-[#2F374C] bg-[#1B1F2B] px-3.5 py-1.5 text-xs font-medium text-[#E6E8EE] transition hover:border-[#D4A351] hover:text-[#F3D496]"
              >
                Clear Filters
              </button>
            )}
          </div>
        ) : (
          /* Responsive Shot Grid */
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
            {filteredShots.map((shot, idx) => (
              <ShotCard
                key={`${shot.shot_id}-${idx}`}
                shot={shot}
                mode={mode}
                isSelected={shot.shot_id === selectedShotId}
                takesVersion={takesVersionByShot[shot.shot_id] ?? 0}
                onSelect={(s) => setSelectedShotId(s.shot_id)}
                onTakesUpdated={handleTakesUpdated}
                onShotSaved={handleShotSaved}
              />
            ))}
          </div>
        )}
      </main>

      {/* Slide-Over Shot Inspector Drawer */}
      <ShotInspector
        shot={selectedShot}
        mode={mode}
        voices={voices}
        globalPromptSuffix={globalPromptSuffix}
        takesVersion={
          selectedShot ? (takesVersionByShot[selectedShot.shot_id] ?? 0) : 0
        }
        hasPrev={selectedIndex > 0}
        hasNext={
          selectedIndex >= 0 && selectedIndex < filteredShots.length - 1
        }
        onClose={() => setSelectedShotId(null)}
        onPrev={() => {
          if (selectedIndex > 0) {
            setSelectedShotId(filteredShots[selectedIndex - 1].shot_id);
          }
        }}
        onNext={() => {
          if (
            selectedIndex >= 0 &&
            selectedIndex < filteredShots.length - 1
          ) {
            setSelectedShotId(filteredShots[selectedIndex + 1].shot_id);
          }
        }}
        onShotSaved={handleShotSaved}
        onTakesUpdated={handleTakesUpdated}
      />
    </div>
  );
}

export default App;
