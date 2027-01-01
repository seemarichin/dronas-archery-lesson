(function () {
  "use strict";

  const CATEGORY_LABELS = {
    all: "All",
    title_cards: "Title Cards",
    character_cards: "Character Cards",
    dialogue: "Dialogue",
    action: "Action",
  };

  const TURNAROUND_GROUPS = [
    { id: "all", label: "All Assets" },
    { id: "characters", label: "Characters" },
    { id: "props", label: "Props" },
    { id: "environments", label: "Environments" },
    { id: "motion_graphics", label: "Motion Graphics" },
  ];

  let state = {
    data: null,
    turnaroundTab: "all",
    shotFilter: "all",
    search: "",
  };

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = String(text);
    return node;
  }

  function formatRuntime(sec) {
    if (typeof sec !== "number" || !Number.isFinite(sec)) return "—";
    const mins = Math.floor(sec / 60);
    const rem = (sec - mins * 60).toFixed(1).padStart(4, "0");
    return mins > 0 ? `${mins}m ${rem}s` : `${sec.toFixed(1)}s`;
  }

  async function loadPortfolioData() {
    try {
      const res = await fetch("./data/portfolio.json", {
        cache: "no-cache",
        headers: { Accept: "application/json" },
      });
      if (res.ok) {
        return await res.json();
      }
    } catch (_) {
      // Offline file:// fallback below
    }
    if (window.__PORTFOLIO_DATA__) {
      return window.__PORTFOLIO_DATA__;
    }
    throw new Error("Unable to load data/portfolio.json");
  }

  function openLightbox(title, bodyBuilder) {
    const modal = document.getElementById("lightbox");
    const titleEl = document.getElementById("lightbox-title");
    const bodyEl = document.getElementById("lightbox-body");
    titleEl.textContent = title;
    bodyEl.innerHTML = "";
    bodyBuilder(bodyEl);
    modal.classList.remove("hidden");
  }

  function closeLightbox() {
    document.getElementById("lightbox").classList.add("hidden");
  }

  function renderHeader(data) {
    document.getElementById("project-title").textContent = data.project;
    document.getElementById("episode-title").textContent = data.episode;
    document.getElementById("project-subtitle").textContent = data.subtitle;
    document.getElementById("stat-shots").textContent = `${data.stats.shot_count} SHOTS`;
    document.getElementById("stat-runtime").textContent =
      data.stats.runtime_sec ? `RUNTIME ${formatRuntime(data.stats.runtime_sec)}` : "STORYBOARD";

    if (data.repo_url) {
      const heroGh = document.getElementById("hero-github-link");
      const pipeGh = document.getElementById("pipeline-github-link");
      if (heroGh) heroGh.href = data.repo_url;
      if (pipeGh) pipeGh.href = data.repo_url;
    }

    if (data.global_prompt_suffix) {
      document.getElementById("global-suffix-pill").textContent =
        `Global continuity suffix: "${data.global_prompt_suffix}"`;
    }

    const footerMeta = document.getElementById("footer-meta");
    footerMeta.textContent =
      `${data.stats.shot_count} shots · ${data.stats.turnaround_count} dev assets · ` +
      `images optimized ${data.stats.raw_images_mb} MB → ${data.stats.optimized_images_mb} MB (-${data.stats.image_savings_pct}%)`;
  }

  function renderStyleExploration(data) {
    const section = document.getElementById("style-exploration-section");
    const grid = document.getElementById("style-exploration-grid");
    const se = data.style_exploration;
    if (!section || !grid) return;
    if (!se || !Array.isArray(se.items) || se.items.length === 0) {
      section.style.display = "none";
      return;
    }
    section.style.display = "";
    const titleEl = document.getElementById("style-exploration-title");
    const capEl = document.getElementById("style-exploration-caption");
    if (titleEl && se.title) titleEl.textContent = se.title;
    if (capEl && se.caption) capEl.textContent = se.caption;

    grid.innerHTML = "";
    for (const item of se.items) {
      const card = el("article", "style-card");

      const media = el("div", "style-card-media");
      const img = document.createElement("img");
      img.src = `./${item.path}`;
      img.alt = item.label;
      img.loading = "lazy";
      media.appendChild(img);
      card.appendChild(media);

      const cap = el("div", "style-card-caption");
      cap.appendChild(el("span", "style-card-title", item.label));
      if (item.edition) {
        cap.appendChild(el("span", "style-card-edition", item.edition));
      }
      card.appendChild(cap);

      card.addEventListener("click", () => {
        openLightbox(item.label, (body) => {
          const full = document.createElement("img");
          full.className = "lightbox-img";
          full.src = `./${item.path}`;
          full.alt = item.label;
          body.appendChild(full);
        });
      });

      grid.appendChild(card);
    }
  }

  function renderHeroVideo(data) {
    const fv = data.featured_video;
    const pills = document.getElementById("video-meta-pills");
    pills.innerHTML = "";
    const metaItems = [
      fv.resolution,
      `${fv.fps} fps`,
      `${fv.crossfade_sec}s xfade`,
      fv.duration_sec ? formatRuntime(fv.duration_sec) : null,
      fv.size_mb ? `${fv.size_mb} MB` : null,
    ].filter(Boolean);
    for (const m of metaItems) {
      pills.appendChild(el("span", "badge", m));
    }

    const stage = document.getElementById("video-stage");
    stage.innerHTML = "";
    const vTag = data.generated_at ? `?v=${encodeURIComponent(data.generated_at)}` : "";
    if (fv.included && fv.path) {
      const video = document.createElement("video");
      video.className = "hero-video";
      video.src = `./${fv.path}${vTag}`;
      if (fv.poster) video.poster = `./${fv.poster}${vTag}`;
      video.controls = true;
      video.playsInline = true;
      video.preload = "metadata";
      stage.appendChild(video);
    } else if (fv.embed_url) {
      const iframe = document.createElement("iframe");
      iframe.className = "hero-video";
      iframe.src = fv.embed_url;
      iframe.allowFullscreen = true;
      iframe.title = `${data.project} — ${data.episode}`;
      iframe.style.border = "0";
      stage.appendChild(iframe);
    } else {
      const box = el("div", "video-placeholder");
      if (fv.poster) {
        box.style.backgroundImage = `url('./${fv.poster}')`;
      }
      const inner = el("div", "video-placeholder-inner");
      inner.appendChild(el("h3", "", `${data.episode} — Master Cut (${fv.resolution})`));
      inner.appendChild(
        el(
          "p",
          "",
          fv.placeholder_reason ||
            "Master cut omitted to stay within GitHub's 100 MB static file limit."
        )
      );
      box.appendChild(inner);
      stage.appendChild(box);
    }

    // Print-only cover block for clean landscape PDF lookbook
    const printBlock = document.getElementById("print-cover-block");
    printBlock.innerHTML = "";
    if (fv.poster) {
      const posterImg = document.createElement("img");
      posterImg.src = `./${fv.poster}`;
      posterImg.alt = data.episode;
      printBlock.appendChild(posterImg);
    }
    const printInfo = el("div");
    printInfo.appendChild(el("div", "eyebrow", "MASTER CUT SPECIFICATIONS"));
    printInfo.appendChild(el("h3", "", `${data.project} — ${data.episode}`));
    printInfo.appendChild(
      el(
        "p",
        "pipeline-summary",
        `${fv.shot_count} sequenced shots · ${formatRuntime(fv.duration_sec)} · ${fv.resolution} @ ${fv.fps} fps · ` +
          `${fv.crossfade_sec}s FFmpeg xfade + acrossfade · EBU R128 loudnorm`
      )
    );
    printBlock.appendChild(printInfo);
  }

  function renderStudioDemo(data) {
    const panel = document.getElementById("studio-demo-panel");
    const stage = document.getElementById("studio-demo-stage");
    const pills = document.getElementById("studio-demo-pills");
    const cap = document.getElementById("studio-demo-caption");
    const printBlock = document.getElementById("studio-demo-print-block");
    const demo = data.studio_demo_video;

    if (!panel || !stage) return;
    if (!demo || !demo.included || !demo.path) {
      panel.style.display = "none";
      return;
    }

    panel.style.display = "";
    if (pills) {
      pills.innerHTML = "";
      const items = [
        demo.resolution,
        demo.fps ? `${demo.fps} fps` : null,
        demo.duration_sec ? formatRuntime(demo.duration_sec) : null,
        demo.size_mb ? `${demo.size_mb} MB` : null,
      ].filter(Boolean);
      for (const m of items) {
        pills.appendChild(el("span", "badge", m));
      }
    }

    stage.innerHTML = "";
    const video = document.createElement("video");
    video.className = "studio-demo-video";
    video.src = `./${demo.path}`;
    if (demo.poster) video.poster = `./${demo.poster}`;
    video.controls = true;
    video.playsInline = true;
    video.preload = "metadata";
    video.autoplay = false;
    stage.appendChild(video);

    if (cap && demo.caption) {
      cap.textContent = demo.caption;
    }

    if (printBlock) {
      printBlock.innerHTML = "";
      if (demo.poster) {
        const img = document.createElement("img");
        img.src = `./${demo.poster}`;
        img.alt = "Shot Pipeline Studio UI Demo";
        printBlock.appendChild(img);
      }
    }
  }

  function renderComparisonBlock(mc, ids) {
    const panel = document.getElementById(ids.panel);
    const grid = document.getElementById(ids.grid);
    const titleEl = document.getElementById(ids.title);
    const capEl = document.getElementById(ids.caption);

    if (!panel || !grid) return;
    if (!mc || !Array.isArray(mc.items) || mc.items.length === 0) {
      panel.style.display = "none";
      return;
    }

    panel.style.display = "";
    if (titleEl && mc.title) titleEl.textContent = mc.title;
    if (capEl && mc.caption) capEl.textContent = mc.caption;

    grid.innerHTML = "";
    for (const item of mc.items) {
      const card = el("article", `compare-card${item.is_active ? " is-active" : ""}`);

      const head = el("div", "compare-card-head");
      head.appendChild(
        el(
          "h4",
          "compare-card-title",
          `${item.shot_id} · ${item.model_label}${item.duration_sec ? ` (${item.duration_sec}s)` : ""}`
        )
      );
      head.appendChild(
        el(
          "span",
          `compare-badge${item.is_active ? " active" : ""}`,
          item.status_badge || `TAKE ${item.take}`
        )
      );
      card.appendChild(head);

      if (item.media_type === "gif" || (item.path && item.path.toLowerCase().endsWith(".gif"))) {
        const gifImg = document.createElement("img");
        gifImg.className = "compare-gif";
        gifImg.src = `./${item.path}`;
        gifImg.alt = `${item.shot_id} ${item.model_label}`;
        gifImg.loading = "lazy";
        card.appendChild(gifImg);
      } else {
        const video = document.createElement("video");
        video.className = "compare-video";
        video.src = `./${item.path}`;
        if (item.poster) video.poster = `./${item.poster}`;
        video.controls = true;
        video.playsInline = true;
        video.preload = "metadata";
        video.autoplay = false;
        card.appendChild(video);
      }

      if (item.poster) {
        const pImg = document.createElement("img");
        pImg.className = "compare-print-img";
        pImg.src = `./${item.poster}`;
        pImg.alt = `${item.shot_id} ${item.take}`;
        card.appendChild(pImg);
      }

      if (item.notes) {
        card.appendChild(el("p", "compare-notes", item.notes));
      }

      grid.appendChild(card);
    }
  }

  function renderModelComparison(data) {
    renderComparisonBlock(data.model_comparison, {
      panel: "model-compare-panel",
      grid: "model-compare-grid",
      title: "model-compare-title",
      caption: "model-compare-caption",
    });
    renderComparisonBlock(data.video_edit_comparison, {
      panel: "video-edit-compare-panel",
      grid: "video-edit-compare-grid",
      title: "video-edit-compare-title",
      caption: "video-edit-compare-caption",
    });
    renderComparisonBlock(data.biomechanics_workflow, {
      panel: "biomechanics-compare-panel",
      grid: "biomechanics-compare-grid",
      title: "biomechanics-compare-title",
      caption: "biomechanics-compare-caption",
    });

    const promptPanel = document.getElementById("biomechanics-prompt-panel");
    const bw = data.biomechanics_workflow;
    if (promptPanel) {
      promptPanel.innerHTML = "";
      if (bw && Array.isArray(bw.items) && bw.items.length > 0) {
        if (Array.isArray(bw.beats) && bw.beats.length > 0) {
          const beatsGrid = el("div", "biomech-beats-grid");
          for (const beat of bw.beats) {
            const bCard = el("article", "biomech-beat-card");
            bCard.appendChild(el("span", "biomech-beat-step", beat.step));
            if (beat.title) bCard.appendChild(el("h4", "biomech-beat-title", beat.title));
            if (beat.observation) bCard.appendChild(el("p", "biomech-beat-obs", beat.observation));
            if (beat.prompt_clause) bCard.appendChild(el("p", "biomech-beat-clause", beat.prompt_clause));
            beatsGrid.appendChild(bCard);
          }
          promptPanel.appendChild(beatsGrid);
        }
        if (bw.prompt) {
          const fullBox = el("div", "biomech-full-prompt");
          const fullHead = el("div", "biomech-full-prompt-head");
          fullHead.appendChild(
            el("span", "subsection-eyebrow", "TRANSLATED SHOT PROMPT · SH019 (pipeline/manifest.json)")
          );
          fullHead.appendChild(
            el("span", "mono-muted", "Pinned: sh017_start.jpeg → sh019_end.png · 4s · 720p")
          );
          fullBox.appendChild(fullHead);
          fullBox.appendChild(el("p", "biomech-full-prompt-text", bw.prompt));
          promptPanel.appendChild(fullBox);
        }
      }
    }
  }

  function renderPipeline(data) {
    const grid = document.getElementById("pipeline-grid");
    grid.innerHTML = "";
    for (const item of data.pipeline_architecture) {
      const card = el("article", "pipeline-card");
      card.appendChild(el("span", "pipeline-module", item.module));
      card.appendChild(el("h3", "pipeline-role", item.role));
      card.appendChild(el("p", "pipeline-summary", item.summary));
      const ul = el("ul", "pipeline-list");
      for (const h of item.highlights) {
        ul.appendChild(el("li", "", h));
      }
      card.appendChild(ul);
      grid.appendChild(card);
    }
  }

  function renderTurnarounds() {
    const data = state.data;
    const tabsEl = document.getElementById("turnaround-tabs");
    tabsEl.innerHTML = "";

    const allItems = [
      ...(data.turnarounds.characters || []),
      ...(data.turnarounds.props || []),
      ...(data.turnarounds.environments || []),
      ...(data.turnarounds.motion_graphics || []),
    ];

    for (const g of TURNAROUND_GROUPS) {
      const count = g.id === "all" ? allItems.length : (data.turnarounds[g.id] || []).length;
      if (count === 0 && g.id !== "all") continue;
      const btn = el(
        "button",
        `pill-btn${state.turnaroundTab === g.id ? " active" : ""}`,
        `${g.label} (${count})`
      );
      btn.type = "button";
      btn.addEventListener("click", () => {
        state.turnaroundTab = g.id;
        renderTurnarounds();
      });
      tabsEl.appendChild(btn);
    }

    const items =
      state.turnaroundTab === "all"
        ? allItems
        : data.turnarounds[state.turnaroundTab] || [];

    const grid = document.getElementById("turnaround-grid");
    grid.innerHTML = "";
    for (const item of items) {
      const card = el("article", "turnaround-card");
      const img = document.createElement("img");
      img.src = `./${item.path}`;
      img.alt = item.label;
      img.loading = "lazy";
      card.appendChild(img);

      const cap = el("div", "turnaround-caption");
      cap.appendChild(el("span", "", item.label));
      cap.appendChild(el("span", "turnaround-group", item.group));
      card.appendChild(cap);

      card.addEventListener("click", () => {
        openLightbox(`${item.label} · ${item.group}`, (body) => {
          const full = document.createElement("img");
          full.className = "lightbox-img";
          full.src = `./${item.path}`;
          full.alt = item.label;
          body.appendChild(full);
        });
      });

      grid.appendChild(card);
    }
  }

  function renderShotFilters() {
    const shots = state.data.shots;
    const counts = { all: shots.length, title_cards: 0, character_cards: 0, dialogue: 0, action: 0 };
    for (const s of shots) {
      if (counts[s.category] !== undefined) counts[s.category] += 1;
    }

    const bar = document.getElementById("shot-filters");
    bar.innerHTML = "";
    for (const [id, label] of Object.entries(CATEGORY_LABELS)) {
      const btn = el(
        "button",
        `pill-btn${state.shotFilter === id ? " active" : ""}`,
        `${label} (${counts[id] || 0})`
      );
      btn.type = "button";
      btn.addEventListener("click", () => {
        state.shotFilter = id;
        renderShotFilters();
        renderShots();
      });
      bar.appendChild(btn);
    }
  }

  function openShotModal(shot) {
    openLightbox(`${shot.shot_id} — ${shot.title}`, (body) => {
      if (shot.first_frame || shot.last_frame) {
        const pair = el(
          "div",
          `shot-frames ${shot.first_frame && shot.last_frame ? "two-frames" : "one-frame"}`
        );
        if (shot.first_frame) {
          const fig = el("figure", "frame-figure");
          const img = document.createElement("img");
          img.src = `./${shot.first_frame}`;
          img.alt = `${shot.shot_id} start frame`;
          fig.appendChild(img);
          fig.appendChild(el("span", "frame-label", "START FRAME"));
          pair.appendChild(fig);
        }
        if (shot.last_frame) {
          const fig = el("figure", "frame-figure");
          const img = document.createElement("img");
          img.src = `./${shot.last_frame}`;
          img.alt = `${shot.shot_id} end frame`;
          fig.appendChild(img);
          fig.appendChild(el("span", "frame-label", "END FRAME"));
          pair.appendChild(fig);
        }
        body.appendChild(pair);
      }

      if (shot.reference_gif) {
        const refBlock = el("div", "lightbox-ref-block");
        refBlock.appendChild(
          el("span", "detail-label", "Live-Action Biomechanics Reference (Motion Timing Study)")
        );
        const refImg = document.createElement("img");
        refImg.className = "lightbox-ref-gif";
        refImg.src = `./${shot.reference_gif}`;
        refImg.alt = `${shot.shot_id} live-action motion reference`;
        refBlock.appendChild(refImg);
        body.appendChild(refBlock);
      }

      const meta = el("div", "lightbox-meta");
      if (shot.dialogue) {
        const dlg = el("p", "shot-dialogue");
        if (shot.speaker) dlg.appendChild(el("span", "shot-speaker", shot.speaker));
        dlg.appendChild(document.createTextNode(`“${shot.dialogue}”`));
        meta.appendChild(dlg);
      }
      if (shot.prompt) {
        const blk = el("div", "detail-block");
        blk.appendChild(el("span", "detail-label", "Video Prompt"));
        blk.appendChild(el("p", "", shot.prompt));
        meta.appendChild(blk);
      }
      if (shot.voice_direction) {
        const blk = el("div", "detail-block");
        blk.appendChild(el("span", "detail-label", `Audio Direction (${shot.audio_source})`));
        blk.appendChild(el("p", "", shot.voice_direction));
        meta.appendChild(blk);
      }
      if (shot.notes) {
        const blk = el("div", "detail-block");
        blk.appendChild(el("span", "detail-label", "Production Notes"));
        blk.appendChild(el("p", "", shot.notes));
        meta.appendChild(blk);
      }
      body.appendChild(meta);
    });
  }

  function renderShots() {
    const q = state.search.trim().toLowerCase();
    const filtered = state.data.shots.filter((shot) => {
      if (state.shotFilter !== "all" && shot.category !== state.shotFilter) return false;
      if (!q) return true;
      const hay = [
        shot.shot_id,
        shot.title,
        shot.speaker,
        shot.dialogue,
        shot.prompt,
        shot.voice_direction,
        shot.notes,
      ]
        .filter(Boolean)
        .join(" ")
        .toLowerCase();
      return hay.includes(q);
    });

    const grid = document.getElementById("shot-grid");
    grid.innerHTML = "";

    for (const shot of filtered) {
      const card = el("article", "shot-card");

      // Header
      const header = el("div", "shot-card-header");
      const idGroup = el("div", "shot-id-group");
      idGroup.appendChild(el("span", "shot-id-pill", shot.shot_id));
      idGroup.appendChild(el("h3", "shot-title", shot.title));
      header.appendChild(idGroup);

      const tags = el("div", "shot-tags");
      if (shot.timecode) tags.appendChild(el("span", "tag", shot.timecode));
      if (shot.duration_sec) tags.appendChild(el("span", "tag", `${shot.duration_sec}s`));
      if (shot.reference_gif) {
        tags.appendChild(el("span", "tag tag-ref", "Ref Study"));
      }
      if (shot.active_take && shot.active_take.take) {
        tags.appendChild(el("span", "tag tag-take", `Take ${shot.active_take.take}`));
      }
      header.appendChild(tags);
      card.appendChild(header);

      // Start / End Keyframes
      if (shot.first_frame || shot.last_frame) {
        const frames = el(
          "div",
          `shot-frames ${shot.first_frame && shot.last_frame ? "two-frames" : "one-frame"}`
        );
        if (shot.first_frame) {
          const fig = el("figure", "frame-figure");
          const img = document.createElement("img");
          img.src = `./${shot.first_frame}`;
          img.alt = `${shot.shot_id} start frame`;
          img.loading = "lazy";
          fig.appendChild(img);
          fig.appendChild(el("span", "frame-label", "START"));
          fig.addEventListener("click", () => openShotModal(shot));
          frames.appendChild(fig);
        }
        if (shot.last_frame) {
          const fig = el("figure", "frame-figure");
          const img = document.createElement("img");
          img.src = `./${shot.last_frame}`;
          img.alt = `${shot.shot_id} end frame`;
          img.loading = "lazy";
          fig.appendChild(img);
          fig.appendChild(el("span", "frame-label", "END"));
          fig.addEventListener("click", () => openShotModal(shot));
          frames.appendChild(fig);
        }
        card.appendChild(frames);
      }

      // Body
      const body = el("div", "shot-body");
      if (shot.dialogue) {
        const dlg = el("p", "shot-dialogue");
        if (shot.speaker && shot.speaker !== "None") {
          dlg.appendChild(el("span", "shot-speaker", shot.speaker));
        }
        dlg.appendChild(document.createTextNode(`“${shot.dialogue}”`));
        body.appendChild(dlg);
      }

      if (shot.prompt) {
        const blk = el("div", "detail-block");
        blk.appendChild(el("span", "detail-label", "Video Prompt"));
        blk.appendChild(el("p", "prompt-text", shot.prompt));
        body.appendChild(blk);
      }

      if (shot.voice_direction) {
        const blk = el("div", "detail-block");
        blk.appendChild(el("span", "detail-label", `Audio Direction · ${shot.audio_source}`));
        blk.appendChild(el("p", "prompt-text", shot.voice_direction));
        body.appendChild(blk);
      }

      const footer = el("div", "shot-footer");
      footer.appendChild(
        el(
          "span",
          "",
          `#${shot.sequence_order ?? "—"} · ${shot.resolution} · ${shot.aspect_ratio}`
        )
      );
      const expandBtn = el("button", "link-btn no-print", "Full Prompt & Frames →");
      expandBtn.type = "button";
      expandBtn.addEventListener("click", () => openShotModal(shot));
      footer.appendChild(expandBtn);
      body.appendChild(footer);

      card.appendChild(body);
      grid.appendChild(card);
    }
  }

  async function init() {
    document.getElementById("print-btn").addEventListener("click", () => window.print());
    document.getElementById("lightbox-close").addEventListener("click", closeLightbox);
    document.getElementById("lightbox-backdrop").addEventListener("click", closeLightbox);
    window.addEventListener("keydown", (e) => {
      if (e.key === "Escape") closeLightbox();
    });

    document.getElementById("shot-search").addEventListener("input", (e) => {
      state.search = e.target.value;
      renderShots();
    });

    state.data = await loadPortfolioData();
    renderHeader(state.data);
    renderHeroVideo(state.data);
    renderStudioDemo(state.data);
    renderPipeline(state.data);
    renderModelComparison(state.data);
    renderStyleExploration(state.data);
    renderTurnarounds();
    renderShotFilters();
    renderShots();
  }

  init().catch((err) => {
    const grid = document.getElementById("shot-grid");
    if (grid) {
      grid.innerHTML = `<p style="color:#fda4af;font-family:monospace;">Failed to load portfolio data: ${err.message}</p>`;
    }
  });
})();
