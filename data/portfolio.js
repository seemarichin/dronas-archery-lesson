window.__PORTFOLIO_DATA__ = {
  "project": "Chronicles of Hastinapur",
  "project_slug": "mahabharata_pipeline_test",
  "episode": "Episode 1: The Eye of the Bird",
  "subtitle": "AI-Assisted 3D Animated Short · Production Portfolio & Technical Lookbook",
  "repo_url": "https://github.com/seemarichin/dronas-archery-lesson",
  "global_prompt_suffix": "All characters have completely smooth, plain, bare, unmarked foreheads with clear skin.",
  "generated_at": "2027-01-01T20:34:21.534592+00:00",
  "stats": {
    "shot_count": 20,
    "active_takes": 20,
    "runtime_sec": 112.2,
    "turnaround_count": 29,
    "style_exploration_count": 2,
    "raw_images_mb": 129.04,
    "optimized_images_mb": 5.89,
    "image_savings_pct": 95.4
  },
  "featured_video": {
    "included": true,
    "path": "assets/video/hastinapur_master_1280x720.mp4",
    "filename": "hastinapur_master_1280x720.mp4",
    "size_mb": 46.24,
    "duration_sec": 112.2,
    "resolution": "1280x720",
    "fps": 30,
    "crossfade_sec": 0.12,
    "shot_count": 20,
    "poster": "assets/refs/motion_graphics/episode_1_title.webp",
    "embed_url": null,
    "placeholder_reason": null
  },
  "studio_demo_video": {
    "included": true,
    "path": "assets/video/pipeline_studio_demo.mp4",
    "poster": "assets/video/pipeline_studio_demo_poster.webp",
    "filename": "pipeline_studio_demo.mp4",
    "size_mb": 6.05,
    "duration_sec": 65.67,
    "resolution": "1280x720",
    "fps": 30,
    "caption": "65-second UI walkthrough of Shot Pipeline Studio: shot grid filtering, take approval, manifest JSON inspection, continuity locking, dry-run validation, and master cut assembly."
  },
  "model_comparison": {
    "shot_id": "sh008_5",
    "title": "Hybrid Model Fallback: 6-Character Ensemble Wide Shot (sh008_5)",
    "caption": "Gemini Omni 1.2 Flash handled 19 of 20 single- and two-character shots cleanly with fast iteration and native voice/foley, while wide ensemble framing with six small faces introduced subtle facial drift. Because the pipeline tracks takes as model-agnostic versioned assets, dropping a Seedance render in as take v007 flowed straight into active approval and FFmpeg assembly with zero code changes.",
    "items": [
      {
        "shot_id": "sh008_5",
        "take": "v006",
        "model_label": "Gemini Omni 1.2 Flash",
        "status_badge": "TAKE v006 · OMNI",
        "is_active": false,
        "path": "assets/video/comparisons/sh008_5_v006_omni.mp4",
        "poster": "assets/video/comparisons/sh008_5_v006_omni_poster.webp",
        "size_mb": 2.24,
        "duration_sec": 5.03,
        "resolution": "1280x720",
        "notes": "With six small simultaneous faces in a wide frame, Omni shifts toward flatter 2D-like shading and introduces subtle eye and mouth drift on the seated princes."
      },
      {
        "shot_id": "sh008_5",
        "take": "v007",
        "model_label": "Seedance (Approved Take)",
        "status_badge": "TAKE v007 · SEEDANCE · ACTIVE",
        "is_active": true,
        "path": "assets/video/comparisons/sh008_5_v007_seedance.mp4",
        "poster": "assets/video/comparisons/sh008_5_v007_seedance_poster.webp",
        "size_mb": 2.62,
        "duration_sec": 4.06,
        "resolution": "1280x720",
        "notes": "Seedance preserves consistent 3D volumetric facial proportions, natural eye-lines, and atmospheric sunbeam depth across all six characters—imported directly as v007 with zero pipeline changes."
      }
    ]
  },
  "video_edit_comparison": {
    "shot_id": "sh011",
    "title": "Surgical Video-to-Video Cleanup: Off-Screen Entrance Artifact Removal (sh011)",
    "caption": "On most shots, 'Clean & Upres Frame' removes unwanted forehead markings on first_frame and last_frame before generation. On sh011 (take v024), however, Guru Drona is completely off-screen in first_frame and turns into side profile in last_frame with the center of his forehead hidden from camera—so keyframe cleanup could not constrain his entrance, and Omni hallucinated a tilak as he walked in. Rather than discarding an approved 8s two-character performance, we ran a turn-by-turn Gemini Omni video edit (previous_interaction_id, ~$0.56 at 720p) to remove the forehead marking in-place and losslessly muxed v024's original dialogue audio onto take v025.",
    "items": [
      {
        "shot_id": "sh011",
        "take": "v024",
        "model_label": "Before — Original Take v024",
        "status_badge": "TAKE v024 · BEFORE EDIT",
        "is_active": false,
        "path": "assets/video/comparisons/sh011_v024_before_edit.mp4",
        "poster": "assets/video/comparisons/sh011_v024_before_edit_poster.webp",
        "size_mb": 4.26,
        "duration_sec": 8.04,
        "resolution": "1280x720",
        "notes": "Guru Drona walks in from off-screen left at 0:01 with a hallucinated forehead tilak, then turns into side profile by last_frame where his forehead center is hidden—preventing keyframe-based 'Clean & Upres Frame' cleanup."
      },
      {
        "shot_id": "sh011",
        "take": "v025",
        "model_label": "After — Omni Video Edit v025",
        "status_badge": "TAKE v025 · OMNI EDIT · ACTIVE",
        "is_active": true,
        "path": "assets/video/comparisons/sh011_v025_omni_edit.mp4",
        "poster": "assets/video/comparisons/sh011_v025_omni_edit_poster.webp",
        "size_mb": 3.98,
        "duration_sec": 8.0,
        "resolution": "1280x720",
        "notes": "Turn-by-turn Gemini Omni video edit (via previous_interaction_id) cleanly removes Drona's forehead tilak across his entire entrance while preserving the exact two-character acting, camera push-in, and lossless v024 audio."
      }
    ]
  },
  "biomechanics_workflow": {
    "shot_id": "sh019",
    "title": "Biomechanics-Driven Motion Prompting: Live-Action Archery Reference (sh019)",
    "caption": "To avoid generic AI motion on Arjuna's arrow release (sh019), I studied live-action archery reference footage to break down the physical timing—full-draw hold, crisp finger release, jawline recoil, and the bowstring shockwave rippling through the hair strands—and translated those beats directly into the shot prompt.",
    "prompt": "Static locked-off tight medium close-up animating the exact scene from the starting image. No camera movement, no zoom, no pan. Arjuna holds his full draw in dead-still concentration for several quiet heartbeats—his eyelids narrowed into focused aiming squint locked sharply on the target off-frame to the upper right, brow slightly lowered and tense, jaw set, with only imperceptible breathing and subtle back-tension micro-expansion as the string rests near his cheek. He maintains this exact tight squint unbroken all the way through the hold and up to the instant of release. Then, with a sudden, crisp release, his drawing fingers snap open cleanly; the bowstring snaps forward with a brief vibration, launching the arrow swiftly off the upper right edge of the frame in a blur. His right drawing hand recoils naturally straight back along his jawline into a clean follow-through, while his left arm and wooden bow hold completely rock-steady and his head remains frozen on the target without flinching. Only after the arrow has left the bow do his squinted eyelids and tense brow open as he watches the shot fly. At the exact moment of release, the shockwave of the bowstring whips his hair visibly: the hair strands at his temples and along his forehead kick forward and flutter noticeably, while the loose dark locks behind his ears and neck bounce and sway with a clear, dynamic follow-through ripple before settling. Golden dust motes disturb slightly in the morning sunbeam. Soundscape: tense ambient stillness, a crisp taut bowstring twang, and a sharp arrow whoosh disappearing off-screen. Stylized 3D feature animation aesthetic, smooth volumetric shading, warm subsurface skin scattering, rich warm lighting, consistent character face.",
    "beats": [
      {
        "step": "01 · FULL-DRAW HOLD",
        "title": "Anchor & Unbroken Squint",
        "observation": "Dead-still concentration at anchor with narrowed aiming squint and subtle back-tension.",
        "prompt_clause": "“Arjuna holds his full draw in dead-still concentration for several quiet heartbeats—his eyelids narrowed into focused aiming squint… He maintains this exact tight squint unbroken all the way through the hold and up to the instant of release.”"
      },
      {
        "step": "02 · CRISP FINGER RELEASE",
        "title": "Finger Snap & Locked Bow Arm",
        "observation": "Drawing fingers snap open cleanly while the bow arm and head stay frozen on target.",
        "prompt_clause": "“With a sudden, crisp release, his drawing fingers snap open cleanly; the bowstring snaps forward with a brief vibration… while his left arm and wooden bow hold completely rock-steady and his head remains frozen on the target without flinching.”"
      },
      {
        "step": "03 · JAWLINE RECOIL",
        "title": "Follow-Through & Delayed Eye-Open",
        "observation": "Drawing hand tracks straight back along the jaw; squinted eyes relax only after the arrow clears.",
        "prompt_clause": "“His right drawing hand recoils naturally straight back along his jawline into a clean follow-through… Only after the arrow has left the bow do his squinted eyelids and tense brow open as he watches the shot fly.”"
      },
      {
        "step": "04 · HAIR SHOCKWAVE",
        "title": "Secondary Bowstring Impulse",
        "observation": "String snap kicks temple strands forward and sends a dynamic follow-through wave behind the ear.",
        "prompt_clause": "“At the exact moment of release, the shockwave of the bowstring whips his hair visibly: the hair strands at his temples and along his forehead kick forward… while the loose dark locks behind his ears and neck bounce and sway with a clear, dynamic follow-through ripple before settling.”"
      }
    ],
    "items": [
      {
        "shot_id": "sh019",
        "take": "ref",
        "media_type": "gif",
        "model_label": "Live-Action Archery Reference",
        "status_badge": "LIVE-ACTION REF · BIOMECHANICS STUDY",
        "is_active": false,
        "path": "assets/video/comparisons/sh019_archer_ref.gif",
        "poster": "assets/video/comparisons/sh019_archer_ref_poster.webp",
        "size_mb": 2.75,
        "duration_sec": 6.47,
        "resolution": "426x240",
        "notes": "High-speed recurve archery reference studied to isolate physical release mechanics: unbroken aiming squint at full-draw anchor, crisp finger snap, straight-back jawline follow-through, and the bowstring shockwave whipping loose hair strands."
      },
      {
        "shot_id": "sh019",
        "take": "v011",
        "media_type": "video",
        "model_label": "Gemini Omni 1.2 Flash (Approved Take)",
        "status_badge": "TAKE v011 · OMNI · ACTIVE",
        "is_active": true,
        "path": "assets/video/comparisons/sh019_v011_omni.mp4",
        "poster": "assets/video/comparisons/sh019_v011_omni_poster.webp",
        "size_mb": 1.4,
        "duration_sec": 4.03,
        "resolution": "1280x720",
        "notes": "Pinned between sh017_start.jpeg and sh019_end.png, Omni executes the dead-still aiming squint, crisp finger snap, straight-back jawline recoil, delayed post-release eye-open, and temple/neck hair ripple in a single pass with native bowstring twang foley."
      }
    ]
  },
  "pipeline_architecture": [
    {
      "module": "manifest.json",
      "role": "Declarative Shot Ledger",
      "summary": "Single source of truth defining sequence_order, reusable character voice profiles, dialogue, start/end keyframe continuity, and per-shot video prompts, guarded by Pydantic v2 validation.",
      "highlights": [
        "20 sequenced shots",
        "SHA-256 content-addressed caching",
        "Global prompt continuity suffix"
      ]
    },
    {
      "module": "comfy_worker.py",
      "role": "Deterministic ComfyUI Automation",
      "summary": "Headless API worker patching LoadImage, KSampler seeds, and UltraSharp 4x video upscaling nodes (1920x1080 Lanczos) with idempotent ffprobe resolution checks.",
      "highlights": [
        "Locked deterministic seeds",
        "Idempotent 1080p UltraSharp upres",
        "Atomic file + JSON sidecar writes"
      ]
    },
    {
      "module": "assemble.py",
      "role": "FFmpeg Master Cut & Review Reel",
      "summary": "Normalizes mixed-resolution takes to 1280x720 (setsar=1, yuv420p) with EBU R128 loudnorm and chains sample-accurate 0.12s xfade + acrossfade transitions across every cut.",
      "highlights": [
        "1280x720 / 30fps / yuv420p normalization",
        "0.12s xfade + acrossfade smoothing",
        "Sample-accurate A/V sync + sidecar"
      ]
    },
    {
      "module": "pytest",
      "role": "Automated Pipeline Verification",
      "summary": "Fast offline test suite locking down duration clamping, cost estimation, take versioning, manifest schema validation, Comfy node patching, keyframe cleaning, and FFmpeg assembly.",
      "highlights": [
        "73+ automated tests",
        "Mocked API & real FFmpeg integration checks",
        "Zero paid API calls during CI"
      ]
    }
  ],
  "style_exploration": {
    "title": "Visual Development: Vintage Chandamama Style Exploration",
    "caption": "These editorial cover explorations helped establish the golden-hour color palette, character silhouettes, and dramatic forest staging before transitioning to the stylized 3D volumetric look.",
    "items": [
      {
        "id": "chandama_style_v001",
        "label": "Concept Cover v001 — October 1983 Edition",
        "edition": "OCT 1983",
        "path": "assets/exploration/styles/chandama_style_v001.webp"
      },
      {
        "id": "chandama_style_v002",
        "label": "Concept Cover v002 — November 1985 Edition",
        "edition": "NOV 1985",
        "path": "assets/exploration/styles/chandama_style_v002.webp"
      }
    ]
  },
  "turnarounds": {
    "characters": [
      {
        "id": "Arjun_front",
        "label": "Arjun Front",
        "group": "Characters",
        "path": "assets/refs/characters/Arjun_front.webp"
      },
      {
        "id": "arjuna_hero_pose",
        "label": "Arjuna Hero Pose",
        "group": "Characters",
        "path": "assets/refs/characters/arjuna_hero_pose.webp"
      },
      {
        "id": "arjuna_turnaround",
        "label": "Arjuna Turnaround",
        "group": "Characters",
        "path": "assets/refs/characters/arjuna_turnaround.webp"
      },
      {
        "id": "Bhima_front",
        "label": "Bhima Front",
        "group": "Characters",
        "path": "assets/refs/characters/Bhima_front.webp"
      },
      {
        "id": "bhima_hero_pose",
        "label": "Bhima Hero Pose",
        "group": "Characters",
        "path": "assets/refs/characters/bhima_hero_pose.webp"
      },
      {
        "id": "bhima_turnaround",
        "label": "Bhima Turnaround",
        "group": "Characters",
        "path": "assets/refs/characters/bhima_turnaround.webp"
      },
      {
        "id": "Drona_front",
        "label": "Drona Front",
        "group": "Characters",
        "path": "assets/refs/characters/Drona_front.webp"
      },
      {
        "id": "drona_hero_pose",
        "label": "Drona Hero Pose",
        "group": "Characters",
        "path": "assets/refs/characters/drona_hero_pose.webp"
      },
      {
        "id": "guru_drona_turnaround",
        "label": "Guru Drona Turnaround",
        "group": "Characters",
        "path": "assets/refs/characters/guru_drona_turnaround.webp"
      },
      {
        "id": "Nakula_front",
        "label": "Nakula Front",
        "group": "Characters",
        "path": "assets/refs/characters/Nakula_front.webp"
      },
      {
        "id": "nakula_sahadeva_hero_pose",
        "label": "Nakula Sahadeva Hero Pose",
        "group": "Characters",
        "path": "assets/refs/characters/nakula_sahadeva_hero_pose.webp"
      },
      {
        "id": "nakula_turnaround",
        "label": "Nakula Turnaround",
        "group": "Characters",
        "path": "assets/refs/characters/nakula_turnaround.webp"
      },
      {
        "id": "Sahadeva_front",
        "label": "Sahadeva Front",
        "group": "Characters",
        "path": "assets/refs/characters/Sahadeva_front.webp"
      },
      {
        "id": "sahadeva_turnaround",
        "label": "Sahadeva Turnaround",
        "group": "Characters",
        "path": "assets/refs/characters/sahadeva_turnaround.webp"
      },
      {
        "id": "Yudhishthira_front",
        "label": "Yudhishthira Front",
        "group": "Characters",
        "path": "assets/refs/characters/Yudhishthira_front.webp"
      },
      {
        "id": "yudhishthira_hero_pose",
        "label": "Yudhishthira Hero Pose",
        "group": "Characters",
        "path": "assets/refs/characters/yudhishthira_hero_pose.webp"
      },
      {
        "id": "yudhishthira_turnaround",
        "label": "Yudhishthira Turnaround",
        "group": "Characters",
        "path": "assets/refs/characters/yudhishthira_turnaround.webp"
      }
    ],
    "props": [
      {
        "id": "arrow",
        "label": "Arrow",
        "group": "Props",
        "path": "assets/refs/props/arrow.webp"
      },
      {
        "id": "bow",
        "label": "Bow",
        "group": "Props",
        "path": "assets/refs/props/bow.webp"
      },
      {
        "id": "wooden_bird",
        "label": "Wooden Bird",
        "group": "Props",
        "path": "assets/refs/props/wooden_bird.webp"
      },
      {
        "id": "wooden_bird_left_eye",
        "label": "Wooden Bird Left Eye",
        "group": "Props",
        "path": "assets/refs/props/wooden_bird_left_eye.webp"
      },
      {
        "id": "wooden_bird_right_eye",
        "label": "Wooden Bird Right Eye",
        "group": "Props",
        "path": "assets/refs/props/wooden_bird_right_eye.webp"
      }
    ],
    "environments": [
      {
        "id": "banyan_forest",
        "label": "Banyan Forest",
        "group": "Environments",
        "path": "assets/refs/environments/banyan_forest.webp"
      },
      {
        "id": "banyan_forest_tunnel",
        "label": "Banyan Forest Tunnel",
        "group": "Environments",
        "path": "assets/refs/environments/banyan_forest_tunnel.webp"
      },
      {
        "id": "hastinapur_sunrise",
        "label": "Hastinapur Sunrise",
        "group": "Environments",
        "path": "assets/refs/environments/hastinapur_sunrise.webp"
      }
    ],
    "motion_graphics": [
      {
        "id": "end_credits",
        "label": "End Credits",
        "group": "Motion Graphics",
        "path": "assets/refs/motion_graphics/end_credits.webp"
      },
      {
        "id": "episode_1_establishing",
        "label": "Episode 1 Establishing",
        "group": "Motion Graphics",
        "path": "assets/refs/motion_graphics/episode_1_establishing.webp"
      },
      {
        "id": "episode_1_title",
        "label": "Episode 1 Title",
        "group": "Motion Graphics",
        "path": "assets/refs/motion_graphics/episode_1_title.webp"
      },
      {
        "id": "title",
        "label": "Title",
        "group": "Motion Graphics",
        "path": "assets/refs/motion_graphics/title.webp"
      }
    ]
  },
  "shots": [
    {
      "shot_id": "sh002",
      "sequence_order": 1,
      "title": "Kingdom Establishing & Aerial Sunrise (Hastinapur)",
      "category": "dialogue",
      "timecode": "00:00 - 00:04",
      "speaker": "Narrator",
      "dialogue": "In the golden kingdom of Hastinapur, five young brothers train to become legends.",
      "prompt": "Slow, majestic aerial drone glide forward over the sunlit banyan canopy toward the grand golden sandstone palace of Hastinapur. Banners ripple gently in the morning breeze, birds glide across the golden sunbeams, drifting morning mist catches the warm light. Soundscape: soft rushing morning wind, a single distant resonant temple bell chime, a short, complete adventurous bamboo flute and dhol phrase that builds and resolves cleanly on a final decisive drum hit and sustained flute note at the end of the clip, and a bright, confident, upbeat 11-year-old storyteller voice in a warm animated-adventure tone, clear and playful without sounding rushed, saying: 'In the golden kingdom of Hastinapur, five young brothers train to become legends.' Stylized 3D feature animation aesthetic, smooth volumetric shading, warm subsurface skin scattering, rich warm lighting.",
      "duration_sec": 4,
      "resolution": "720p",
      "aspect_ratio": "16:9",
      "audio_source": "omni_native",
      "voice_direction": "Bright, confident, upbeat 11-year-old storyteller voice in a warm animated-adventure tone, clear and playful without sounding rushed.",
      "audio_notes": "VO intentionally coupled with native wind, temple bell, and resolved bansuri/dhol phrase in Omni.",
      "notes": "Establishing aerial; scale & lighting foundation.",
      "first_frame": "assets/refs/environments/hastinapur_sunrise.webp",
      "last_frame": null,
      "active_take": {
        "take": "v003",
        "approved": false,
        "duration_sec": 10,
        "resolution": "720p",
        "input_hash": "b70aa6441c3d",
        "generated_at": "2026-12-24T07:03:32.476206+00:00"
      }
    },
    {
      "shot_id": "sh003",
      "sequence_order": 2,
      "title": "Character Card: Yudhishthira (Intro Animation)",
      "category": "character_cards",
      "timecode": "00:04 - 00:08",
      "speaker": "Narrator",
      "dialogue": "Yudhishthira, the Just.",
      "prompt": "Stylized slow-motion character-select animation. Lock the character's exact facial features and clean, bare, unmarked forehead from the starting frame throughout the entire clip. Subtle, confident camera push-in (very slight zoom) toward the character on the right side of the frame while keeping their face and pose crisp and rock-steady. Gentle dramatic wind ripples their hair and fabric in slow motion as glowing golden dust motes and drifting banyan leaves swirl smoothly across the background. Subtle blink and slight confident tilt of the chin, holding their hero expression. Clean negative space remains open on the left side of the frame. Soundscape: gentle shimmering chime whoosh, faint breeze, subtle flute hold underneath, and a bright, confident, upbeat 11-year-old storyteller voice in a warm animated-adventure tone, clear and playful without sounding rushed, saying: 'Yudhishthira… the just.' Stylized 3D feature animation aesthetic, smooth volumetric shading, warm subsurface skin scattering, rich warm lighting.",
      "duration_sec": 4,
      "resolution": "720p",
      "aspect_ratio": "16:9",
      "audio_source": "omni_native",
      "voice_direction": "Bright, confident, upbeat 11-year-old storyteller voice in a warm animated-adventure tone, clear and playful without sounding rushed.",
      "audio_notes": "VO intentionally coupled with native shimmering chime whoosh, faint breeze, and subtle flute hold in Omni.",
      "notes": "UI framing: character intro card. Clean negative space on left for title overlay.",
      "first_frame": "assets/refs/characters/yudhishthira_hero_pose.webp",
      "last_frame": "assets/shots/sh003_end.webp",
      "active_take": {
        "take": "v005",
        "approved": false,
        "duration_sec": 4,
        "resolution": "720p",
        "input_hash": "992161e81c53",
        "generated_at": "2026-12-24T07:51:36.784893+00:00"
      }
    },
    {
      "shot_id": "sh004",
      "sequence_order": 3,
      "title": "Character Card: Bhima (Intro Animation)",
      "category": "character_cards",
      "timecode": "00:08 - 00:14",
      "speaker": "Narrator",
      "dialogue": "Bhima, the Mighty.",
      "prompt": "Stylized slow-motion character-select animation. Lock the character's exact facial features and clean, bare, unmarked forehead from the starting frame throughout the entire clip. Subtle, confident camera push-in (very slight zoom) toward the character on the right side of the frame while keeping their face and pose crisp and rock-steady. Gentle dramatic wind ripples their hair and fabric in slow motion as glowing golden dust motes and drifting banyan leaves swirl smoothly across the warm amber daylight background. Subtle blink and broad confident grin, hands on hips, holding their hero expression. Clean negative space remains open on the left side of the frame. Soundscape: deep warm wooden drum thump, subtle whoosh, faint breeze, and a bright, confident, upbeat 11-year-old storyteller voice in a warm animated-adventure tone, clear and playful without sounding rushed, saying: 'Bhima… the mighty.' Stylized 3D feature animation aesthetic, smooth volumetric shading, warm subsurface skin scattering, rich warm lighting.",
      "duration_sec": 6,
      "resolution": "720p",
      "aspect_ratio": "16:9",
      "audio_source": "omni_native",
      "voice_direction": "Bright, confident, upbeat 11-year-old storyteller voice in a warm animated-adventure tone, clear and playful without sounding rushed.",
      "audio_notes": "VO intentionally coupled with native deep warm wooden drum thump, subtle whoosh, and faint breeze in Omni.",
      "notes": "UI framing: character intro card. Clean negative space on left for title overlay.",
      "first_frame": "assets/refs/characters/bhima_hero_pose.webp",
      "last_frame": null,
      "active_take": {
        "take": "v003",
        "approved": false,
        "duration_sec": 6,
        "resolution": "720p",
        "input_hash": "03272100b5ce",
        "generated_at": "2026-12-24T21:34:09.971720+00:00"
      }
    },
    {
      "shot_id": "sh005",
      "sequence_order": 4,
      "title": "Character Card: Arjuna (Intro Animation)",
      "category": "character_cards",
      "timecode": "00:14 - 00:19",
      "speaker": "Arjuna",
      "dialogue": "Arjuna… the focused.",
      "prompt": "Stylized slow-motion character-select animation. Lock the character's exact facial features and clean, bare, unmarked forehead from the starting frame throughout the entire clip. Subtle, confident camera push-in (very slight zoom) toward Arjuna on the right side of the frame while keeping his drawn recurve bow steady. Arjuna looks directly at the camera with clear, determined eyes, opens his mouth naturally with accurate lip-sync, and speaks aloud in a bright, confident, upbeat 11-year-old boy's voice in a warm animated-adventure tone, clear and playful without sounding rushed: 'Arjuna… the focused.' Gentle wind ripples his hair and fabric as glowing golden dust motes and cool blue-and-gold light shafts swirl smoothly across the background. Subtle blink and slight confident nod after speaking. Clean negative space remains open on the left side of the frame. Subtle soundscape underneath: gentle shimmering chime whoosh, faint breeze, and soft flute hold. Stylized 3D feature animation aesthetic, smooth volumetric shading, warm subsurface skin scattering, rich warm lighting.",
      "duration_sec": 5,
      "resolution": "720p",
      "aspect_ratio": "16:9",
      "audio_source": "omni_native",
      "voice_direction": "Calm, quiet, deeply focused young prince's voice, steady, composed, and serene.",
      "audio_notes": "Arjuna speaks his own intro line on camera over a subtle chime whoosh, faint breeze, and flute hold.",
      "notes": "UI framing: character intro card. Clean negative space on left for title overlay.",
      "first_frame": "assets/shots/sh005_start.webp",
      "last_frame": "assets/shots/sh005_end.webp",
      "active_take": {
        "take": "v006",
        "approved": false,
        "duration_sec": 5,
        "resolution": "720p",
        "input_hash": "444952e511e1",
        "generated_at": "2026-12-24T22:12:29.629743+00:00"
      }
    },
    {
      "shot_id": "sh006",
      "sequence_order": 5,
      "title": "Character Card: Nakula & Sahadeva (Intro Animation)",
      "category": "character_cards",
      "timecode": "00:19 - 00:25",
      "speaker": "Narrator",
      "dialogue": "Nakula and Sahadeva… swift and sharp.",
      "prompt": "Stylized slow-motion character-select animation. Lock the characters' exact facial features and completely smooth, plain, bare, unmarked foreheads with clear skin—no tilak—from the starting frame throughout the entire clip. Subtle, confident camera push-in (very slight zoom) toward the characters on the right side of the frame while keeping their faces and pose crisp and rock-steady. Dual character intro card on emerald forest bokeh; the twins stand back-to-back in matching green dhotis (one holding a scroll), smiling. Gentle dramatic wind ripples their hair and fabric in slow motion as glowing golden dust motes and drifting banyan leaves swirl smoothly across the background. Subtle blink and slight confident tilt of the chin, holding their hero expressions. Clean negative space remains open on the left side of the frame. Soundscape: quick airy dual whoosh and light energetic chime, faint breeze, and a bright, confident, upbeat 11-year-old storyteller voice in a warm animated-adventure tone, clear and playful without sounding rushed: 'Nakula and Sahadeva… swift and sharp.' Stylized 3D feature animation aesthetic, smooth volumetric shading, warm subsurface skin scattering, rich warm lighting.",
      "duration_sec": 6,
      "resolution": "720p",
      "aspect_ratio": "16:9",
      "audio_source": "omni_native",
      "voice_direction": "Bright, confident, upbeat 11-year-old storyteller voice in a warm animated-adventure tone, clear and playful without sounding rushed.",
      "audio_notes": "VO intentionally coupled with native quick airy dual whoosh, light energetic chime, and faint breeze in Omni.",
      "notes": "UI framing: dual character intro card. Clean negative space on left for title overlay.",
      "first_frame": "assets/refs/characters/nakula_sahadeva_hero_pose.webp",
      "last_frame": null,
      "active_take": {
        "take": "v001",
        "approved": false,
        "duration_sec": 6,
        "resolution": "720p",
        "input_hash": "8df9632824b9",
        "generated_at": "2026-12-24T22:30:29.030146+00:00"
      }
    },
    {
      "shot_id": "sh007",
      "sequence_order": 6,
      "title": "Episode 1 Title Card (The Eye of the Bird)",
      "category": "title_cards",
      "timecode": "00:25 - 00:32",
      "speaker": "Narrator",
      "dialogue": "Episode One: The Eye of the Bird.",
      "prompt": "Stylized 3D animated title card reveal. Lock the exact title typography, composition, and warm golden lighting from the starting frame throughout the entire clip. Very subtle, slow cinematic camera push-in toward the center of the title card. Gentle warm golden sunbeams, drifting banyan leaves, and glowing dust motes float smoothly across the frame in slow motion without obscuring the text. Subtle shimmer passes softly across the title lettering while keeping it crisp, legible, and rock-steady. Soundscape: gentle warm flute swell, soft shimmering chime, faint forest breeze, and a bright, confident, upbeat 11-year-old storyteller voice in a warm animated-adventure tone, clear and playful without sounding rushed, saying: 'Episode One… The Eye of the Bird.' Stylized 3D feature animation aesthetic, smooth volumetric shading, warm subsurface skin scattering, rich warm lighting.",
      "duration_sec": 7,
      "resolution": "720p",
      "aspect_ratio": "16:9",
      "audio_source": "omni_native",
      "voice_direction": "Bright, confident, upbeat 11-year-old storyteller voice in a warm animated-adventure tone, clear and playful without sounding rushed.",
      "audio_notes": "VO intentionally coupled with native warm flute swell, soft shimmering chime, and faint forest breeze in Omni.",
      "notes": "Episode 1 title card transition using episode_1_title.jpeg as the starting frame.",
      "first_frame": "assets/refs/motion_graphics/episode_1_title.webp",
      "last_frame": null,
      "active_take": {
        "take": "v002",
        "approved": false,
        "duration_sec": 7,
        "resolution": "720p",
        "input_hash": "6bae1d7b906d",
        "generated_at": "2026-12-30T01:41:49.540615+00:00"
      }
    },
    {
      "shot_id": "sh008",
      "sequence_order": 7,
      "title": "Kingdom Establishing & Aerial Glide (Hastinapur)",
      "category": "title_cards",
      "timecode": "00:32 - 00:40",
      "speaker": "",
      "dialogue": "",
      "prompt": "High-altitude wide bird's-eye establishing shot, keeping the camera locked at the distant aerial vantage point of the starting image with only a very slow, subtle push-in (no dive, no descent toward the ground, no close-up, no cut). The entire sunlit banyan forest, river, and distant golden sandstone palace of Hastinapur remain in wide view. Down in the clearing beneath the great banyan tree, the tiny distant figures of the elderly guru and the five young brothers stay small and far away—showing only subtle, natural silhouette-scale motion as they shift their weight, slightly raise their arms and wooden bows, and turn gently while training together. No detailed facial close-ups. Banners ripple gently in the morning breeze, birds glide across the golden sunbeams, and drifting morning mist catches the warm light. Soundscape: soft rushing morning wind, a single distant resonant temple bell chime, and a short, complete adventurous bamboo flute and dhol phrase that builds and resolves cleanly on a final decisive drum hit and sustained flute note at the end of the clip. No dialogue, no voiceover. Stylized 3D feature animation aesthetic, smooth volumetric shading, warm subsurface skin scattering, rich warm lighting.",
      "duration_sec": 8,
      "resolution": "720p",
      "aspect_ratio": "16:9",
      "audio_source": "omni_native",
      "voice_direction": "",
      "audio_notes": "No dialogue or VO. Soft rushing morning wind, a distant temple bell chime, and a bamboo flute and dhol phrase resolving on a decisive drum hit.",
      "notes": "Establishing aerial using episode_1_establishing.jpeg as the starting frame. Spatial continuity pass.",
      "first_frame": "assets/refs/motion_graphics/episode_1_establishing.webp",
      "last_frame": null,
      "active_take": {
        "take": "v004",
        "approved": false,
        "duration_sec": 8,
        "resolution": "720p",
        "input_hash": "ecfab5515952",
        "generated_at": "2026-12-29T06:05:29.736965+00:00"
      }
    },
    {
      "shot_id": "sh008_5",
      "sequence_order": 8,
      "title": "Banyan Clearing Introduction (A Simple Test)",
      "category": "title_cards",
      "timecode": "00:40 - 00:45",
      "speaker": "Guru Drona",
      "dialogue": "Today, my boys, a simple test.",
      "prompt": "Completely locked-off tripod wide shot in the sunlit ancient banyan and bamboo forest clearing beside the gentle stream, zero camera movement, zero pan, zero zoom. All six characters remain seated on the mossy rocks and fallen log in their exact starting positions from the first frame. Elderly Guru Drona sits calmly on the left beneath the massive banyan tree, holding his crooked wooden staff in his right hand, gently gesturing with his raised left hand and nodding as he begins to speak to the princes. Beside him, Yudhishthira sits upright on a flat rock listening attentively with a soft smile, hands resting together in his lap; Bhima sits relaxed on a mossy boulder with his left arm resting on the fallen log, smiling cheerfully and subtly shifting his weight; Arjuna sits calmly on a stepping stone by the stream with his wooden bow resting across his lap, gently adjusting his grip on the bow; on the right beside the tall bamboo grove, Nakula sits smiling attentively with his hands folded, and Sahadeva sits beside him holding his rolled palm-leaf scroll. Keep all character designs, 3D volumetric shading, smooth subsurface skin texture, clothing, jewelry, bows/quivers resting against the rocks, and smooth, bare unmarked foreheads completely consistent with the starting frame. Only natural, subtle breathing, blinking, small head turns toward Guru Drona, and gentle hand gestures—no standing up, no walking, no dramatic repositioning. Soft golden morning sunbeams cut diagonally through the mist and canopy with gently drifting dust motes, gentle ripples gliding across the shallow stream, and a subtle breeze moving the hanging vines, banyan leaves, and bamboo foliage. Soundscape: gentle forest breeze, rustling leaves, soft rippling stream, and a calm, warm elderly guru's voice saying softly: 'Today, my boys, a simple test.' Stylized 3D feature animation aesthetic, smooth volumetric shading, warm subsurface skin scattering, rich warm golden-hour morning lighting.",
      "duration_sec": 5,
      "resolution": "720p",
      "aspect_ratio": "16:9",
      "audio_source": "omni_native",
      "voice_direction": "Warm, resonant elderly mentor voice, calm, measured, and authoritative with gentle gravity.",
      "audio_notes": "Guru Drona's introductory line coupled with soft birdsong, gentle forest breeze, and rustling leaves.",
      "notes": "5s locked-off wide shot introducing the seated clearing beat before the archery lineup (sh009). Set video.first_frame once the starting frame image is placed in refs/shots/.",
      "first_frame": "assets/shots/sh008_5_start.webp",
      "last_frame": "assets/shots/sh008_5_end.webp",
      "active_take": {
        "take": "v007",
        "approved": true,
        "duration_sec": 4,
        "resolution": "720p",
        "input_hash": "cd792c3216b2",
        "generated_at": "2026-12-30T23:41:39.339788+00:00"
      }
    },
    {
      "shot_id": "sh009",
      "sequence_order": 9,
      "title": "Lineup & Challenge Setup (Shot 1)",
      "category": "dialogue",
      "timecode": "00:45 - 00:51",
      "speaker": "Guru Drona",
      "dialogue": "Strike the wooden bird's right eye. First… tell me what you see.",
      "prompt": "Smooth, cinematic push-in and subtle tilt-up starting from the dramatic golden-hour backlit wide shot of the ancient banyan forest clearing and gliding steadily toward the tight close-up of the painted carved wooden bird perched on the mossy upper-right branch. In the opening wide frame, Guru Drona stands on the left holding his crooked wooden staff and pointing upward toward the bird while the five young brothers stand in a clean line holding their drawn wooden bows steady and angled toward the upper right. All six figures remain strongly backlit with warm golden rim-lighting along their edges so facial details stay softly in shadow and their silhouettes stay crisp and steady—zero warping, no sudden movement. As the camera pushes smoothly upward along the glowing diagonal morning sunbeams past the hanging vines and leaves, it settles cleanly onto the exact ending close-up of the completely still carved wooden bird rim-lit in golden bokeh and drifting dust motes. Subtle breeze gently moves only the hanging vines and foliage. Bird remains completely motionless. Soundscape: soft morning birdsong, gentle rustling leaves, faint wooden creak of taut bowstrings, and a calm, warm elderly mentor voice saying: 'Strike the wooden bird's right eye. First… tell me what you see.' Stylized 3D feature animation aesthetic, smooth volumetric shading, warm subsurface skin scattering, rich warm backlit golden lighting.",
      "duration_sec": 6,
      "resolution": "720p",
      "aspect_ratio": "16:9",
      "audio_source": "omni_native",
      "voice_direction": "Warm, resonant elderly mentor voice, calm, measured, and authoritative with gentle gravity.",
      "audio_notes": "Guru Drona's line coupled with soft morning birdsong, gentle rustling leaves, and faint wooden creak of taut bowstrings.",
      "notes": "Backlit golden-hour wide silhouette start frame pushing smoothly into the zoomed-in carved wooden bird end frame.",
      "first_frame": "assets/shots/sh009_start_2.webp",
      "last_frame": "assets/shots/sh009_end.webp",
      "active_take": {
        "take": "v010",
        "approved": false,
        "duration_sec": 6,
        "resolution": "720p",
        "input_hash": "1012bbfe7220",
        "generated_at": "2026-12-30T00:52:12.810518+00:00"
      }
    },
    {
      "shot_id": "sh011",
      "sequence_order": 10,
      "title": "Yudhishthira & Guru Drona Continuous Two-Shot",
      "category": "dialogue",
      "timecode": "00:51 - 00:59",
      "speaker": "Yudhishthira & Guru Drona",
      "dialogue": "I see the tree, the branches and the leaves. / You see too much. Step aside.",
      "prompt": "Continuous 8-second shot in the sunlit ancient banyan forest clearing, stylized 3D animated feature film aesthetic with smooth volumetric shading and golden morning sunbeams. In the first half (0–4s), hold a steady medium close-up on Yudhishthira on the right as he holds his drawn wooden bow and arrow toward the upper right, eyes glancing wide across the canopy as he speaks clearly: 'I see the tree, the branches and the leaves.' While he finishes speaking, elderly Guru Drona calmly steps into the left side of the frame holding his crooked wooden staff in his left hand and comes to a stop looking attentively at Yudhishthira. In the second half (4–8s), the camera transitions into a smooth, slow cinematic push-in (gentle dolly zoom-in) to tighten the framing on both characters. Drona gives a slight, calm nod and speaks gently yet firmly in a measured, wise elderly mentor voice: 'You see too much. Step aside.' His lips move naturally with the dialogue while his eyes remain fixed on Yudhishthira. Throughout Drona's line, Yudhishthira holds his steady stance and slight, attentive smile without reacting yet. Only after Drona finishes the last word 'aside,' as the push-in lands on the tighter chest-and-waist-up close-up, Yudhishthira's smile slowly fades in quiet surprise; a soft, disappointed expression settles over his face, his gaze lowers slightly, and his shoulders droop as he gently relaxes his stance. Soft morning breeze sways the background leaves and golden dust motes drift through the sunbeams. Soundscape: soft morning birdsong, gentle footsteps on the forest floor as Drona enters, faint wooden creak of the bowstring, and rustling leaves.",
      "duration_sec": 8,
      "resolution": "720p",
      "aspect_ratio": "16:9",
      "audio_source": "omni_native",
      "voice_direction": "",
      "audio_notes": "8s continuous two-beat dialogue shot; Yudhishthira speaks first (0–4s) as Drona enters, then Drona replies (4–8s) as the camera pushes in to Yudhishthira's reaction.",
      "notes": "Merged sh011 + sh012 into one continuous 8s take (sh011_start.png -> sh012_end_2.jpeg) for seamless lighting, motion, and performance continuity.",
      "first_frame": "assets/shots/sh011_start.webp",
      "last_frame": "assets/shots/sh012_end_2.webp",
      "active_take": {
        "take": "v025",
        "approved": true,
        "duration_sec": 8,
        "resolution": "720p",
        "input_hash": "61e23f12aa0e",
        "generated_at": "2026-12-31T20:57:02.508528+00:00"
      }
    },
    {
      "shot_id": "sh012",
      "sequence_order": 11,
      "title": "Bhima & Guru Drona Continuous Two-Shot",
      "category": "dialogue",
      "timecode": "00:59 - 01:08",
      "speaker": "Bhima & Guru Drona",
      "dialogue": "I see the huge banyan tree, the blue sky, and… the whole bird! / Lower your bow, Bhima.",
      "prompt": "Continuous 9-second static locked-off shot in the sunlit ancient banyan forest clearing, stylized 3D animated feature film aesthetic with smooth volumetric shading, rich warm golden morning lighting, and shallow depth of field. No camera movement, no zoom, no pan. In the first half (0–5.5s), Bhima stands on the right holding both hands firmly on his raised wooden bow and nocked arrow, tilting his head slightly as his eyes wander cheerfully across the canopy while speaking warmly: 'I see the huge banyan tree, the blue sky, and… the whole bird!' In the left foreground, elderly Guru Drona remains steady with his back and right profile partially to the camera, holding his single wooden staff in his right hand, watching Bhima attentively. After a brief half-second pause (5.5–9s), Drona keeps his eyes on Bhima, gives an amused, gentle shake of his head, and speaks warmly: 'Lower your bow, Bhima.' As he speaks, Drona reaches out with his free left hand toward the right side of the frame to give Bhima a gentle, reassuring tap on the shoulder (or stops just shy of touching if needed for clean arm geometry). Bhima holds his cheerful, hopeful smile and drawn bow right until Drona speaks and taps him—then his smile drops into a sad, deflated frown, his eyebrows dip, his shoulders droop, and he slowly relaxes and lowers his wooden recurve bow and arrow. Both characters have completely smooth, plain, bare, unmarked foreheads with clear skin—no tilak. Keep the wooden bow and nocked arrow fully visible and held firmly in Bhima's hands throughout the clip. Subtle blinking, calm breathing, gentle morning breeze swaying the banyan leaves, and golden dust motes drifting through the diagonal sunbeams. Soundscape: soft birdsong, rustling leaves, gentle forest ambience.",
      "duration_sec": 9,
      "resolution": "720p",
      "aspect_ratio": "16:9",
      "audio_source": "omni_native",
      "voice_direction": "",
      "audio_notes": "9s continuous locked-off two-beat dialogue shot; Bhima speaks first (0–5.5s), brief pause, then Drona speaks 'Lower your bow, Bhima.' and lowers Bhima's confidence.",
      "notes": "Merged sh013 + sh014 into one continuous 9s take (sh013_start.png -> sh014_end.png) for seamless lighting, motion, and performance continuity.",
      "first_frame": "assets/shots/sh012_start.webp",
      "last_frame": "assets/shots/sh014_end.webp",
      "active_take": {
        "take": "v026",
        "approved": false,
        "duration_sec": 9,
        "resolution": "720p",
        "input_hash": "ea3e405bdeb2",
        "generated_at": "2026-12-31T21:12:46.813416+00:00"
      }
    },
    {
      "shot_id": "sh015",
      "sequence_order": 12,
      "title": "Nakula & Sahadeva Two-Shot",
      "category": "dialogue",
      "timecode": "01:08 - 01:16",
      "speaker": "Nakula, Sahadeva & Guru Drona",
      "dialogue": "I see the swaying branches, the golden light, and the bird! / Oh! And I see a little butterfly! / Step back, my boys.",
      "prompt": "Static locked-off medium shot animating the exact scene from the starting image. No camera movement, no zoom, no pan. Keep both speakers distinct and in order: First, only the twin in the middle speaks while glancing up at the canopy, saying: 'I see the swaying branches, the golden light, and the bird!' He finishes his entire line including 'and the bird' before the second twin speaks. Next, only the twin on the far right quickly looks off-screen toward the upper edge of the frame and chimes in brightly: 'Oh! And I see a little butterfly!' Do not have the second twin mention the bird, and do not show any butterfly or insect in the frame—the moment is purely suggestive through his gaze and expression. Then Guru Drona walks forward from the left holding his single wooden staff, stops, gives a brief amused shake of his head, raises his free palm, and says: 'Step back, my boys.' On his gesture, both twins blink in unison and gently relax their shoulders while keeping both hands firmly on their wooden bows and nocked arrows throughout the entire clip. All characters have completely smooth, plain, bare, unmarked foreheads with clear skin—no tilak. Subtle blinking, calm breathing, gentle morning breeze, and floating dust motes. Soundscape: soft birdsong, rustling leaves, gentle footsteps on the forest floor. Stylized 3D feature animation aesthetic, smooth volumetric shading, warm subsurface skin scattering, rich warm lighting.",
      "duration_sec": 8,
      "resolution": "720p",
      "aspect_ratio": "16:9",
      "audio_source": "omni_native",
      "voice_direction": "",
      "audio_notes": "Three-beat dialogue sequence coupled with soft birdsong, rustling leaves, and gentle footsteps on the forest floor.",
      "notes": "Locked-off shot using sh015_start; first twin gets 'and the bird!', second twin gets only 'Oh! And I see a little butterfly!' (off-screen/suggestive).",
      "first_frame": "assets/shots/sh015_start.webp",
      "last_frame": "assets/shots/sh015_end.webp",
      "active_take": {
        "take": "v004",
        "approved": false,
        "duration_sec": 8,
        "resolution": "720p",
        "input_hash": "106c1df9483e",
        "generated_at": "2026-12-25T01:40:40.901484+00:00"
      }
    },
    {
      "shot_id": "sh016",
      "sequence_order": 13,
      "title": "Guru Drona Focus (Now Arjuna)",
      "category": "dialogue",
      "timecode": "01:16 - 01:22",
      "speaker": "Guru Drona",
      "dialogue": "Now Arjuna… what do you see?",
      "prompt": "Camera transition from start to end frame focusing on Guru Drona. The twins' foreheads remain completely smooth, plain, bare, and unmarked—no tilak—matching the reference image. Drona also has a completely smooth, plain, bare, unmarked forehead. Drona takes a quiet, deliberate pause (0–2.5s) with natural subtle breathing, a slow blink, and a slight thoughtful nod while observing his student. After the pause (2.5–6s), his gentle expression turns warmly expectant. Soft morning breeze moves stray strands of his white hair and the edges of his saffron robe, while golden dust motes drift gently through the sunlit banyan forest background. Soundscape: quiet hushed morning birdsong, faint rustling leaves, and a calm, resonant elderly mentor voice saying: 'Now Arjuna… what do YOU see?' Stylized 3D feature animation aesthetic, smooth volumetric shading, warm subsurface skin scattering, rich warm lighting.",
      "duration_sec": 6,
      "resolution": "720p",
      "aspect_ratio": "16:9",
      "audio_source": "omni_native",
      "voice_direction": "Warm, resonant elderly mentor voice, calm, measured, and authoritative with gentle gravity.",
      "audio_notes": "Quiet hushed morning birdsong and faint rustling leaves under Drona's question.",
      "notes": "6s start-to-end camera transition focusing on Drona. Middle reference frame exists on disk as refs/shots/sh016_mid.png (not passed in reference_images due to Omni warn-and-strip when first_frame/last_frame are pinned).",
      "first_frame": "assets/shots/sh015_end.webp",
      "last_frame": "assets/shots/sh016_end.webp",
      "active_take": {
        "take": "v001",
        "approved": false,
        "duration_sec": 6,
        "resolution": "720p",
        "input_hash": "27b2daf25555",
        "generated_at": "2026-12-25T01:44:20.915778+00:00"
      }
    },
    {
      "shot_id": "sh017",
      "sequence_order": 14,
      "title": "Arjuna Close-Up",
      "category": "dialogue",
      "timecode": "01:22 - 01:30",
      "speaker": "Arjuna",
      "dialogue": "Only the bird's right eye, Gurudev. Nothing else.",
      "prompt": "Static locked-off tight medium close-up animating the exact scene from the starting image. No camera movement, no zoom, no pan. Arjuna holds his wooden bow and nocked arrow completely steady toward the upper right, face serene, eyes locked tightly on his target with zero blinking and zero distraction. Completely smooth, plain, bare, unmarked forehead with clear skin—no tilak. Keep the wooden bow and nocked arrow fully visible and unchanged throughout the entire clip. Very subtle breathing and golden dust motes drifting softly in the sunbeam. Soundscape: ambient forest sounds fade to near stillness, and a calm, quiet voice says: 'Only the bird's right eye, Gurudev. Nothing else.' Stylized 3D feature animation aesthetic, smooth volumetric shading, warm subsurface skin scattering, rich warm lighting.",
      "duration_sec": 8,
      "resolution": "720p",
      "aspect_ratio": "16:9",
      "audio_source": "omni_native",
      "voice_direction": "Calm, quiet, deeply focused young prince's voice, steady, composed, and serene.",
      "audio_notes": "Ambient forest sounds fade to near stillness beneath Arjuna's line.",
      "notes": "8s locked-off tight medium close-up using sh017_start.jpeg; zero blinking and unwavering focus on the bird's right eye.",
      "first_frame": "assets/shots/sh017_start.webp",
      "last_frame": null,
      "active_take": {
        "take": "v001",
        "approved": false,
        "duration_sec": 8,
        "resolution": "720p",
        "input_hash": "569555557fa8",
        "generated_at": "2026-12-25T01:48:00.092414+00:00"
      }
    },
    {
      "shot_id": "sh018",
      "sequence_order": 15,
      "title": "Guru Drona Approval (Then Shoot)",
      "category": "dialogue",
      "timecode": "01:30 - 01:34",
      "speaker": "Guru Drona",
      "dialogue": "Then shoot.",
      "prompt": "Static locked-off medium close-up animating the exact scene from the starting image. No camera movement, no zoom, no pan. Guru Drona holds his single wooden staff steadily. His weathered face softens into a deeply proud, warm smile, eyes glistening slightly as he gives a single slow nod of approval. Completely smooth, plain, bare, unmarked forehead with clear skin—no tilak. Subtle blinking, calm breathing, gentle morning breeze, and golden dust motes drifting in the sunlight. Soundscape: near silence with a single warm, soft bamboo flute note rising gently, and a calm elderly mentor voice whispering proudly: 'Then shoot.' Stylized 3D feature animation aesthetic, smooth volumetric shading, warm subsurface skin scattering, rich warm lighting.",
      "duration_sec": 4,
      "resolution": "720p",
      "aspect_ratio": "16:9",
      "audio_source": "omni_native",
      "voice_direction": "Warm, resonant elderly mentor voice, calm, measured, and authoritative with gentle gravity.",
      "audio_notes": "Near silence with a single warm, soft bamboo flute note rising gently beneath Drona's whispered command.",
      "notes": "4s locked-off medium close-up using sh018_start.jpeg; subtle proud nod and whispered 'Then shoot.' cueing the arrow release.",
      "first_frame": "assets/shots/sh018_start.webp",
      "last_frame": null,
      "active_take": {
        "take": "v001",
        "approved": false,
        "duration_sec": 4,
        "resolution": "720p",
        "input_hash": "864f55929a00",
        "generated_at": "2026-12-25T01:51:02.739224+00:00"
      }
    },
    {
      "shot_id": "sh018_5",
      "sequence_order": 16,
      "title": "Arjuna Heroic Push-In (Lock Focus)",
      "category": "action",
      "timecode": "01:34 - 01:38",
      "speaker": "None",
      "dialogue": "",
      "prompt": "Starting from the wide establishing shot of young Arjuna standing rooted on the sunlit forest floor beneath the massive banyan tree holding his drawn wooden bow and bronze-tipped arrow aimed toward the upper right, the camera glides smoothly and steadily forward toward his face and bow hand. As the camera pushes in, Arjuna settles into total stillness and razor-sharp focus—his eyes unblinking and locked onto the target, jaw relaxed with quiet confidence, and his completely smooth, bare, unmarked forehead catching warm rim-light. Golden dust motes drift slowly through the diagonal morning sunbeams, and a faint breeze gently stirs the hanging vines and background foliage while the bow geometry, quiver, and golden-hour volumetric lighting remain completely locked and consistent. Zero facial warping, no sudden movement. Soundscape: gentle morning forest ambience fading into a quiet, tense hush, accompanied by the subtle wooden creak of the taut bowstring and a soft, calm breath.",
      "duration_sec": 4,
      "resolution": "720p",
      "aspect_ratio": "16:9",
      "audio_source": "omni_native",
      "voice_direction": "",
      "audio_notes": "SFX only (no dialogue). Gentle morning forest ambience fading into a quiet tense hush, subtle wooden creak of the taut bowstring, and a soft calm breath.",
      "notes": "4s smooth push-in from wide heroic stance (sh018_5_start.jpeg) into Arjuna's locked focus before arrow release.",
      "first_frame": "assets/shots/sh018_5_start.webp",
      "last_frame": "assets/shots/sh017_start.webp",
      "active_take": {
        "take": "v001",
        "approved": false,
        "duration_sec": 4,
        "resolution": "720p",
        "input_hash": "6cb5688bd6ce",
        "generated_at": "2026-12-30T02:18:49.923236+00:00"
      }
    },
    {
      "shot_id": "sh019",
      "sequence_order": 17,
      "title": "Arjuna Arrow Release",
      "category": "action",
      "timecode": "01:38 - 01:42",
      "speaker": "None",
      "dialogue": "",
      "prompt": "Static locked-off tight medium close-up animating the exact scene from the starting image. No camera movement, no zoom, no pan. Arjuna holds his full draw in dead-still concentration for several quiet heartbeats—his eyelids narrowed into focused aiming squint locked sharply on the target off-frame to the upper right, brow slightly lowered and tense, jaw set, with only imperceptible breathing and subtle back-tension micro-expansion as the string rests near his cheek. He maintains this exact tight squint unbroken all the way through the hold and up to the instant of release. Then, with a sudden, crisp release, his drawing fingers snap open cleanly; the bowstring snaps forward with a brief vibration, launching the arrow swiftly off the upper right edge of the frame in a blur. His right drawing hand recoils naturally straight back along his jawline into a clean follow-through, while his left arm and wooden bow hold completely rock-steady and his head remains frozen on the target without flinching. Only after the arrow has left the bow do his squinted eyelids and tense brow open as he watches the shot fly. At the exact moment of release, the shockwave of the bowstring whips his hair visibly: the hair strands at his temples and along his forehead kick forward and flutter noticeably, while the loose dark locks behind his ears and neck bounce and sway with a clear, dynamic follow-through ripple before settling. Golden dust motes disturb slightly in the morning sunbeam. Soundscape: tense ambient stillness, a crisp taut bowstring twang, and a sharp arrow whoosh disappearing off-screen. Stylized 3D feature animation aesthetic, smooth volumetric shading, warm subsurface skin scattering, rich warm lighting, consistent character face.",
      "duration_sec": 4,
      "resolution": "720p",
      "aspect_ratio": "16:9",
      "audio_source": "omni_native",
      "voice_direction": "",
      "audio_notes": "SFX only (no dialogue). Ambient stillness broken by a crisp bowstring twang and sharp arrow whoosh off-screen.",
      "notes": "4s locked-off tight medium close-up using sh019_start.png; subtle hair-strand recoil ripple on the forehead at release sells the bowstring snap.",
      "first_frame": "assets/shots/sh017_start.webp",
      "last_frame": "assets/shots/sh019_end.webp",
      "active_take": {
        "take": "v011",
        "approved": false,
        "duration_sec": 4,
        "resolution": "720p",
        "input_hash": "fff4617dde60",
        "generated_at": "2026-12-29T05:53:00.169729+00:00"
      },
      "reference_gif": "assets/video/comparisons/sh019_archer_ref.gif"
    },
    {
      "shot_id": "sh020",
      "sequence_order": 18,
      "title": "Flying Arrow Tracking Shot",
      "category": "action",
      "timecode": "01:42 - 01:46",
      "speaker": "None",
      "dialogue": "",
      "prompt": "Smooth slow-motion side-tracking shot animating the exact bamboo arrow from the starting frame. The arrow glides forward from left to right along its nearly level, slightly downward-curving arc high above the forest canopy, rotating subtly around its shaft. The camera tracks cleanly alongside the arrow so the bronze tip, bamboo shaft, and orange-and-white feathers stay crisp and rigid while the sunlit banyan branches and golden sunbeams rush softly past in parallax motion blur behind it. Delicate translucent wisps of air and a few tiny leaves swirl in its wake. Soundscape: atmospheric near-silence, a deep, smooth slow-motion whoosh cutting through the air, and a subtle tense bamboo flute swell building toward impact. Stylized 3D feature animation aesthetic, smooth volumetric shading, warm subsurface skin scattering, rich warm lighting.",
      "duration_sec": 4,
      "resolution": "720p",
      "aspect_ratio": "16:9",
      "audio_source": "omni_native",
      "voice_direction": "",
      "audio_notes": "SFX & score only (no dialogue). Atmospheric near-silence with a deep, smooth slow-motion air whoosh and a subtle tense bamboo flute swell building toward impact.",
      "notes": "4s slow-motion side-tracking shot using sh020_start.jpeg; arrow tracks left-to-right into the upcoming wooden-bird impact.",
      "first_frame": "assets/shots/sh020_start.webp",
      "last_frame": null,
      "active_take": {
        "take": "v001",
        "approved": false,
        "duration_sec": 4,
        "resolution": "720p",
        "input_hash": "03316688b501",
        "generated_at": "2026-12-25T01:57:58.567106+00:00"
      }
    },
    {
      "shot_id": "sh021",
      "sequence_order": 19,
      "title": "Arrow Impact (Bird's Eye Target)",
      "category": "action",
      "timecode": "01:46 - 01:50",
      "speaker": "None",
      "dialogue": "",
      "prompt": "Dynamic locked-off close-up animating from the starting image to the ending image. No camera movement, no zoom, no pan. For a tense split second, the painted wooden bird sits on the mossy branch—then suddenly, with massive kinetic force, the arrow strikes dead-center into the bird's eye target, rocking it backward and sending splintered wood chips, flying debris, and clouds of sunlit wood dust exploding outward. Stylized 3D feature animation aesthetic, smooth volumetric shading, warm subsurface skin scattering, rich warm lighting.",
      "duration_sec": 4,
      "resolution": "720p",
      "aspect_ratio": "16:9",
      "audio_source": "omni_native",
      "voice_direction": "",
      "audio_notes": "SFX only (no dialogue). Tense brief hush broken by a sharp wooden crack/thwack on impact, splintering wood debris, and rustling leaves.",
      "notes": "4s locked-off start-to-end impact shot using sh021_start.jpeg and sh021_end.jpeg.",
      "first_frame": "assets/shots/sh021_start.webp",
      "last_frame": "assets/shots/sh021_end.webp",
      "active_take": {
        "take": "v001",
        "approved": false,
        "duration_sec": 4,
        "resolution": "720p",
        "input_hash": "d6dda5524f5a",
        "generated_at": "2026-12-25T02:07:54.113918+00:00"
      }
    },
    {
      "shot_id": "sh022",
      "sequence_order": 20,
      "title": "Bird Shattering & End-Credits Voiceover",
      "category": "title_cards",
      "timecode": "01:50 - 02:05",
      "speaker": "Narrator",
      "dialogue": "When you keep your focus on what truly matters… nothing can stand in your way.",
      "prompt": "Extended ultra slow-motion cinematic close-up pulling very gently back as the carved wooden bird continues breaking apart in the sunlit ancient banyan forest. Painted wooden splinters, tiny fragments, and fine sawdust are already mid-air, continuing to tumble, scatter, and drift lazily downward in slow motion past the mossy banyan branch. The wooden arrow tip strikes the exact center of the carved bird's eye, sending sharp radial cracks outward like a starburst from the pupil. The force erupts from the eye outward, blasting painted wooden splinters and sawdust away from the center of the eye in all directions while the outer wings and tail break apart a split second later. As the larger pieces drift gently out of frame, fine golden sawdust and tiny specks of wood dust keep floating lazily through warm diagonal sunbeams against soft-focus emerald forest bokeh, creating a calm, open, uncluttered backdrop perfect for rolling end credits. Stylized 3D feature animation aesthetic, smooth volumetric shading, warm subsurface skin scattering. Soundscape: soft resonant twang fading into muffled dreamy slow-motion silence, gentle morning breeze, a warm bamboo flute chord swelling softly underneath, and a bright, confident, upbeat 11-year-old storyteller voice in a warm animated-adventure tone delivering this line early in the clip (seconds 1 to 5): 'When you keep your focus on what truly matters… nothing can stand in your way.' After the voiceover ends, only the soft, peaceful flute melody, faint breeze, and shimmering ambience continue steadily to the end of the clip.",
      "duration_sec": 15,
      "resolution": "720p",
      "aspect_ratio": "16:9",
      "audio_source": "omni_native",
      "voice_direction": "Bright, confident, upbeat 11-year-old storyteller voice in a warm animated-adventure tone, clear and playful without sounding rushed.",
      "audio_notes": "Soft resonant twang fading into muffled dreamy slow-motion silence, gentle morning breeze, and a warm bamboo flute chord swelling underneath; flute melody and shimmering ambience continue through the 10-second tail for rolling end credits.",
      "notes": "15s ultra slow-motion closing shot using sh022_start.png; original prompt verbatim.",
      "first_frame": "assets/shots/sh021_end.webp",
      "last_frame": null,
      "active_take": {
        "take": "v003",
        "approved": false,
        "duration_sec": 15,
        "resolution": "720p",
        "input_hash": "fa8ba3f651e1",
        "generated_at": "2026-12-25T03:16:35.717854+00:00"
      }
    }
  ]
};
