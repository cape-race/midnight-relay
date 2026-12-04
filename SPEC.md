# Midnight Relay (Working Title) — Full Game & Technical Specification

> A cozy, early-2000s retro open-world driving game inspired by the coastal roads, foghorns, aviation & radio heritage, and quiet late-night memories of Newfoundland and Labrador. Zero timers, zero violence, smooth 60 FPS across mobile, desktop, and web.

---

## 1. Vision & Core Pillars

- **Emotional Goal ("The Plot")**: Flow state + gentle curiosity. A 10–15 minute mental reset after work or late at night—no battle passes, no ticking clocks, no aggressive AI, and no grind.
- **Visual Identity ("Honest Polish")**: Early-2000s PS2-era boxy 3D aesthetic (*GTA: Vice City*, *Driver 2*, *Tanki Online* charm). Sharp low-poly silhouettes, crisp low-res pixel textures (Nearest filtering), warm golden-hour/twilight color grading, and exponential Atlantic fog—deliberately avoiding both glossy "AI plastic" and muddy flat-lit 2013 asset flips.
- **Playable OR Watchable**: Works both as a tactile third-person cruiser and as a **Zen Autopilot / Documentary Mode** you can watch while eating dinner or unwinding.
- **Respectful Fictionalization**: Inspired by real Newfoundland & Labrador culture and geography under fictionalized place names (e.g., *Cape Avalon*, *Foghaven Island*) with a clean 3-second boot disclaimer:
  > *"Inspired by the coastal roads of Atlantic Canada. All locations and events are fictional—drive safely and respect local communities."*

---

## 2. Target Hardware, Toolchain & Performance Budget

### Target Platform Compatibility & Toolchain
- **Baseline Hardware**: Low-power integrated GPU laptops, mid-range Android phones, iOS, and WebGL2 browsers
- **Game Engine**: **Godot 4.7.2** (`GL Compatibility` renderer)
- **3D Modeling**: **Blender 3.6+**
- **Android Tooling**: **JDK** + **Android Platform Tools (`adb`)**
- **Workflow Rule for Integrated & Mobile GPUs**:
  - In Godot 4, always use the **`Compatibility` (OpenGL ES 3.0)** renderer.
  - In Blender, model in **Solid** shading mode (never Cycles); disable heavy viewport ambient occlusion/bloom; export meshes as compact `.glb` (glTF Binary).
  - *Constraint as a superpower*: If a scene runs smoothly at 60 FPS on entry-level integrated graphics, it runs effortlessly on mid-range Android phones and web browsers.

### Multi-Platform Export Targets (Single Codebase)
| Platform | Priority | Notes |
| --- | --- | --- |
| **macOS / Windows / Linux** | Phase 1 (Dev & Test) | Instant local iteration with WASD / Arrow keys / Gamepad |
| **Web (HTML5 / itch.io)** | Phase 2 (Sharing) | Zero-install browser play for Reddit / X / TikTok feedback |
| **Android (APK / AAB)** | Phase 2–3 (Primary Mobile) | Exported via Godot Android templates + existing `adb` & JDK |
| **iOS (iPhone / iPad)** | Phase 4 (Optional) | Supported via Xcode export on macOS when ready |

### Strict 60 FPS Performance Budget
- **Visible Triangles in Frustum**: ≤ 45,000 tris
- **Draw Calls**: ≤ 100 per frame (merge static environment props per district; share material atlases)
- **Textures**: `256×256` or `512×512`, `Nearest` (pixelated) filtering, no heavy PBR normal/roughness stacks
- **Lighting**: 1 directional sun/moon light (soft or disabled real-time shadows on mobile low preset), baked vertex colors/lighting, lightweight omni/spot lights for car headlights and neon awnings, exponential distance fog (`Fog` in `WorldEnvironment`) to mask chunk draw distance cleanly.

---

## 3. World & Map Architecture

A **compressed ~3–4 km loop** (10–15 minutes end-to-end at cruising speed) delivering a GTA-style city-to-coast-to-island transition without laggy open-world bloat. Real street curves for the harbor town can be bootstrapped in Blender via the free **Blosm (OpenStreetMap)** add-on and simplified into boxy early-2000s geometry.

### Version 1.0 Map — Six Connected Districts
1. **Pine Pond Cabin (Home Base — Terra Nova-inspired)**
   - Quiet wooded dirt track by a pond; park your car to change paint/rims/suspension, pick time of day or weather, or launch an outing.
