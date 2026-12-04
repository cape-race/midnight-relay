# Midnight Relay — Streamlined Launch, Distribution & Marketing Playbook

> **Mission:** Take **Midnight Relay (Pacific Bay Streamlined Edition)** from a finished local Godot 4.7 project to live players across **Web (Play Anywhere)**, **Android (APK + Google Play Closed Testing -> Production)**, and **Desktop**, using zero-cost hosting, organic short-form video hooks, and a streamlined **~20 MB** core asset footprint.

---

## 1. Product Positioning & Differentiators

### Why Players Care (Core Hooks)
| Pillar | What Midnight Relay Delivers | Why It Stands Out in Mobile / Web Driving |
| :--- | :--- | :--- |
| **Zero-Friction Calm Cruiser** | Zero ads, zero energy bars, zero wait timers, full offline support | Most free mobile racers lock driving behind fuel timers and aggressive interstitials |
| **Real Exhaust Audio & Crackles** | Authentic recorded Nissan GT-R Fi Exhaust, Nissan 370Z Armytrix, & BMW M3 G80 Fi Exhaust WAVs + `Stock` / `Sport` / `Race` pop modes + Neutral `[V]`/`N` free-revving | Competitors use flat synthetic sine buzzes; players immediately hear the redline overrun bangs |
| **Living Pacific Bay City** | 4 drivable interactive hubs along Ocean Blvd: **Skyline Spiral Parking Tower**, **Pacific Coast Gas Station**, **Pacific Bites Drive-Thru**, **Apex Auto Service** | Combines chill sunset highway cruising with real GTA/Test-Drive-style city stops and walking on foot |
| **Play Anywhere Core (~20 MB Assets)** | Compact Pacific Bay build (heavy legacy Avalon terrain offloaded to `archive/st_johns_avalon_backup/`) | Instant browser load and tiny APK/AAB download on cellular connections |

### Target Player Segments
1. **Chill Late-Night Cruisers (Web + Mobile Touch)**: Drawn by sunset beaches, opt-in `Pacific Lo-Fi 102.1` radio (or playing their own Spotify/AUX), ADAS Cruise & Self-Driving, and seamless car-to-foot transitions.
2. **Enthusiast Car Culture ("Sound & Drift ASMR")**: Drawn by Neutral free-revving crackles, 6-speed paddle shifts with rev-match feedback, rear tire smoke drifting, live paint resprays, and spiral parking tower runs.
3. **Indie / Godot Tech Audience**: Drawn by clean Godot 4.7 GL Compatibility performance, procedural city hubs, and moddable JSON mission + `.pck` CDN packs (`docs/MODULAR_CDN_COMMUNITY_ARCHITECTURE.md`).

---

## 2. Streamlined Architecture & Free Distribution Stack

### 2.1 Source Control & Backup Separation
- Active development stays lean inside `godot_project/` (`assets/` is **~20 MB**, `data/pacific_bay/` streamlined).
- Legacy `archive/`, `tools/cc_sources/`, and `builds/` are excluded via `.gitignore` so GitHub pushes remain small and CI clones in seconds.
- Preserve `godot_project/assets/audio/CREDITS_AUDIO.txt` inside all builds, About panels, and release notes (required for **CC BY 3.0** Wikimedia Commons exhaust audio attribution).

### 2.2 Multi-Platform Distribution Matrix
| Channel | Export Preset (`export_presets.cfg`) | Purpose | Cost |
| :--- | :--- | :--- | :--- |
| **GitHub Pages (Primary Web Demo)** | Preset 2: `Web (Play Anywhere HTML5)` | 1-click zero-install browser version on phone & PC + hosts `privacy_policy.html` | **$0** |
| **itch.io (Indie Discovery Mirror)** | Same HTML5 `.zip` (+ optional macOS/Windows desktop zips) | Captures organic itch.io "New & Popular / Driving" browser traffic | **$0** |
| **GitHub Releases (Direct Testers)** | Preset 1: `Android (Sideload Tester APK)` | Instant APK links for Discord, Reddit, and early testers without store wait | **$0** |
| **Google Play Store (Mobile Scale)** | Preset 0: `Android (Play Closed Test AAB)` | Official Android Store discovery; passes 12-tester / 14-day gate cleanly | **$25 once** |

> [!TIP]
> **Critical Web Export Setting:** Keep **Threads Support = OFF** on Preset 2 (`Web (Play Anywhere HTML5)`). GitHub Pages does not emit COOP/COEP headers natively; single-threaded WebGL works everywhere out of the box, including iOS Safari and Instagram/TikTok in-app browsers.

---

## 3. Storefront Listing, ASO Copy & Visual Asset Kit

### 3.1 Existing Assets vs Pre-Launch Captures Needed
- **Ready in Repository:**
  - App Icons & Adaptive Layers: `godot_project/assets/branding/app_icon_512.png`, `android_adaptive_fg.png`, `android_adaptive_bg.png`, `boot_splash.png`
  - Play Store Banner: `docs/store_assets/feature_graphic_1024x500.png`
  - Privacy Compliance Page: `docs/privacy_policy.html` & `docs/PRIVACY_POLICY.md`
  - Audio License Attribution: `godot_project/assets/audio/CREDITS_AUDIO.txt`
