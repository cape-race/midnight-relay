# Midnight Relay: Pacific Bay GT

**Offline-first Godot 4.7 coastal cruiser** — zero ads, zero wait timers, and only **20 MB** of streamlined active game assets.

- **Play Live in Browser (HTML5):** https://cape-race.github.io/midnight-relay/
- **Privacy Policy:** https://cape-race.github.io/midnight-relay/privacy_policy.html

---

## Highlights (Pacific Bay Streamlined Edition)

- **4 Interactive City Hubs on Ocean Boulevard (`pacific_city_hubs.gd`):**
  1. **Skyline Spiral Parking Tower** — 3 continuous helical concrete levels climbing up to the panoramic **Rooftop Overlook**.
  2. **Pacific Bites Drive-Thru** — interactive order intercom menu and pickup window flow.
  3. **Pacific Coast Gas Station** — drive-under canopy pumps (`Refuel` + `Express Gloss Wash`).
  4. **Apex Auto Service & Tuning Bay** — twin drive-in bays with wash, live body paint resprays, and exhaust overrun tuning.
- **Authentic Recorded Sports-Car Exhaust & Pops:** Extracted CC BY 3.0 loops and crackles (`Nissan GT-R Fi Exhaust`, `Nissan 370Z Nismo Armytrix`, `BMW M3 G80 Fi Exhaust`) with **Neutral (`N` / `V`)** free-revving and selectable **`Stock` (no pops) / `Sport` / `Race`** overrun modes. See [CREDITS_AUDIO.txt](godot_project/assets/audio/CREDITS_AUDIO.txt).
- **GT Driving & On-Foot Exploration:** 6-speed paddle shifters (`Q` / `F`), progressive rear-smoke drifting (`Space`), ADAS Self-Driving (`Z`) & Cruise Control (`T`), opt-in Lo-Fi / Synth / Ambient radio (`N`), and exit-car walking anywhere on foot (`E`).

---

## Quick Start

### Run Locally (Godot 4.7.2+)
```bash
godot --path godot_project
```

### Controls
| Action | Desktop | Touch / Mobile HUD |
| :--- | :--- | :--- |
| Drive / Steer | `W A S D` / Arrows | Touch pedals & Left/Right arrows (or Slider / Tilt) |
| Drift / Handbrake | `Space` | `DRIFT` |
| Paddle Shifts (`M1–M6`) | `Q` Down / `F` Up / `G` Mode | Instrument Cluster HUD pills |
| Neutral Free-Rev | `V` / `0` | `N` pill |
| City Hubs / Exit Car | `E` | Context orb (`REFUEL`, `ORDER`, `PICKUP`, `SERVICE`, `EXIT`) |
| ADAS Self-Drive / Cruise | `Z` / `T` | Mode pills |
| Radio Toggle / Cycle | `N` / Settings | Radio pill |

---

## Distribution & Documentation
- **Automated Web Deploy:** [.github/workflows/deploy-pages.yml](.github/workflows/deploy-pages.yml) exports the Web HTML5 build (single-threaded WebGL2) automatically on pushes to `main`.
- **Launch & Marketing Playbook:** [docs/LAUNCH_AND_MARKETING_PLAN.md](docs/LAUNCH_AND_MARKETING_PLAN.md)
- **Mobile & Release Guide:** [docs/MOBILE_AND_GITHUB_RELEASE_GUIDE.md](docs/MOBILE_AND_GITHUB_RELEASE_GUIDE.md)
- **Modular CDN Add-On Spec:** [docs/MODULAR_CDN_COMMUNITY_ARCHITECTURE.md](docs/MODULAR_CDN_COMMUNITY_ARCHITECTURE.md)
- **Audio Credits (CC BY 3.0):** [godot_project/assets/audio/CREDITS_AUDIO.txt](godot_project/assets/audio/CREDITS_AUDIO.txt)
