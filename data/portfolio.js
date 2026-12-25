window.__PORTFOLIO_DATA__ = {
  "project": "Chronicles of Hastinapur",
  "project_slug": "mahabharata_pipeline_test",
  "episode": "Episode 1: The Eye of the Bird",
  "subtitle": "AI-Assisted 3D Animated Short · Production Portfolio & Technical Lookbook",
  "global_prompt_suffix": "All characters have completely smooth, plain, bare, unmarked foreheads with clear skin.",
  "generated_at": "2026-12-25T04:29:25.041117+00:00",
  "stats": {
    "shot_count": 21,
    "active_takes": 21,
    "runtime_sec": 122.6,
    "turnaround_count": 22,
    "raw_images_mb": 119.05,
    "optimized_images_mb": 4.33,
    "image_savings_pct": 96.4
  },
  "featured_video": {
    "included": true,
    "path": "assets/video/hastinapur_master_1280x720.mp4",
    "filename": "hastinapur_master_1280x720.mp4",
    "size_mb": 63.42,
    "duration_sec": 122.6,
    "resolution": "1280x720",
    "fps": 24,
    "crossfade_sec": 0.12,
    "shot_count": 21,
    "poster": "assets/refs/motion_graphics/episode_1_title.webp",
    "embed_url": null,
    "placeholder_reason": null
  },
  "pipeline_architecture": [
    {
      "module": "manifest.json",
      "role": "Declarative Shot Ledger",
      "summary": "Single source of truth defining sequence_order, dialogue, voice direction, start/end keyframe continuity, and per-shot video prompts, guarded by Pydantic v2 validation.",
      "highlights": [
        "21 sequenced shots",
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
      "summary": "Normalizes mixed-resolution takes to 1280x720 (setsar=1, yuv420p, 24 fps) with EBU R128 loudnorm and chains sample-accurate 0.12s xfade + acrossfade transitions across every cut.",
      "highlights": [
        "1280x720 / 24fps / yuv420p normalization",
        "0.12s xfade + acrossfade smoothing",
        "Sample-accurate A/V sync + sidecar"
      ]
    },
    {
      "module": "pytest",
      "role": "Automated Pipeline Verification",
      "summary": "Fast offline test suite locking down duration clamping, cost estimation, take versioning, manifest schema validation, Comfy node patching, keyframe cleaning, and FFmpeg assembly.",
      "highlights": [
        "54+ test functions (92 parametrized cases)",
        "Mocked API & real FFmpeg integration checks",
        "Zero paid API calls during CI"
      ]
    }
  ],
  "turnarounds": {
    "characters": [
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
        "id": "sahadeva_turnaround",
        "label": "Sahadeva Turnaround",
        "group": "Characters",
        "path": "assets/refs/characters/sahadeva_turnaround.webp"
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
      "sequence_order": 2,
      "title": "Kingdom Establishing & Aerial Sunrise (Hastinapur)",
      "category": "dialogue",
      "timecode": "00:09 - 00:21",
      "speaker": "Narrator",
      "dialogue": "In the golden kingdom of Hastinapur, five young brothers train to become legends.",
      "prompt": "Slow, majestic aerial drone glide forward over the sunlit banyan canopy toward the grand golden sandstone palace of Hastinapur. Banners ripple gently in the morning breeze, birds glide across the golden sunbeams, drifting morning mist catches the warm light. Soundscape: soft rushing morning wind, a single distant resonant temple bell chime, a short, complete adventurous bamboo flute and dhol phrase that builds and resolves cleanly on a final decisive drum hit and sustained flute note at the end of the clip, and a bright, confident, upbeat 11-year-old storyteller voice in a warm animated-adventure tone, clear and playful without sounding rushed, saying: 'In the golden kingdom of Hastinapur, five young brothers train to become legends.' Pixar-style 3D animated film aesthetic, rich warm lighting.",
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
      "sequence_order": 3,
      "title": "Character Card: Yudhishthira (Intro Animation)",
      "category": "character_cards",
      "timecode": "00:21 - 00:25",
      "speaker": "Narrator",
      "dialogue": "Yudhishthira, the Just.",
      "prompt": "Stylized slow-motion character-select animation. Lock the character's exact facial features and clean, bare, unmarked forehead from the starting frame throughout the entire clip. Subtle, confident camera push-in (very slight zoom) toward the character on the right side of the frame while keeping their face and pose crisp and rock-steady. Gentle dramatic wind ripples their hair and fabric in slow motion as glowing golden dust motes and drifting banyan leaves swirl smoothly across the background. Subtle blink and slight confident tilt of the chin, holding their hero expression. Clean negative space remains open on the left side of the frame. Soundscape: gentle shimmering chime whoosh, faint breeze, subtle flute hold underneath, and a bright, confident, upbeat 11-year-old storyteller voice in a warm animated-adventure tone, clear and playful without sounding rushed, saying: 'Yudhishthira… the just.' Pixar-style 3D animated film aesthetic, rich warm lighting.",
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
      "sequence_order": 4,
      "title": "Character Card: Bhima (Intro Animation)",
      "category": "character_cards",
      "timecode": "00:25 - 00:31",
      "speaker": "Narrator",
      "dialogue": "Bhima, the Mighty.",
      "prompt": "Stylized slow-motion character-select animation. Lock the character's exact facial features and clean, bare, unmarked forehead from the starting frame throughout the entire clip. Subtle, confident camera push-in (very slight zoom) toward the character on the right side of the frame while keeping their face and pose crisp and rock-steady. Gentle dramatic wind ripples their hair and fabric in slow motion as glowing golden dust motes and drifting banyan leaves swirl smoothly across the warm amber daylight background. Subtle blink and broad confident grin, hands on hips, holding their hero expression. Clean negative space remains open on the left side of the frame. Soundscape: deep warm wooden drum thump, subtle whoosh, faint breeze, and a bright, confident, upbeat 11-year-old storyteller voice in a warm animated-adventure tone, clear and playful without sounding rushed, saying: 'Bhima… the mighty.' Pixar-style 3D animated film aesthetic, rich warm lighting.",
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
      "sequence_order": 5,
      "title": "Character Card: Arjuna (Intro Animation)",
      "category": "character_cards",
      "timecode": "00:31 - 00:36",
      "speaker": "Narrator",
      "dialogue": "Arjuna… the focused.",
      "prompt": "Stylized slow-motion character-select animation. Lock the character's exact facial features and clean, bare, unmarked forehead from the starting frame throughout the entire clip. Subtle, confident camera push-in (very slight zoom) toward Arjuna on the right side of the frame while keeping his drawn recurve bow steady. Arjuna looks directly at the camera with clear, determined eyes, opens his mouth naturally with accurate lip-sync, and speaks aloud in a bright, confident, upbeat 11-year-old boy's voice in a warm animated-adventure tone, clear and playful without sounding rushed: 'Arjuna… the focused.' Gentle wind ripples his hair and fabric as glowing golden dust motes and cool blue-and-gold light shafts swirl smoothly across the background. Subtle blink and slight confident nod after speaking. Clean negative space remains open on the left side of the frame. Subtle soundscape underneath: gentle shimmering chime whoosh, faint breeze, and soft flute hold. Pixar-style 3D animated film aesthetic, rich warm lighting.",
      "duration_sec": 5,
      "resolution": "720p",
      "aspect_ratio": "16:9",
      "audio_source": "omni_native",
      "voice_direction": "Bright, confident, upbeat 11-year-old boy's voice in a warm animated-adventure tone, clear and playful without sounding rushed, spoken on-camera with natural lip-sync.",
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
      "sequence_order": 6,
      "title": "Character Card: Nakula & Sahadeva (Intro Animation)",
      "category": "character_cards",
      "timecode": "00:35 - 00:41",
      "speaker": "Narrator",
      "dialogue": "Nakula and Sahadeva… swift and sharp.",
      "prompt": "Stylized slow-motion character-select animation. Lock the characters' exact facial features and completely smooth, plain, bare, unmarked foreheads with clear skin—no tilak—from the starting frame throughout the entire clip. Subtle, confident camera push-in (very slight zoom) toward the characters on the right side of the frame while keeping their faces and pose crisp and rock-steady. Dual character intro card on emerald forest bokeh; the twins stand back-to-back in matching green dhotis (one holding a scroll), smiling. Gentle dramatic wind ripples their hair and fabric in slow motion as glowing golden dust motes and drifting banyan leaves swirl smoothly across the background. Subtle blink and slight confident tilt of the chin, holding their hero expressions. Clean negative space remains open on the left side of the frame. Soundscape: quick airy dual whoosh and light energetic chime, faint breeze, and a bright, confident, upbeat 11-year-old storyteller voice in a warm animated-adventure tone, clear and playful without sounding rushed: 'Nakula and Sahadeva… swift and sharp.' Pixar-style 3D animated film aesthetic, rich warm lighting.",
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
      "sequence_order": 7,
      "title": "Episode 1 Title Card (The Eye of the Bird)",
      "category": "title_cards",
      "timecode": "00:41 - 00:46",
      "speaker": "Narrator",
      "dialogue": "Episode One: The Eye of the Bird.",
      "prompt": "Stylized 3D animated title card reveal. Lock the exact title typography, composition, and warm golden lighting from the starting frame throughout the entire clip. Very subtle, slow cinematic camera push-in toward the center of the title card. Gentle warm golden sunbeams, drifting banyan leaves, and glowing dust motes float smoothly across the frame in slow motion without obscuring the text. Subtle shimmer passes softly across the title lettering while keeping it crisp, legible, and rock-steady. Soundscape: gentle warm flute swell, soft shimmering chime, faint forest breeze, and a bright, confident, upbeat 11-year-old storyteller voice in a warm animated-adventure tone, clear and playful without sounding rushed, saying: 'Episode One… The Eye of the Bird.' Pixar-style 3D animated film aesthetic, rich warm lighting.",
      "duration_sec": 5,
      "resolution": "720p",
      "aspect_ratio": "16:9",
      "audio_source": "omni_native",
      "voice_direction": "Bright, confident, upbeat 11-year-old storyteller voice in a warm animated-adventure tone, clear and playful without sounding rushed.",
      "audio_notes": "VO intentionally coupled with native warm flute swell, soft shimmering chime, and faint forest breeze in Omni.",
      "notes": "Episode 1 title card transition using episode_1_title.jpeg as the starting frame.",
      "first_frame": "assets/refs/motion_graphics/episode_1_title.webp",
      "last_frame": null,
      "active_take": {
        "take": "v001",
        "approved": false,
        "duration_sec": 5,
        "resolution": "720p",
        "input_hash": "a7bd73bb197f",
        "generated_at": "2026-12-24T22:36:16.566830+00:00"
      }
    },
    {
      "shot_id": "sh008",
      "sequence_order": 8,
      "title": "Kingdom Establishing & Aerial Glide (Hastinapur)",
      "category": "title_cards",
      "timecode": "00:45 - 00:47",
      "speaker": "Narrator",
      "dialogue": "In the golden kingdom of Hastinapur, five young brothers train to become legends.",
      "prompt": "Slow, majestic aerial drone glide forward over the sunlit banyan canopy toward the grand golden sandstone palace of Hastinapur. Banners ripple gently in the morning breeze, birds glide across the golden sunbeams, and drifting morning mist catches the warm light. Soundscape: soft rushing morning wind, a single distant resonant temple bell chime, a short, complete adventurous bamboo flute and dhol phrase that builds and resolves cleanly on a final decisive drum hit and sustained flute note at the end of the clip, and a bright, confident, upbeat 11-year-old storyteller voice in a warm animated-adventure tone, clear and playful without sounding rushed: 'In the golden kingdom of Hastinapur, five young brothers train to become legends.' Pixar-style 3D animated film aesthetic, rich warm lighting.",
      "duration_sec": 6,
      "resolution": "720p",
      "aspect_ratio": "16:9",
      "audio_source": "omni_native",
      "voice_direction": "Bright, confident, upbeat 11-year-old storyteller voice in a warm animated-adventure tone, clear and playful without sounding rushed.",
      "audio_notes": "VO intentionally coupled with soft rushing morning wind, a distant temple bell chime, and a bamboo flute and dhol phrase resolving on a decisive drum hit.",
      "notes": "Establishing aerial using episode_1_establishing.jpeg as the starting frame. Spatial continuity pass.",
      "first_frame": "assets/refs/motion_graphics/episode_1_establishing.webp",
      "last_frame": null,
      "active_take": {
        "take": "v001",
        "approved": false,
        "duration_sec": 6,
        "resolution": "720p",
        "input_hash": "c8b8c746bad0",
        "generated_at": "2026-12-24T22:41:57.598303+00:00"
      }
    },
    {
      "shot_id": "sh009",
      "sequence_order": 9,
      "title": "Lineup & Challenge Setup (Shot 1)",
      "category": "dialogue",
      "timecode": "00:47 - 00:51",
      "speaker": "Guru Drona",
      "dialogue": "Strike the wooden bird's right eye. First… tell me what you see.",
      "prompt": "Slow, smooth cinematic push-in (gentle zoom forward) starting from the extra-wide forest establishing shot and drifting slowly upward along the line of golden sunbeams toward the small carved wooden bird perched high on the banyan branch in the upper right. Below in the clearing, Guru Drona stands calmly holding his wooden staff and pointing upward toward the branch while the five young brothers hold their drawn wooden bows steady and angled toward the target. All characters have completely smooth, plain, bare, unmarked foreheads with clear skin. Natural subtle breeze rustles the hanging vines and leaves, with golden dust motes floating through the light. Keep the distant characters' postures and silhouettes crisp and steady. Bird should not have any motion. Soundscape: soft morning birdsong, gentle rustling leaves, faint wooden creak of taut bowstrings, and a calm, warm elderly mentor voice saying: 'Strike the wooden bird's right eye. First… tell me what you see.' Pixar-style 3D animated film aesthetic, rich warm lighting.",
      "duration_sec": 6,
      "resolution": "720p",
      "aspect_ratio": "16:9",
      "audio_source": "omni_native",
      "voice_direction": "Calm, warm elderly mentor voice, measured and authoritative.",
      "audio_notes": "Guru Drona's line coupled with soft morning birdsong, gentle rustling leaves, and faint wooden creak of taut bowstrings.",
      "notes": "Wide profile lineup & challenge setup using shot009_start.jpeg as the starting frame.",
      "first_frame": "assets/shots/sh009_start.webp",
      "last_frame": "assets/shots/sh009_end.webp",
      "active_take": {
        "take": "v004",
        "approved": false,
        "duration_sec": 6,
        "resolution": "720p",
        "input_hash": "6f7f112c1fb9",
        "generated_at": "2026-12-24T23:05:53.804301+00:00"
      }
    },
    {
      "shot_id": "sh011",
      "sequence_order": 11,
      "title": "Yudhishthira Close-Up",
      "category": "dialogue",
      "timecode": "00:55 - 00:59",
      "speaker": "Yudhishthira",
      "dialogue": "I see the tree, the branches and the leaves.",
      "prompt": "Static locked-off medium close-up in the sunlit ancient banyan forest clearing. Yudhishthira is practicing archery, holding his wooden bow raised toward the upper right, eyes glancing wide across the forest around him. Completely smooth, plain, bare, unmarked forehead with clear skin. Warm Pixar-style 3D animated film aesthetic, golden morning sunbeams, shallow depth of field, soft breeze moving his hair. Soundscape: soft birdsong, rustling leaves, and an earnest prince's voice saying: 'I see the tree, the branches and the leaves.'",
      "duration_sec": 5,
      "resolution": "720p",
      "aspect_ratio": "16:9",
      "audio_source": "omni_native",
      "voice_direction": "Earnest young prince's voice, calm and clear.",
      "audio_notes": "Yudhishthira speaks on-camera coupled with soft birdsong and rustling leaves.",
      "notes": "Medium close-up of Yudhishthira answering Guru Drona's question.",
      "first_frame": "assets/shots/sh011_start.webp",
      "last_frame": "assets/shots/sh011_end.webp",
      "active_take": {
        "take": "v005",
        "approved": false,
        "duration_sec": 5,
        "resolution": "720p",
        "input_hash": "a632fd398129",
        "generated_at": "2026-12-24T23:23:21.999854+00:00"
      }
    },
    {
      "shot_id": "sh012",
      "sequence_order": 12,
      "title": "Guru Drona & Yudhishthira Two-Shot",
      "category": "dialogue",
      "timecode": "00:59 - 01:03",
      "speaker": "Guru Drona",
      "dialogue": "You see too much. Step aside.",
      "prompt": "*\"Static locked-off medium shot transitioning smoothly from the starting frame to the ending frame. Zero camera movement, zero zoom, zero pan. Keep Yudhishthira anchored in the foreground holding his drawn wooden bow and nocked arrow, with continuous natural life so he never looks frozen: steady breathing, subtle flexing of his arms and shoulders, micro-adjustments of his aim, blinking, and a soft morning breeze moving his hair and clothes.\n\nFirst half (0–2.5s): Yudhishthira remains genuinely positive, bright-eyed, and happily smiling as he aims upward with confident energy. From the left edge of the frame, Guru Drona walks calmly into the clearing holding his single wooden staff in his right hand, stepping steadily forward until he stops in his exact standing position behind Yudhishthira on the left. Drona pauses, looks gently at him, and speaks calmly: 'You see too much. Step aside.'\n\nSecond half (2.5–5s): Only after Drona finishes speaking does Yudhishthira react—his shoulders drop slightly as he exhales, his confident smile fades into a disappointed, sad, crestfallen expression, and his eyes lower slightly in quiet defeat while easing back on his bow. Keep the forest background, banyan trunks, and golden morning sunbeams completely fixed, with drifting dust motes and gently rustling leaves. Soundscape: soft morning birdsong, gentle footsteps on the forest floor, faint wooden creak of the bowstring, and a calm, gentle elderly mentor voice saying: 'You see too much. Step aside.'\"*",
      "duration_sec": 5,
      "resolution": "720p",
      "aspect_ratio": "16:9",
      "audio_source": "omni_native",
      "voice_direction": "Calm, gentle elderly mentor voice.",
      "audio_notes": "Guru Drona speaks on-camera coupled with soft morning birdsong, gentle footsteps on the forest floor, and faint wooden creak of the bowstring.",
      "notes": "Locked-off start-to-end transition; Drona enters from left behind Yudhishthira, dialogue lands in first half, reaction in second half.",
      "first_frame": "assets/shots/sh012_start.webp",
      "last_frame": "assets/shots/sh012_end.webp",
      "active_take": {
        "take": "v005",
        "approved": false,
        "duration_sec": 5,
        "resolution": "720p",
        "input_hash": "f3a4423470f3",
        "generated_at": "2026-12-24T23:46:38.357327+00:00"
      }
    },
    {
      "shot_id": "sh013",
      "sequence_order": 13,
      "title": "Bhima Close-Up",
      "category": "dialogue",
      "timecode": "01:03 - 01:07",
      "speaker": "Bhima",
      "dialogue": "I see the huge banyan tree, the blue sky, and… the whole bird!",
      "prompt": "Static locked-off medium close-up animating the exact scene from the starting image. No camera movement, no zoom, no pan. Bhima keeps both hands firmly on his raised wooden bow and nocked arrow throughout the clip, tilting his head slightly as his eyes wander cheerfully across the canopy. Completely smooth, plain, bare, unmarked forehead with clear skin—no tilak. Keep the wooden bow and arrow fully visible and unchanged. Subtle blinking, calm breathing, gentle morning breeze, and golden dust motes drifting in the sunlight. Soundscape: soft birdsong, rustling leaves, and a sturdy, cheerful voice saying: 'I see the huge banyan tree, the blue sky, and… the whole bird!'",
      "duration_sec": 6,
      "resolution": "720p",
      "aspect_ratio": "16:9",
      "audio_source": "omni_native",
      "voice_direction": "A warm, hearty, slightly booming young boy's voice (around 12 years old) with a deeper, sturdy chest tone than his brothers—cheerful, enthusiastic, and full of playful confidence, with a big friendly grin you can hear in his voice.",
      "audio_notes": "Bhima speaks on-camera coupled with soft birdsong and rustling leaves.",
      "notes": "Locked-off start-to-end transition for Bhima close-up.",
      "first_frame": "assets/shots/sh013_start.webp",
      "last_frame": "assets/shots/sh013_end.webp",
      "active_take": {
        "take": "v003",
        "approved": false,
        "duration_sec": 6,
        "resolution": "720p",
        "input_hash": "ea9934919cfd",
        "generated_at": "2026-12-24T23:59:38.851356+00:00"
      }
    },
    {
      "shot_id": "sh014",
      "sequence_order": 14,
      "title": "Guru Drona & Bhima Two-Shot",
      "category": "dialogue",
      "timecode": "01:07 - 01:10",
      "speaker": "Guru Drona",
      "dialogue": "Lower your bow, Bhima.",
      "prompt": "Static locked-off medium two-shot transitioning smoothly from the starting frame to the ending frame over 3 seconds. Zero camera movement, zero zoom, zero pan. From screen-left on the starting frame, elderly Guru Drona walks calmly into the clearing and stops in the exact spot where he is already standing on the ending frame. Keep Bhima anchored in place, blending his pose and expression seamlessly from the starting frame to the ending frame with subtle natural breathing, blinking, and slight facial motion so he never looks frozen. Both characters have completely smooth, plain, bare, unmarked foreheads with clear skin—no tilak. Keep the forest background, banyan trunks, and golden morning sunbeams completely fixed, with drifting dust motes and gently rustling leaves. Soundscape: gentle footsteps on the forest floor, soft breeze in the leaves, distant morning birdsong. Pixar-style 3D animated film aesthetic, rich warm lighting.",
      "duration_sec": 3,
      "resolution": "720p",
      "aspect_ratio": "16:9",
      "audio_source": "omni_native",
      "voice_direction": "Ambient only (footsteps, soft breeze, distant birdsong).",
      "audio_notes": "3-second visual transition blocking shot; dialogue can be layered or triggered in the next beat.",
      "notes": "3s locked-off start-to-end transition; Drona walks in from screen-left to his exact end-frame position while Bhima blends smoothly with subtle breathing and face motion.",
      "first_frame": "assets/shots/sh013_end.webp",
      "last_frame": "assets/shots/sh014_end.webp",
      "active_take": {
        "take": "v001",
        "approved": false,
        "duration_sec": 3,
        "resolution": "720p",
        "input_hash": "8628af48aafb",
        "generated_at": "2026-12-25T01:08:56.821493+00:00"
      }
    },
    {
      "shot_id": "sh014_b",
      "sequence_order": 15,
      "title": "Guru Drona & Bhima Two-Shot (Dialogue & Reaction)",
      "category": "dialogue",
      "timecode": "01:10 - 01:15",
      "speaker": "Guru Drona",
      "dialogue": "Lower your bow, Bhima.",
      "prompt": "Static locked-off medium shot animating the exact scene from the starting image. No camera movement, no zoom, no pan. Guru Drona walks forward from behind until he stops beside Bhima, keeping his single wooden staff in his right hand. Drona speaks with an amused, gentle shake of his head, then reaches out with his free hand and gives Bhima a gentle, reassuring tap on the shoulder. Bhima keeps his cheerful, hopeful smile right until the moment Drona taps his shoulder—then his smile instantly drops into a sad, deflated frown as his eyebrows dip and he slowly relaxes his shoulders and lowers his wooden bow. Both characters have completely smooth, plain, bare, unmarked foreheads with clear skin—no tilak. Keep the wooden bow and nocked arrow fully visible and held firmly in Bhima's hands. Subtle blinking, calm breathing, gentle morning breeze, and floating dust motes. Soundscape: soft birdsong, rustling leaves, gentle footsteps on the forest floor, and a warm, amused elderly mentor voice saying: 'Lower your bow, Bhima.' Pixar-style 3D animated film aesthetic, rich warm lighting.",
      "duration_sec": 5,
      "resolution": "720p",
      "aspect_ratio": "16:9",
      "audio_source": "omni_native",
      "voice_direction": "Warm, amused elderly mentor voice, gentle and reassuring.",
      "audio_notes": "Guru Drona speaks on-camera coupled with soft birdsong, rustling leaves, and gentle footsteps on the forest floor.",
      "notes": "Follow-up beat to sh014; Drona taps Bhima's shoulder on 'Lower your bow, Bhima.' triggering Bhima's deflated reaction.",
      "first_frame": "assets/shots/sh014_end.webp",
      "last_frame": "assets/shots/sh014_b_end.webp",
      "active_take": {
        "take": "v003",
        "approved": false,
        "duration_sec": 5,
        "resolution": "720p",
        "input_hash": "b4c2e67d69ae",
        "generated_at": "2026-12-25T01:19:26.044639+00:00"
      }
    },
    {
      "shot_id": "sh015",
      "sequence_order": 16,
      "title": "Nakula & Sahadeva Two-Shot",
      "category": "dialogue",
      "timecode": "01:15 - 01:23",
      "speaker": "Nakula, Sahadeva & Guru Drona",
      "dialogue": "I see the swaying branches, the golden light, and the bird! / Oh! And I see a little butterfly! / Step back, my boys.",
      "prompt": "Static locked-off medium shot animating the exact scene from the starting image. No camera movement, no zoom, no pan. Keep both speakers distinct and in order: First, only the twin in the middle speaks while glancing up at the canopy, saying: 'I see the swaying branches, the golden light, and the bird!' He finishes his entire line including 'and the bird' before the second twin speaks. Next, only the twin on the far right quickly looks off-screen toward the upper edge of the frame and chimes in brightly: 'Oh! And I see a little butterfly!' Do not have the second twin mention the bird, and do not show any butterfly or insect in the frame—the moment is purely suggestive through his gaze and expression. Then Guru Drona walks forward from the left holding his single wooden staff, stops, gives a brief amused shake of his head, raises his free palm, and says: 'Step back, my boys.' On his gesture, both twins blink in unison and gently relax their shoulders while keeping both hands firmly on their wooden bows and nocked arrows throughout the entire clip. All characters have completely smooth, plain, bare, unmarked foreheads with clear skin—no tilak. Subtle blinking, calm breathing, gentle morning breeze, and floating dust motes. Soundscape: soft birdsong, rustling leaves, gentle footsteps on the forest floor. Pixar-style 3D animated film aesthetic, rich warm lighting.",
      "duration_sec": 8,
      "resolution": "720p",
      "aspect_ratio": "16:9",
      "audio_source": "omni_native",
      "voice_direction": "Two distinct young twin boys' voices in clear sequence (middle twin finishes 'and the bird!' before the far-right twin starts 'Oh! And I see a little butterfly!'), followed by a warm, amused elderly mentor voice.",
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
      "sequence_order": 17,
      "title": "Guru Drona Focus (Now Arjuna)",
      "category": "dialogue",
      "timecode": "01:23 - 01:29",
      "speaker": "Guru Drona",
      "dialogue": "Now Arjuna… what do you see?",
      "prompt": "Camera transition from start to end frame focusing on Guru Drona. The twins' foreheads remain completely smooth, plain, bare, and unmarked—no tilak—matching the reference image. Drona also has a completely smooth, plain, bare, unmarked forehead. Drona takes a quiet, deliberate pause (0–2.5s) with natural subtle breathing, a slow blink, and a slight thoughtful nod while observing his student. After the pause (2.5–6s), his gentle expression turns warmly expectant and he speaks calmly and deliberately: 'Now Arjuna… what do you see?' Soft morning breeze moves stray strands of his white hair and the edges of his saffron robe, while golden dust motes drift gently through the sunlit banyan forest background. Soundscape: quiet hushed morning birdsong, faint rustling leaves, and a calm, resonant elderly mentor voice saying: 'Now Arjuna… what do YOU see?' Pixar-style 3D animated film aesthetic, rich warm lighting.",
      "duration_sec": 6,
      "resolution": "720p",
      "aspect_ratio": "16:9",
      "audio_source": "omni_native",
      "voice_direction": "Calm, resonant elderly mentor voice, deliberate and warmly expectant with subtle emphasis on 'YOU'.",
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
      "sequence_order": 18,
      "title": "Arjuna Close-Up",
      "category": "dialogue",
      "timecode": "01:29 - 01:37",
      "speaker": "Arjuna",
      "dialogue": "Only the bird's right eye, Gurudev. Nothing else.",
      "prompt": "Static locked-off tight medium close-up animating the exact scene from the starting image. No camera movement, no zoom, no pan. Arjuna holds his wooden bow and nocked arrow completely steady toward the upper right, face serene, eyes locked tightly on his target with zero blinking and zero distraction. Completely smooth, plain, bare, unmarked forehead with clear skin—no tilak. Keep the wooden bow and nocked arrow fully visible and unchanged throughout the entire clip. Very subtle breathing and golden dust motes drifting softly in the sunbeam. Soundscape: ambient forest sounds fade to near stillness, and a calm, quiet voice says: 'Only the bird's right eye, Gurudev. Nothing else.' Pixar-style 3D animated film aesthetic, rich warm lighting.",
      "duration_sec": 8,
      "resolution": "720p",
      "aspect_ratio": "16:9",
      "audio_source": "omni_native",
      "voice_direction": "Calm, quiet, deeply focused young prince's voice, steady and serene.",
      "audio_notes": "Ambient forest sounds fade to near stillness beneath Arjuna's line.",
      "notes": "8s locked-off tight medium close-up using sh017_start.png; zero blinking and unwavering focus on the bird's right eye.",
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
      "sequence_order": 19,
      "title": "Guru Drona Approval (Then Shoot)",
      "category": "dialogue",
      "timecode": "01:37 - 01:41",
      "speaker": "Guru Drona",
      "dialogue": "Then shoot.",
      "prompt": "Static locked-off medium close-up animating the exact scene from the starting image. No camera movement, no zoom, no pan. Guru Drona holds his single wooden staff steadily. His weathered face softens into a deeply proud, warm smile, eyes glistening slightly as he gives a single slow nod of approval. Completely smooth, plain, bare, unmarked forehead with clear skin—no tilak. Subtle blinking, calm breathing, gentle morning breeze, and golden dust motes drifting in the sunlight. Soundscape: near silence with a single warm, soft bamboo flute note rising gently, and a calm elderly mentor voice whispering proudly: 'Then shoot.' Pixar-style 3D animated film aesthetic, rich warm lighting.",
      "duration_sec": 4,
      "resolution": "720p",
      "aspect_ratio": "16:9",
      "audio_source": "omni_native",
      "voice_direction": "Calm elderly mentor voice, whispered proudly and warmly.",
      "audio_notes": "Near silence with a single warm, soft bamboo flute note rising gently beneath Drona's whispered command.",
      "notes": "4s locked-off medium close-up using sh018_start.png; subtle proud nod and whispered 'Then shoot.' cueing the arrow release.",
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
      "shot_id": "sh019",
      "sequence_order": 20,
      "title": "Arjuna Arrow Release",
      "category": "action",
      "timecode": "01:41 - 01:45",
      "speaker": "None",
      "dialogue": "",
      "prompt": "Static locked-off tight medium close-up animating the exact scene from the starting image. No camera movement, no zoom, no pan. Arjuna holds his aim steady for a quiet heartbeat, then smoothly releases the bowstring—sending the arrow flying swiftly off the upper right edge of the frame while keeping his wooden bow held steady and his eyes locked calmly on the target. Completely smooth, plain, bare, unmarked forehead with clear skin—no tilak. On the exact moment of release, the loose hair strands hanging over his forehead catch a quick, subtle recoil ripple and gentle breeze flutter to sell the snap and impact of the bowstring. Golden dust motes ripple slightly in the morning sunbeam. Soundscape: ambient stillness, a crisp bowstring twang, and a sharp whoosh as the arrow shoots off-screen. Pixar-style 3D animated film aesthetic, rich warm lighting.",
      "duration_sec": 4,
      "resolution": "720p",
      "aspect_ratio": "16:9",
      "audio_source": "omni_native",
      "voice_direction": "SFX only (no dialogue).",
      "audio_notes": "Ambient stillness broken by a crisp bowstring twang and sharp arrow whoosh off-screen.",
      "notes": "4s locked-off tight medium close-up using sh019_start.png; subtle hair-strand recoil ripple on the forehead at release sells the bowstring snap.",
      "first_frame": "assets/shots/sh017_start.webp",
      "last_frame": "assets/shots/sh019_end.webp",
      "active_take": {
        "take": "v002",
        "approved": false,
        "duration_sec": 4,
        "resolution": "720p",
        "input_hash": "b3fe5d44c76d",
        "generated_at": "2026-12-25T01:55:12.032508+00:00"
      }
    },
    {
      "shot_id": "sh020",
      "sequence_order": 21,
      "title": "Flying Arrow Tracking Shot",
      "category": "action",
      "timecode": "01:45 - 01:49",
      "speaker": "None",
      "dialogue": "",
      "prompt": "Smooth slow-motion side-tracking shot animating the exact bamboo arrow from the starting frame. The arrow glides forward from left to right along its nearly level, slightly downward-curving arc high above the forest canopy, rotating subtly around its shaft. The camera tracks cleanly alongside the arrow so the bronze tip, bamboo shaft, and orange-and-white feathers stay crisp and rigid while the sunlit banyan branches and golden sunbeams rush softly past in parallax motion blur behind it. Delicate translucent wisps of air and a few tiny leaves swirl in its wake. Soundscape: atmospheric near-silence, a deep, smooth slow-motion whoosh cutting through the air, and a subtle tense bamboo flute swell building toward impact. Pixar-style 3D animated film aesthetic, rich warm lighting.",
      "duration_sec": 4,
      "resolution": "720p",
      "aspect_ratio": "16:9",
      "audio_source": "omni_native",
      "voice_direction": "SFX & score only (no dialogue).",
      "audio_notes": "Atmospheric near-silence with a deep, smooth slow-motion air whoosh and a subtle tense bamboo flute swell building toward impact.",
      "notes": "4s slow-motion side-tracking shot using sh020_start.png; arrow tracks left-to-right into the upcoming wooden-bird impact.",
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
      "sequence_order": 22,
      "title": "Arrow Impact (Bird's Eye Target)",
      "category": "action",
      "timecode": "01:49 - 01:53",
      "speaker": "None",
      "dialogue": "",
      "prompt": "Dynamic locked-off close-up animating from the starting image to the ending image. No camera movement, no zoom, no pan. For a tense split second, the painted wooden bird sits on the mossy branch—then suddenly, with massive kinetic force, the arrow strikes dead-center into the bird's eye target, rocking it backward and sending splintered wood chips, flying debris, and clouds of sunlit wood dust exploding outward. Pixar-style 3D animated film aesthetic, rich warm lighting.",
      "duration_sec": 4,
      "resolution": "720p",
      "aspect_ratio": "16:9",
      "audio_source": "omni_native",
      "voice_direction": "SFX only (no dialogue).",
      "audio_notes": "Tense brief hush broken by a sharp wooden crack/thwack on impact, splintering wood debris, and rustling leaves.",
      "notes": "3s locked-off start-to-end impact shot using sh021_start.png and sh021_end.png.",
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
      "sequence_order": 23,
      "title": "Bird Shattering & End-Credits Voiceover",
      "category": "title_cards",
      "timecode": "01:53 - 02:08",
      "speaker": "Narrator (11-Year-Old Storyteller)",
      "dialogue": "When you keep your focus on what truly matters… nothing can stand in your way.",
      "prompt": "Extended ultra slow-motion cinematic close-up pulling very gently back as the carved wooden bird continues breaking apart in the sunlit ancient banyan forest. Painted wooden splinters, tiny fragments, and fine sawdust are already mid-air, continuing to tumble, scatter, and drift lazily downward in slow motion past the mossy banyan branch. The wooden arrow tip strikes the exact center of the carved bird's eye, sending sharp radial cracks outward like a starburst from the pupil. The force erupts from the eye outward, blasting painted wooden splinters and sawdust away from the center of the eye in all directions while the outer wings and tail break apart a split second later. As the larger pieces drift gently out of frame, fine golden sawdust and tiny specks of wood dust keep floating lazily through warm diagonal sunbeams against soft-focus emerald forest bokeh, creating a calm, open, uncluttered backdrop perfect for rolling end credits. Pixar-style 3D animated feature film aesthetic. Soundscape: soft resonant twang fading into muffled dreamy slow-motion silence, gentle morning breeze, a warm bamboo flute chord swelling softly underneath, and a bright, confident, upbeat 11-year-old storyteller voice in a warm animated-adventure tone delivering this line early in the clip (seconds 1 to 5): 'When you keep your focus on what truly matters… nothing can stand in your way.' After the voiceover ends, only the soft, peaceful flute melody, faint breeze, and shimmering ambience continue steadily to the end of the clip.",
      "duration_sec": 15,
      "resolution": "720p",
      "aspect_ratio": "16:9",
      "audio_source": "omni_native",
      "voice_direction": "Bright, confident, upbeat 11-year-old storyteller voice in a warm animated-adventure tone, delivered between seconds 1 and 5.",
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