- **Capture Before Publishing (Day 2 Checklist):**
  1. **5–6 16:9 Screenshots** showcasing varied time-of-day lighting (`Sunset`, `Midnight Neon`):
     - Ocean Blvd cruise with speedo & neon skyline
     - Climbing Skyline Spiral Parking Tower / Rooftop Overlook view
     - Pulling through Pacific Bites Drive-Thru menu & pickup window
     - Inside Apex Auto Service bay showing Paint Respray + Exhaust Pop Tuner
     - GT drift corner with rear tire smoke + driver walking at Sunset Pier
  2. **20-Second Trailer (`1080x1920` vertical + `1920x1080` landscape)** featuring engine audio as the hero track (start silent -> Neutral redline crackles -> Ocean Blvd launch -> Spiral climb -> title card).

### 3.2 Ready-to-Paste Store Copy (Google Play & itch.io)
- **Title:** `Midnight Relay: Pacific Bay GT`
- **Short Description (79 chars):** `Drive, drift, refuel & climb spiral parking in Pacific Bay—offline, zero timers.`
- **Full Description Pitch:**
  > **No fuel wait timers. No forced ads. Just Pacific Bay, your coupe, and an open boulevard.**
  >
  > Cruise four lanes of coastal neon in a 6-speed GT coupe, toggle **Neutral (`N`)** to hear real recorded exhaust crackles hit the limiter, or pull off Ocean Boulevard into an interactive city:
  > - **Skyline Spiral Parking Tower:** Climb 3 continuous concrete helical turns to the **Rooftop Overlook**.
  > - **Pacific Bites Drive-Thru:** Pull up to the illuminated intercom kiosk, place an order, and collect at the pickup window.
  > - **Apex Auto Service & Tuning Bay:** Express wash, live body paint resprays, and 3 exhaust overrun tunes (`Stock` quiet / `Sport` crackles / `Race` Stage 2 bangs).
  > - **Pacific Coast Gas Station:** Top up fuel or cruise indefinitely.
  > - **Exit Car Anytime:** Walk piers and rooftops on foot, switch on ADAS Self-Driving (`60+ km/h` lane assist), or keep background music off and spin your own Spotify playlist.
- **Target ASO / itch.io Tags:** `open world driving`, `exhaust sound simulator`, `car cruising game`, `offline drift game`, `godotsandbox`, `free roam car game`, `parking tower`.

---

## 4. 30-Day Week-by-Week Launch Plan

### Week 1 — Package, Ship Live Web URL & Capture Media
1. **Initialize Git & Push Clean Repo:** Verify `git status` excludes `archive/`, `builds/`, and `tools/cc_sources/`.
2. **Download Godot 4.7.2 Export Templates** (`Editor -> Manage Export Templates`).
3. **Export Web HTML5 (`builds/web/index.html`)** -> deploy to **GitHub Pages** + mirror to **itch.io** (`Play in Browser` checked, mobile viewport enabled).
4. **Export Android Tester APK & Play AAB** -> back up release `.keystore` to a password manager + offline USB (losing your Play keystore blocks future app updates permanently). Publish `v1.0-beta1` APK on GitHub Releases.
5. **Record Raw Gameplay Footage:** Capture the 5 screenshots and 4 raw 15-second vertical clips with system audio enabled so exhaust crackles shine cleanly.

### Week 2 — Google Play Closed Testing Sprint (12 Testers / 14 Days)
Google Play personal developer accounts require **at least 12 testers continuously opted in for 14 days** before unlocking Production.
1. **Open Closed Testing Track** in Play Console using your GitHub Pages `privacy_policy.html` URL, `feature_graphic_1024x500.png`, and `v1.0-beta1.aab`.
2. **Recruit 16–20 Testers** (build a 30% buffer above 12 in case someone uninstalls early):
   - Peer swap communities (`r/AndroidClosedTesting`, indie Discord tester channels)
   - Organic showcase posts in `r/AndroidGaming`, `r/godot`, and car enthusiast Discords (always offer the instant **GitHub Pages link** to non-Android viewers alongside the tester opt-in group!).
3. **Collect Micro-Feedback:** Embed a tiny 3-question Google Form link in your tester post (`1. Phone model / Web FPS?  2. Favorite hub: Spiral Parking / Drive-Thru / Service?  3. Any bug or physics glitch?`).

### Week 3 — Short-Form Video Push & Mid-Beta Patch (`v1.0-beta2`)
1. **Post 4 High-Hook Vertical Clips** across TikTok, YouTube Shorts, Instagram Reels, and Reddit video (`v.redd.it` natively uploaded — never paste raw YouTube links on Reddit):
   - Always pin the **1-click browser play link** in the first comment / bio so mobile viewers try the game within 5 seconds of watching.
2. **Ship `v1.0-beta2` Around Day 10:** Bundle tester bugfixes + polish and push an updated AAB/Web build. Google Play reviewers look favorably on real iteration between `beta1` and `beta2` during Closed Testing.