2. **Harbor Town / "The Row" (Downtown St. John's-inspired)**
   - Steep colorful Jellybean Row hill streets, waterfront docks, bakery, vinyl record shop, harbor pub (*Screech-In* Easter egg), neighborhood car wash, and coastal mechanic garage.
3. **Neon Drive-In Diner & Corner Gas Station**
   - Glowing retro drive-in canopy (pull in and flash headlights for a burger/milkshake tray pause), 24-hour 3:00 AM French Vanilla drive-thru, and highway gas station convoy meet-up spot.
4. **Ferry Dock & "Foghaven" Outpost (Portugal Cove → Bell Island-inspired)**
   - Roll-on/roll-off coastal ferry crossing with deep ferry horn; quiet island roads, tiny local grocery store, roadside fish-and-chips cart, and a clearly decommissioned, wildflower-overgrown vintage airstrip for stress-free speed/drift practice.
5. **The Coastal Loop & Cape Lighthouse (Irish Loop, Ferryland & Cape Race-inspired)**
   - Sweeping ocean-cliff highway, stone bridge, grassy lighthouse picnic peninsula, boggy marshlands (calm roadside moose encounters), wooden fishing stages on stilts, puffin sea-stack cliffs + drifting Iceberg Alley lookouts, and a blinking Cape lighthouse with the signature two-tone diaphone foghorn.
6. **Historic Cable Station & Oceanic Airport (Heart's Content & Gander-inspired)**
   - Victorian brick transatlantic cable station on the bay (amateur radio/Morse heritage & QSL card stop) plus a mid-century airport perimeter lookout & roadside aviation museum with classic prop aircraft.

### Version 2.0 Expansions (Explicitly Deferred Until V1.0 Ships)
- **Southern "Mini-France" Ferry** (*Saint-Pierre & Miquelon*-inspired): Cobblestone streets, boulangerie espresso/croissant stop, French radio station, customs stamp.
- **Northern Aurora Highway** (*Trans-Labrador*-inspired): Long remote wilderness night drive under animated Northern Lights.
- **The Forgotten Zone** (Urban-exploration / *Chernobyl*-inspired): Quiet, overgrown abandoned radar domes & coastal ghost towns with a clicking dashboard Geiger counter (pure reflection, zero combat).

---

## 4. Core Gameplay Systems Specification

### 4.1 Vehicle Physics & Camera ("Game Feel")
- **Controller**: Arcade-tuned `VehicleBody3D` (or custom 4-wheel raycast `RigidBody3D`) featuring:
  - Soft suspension travel and visible body roll in corners
  - Forgiving grip on dry asphalt; controllable, playful slide on wet asphalt and gravel
  - Subtle tire skid marks & gravel dust particles on sharp turns
  - Dashboard prop anchor (steaming French Vanilla cup; drive-in food tray when parked under awning)
- **Camera System**:
  - **Primary**: Smooth third-person GTA-style chase camera with speed-reactive spring lag and gentle height adjustment on steep hills.
  - **Toggles**: Slightly wider scenic chase view, cinematic orbit camera (when parked or in Zen Autopilot), interior driver/cockpit view (`Cam_Interior`), and rear-view glance.
- **Vehicle Rigging & Interaction Hierarchy (`assets/models/coupe_2000s.glb` under `Car2000s`)**:
  - **Body & Cabin**: `CarBody` (with recessed headlights, multi-chamber taillights, and open door cutouts), `CabinInterior` (dashboard, amber gauges, bucket seats, cup holder prop), `SteeringWheel` (hub-centered for steering rotation), and `DriverAvatar` (toggleable seated low-poly driver visible through semi-transparent `CarGlass_Tinted`).
  - **Articulated Doors**: `DoorHinge_L` → `Door_L` and `DoorHinge_R` → `Door_R` (pivoted at front A-pillar hinges with frameless glass, side mirrors, and interior door cards for open/close animations).
  - **Wheels**: `WheelFL`, `WheelFR`, `WheelRL`, `WheelRR` (axle-centered for `VehicleWheel3D`).
  - **Interaction & Attachment Anchors**: `Seat_Driver`, `Seat_Passenger`, `ExitPoint_L`, `ExitPoint_R`, `DoorInteract_L`, `DoorInteract_R`, `Cam_Interior`, `CupHolder_Mount`, `Headlight_L`, `Headlight_R`, `Taillight_L`, `Taillight_R`.

### 4.2 Input Abstraction & Smooth Steering Ergonomics (Desktop + Mobile)
All gameplay logic binds exclusively to Godot InputMap actions—never raw keys or touch coordinates:
- `steer_left`, `steer_right`, `accelerate`, `brake`, `handbrake`
- `camera_cycle`, `headlights_toggle`, `wipers_toggle`
- `radio_next`, `radio_prev`, `radio_aux_open`
- `autopilot_toggle`, `chill_gas_toggle`, `handling_toggle`, `horn_flash`, `scrapbook_open`, `pause_menu`
- **Player-Selectable Steering Feel Presets**:
  - **Smooth Cruise (Default)**: Non-linear progressive curve (`pow(abs(x), 1.75)`), gentle turn-in (`1.65`) with fast self-centering (`4.8`), instant counter-steer boost, narrow highway lock (`0.11 rad` above 80 km/h vs. `0.46 rad` low speed), and yaw damping + slip stability assist to eliminate fishtailing.
  - **Classic Arcade**: Near-linear curve (`1.15`), rapid turn-in (`3.4`), wider highway lock (`0.22 rad`), and lighter yaw/slip assist for a snappier old-school *GTA* feel.
  - **Sensitivity Slider**: `Low / Medium / High` user tweakable multiplier.
- **Mobile Control Options (Auto-Shown on Touch Devices)**:
  1. **Analog Thumb Drag Slider (Default Mobile)**: Dragging a thumb left/right anywhere along the bottom steering zone gives true continuous analog steering—far smoother than binary buttons.
  2. **One-Thumb "Chill Auto-Gas" Mode**: Car holds a calm cruising speed automatically while the player steers effortlessly with one thumb (press brake anytime to slow/stop).
  3. **Optional Tilt / Gyroscope & Classic Steer Buttons**: Selectable in settings for player preference.

### 4.3 Dynamic Time, Weather & Atmosphere
- **Time-of-Day Presets & Cycle**: Slow configurable cycle (e.g., 15 real minutes = 24 in-game hours) plus direct presets (`3:00 AM Stars`, `5:30 AM Dawn`, `Bright Morning`, `Golden Hour`, `Twilight Mist`).
- **Atlantic Weather Shift**: Smoothly interpolates fog density, wind sound, sky palette, and light drizzle (`Clear` → `Coastal Mist` → `Light Atlantic Rain`). Headlights and town streetlights switch on automatically at dusk.

### 4.4 Comfort Meter (Zero-Timer Skill Loop)
- Used on passenger/convoy/fragile-cargo outings instead of countdown timers.
- Tracks gentle acceleration, smooth cornering, avoiding curb slams, and slowing smoothly for roadside moose.
- Never triggers a "Game Over"—a high comfort score simply rewards warm passenger dialogue bubbles and a clean stamp in your Glovebox Scrapbook.

### 4.5 Modular 10–15 Minute Outings & Procedural Radio Calls
Each outing is a lightweight data resource (`res://data/drives/*.json` or `.tres`) defining: `id`, `title`, `start_spawn`, `waypoints[]`, `time_preset`, `weather_preset`, `uses_comfort_meter`, `dialogue_triggers[]`, `scrapbook_reward_id`.

**Core Handcrafted Outings (V1.0)**
1. **The Ferry Arrival** (Opening drive off the mainland ferry into Harbor Town)
2. **Jellybean Row Dinner Date** (Smooth hill pickup + waterfront restaurant parking with Comfort Meter)
3. **Signal Hill Sunset Convoy** (Cruise with 2 AI friend cars from the gas station up to the ridge overlook)
4. **3:00 AM French Vanilla Dawn Run** (Late-night drive-thru stop → empty coastal highway → watch 5:30 AM sunrise before mist rolls in)
5. **Late-Night Drive-In Zen Loop** (Neon drive-in burger stop → corner gas station → quiet street cruise → coastal highway hop)
6. **Last Wednesday Ferry to Foghaven** (Night ferry crossing → quiet island cliffs → fish cart & grocery stop → optional vintage airstrip sprint)
7. **Ferryland Lighthouse Picnic** (Bakery pickup → sweeping coastal cliffs → grassy peninsula parking)
8. **Foggy Marsh Watch** (Dusk coastal fog, radio moose warning, calm stop as a bull moose crosses safely in your headlights)
9. **Late-Night Vinyl & Cable Relay Run** (Deliver records/vacuum tubes to the historic Cable Station in light rain)
10. **Puffin Cliffs & Iceberg Lookout** (Headland boardwalk viewpoint with puffin colony and drifting icebergs)
11. **Midnight Airport Pickup & Car Wash** (Wash road dust, tune paint/suspension, pick up an old friend by the oceanic runway)
12. **Pure Free-Roam Cruise** (Zero objectives—pick car, weather, time, and radio)

**Evergreen Replayability**: After handcrafted drives, an optional **Shortwave Radio Generator** offers endless randomized 5–10 minute untimed errands across random destinations, weather, and times of day.

### 4.6 Zen Autopilot / Documentary Mode
- **1-Tap Toggle** (`autopilot_toggle` button on HUD or main menu).
- Switches vehicle steering/throttle to a calm spline follower along the map's road `Path3D` network (reusing the same road graph as ambient traffic).
- Automatically slows for sharp bends and moose encounters, pulls into scenic stops/drive-ins, and rotates slow cinematic chase/hood/roadside cameras so players can eat or relax hands-free.

### 4.7 Glovebox Scrapbook (Collectibles & Persistence)
Saved locally to `user://save_data.json`:
- **Ham Radio QSL Cards** (e.g., *VO1TAC*-inspired Transatlantic Cable Station confirmation cards)
- **Airport Bookmarks & Oceanic Flight Strips**
- **Retro Coastal Postcards** (with 2-sentence real-world Newfoundland culture/history notes)
- **Stamped Ferry Stubs & Diner Receipts**
- **Car Garage Unlocks** (retro paint palettes, fog lights, rim styles, dash trinkets)

### 4.8 Ambient World Life (Lightweight)
- **AI Traffic**: 10–15 low-poly vehicles following spline loops with simple forward raycasts to yield cleanly to the player.
- **Wildlife Moments**: Triggered by radio warning near coastal bogs; bull moose stands peacefully by the shoulder, waits if player slows/stops, triggers a quiet passenger reaction/photo, and walks calmly into the trees (zero violent collision mechanic).

---

## 5. Audio & Copyright-Safe Music Architecture

To deliver cinematic vibes (like *Gladiator* or synthwave) with **zero copyright takedown risk**:

1. **Built-In Royalty-Free / CC0 Stations** (works offline & in Web builds):
   - *88.4 Dawn Ambient* (cinematic strings/piano — CC0/CC-BY via Pixabay, Free Music Archive, Scott Buckley, Kevin MacLeod)
   - *94.2 Retro Synth / Lo-Fi* (OpenGameArt / Pixabay chillwave)
   - *Coastal Weather & Foghorn* (ambient ocean waves + spatialized Cape Race two-tone diaphone foghorn)
2. **AUX / Spotify Seamless Integration**:
   - Dedicated `AUX / Streaming` station on the in-car radio dial.
   - 1-tap `OS.shell_open()` deep link opens a curated external Spotify playlist (`spotify:playlist:...`) in the user's own app.
   - Engine configures OS audio session mixing so external Spotify/Apple Music continues playing smoothly while in-game music auto-mutes—leaving engine hum, rain, wipers, and foghorns layered on top.
3. **Local Custom Tape Deck** (Desktop & Android):
   - Scans a user-accessible `CustomRadio/` folder for `.mp3`/`.ogg` tracks (classic GTA User Track Player style).
4. **Optional Hidden Dial Frequency**:
   - *Oceanic ATC / Shortwave Morse* tucked at the edge of the radio dial—off by default for mainstream relaxation, discoverable near the Airport or Cable Station for aviation/radio enthusiasts.
5. **Diegetic Sound Effects (Freesound / CC0)**:
   - Pitch-scaled engine hum, tire/gravel roll, windshield wipers & rain loop, radio static click, car door thud, ferry horn, and two-tone coastal foghorn.

---

## 6. Fundamental Model Layer, Menus & Project Structure

### Architecture Overview
All menu screens, map/atmosphere settings, handling presets, outings, and collectibles read from and write to one centralized model layer (`GameState` autoload + typed `Resource` models + JSON catalogs), preventing ad-hoc hardcoded state:

### Current Architecture Update
- **Pacific Bay Coast Flagship Map (`scenes/world/pacific_bay.tscn`, `scripts/world/pacific_bay_world.gd`)**: Stylized SF/LA-inspired open coastal peninsula generated by `blender/terrain/build_pacific_bay.py` (`pacific_bay.glb` + `data/pacific_bay/road_graph.json`) featuring Ocean Boulevard coastal palm drive, vibrant neon/Art Deco downtown blocks, steep Painted Ladies Victorian hills, vermilion Pacific Bay suspension bridge, Point Pacific Lighthouse headland overlook, 4 scenic flat parking turnouts with sculpted parked cars, live-cycling traffic lights, GL Compatibility custom sky/ocean/asphalt shaders (`assets/shaders/`), and 20-vehicle sculpted AI traffic (`assets/models/traffic_fleet.glb`, `scripts/world/traffic_manager.gd`) with dynamic brake lights and lead-vehicle distance radar.
- **6-Speed GT Powertrain (>120–215 km/h), Paddle Shifters, Shift Timing Bar & Tesla-Style ADAS (`scripts/vehicle/arcade_car.gd`, `scripts/models/vehicle_telemetry_data.gd`)**: Real 6-speed + Reverse ratio gearbox (`D1–D6` / `M1–M6`, up to `215 km/h`, high-speed steering taper & speed-scaled aero stability) with paddle shifting (`[Q]`/`[F]` paddles, `[G]` mode toggle, rev-limiter & over-rev guard, `10-LED` optimal shift-timing light bar & `PERFECT SHIFT` / `REV MATCH!` millisecond timing badge), Adaptive Cruise Control (`[T]`, `30–180 km/h`, lead-vehicle headway braking telemetry), and Self-Driving (`[Z]`) with predictive intersection slowdown, road-network A* GPS routing (`RoadNetwork`), and two-stage Tesla-style driver monitoring alerts (`Stage 1 Attention [X]` -> `Stage 2 Takeover "I need assistance!" [U]`).
- **Modular CDN Add-On Engine & Community Missions (`scripts/systems/addon_manager.gd`, `scripts/ui/community_hub_hud.gd`, `docs/MODULAR_CDN_COMMUNITY_ARCHITECTURE.md`)**: Thin base core with progressive on-demand `.pck` resource-pack mounting (`ProjectSettings.load_resource_pack`), SHA-256 verification, remote CDN `catalog.json` syncing, capability registry (`mission_packs`, `marine`, `interiors`, `characters`, `vehicles`), in-game Mission Creator writing schema-v1 `.json` files to `user://community_missions/`, local `.json`/`.pck` import, and `Clear Cache` cleanup (`[K]` Hub).
- **Optional Coastal Tasks (`scripts/drives/mission_manager.gd`, `scripts/ui/mission_hud.gd`)**: 6 built-in + installable community Pacific Bay drives/tasks selectable via `[J]` with a lightweight 3D golden waypoint beacon, distance pill, GPS route sync, and non-blocking return to endless free-roam.
- **Icon-First Automotive HMI & Media Selector (`scripts/ui/icon_button.gd`, `scripts/ui/instrument_cluster.gd`, `scripts/ui/radio_hud.gd`, `scripts/ui/minimap_hud.gd`, `scripts/systems/car_audio.gd`)**: Frosted vector icon dock replacing legacy text clutter, analog RPM dial paired with interactive paddle/gear card & 10-LED shift bar, collapsible Live Powertrain & ADAS Telemetry card (`[I]`), rotatable GTA circular radar + GPS destination picker (`[M]`), and `[N]` In-Car Radio & Media Drawer (station list, local `.mp3/.ogg/.wav` import, and macOS AppleScript / Android AUX external playback hooks for Spotify & Music).
- **Reusable Vehicle Scene & Stability/Headlight Layering**: `scenes/vehicle/retro_car.tscn` uses `center_of_mass = (0, -0.18, 0)`, active anti-roll and anti-pitch stabilizing torque, and low roll influence. Its headlights sit ahead of the nose on `light_cull_mask = 1`, while `CoupeModel` and the wheels use Visual Layer 2 to prevent tire and fender light spill.
- **Greater St. John's & Avalon Streaming Pipeline**: Terrarium DEM elevation and Geofabrik PBF road/building data feed chunked Greater St. John's and Avalon Peninsula `.glb` scenes indexed by `data/avalon_chunks/manifest.json`. `scripts/world/avalon_world.gd` keeps a collider-ready 3×3 neighborhood around the car, reuses shared Nearest-filtered retro materials, and streams the wider backdrop with Stop signs, live-cycling Traffic Signals, and spaced crosswalks.
- **Typed Models (`scripts/models/`)**:
  - `game_settings_data.gd` — Handling preset, steering method, sensitivity, cruise control default, camera default, atmosphere defaults, audio levels, and `user://settings.cfg` persistence (`ConfigFile`).
  - `atmosphere_presets.gd` — Standardized Time-of-Day (`midnight_3am`, `dawn_530`, `morning`, `golden_hour`, `twilight`) and Weather (`clear`, `coastal_mist`, `light_rain`, `foggy_gale`) profiles computing sky, sun, fog, and auto-headlight state.
  - `drive_session_data.gd` — Active map district, outing metadata, active atmosphere, and Comfort Meter state.
- **Data Catalogs (`data/`)**: `maps.json`, `drives/outings.json`, and `scrapbook/items.json`.
- **Standard Menu Flow**: `main_menu.tscn` (District, Outing, Map Settings, Glovebox Scrapbook, Settings) → `pacific_bay.tscn` / `test_drive.tscn` (live `EnvironmentController` + `PauseMenu` on `Esc` with shared `settings_menu.tscn` that previews Time/Weather live).

```text
game/
├── SPEC.md                        # This specification
├── initial-data.txt               # Original brainstorm transcript
├── blender/                       # Source .blend files (not exported into builds)
│   ├── cars/
│   ├── landmarks/
│   └── terrain/
└── godot_project/                 # Godot 4 project root (project.godot)
    ├── project.godot              # Compatibility renderer, GameState autoload & InputMap
    ├── assets/
    │   ├── models/                # Exported .glb files from Blender / CC0 packs
    │   ├── textures/              # 256x256 / 512x512 nearest-filtered textures
    │   └── audio/                 # Engine SFX, foghorn, rain, CC0 radio tracks
    ├── data/
    │   ├── maps.json              # District & map definitions
    │   ├── drives/outings.json    # Modular 10–15 min outing definitions
    │   └── scrapbook/items.json   # Postcards, QSL cards, bookmarks metadata
    ├── scenes/
    │   ├── main/                  # main_menu.tscn (entry) & test_drive.tscn
    │   ├── vehicle/               # Boxy sports car, chase camera, autopilot
    │   ├── world/                 # Test road -> compressed 6-zone coastal map
    │   └── ui/                    # settings_menu.tscn, pause_menu.tscn
    └── scripts/
        ├── models/                # game_settings_data.gd, atmosphere_presets.gd, drive_session_data.gd
        ├── ui/                    # main_menu.gd, settings_menu.gd, pause_menu.gd
        ├── vehicle/               # Arcade vehicle physics & comfort meter
        ├── systems/               # game_state.gd (autoload), environment_controller.gd
        └── drives/                # Outing runner & dialogue bubble controller
```

---

## 7. Phased Build Roadmap

| Phase | Milestone | Deliverable & "Done" Criteria |
| --- | --- | --- |
| **Phase 1: Core Toy** | Driving Feel & Camera | 1 boxy retro sports car on a foggy test road with hills, third-person chase camera, desktop + mobile touch controls, and basic engine audio running cleanly at 60 FPS. |
| **Phase 2: Starter Loop** | First Coastal Slice | Compact Blender `.glb` coastal loop (colorful town block → bridge → misty cliff road → blinking lighthouse with Cape Race foghorn) + Web (HTML5) & Android test export. |
| **Phase 3: The Soul** | Radio, Autopilot & 3 Drives | In-car radio (CC0 + Spotify AUX + hidden ATC), 1-tap Zen Autopilot mode, dynamic dawn/fog cycle, Comfort Meter, Glovebox Scrapbook, and 3 outings (Dinner Date, 3 AM Dawn Run, Drive-In Loop). |
| **Phase 4: Full V1.0 & Share** | Complete World & Playtest | Add Foghaven Ferry + vintage airstrip, Cable Station QSL card, Puffin/Iceberg lookouts, moose encounter, remaining outings, and publish a 15-second clip + free itch.io / Android test build. |
