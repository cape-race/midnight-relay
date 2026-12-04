# Midnight Relay — Mobile, Web (Play Anywhere) & GitHub Release Guide

## 1. Publishing the Repo to GitHub
The `.gitignore` in the repository root excludes `godot_project/.godot/`, `.blend1` backups, and exported binaries (`builds/`, `*.apk`, `*.aab`), keeping git history compact and clean.

```bash
cd path/to/midnight-relay
git init
git add .
git commit -m "Midnight Relay V1: Pacific Bay mobile, GT drift & on-foot explorer"
gh repo create midnight-relay --public --source=. --push
```

---

## 2. Play Anywhere on Phone & PC (GitHub Pages Web Export)
Midnight Relay uses **Godot 4.7 GL Compatibility** with procedural/compressed textures and original WAV audio, so it runs directly inside mobile Safari/Chrome and desktop browsers with zero install.

1. In Godot Editor: **Project -> Export -> Add -> Web (HTML5)**.
2. Use **Threads Support = OFF** (or enable `coi-serviceworker.js` for SharedArrayBuffer on GitHub Pages) and export to `builds/web/index.html`.
3. Enable **GitHub Pages** (`Settings -> Pages -> GitHub Actions` or `gh-pages` branch). Players on iPhone, Android, Mac, and Windows can click your URL and drive immediately — Touch Controls appear automatically on mobile viewports (`Touch / Mobile HUD = Auto`).

---

## 3. Exporting for Android Phones (`APK` / Play Store `AAB`)
- `godot_project/export_presets.cfg` is pre-configured with three compact presets optimized for the streamlined Pacific Bay core (~20 MB `godot_project/assets/`):
  - **Preset 0 (`Android (Play Closed Test AAB)`)** -> `builds/android/midnight_relay_v1_beta1.aab`
  - **Preset 1 (`Android (Sideload Tester APK)`)** -> `builds/android/midnight_relay_v1_beta1.apk`
  - **Preset 2 (`Web (Play Anywhere HTML5)`)** -> `builds/web/index.html`
- `project.godot` and branding assets under `godot_project/assets/branding/` supply:
  - `app_icon_512.png`, `android_adaptive_fg.png`, `android_adaptive_bg.png`, `boot_splash.png`
  - Play Store banner in `docs/store_assets/feature_graphic_1024x500.png`
  - Privacy Policy HTML ready for GitHub Pages in `docs/privacy_policy.html` (and `docs/PRIVACY_POLICY.md`)
- In Godot Editor:
  1. **Editor -> Manage Export Templates -> Download** (4.7.2).
  2. Set Android SDK + debug/release keystore under **Editor Settings -> Export -> Android**.
  3. **Project -> Export**: pick `Android (Play Closed Test AAB)` for Google Play Internal/Closed Testing (12 testers x 14 days), or `Android (Sideload Tester APK)` for direct tester APKs.

---

## 4. Promotion & First-Impression Hooks
- **Clip 1 (15s Hero Reel):** Night or Golden Hour drive past Pacific Bay towers -> initiate GT drift (`Space` / `DRIFT`) with rear tire smoke -> slow down at Sunset Beach Turnout -> press `[E]` / `Exit Car` and walk along the pier with headlights glowing.
- **Caption Hook:** *"Zero timers, offline 60 FPS coastal cruiser — hop out of your coupe anywhere, drift ocean boulevards, or park at the lighthouse with your own Spotify soundtrack."*
- **Desktop Preview of Mobile Controls:** Open `Pause -> Settings -> Touch / Mobile HUD -> Always On`, or click the top-left `Touch` pill directly during a drive.