### Week 4 — Play Console Production Review & Public V1 Launch
1. **Complete Production Access Questionnaire** after Day 14 completes: cite exact tester count, 2 concrete tester feedback improvements shipped in `v1.0-beta2`, and clean crash-free rate in Play Vitals.
2. **Cross-Platform V1 Release Push:**
   - Upload `v1.0` to GitHub Releases (`APK` + `macOS` + `Windows`/`Linux` optional) & itch.io Featured Devlog.
   - Launch posts tailored by community:
     - `r/godot` / **Show HN**: highlight `~20 MB` clean asset architecture, GDScript helical tower + modular `.pck` CDN system.
     - `r/AndroidGaming` / `r/iosgaming` (browser link works on Safari!): highlight **"Zero ads, zero timers, offline open-world cruiser with real exhaust pops."**

---

## 5. Ready-to-Shoot 15-Second Short-Form Video Scripts

> **Rule of Thumb:** Every clip starts mid-action inside the first **0.8 seconds** with **game exhaust audio louder than voice/captions** and **no intro logos**.

### Clip 1 — "The Neutral Free-Rev Hook" (Audio ASMR)
- **0.0–3.5s:** Parked under neon canopy at Pacific Coast Gas Station at Night. Overlay text: *"Free browser/mobile car game with ZERO fake engine audio..."*
- **3.5–8.0s:** Tap `N` (Neutral) -> slam throttle -> hit redline **GT-R/370Z/M3 real exhaust pops & bangs** switching `Stock` -> `Race` inside Apex Auto Service.
- **8.0–15.0s:** Shift into 1st gear -> launch out onto Ocean Blvd into sunset slide. End card: *"Play right now in browser / Android — link in bio."*

### Clip 2 — "Can the Coupe Climb 3 Spiral Floors?" (Spatial Challenge)
- **0.0–2.5s:** Pull straight off Ocean Blvd through the glowing `SKYLINE SPIRAL PARKING` portal. Overlay: *"Most mobile maps use flat PNG buildings. I built a real 3-story spiral parking tower."*
- **2.5–11.5s:** Quick speed-ramp timelapse climbing turns 1 -> 2 -> 3 past amber level strips.
- **11.5–15.0s:** Emerge onto the **Skyline Rooftop Overlook** above Pacific Bay -> tap `EXIT` -> driver walks to rooftop rail overlooking the ocean sunset.

### Clip 3 — "Late-Night Drive-Thru & Paint Respray" (Cozy Roleplay)
- **0.0–5.0s:** Pull into **Pacific Bites Drive-Thru** lane -> tap `ORDER` -> pick `Coastal Classic Burger` & `Midnight Berry Shake`.
- **5.0–9.0s:** Roll forward to `PICKUP WINDOW` -> chime + pickup banner -> cruise down Ocean Blvd into **Apex Auto Service** neon garage.
- **9.0–15.0s:** Tap `Midnight Navy` -> `Rosso GT Red` live respray + `Stage 2 Bangs` -> peel back out under glowing cyan arches.

### Clip 4 — "Anti-Mobile-Slop Pitch" (Browser Instant Play)
- **0.0–4.0s:** Split text overlay over sunset Ocean Blvd GT drift smoke: *"POV: A mobile car game without fuel timers, forced ads, or 4 GB downloads."*
- **4.0–11.0s:** Show Touch Controls pill toggling on -> ADAS Self-Driving cruising beside Ocean Blvd traffic -> exiting car onto the sand/pier.
- **11.0–15.0s:** Text: *"~20 MB core assets. Plays on iPhone, Android, or PC browser in 1 click."*

---

## 6. Lightweight Growth Metrics & Post-Launch Roadmap

### Privacy-Preserving KPIs (Zero In-Game Spyware)
Keep our **zero telemetry / zero tracking** pledge (`docs/PRIVACY_POLICY.md`) completely intact by tracking only platform-native aggregates:
- **Web Conversion:** GitHub Pages traffic (Cloudflare Web Analytics, cookie-free) + itch.io browser plays/session completions.
- **Direct Mobile Demand:** GitHub Releases APK downloads per tag + itch.io Android clicks.
- **Store Health:** Google Play Store listing conversion rate, 14-day tester retention, ANR/crash-free session % (>99.5% target).

### Post-V1 Content Beats (Keeping Players Coming Back via CDN Packs)
1. **Drop 1 (`Community Challenges v1`):** Weekly Time-Trial JSON mission packs pushed via `catalog.json` (zero app store re-review required).
2. **Drop 2 (`Pacific Harbour Boat & Pier Pack`):** Restore optional downloadable `.pck` packs built on the lightweight core (`docs/MODULAR_CDN_COMMUNITY_ARCHITECTURE.md`).
3. **Drop 3 (`Archived Classic Map DLC`):** Optional standalone downloadable revival of Downtown St. John's (stored safely in `archive/st_johns_avalon_backup/`) for desktop/Wi-Fi players who want an extra map without inflating the base download.
