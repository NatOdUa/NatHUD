# Troubleshooting

## 1. Volume wheel changes Windows volume / MPV instead of Feishin UI slider
- Open **Feishin → Settings → Remote**, enable the server on port `4333`, and set a username + password.
- In NatHUD: **Right-click → Settings → Sources → Set Feishin Remote login/password…** and enter those exact credentials (stored locally in Windows Credential Manager).
- Verify no firewall rule blocks `127.0.0.1:4333` locally.

## 2. Browser playback (YouTube / YouTube Music / Spotify Web / etc.) does not respond to seek or volume
- Open **Settings → Sources → Browser: set up and pair tab → Set up code-free pairing** to register Native Messaging (`nathud-nmh.exe`).
- Load the unpacked `browser_extension/` (`v1.0.0`) folder once in `chrome://extensions` or `edge://extensions` (Developer mode ON).
- YouTube and YouTube Music connect automatically via **Auto-follow**; optional sites (Spotify Web, Deezer, SoundCloud, Apple Music, Twitch, Tidal) can be granted in 1 click from the extension popup.
- Confirm NatHUD's active source is set to **Browser** (or **Auto** while playing in the active tab).

## 3. HUD stays above or jumps off the Windows 11 taskbar
- Open **Settings → Size** and choose a **Windows 11 Taskbar Widget** side (`left` / `right`) and backend:
  - `owned` (default) — native Windows 11 taskbar coexistence with automatic fallback from XAML Mica.
  - `embed` — classic `SetParent` embedding for Windows 10 / StartAllBack.
  - `overlay` — lightweight topmost overlay.
  - `appbar` — reserves a dedicated edge strip across the screen.
- Use the subtle 3-dot grip on the inner edge to resize horizontally without overlapping taskbar icons (`200..1600 px`).

## 4. Settings reset between launches
- Always launch via `START_NATHUD.cmd` or a single consistent shortcut.
- By default NatHUD uses `%APPDATA%\NatHUD\config.json` (or `config.json` beside `NatHUD.exe` if writable in portable mode).

## 5. Where is the built-in WASAPI audio mixer / device switcher?
- The modular WASAPI app mixer is **OFF by default** so it consumes `0%` CPU and never loads COM modules into memory unless you want it.
- Enable it anytime in 1 click under **Settings → Mixer → Enable app & device mixer (WASAPI)**, then open it from the HUD button (`🎚`), tray menu, **Open mixer now**, or an optional global hotkey (`toggle_mixer` / `cycle_audio_device`).
