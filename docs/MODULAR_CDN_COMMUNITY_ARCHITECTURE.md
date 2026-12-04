# Midnight Relay — Zero-Bloat Base Core + Modular CDN Add-On Architecture

> **Design Principle:** Ship one ultra-fast, free cross-platform core (~25–35 MB) covering Pacific Bay Coast + vehicle physics + UI, and stream high-detail interiors, characters, specialty vehicles (such as speedboats + offshore islands), and community missions on demand from a global CDN.

---

## 1. Thin Base Core vs. Modular CDN Add-Ons

Instead of bundling gigabytes of assets up front, everything beyond the core cruiser lives in self-contained **Resource Packs (`.pck`) + Signed Manifests (`.json`)** hosted on low-cost edge storage (**Cloudflare R2** with zero egress fees, **Backblaze B2 + Cloudflare**, or **GitHub Releases + jsDelivr**):

```text
[Free Base App (~30 MB)]
  ├─ Core Driving Physics (6-speed GT + ADAS + Paddle Shifters)
  ├─ Base Maps (Pacific Bay Coast, St. John's Downtown, Cape Avalon)
  ├─ Radio / Local Tape / AUX System
  └─ AddonManager + Sandboxed MissionManager
           │
           ├── GET catalog.json (CDN Edge, <10 KB, cached locally)
           └── On-Demand Pack Fetch (.pck + .json + SHA-256 verify)
                 ├─ community_midnight_gt_pack   (JSON missions)
                 ├─ island_speedboat_addon.pck   (Marine physics + Island + Pier)
                 ├─ neon_arcade_interior_pack.pck(Enterable building + NPCs)
                 └─ jdm_coupe_fleet_pack.pck     (New drivable vehicles)
```

---

## 2. Progressive Precision ("Core Shapes + On-Demand Detail")

Your core engine never rewrites physics or breaks precision when new detail arrives:
1. **World Anchors stay fixed in the Base Map**: Buildings, marinas, hills, and road graph coordinates (`RoadNetwork` + `park_pos`) remain invariant across updates.
2. **Capabilities Declared via Registry**: When a player installs a pack (`.pck` via `ProjectSettings.load_resource_pack(path, false)`), `AddonManager` registers what new systems that pack supplies (`"marine": true`, `"interiors": true`, `"characters": true`, `"vehicles": [...]`).
3. **Mission Dependency Checking (`requires_packs`)**: If a community mission uses a **Speedboat** to cross to an island or enters an interior **Diner / Arcade**, the mission manifest lists `"requires_packs": ["island_speedboat_addon"]`. When clicked, the client prompts a 1-click download, mounts the pack live via `load_resource_pack()`, activates the boat controller / interior portal at the exact world anchor, and lets the player run the task cleanly—and press **Clear Cache** anytime to reclaim storage.

---

## 3. Sandboxed Community Mission Format (`Schema v1`)

Community-created missions are **pure JSON** (zero untrusted executables or arbitrary GDScript), eliminating malware risk for players and app stores:

```json
{
  "schema_version": 1,
  "pack_id": "community_midnight_gt_pack",
  "title": "Midnight GT Sprint Pack",
  "author": "Midnight Community",
  "missions": [
    {
      "id": "comm_ocean_200_sprint",
      "title": "200 KM/H Ocean Blvd Sprint",
      "author": "Midnight Relay Community",
      "subtitle": "Stretch 4th & 5th gear above 130 km/h down Ocean Blvd to Sunset Beach.",
      "requires_packs": [],
      "steps": [
        {
          "landmark_id": "sunset_beach",
          "label": "Blast East & Park at Sunset Beach",
          "pos": [190.0, 7.5, 232.0],
          "radius": 22.0,
          "require_stop": true,
          "hint": "Shift up cleanly with [F]!"
        }
      ]
    }
  ]
}
```

### Safe Publishing Pipeline (Community Creators -> CDN)
1. **In-Game Mission Builder (`[K]` -> Create Mission)**: Any player drops waypoints using their parked car (`Use Current Car Spot`) or map landmarks, writes a title & hint, and exports a verified `schema_version: 1` `.json` file under `user://community_missions/`.
2. **Community Submission (GitHub PR / Web Form)**: Creators submit their JSON (and optional Blender `.glb`/`.pck` pack).
3. **Automated CI Validator**: Checks schema bounds, coordinate safety, max file size, and SHA-256 hash, then publishes the updated `catalog.json` + `.pck` to the CDN bucket.
4. **In-Game Sync**: Players refresh the `[K]` Add-Ons Hub, download in seconds, play immediately, and clear old packs cleanly whenever desired.
