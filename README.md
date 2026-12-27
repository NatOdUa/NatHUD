<div align="center">

<img src="app_icon.png" alt="NatHUD Logo" width="96" height="96" />

# NatHUD

**Zero Alt-Tab floating music HUD overlay for Windows 10 / Windows 11**

[![Release](https://img.shields.io/github/v/release/NatOdUa/NatHUD?include_prereleases&label=Release)](https://github.com/NatOdUa/NatHUD/releases)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](pyproject.toml)
[![Platform: Windows](https://img.shields.io/badge/Platform-Windows%2010%20%2F%2011-0078D6?logo=windows11&logoColor=white)](#installation)

*Control playback, seek position, volume, speed, likes, and lyrics over games, fullscreen apps, or directly on the Windows 11 taskbar — completely free and open source by **NAT**.*

[🌐 Website](https://nathud.nat.od.ua/) •
[Features](#features) •
[Screenshots](#screenshots) •
[Installation](#installation) •
[Supported Players](#supported-players) •
[Controls & Gestures](#controls--gestures) •
[Architecture](docs/ARCHITECTURE.md) •
[RU](README.ru.md)

</div>

---

## Screenshots

| **Wide Mode (`340×95`)** | **Card Mode (`210×350`)** |
| :---: | :---: |
| ![NatHUD Wide Mode](docs/images/hud_wide.png) | ![NatHUD Card Mode](docs/images/hud_card.png) |

| **Windows 11 Taskbar Strip (`420×48`)** | **Mini Cube (`86×86`)** |
| :---: | :---: |
| ![NatHUD Taskbar Strip](docs/images/hud_strip.png) | ![NatHUD Cube Mode](docs/images/hud_cube.png) |

| **WASAPI Audio Mixer (`flyout`)** | **4 Mixer Modes, Interactive Tray & Volume OSD** |
| :---: | :---: |
| ![NatHUD WASAPI Audio Mixer](docs/images/mixer_flyout.png) | ![NatHUD 4 Mixer Modes, Tray & Volume OSD](docs/images/mixer_osd_tray.png) |

> 17 responsive layout presets (`42×40` nano-cube up to `240×440` card), direct `W × H` size controls, a **2-step Custom Block Layout Constructor**, and **11 built-in color themes** (*Tokyo Night, Catppuccin Mocha, Nord Arctic, Dracula, Cyberpunk 2077, Gruvbox Retro, Monokai Pro, One Dark Pro, Rose Pine, Emerald Matrix, Liquid Glass (Adaptive)*) + custom theme support with `NATHUD1:` share codes.

---

## Browser Bridge Extension (`v1.0.0`)

Keep `nathud-nmh.exe` and `browser_extension/` (`v1.0.0`) next to NatHUD (included in both the installer and portable package). Open **Sources → Browser: set up and pair tab → Set up code-free pairing**, then load `browser_extension/` once in `chrome://extensions` or `edge://extensions`.

- **Auto-follow & Pin tab:** Automatically tracks YouTube and YouTube Music by default, with optional 1-click permissions for **Spotify Web, Deezer, SoundCloud, Apple Music, Twitch, and Tidal** — plus a universal HTML5 fallback for any HTTPS media page.
- **Per-tab controls:** Native `player.seekTo`, native likes, playback speed, repeat, and per-tab volume without altering the global browser mixer in Windows.
- **Dynamic localhost port & auto-reconnect:** Connects via `127.0.0.1:51839` (with automatic fallback port when occupied) and reconnects cleanly after HUD restarts.

---

## Features

- **v2.30–v2.31 Highlights:** **Compact HUD & Tray Menus** (~8–10 clean rows instead of 25–29) + interactive **Context Menu Builder** (`Settings → Buttons`, 4 presets, `root / sub / hidden`, `↑/↓` order, locked `Settings / Exit`, smart active elevation), **Follow Taskbar Visibility** mode (auto-hide in fullscreen/borderless games), **Smart Progressive Disclosure Settings** (`Simple / All tabs`, search scans all 13 tabs), flexible **Mouse Navigation** (`Back/Forward` side buttons, configurable middle-click, optional short LMB prev/next/play-pause & optional RMB Next with `Shift+RMB` menu), and **Advanced Popup & Toast Timings**.
- **v2.28–v2.29 Highlights:** **Liquid Glass (Adaptive)** theme, opt-in **Dynamic Pill** & **Smart Dodge**, **Mixer Audio Profiles**, **1-Click SHA-256 Self-Update with Automatic Rollback**, **Sleep Timer with Smooth Fade-Out** (works on YouTube/browsers too), opt-in **Auto-Ducking** for Discord/Telegram/Zoom, and **Shareable `NATHUD1:...` Theme Codes**.
- **4-Mode Audio Mixer, Interactive Tray Icon & Volume OSD (`v2.27.0`):** Choose one clean mode in **Settings → Mixer** or the tray right-click submenu:
  1. **Disabled (`0%` CPU):** Zero background hooks, zero tray icon, hidden mixer button.
  2. **NatHUD only *(default)*:** Strictly lazy-loaded inside NatHUD via `🎚` or the menu (`0%` idle overhead).
  3. **NatHUD + Interactive Tray Icon:** Dynamic speaker level icon in the notification area — **LMB** opens the mixer near the tray, **RMB** opens the themed menu with the 4-mode submenu, **scroll wheel over the icon** adjusts master volume with a compact tray-side OSD, and **middle-click** toggles mute/unmute while restoring the exact volume. *(If hidden inside Windows `^`, drag it onto the taskbar.)*
  4. **Replace Windows 10/11 Volume OSD:** Everything in tray mode plus official Win32 `RegisterHotKey` volume key interception (zero Explorer DLL injection), compact themed Volume OSD popup (or mixer mode), and 1-click restore to default Windows OSD.
- **Opt-in User Plugins SDK (`v2.27.0`, off by default):** Zero CPU/scan when disabled; clean `plugin.json` + `main.py` contract with Windows Credential Manager secret storage, isolated polling/command threads, custom actions, and a template under [`docs/plugins_sdk/`](docs/plugins_sdk/README.md).
- **Modular WASAPI Audio Mixer & Output Switcher (`v2.26.0`, lazy-loaded):** Built-in per-app volume mixer and 1-click playback device switcher (`IMMDeviceEnumerator` + `IPolicyConfig`). **Enabled by default with `0%` idle overhead** (never imported into memory until you open `🎚`). Includes 5 distinct presets (*EarTrumpet list, Studio console faders, Game Bar 2-col grid, Horizontal dock strip, Nano pills*), silky 30 FPS VU meters with smooth ballistics, `Ctrl + Wheel` opacity, free border/corner resize per preset, standalone pinned widget mode (`📌`), and 1-click full disable from the `⋯` menu inside the mixer or **Settings → Mixer**.
- **Zero Alt-Tab Overlay & Taskbar Integration:** Always-on-top, normal window, Win+D Desktop Widget, or **Windows 11 Taskbar Widget** with **4 selectable backends** (`owned` default with automatic Win11 XAML Mica fallback, `embed`, `overlay`, `appbar`). Stays visible when clicking File Explorer or Desktop, avoids redundant `SetWindowPos` calls, and never drops below the taskbar.
- **Inner-Edge Taskbar Resize (`64..1600 px`) & Middle-Button Drag:** Subtle 3-dot vertical grip on the taskbar edge (both sides when offset) with `WM_SIZING` clamping (never overlaps taskbar icons), Windows 10/11 UIA support, rolling `10 s` grace, live `W × H` badge tooltip, and zero horizontal overflow in Settings across all 12 languages (`809` keys).
- **1-Click Recovery & Single-Instance Wake IPC:** Recover a hidden HUD directly from the tray (`Show HUD` / `Restore HUD to screen`), Settings, optional global hotkey (`toggle_hud`), or simply by launching `NatHUD.exe` again.
- **Verified Playback Readback:** Seek and volume commands confirm actual player position/volume readback instead of emitting blind UI guesses.
- **Universal Player Support:** Works out of the box with Windows SMTC (Spotify, Deezer, VLC, browsers, etc.), adds native Browser Bridge (`v1.0.0`), 1-click **VLC** HTTP setup, optional **Feishin + MPV** Remote/IPC control, and LAN **Chromecast / DLNA / Kodi / Android TV**.
- **Smart App Triggers & Autostart:** Automatically show/hide the HUD when games or players launch, plus built-in Windows startup (`--tray`).
- **Full 12-Language UI:** EN, RU, UK, DE, ES, FR, PL, PT, TR, ZH, JA, KO (903 exact keys + 31 dynamic prefixes audited per locale, zero horizontal scrollbars in Settings).
- **100% Free & Private:** MIT-licensed source built on `PySide6` (`LGPL-3.0-only`, see [`THIRD_PARTY_LICENSES.txt`](THIRD_PARTY_LICENSES.txt)), zero telemetry, zero external servers, and secure credential storage (**Windows Credential Manager** + **DPAPI**).

---

## Resource Footprint (Windows 11 x64, PySide6 build)

| Metric | Value |
| :--- | :--- |
| Portable / `NatHUD.exe` | ~55.5 MB (self-contained PySide6 LGPL-3.0 + codecs/bridges) |
| Idle CPU (default) | **0%** (lazy-loaded mixer, plugins, polish & ducking) |
| Private RAM (running) | **~99 MB** *(Working Set ~162 MB)* |
| Global hooks (default) | **0 hooks** (anti-cheat safe; Volume OSD replacement is opt-in via Win32 `RegisterHotKey`) |
| Telemetry / Cloud | **None** (100% local, Credential Manager + DPAPI) |

---

## Supported Players

| Source | Play / Pause / Next / Prev | Seek + Readback | App Volume | Setup Needed |
| :--- | :---: | :---: | :---: | :--- |
| **YouTube / YouTube Music** | ✅ | ✅ (`player.seekTo`) | ✅ (per-tab) | Load `browser_extension/` (`v1.0.0`) |
| **Spotify / Deezer / SoundCloud / Apple Music / Twitch / Tidal** | ✅ | ✅ | ✅ (per-tab w/ ext) | Optional 1-click site permission or SMTC out of the box |
| **Windows SMTC** *(any system media player)* | ✅ | ✅ | ✅ (Windows Mixer) | Works out of the box |
| **VLC Media Player** | ✅ | ✅ | ✅ | 1-click *Connect VLC automatically* in Settings |
| **Feishin + MPV** | ✅ | ✅ (`mpvserver-*`) | ✅ (`:4333` WS) | Enable Remote Control `:4333` in Feishin |
| **Chromecast / DLNA / Kodi / Android TV** | ✅ | ✅ | ✅ | Enable in *Settings → Devices* |
| **Navidrome / Subsonic** | — | — | — | Lyrics & high-res covers (optional) |

---

## Installation

### Option 1 — Windows Installer *(Recommended)*
1. Download **`NatHUD_Setup_v2.33.0.exe`** from [Releases](https://github.com/NatOdUa/NatHUD/releases).
2. Run the installer (user-scope, no admin required).
3. Choose optional **Desktop shortcut** and **Launch at Windows startup**.
4. The `browser_extension/` folder and `nathud-nmh.exe` are placed right in `%LOCALAPPDATA%\Programs\NatHUD\`.

### Option 2 — Portable ZIP *(Zero Installation)*
1. Download **`NatHUD-v2.33.0-win64-portable.zip`** from [Releases](https://github.com/NatOdUa/NatHUD/releases) and extract anywhere.
2. Run **`START_NATHUD.cmd`** (uses `%APPDATA%\NatHUD\config.json`, or portable `config.json` beside `NatHUD.exe`).

### Option 3 — Scoop & WinGet
```powershell
scoop bucket add nat https://github.com/NatOdUa/scoop-bucket
scoop install nathud
```
Manifests live in [`packaging/scoop/nathud.json`](packaging/scoop/nathud.json) and [`packaging/winget/NatOdUa.NatHUD.yaml`](packaging/winget/NatOdUa.NatHUD.yaml).

### Option 4 — Run From Source
```powershell
git clone https://github.com/NatOdUa/NatHUD.git
cd NatHUD
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
pythonw nathud.pyw
```

Verify downloaded release binaries anytime with `SHA256SUMS.txt` attached to each GitHub Release:
```powershell
Get-FileHash .\NatHUD.exe -Algorithm SHA256
```

---

## Controls & Gestures

| Gesture / Shortcut | Action |
| :--- | :--- |
| **Mouse Wheel** over HUD | Volume up / down |
| **`Shift` + Wheel** | Seek forward / backward |
| **`Ctrl` + Wheel** | Adjust HUD opacity |
| **`Ctrl` + `Alt` + Wheel** | Cycle active media source |
| **`Middle-Click`** | Switch source |
| **`Ctrl` + `Middle-Click`** | Mute / Unmute |
| **`Middle-Drag` / `Left-Drag`** | Move HUD |
| **`Double-Click`** | Toggle between layout presets |
| **Global Hotkeys** *(opt-in)* | Play/Pause `Ctrl+Shift+Space`, Next/Prev `Ctrl+Shift+Right/Left`, Vol `Ctrl+Shift+Up/Down`, Mute `Ctrl+Shift+M`, Cycle Source `Ctrl+Shift+X`, optional `Show / Hide HUD` |

---

## Quick Setup Guides

### 1. Browser Extension (`v1.0.0`, Chrome / Edge)
1. Open **Settings → Sources → Browser: set up and pair tab → Set up code-free pairing**.
2. Open `chrome://extensions` (or `edge://extensions`), enable **Developer mode**, click **Load unpacked**, and select `browser_extension/`.
3. Open any supported media tab — **Auto-follow** connects automatically.

### 2. VLC Media Player (1-Click)
Open **Settings → Sources → Connect VLC automatically** to configure VLC's local HTTP interface safely with an automatic backup.

### 3. Feishin Native Volume (`:4333`)
1. In **Feishin Desktop**: open **Settings → Remote**, enable the server on port `4333`, and set credentials.
2. In **NatHUD**: open **Settings → Sources → Set Feishin Remote login / password…** (stored securely in Windows Credential Manager, never in `config.json`).

### 4. Launch at Windows Startup
Right-click NatHUD → **Autostart and app triggers…** → enable **Launch NatHUD at Windows startup (minimized to tray)**.

---

## Building & Testing

```powershell
# Run locale audit & strict source/JS/Qt gate
python tools/audit_ui_locales.py
python tools/check_recovery_source.py --require-all

# Run Python unit tests directly
python -m unittest discover -s tests -p "test_*.py" -v

# Build standalone EXEs, portable ZIP, extension ZIP, installer & SHA256SUMS.txt
powershell -ExecutionPolicy Bypass -File .\packaging\build_release.ps1 -Version 2.32.0
```

See [docs/PLAYERS_SETUP.md](docs/PLAYERS_SETUP.md), [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md), [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md), [CONTRIBUTING.md](CONTRIBUTING.md), and [SECURITY.md](SECURITY.md).

---

## Contact & Support

Developed by **NAT** (`nertyog`) • Contact: `info@nat.od.ua` • Support options are available offline inside the app (**Menu → Support**).

## License

Released under the [MIT License](LICENSE). Free for personal and commercial use.
