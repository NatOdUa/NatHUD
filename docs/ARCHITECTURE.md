# Architecture Overview

```text
                       ┌──────────────────────────┐
                       │ NatHUD (PySide6 / PyQt6) │
                       │  Strip / Wide / Cube /   │
                       │  Card / Custom Presets   │
                       └─────────────┬────────────┘
                                     │
         ┌───────────────────────────┼───────────────────────────┬──────────────────────────┐
         ▼                           ▼                           ▼                          ▼
┌─────────────────┐        ┌───────────────────┐       ┌───────────────────┐      ┌─────────────────────┐
│  Feishin + MPV  │        │  Browser Bridge   │       │   Windows SMTC    │      │ Optional WASAPI     │
│                 │        │  127.0.0.1:51839  │       │                   │      │ App Mixer (OFF def) │
│ • MPV NamedPipe │        │ • Chrome / Edge   │       │ • WinRT Media API │      │ • Lazy-loaded only  │
│   (time-pos,    │        │   MV3 Ext v1.0.0  │       │ • Spotify / VLC / │      │   when enabled      │
│    readback)    │        │ • Native seekTo,  │       │   Desktop Apps    │      │ • 5 visual presets  │
│ • Remote WS     │        │   per-tab vol,    │       │ • Local mixer     │      │ • IMMDeviceEnum +   │
│   (:4333) +     │        │   auto-follow &   │       │   fallback opt-in │      │   IPolicyConfig     │
│   WinCred Auth  │        │   code-free NMH   │       │                   │      │ • Active-only poll  │
└─────────────────┘        └───────────────────┘       └───────────────────┘      └─────────────────────┘
```

## Module Layout

- `nathud.pyw` & `qt_compat/` — Cross-binding Qt6 overlay window (`PySide6` default distribution / `PyQt6` dev compatibility), responsive layout modes (`Wide`, `Cube`, `Card`, `Strip`, `Custom`), global hotkeys, gestures, settings, and tray icon.
- `desktop_mode.py` & `taskbar_backends.py` — Win32 Z-order manager, screen boundary recovery, and **4 selectable Windows 11 Taskbar Widget backends** (`owned` default with XAML Mica fallback, `embed`, `overlay`, `appbar`) plus `WM_SIZING` icon-overlap clamping.
- `hud_geometry.py` & `hud_ux.py` — Pure mathematical layout budgets, edge hit-testing, and wheel-detent accumulators.
- `hud_custom_layout.py` & `custom_layout_model.py` — 2-step drag-and-resize Custom Block Layout Constructor with Undo and proportional scaling.
- `mixer_backend.py` & `hud_mixer_popover.py` — Strictly lazy opt-in Windows WASAPI per-app volume mixer and output device switcher (**OFF by default**, zero imports / `0%` CPU when disabled; 200 ms poll timer runs only while visible, COM refs released on hide/close).
- `local_transport.py` & `mpv_support.py` — Serialized IPC transaction pipeline with mandatory post-command playback readback.
- `feishin_remote.py` — Async WebSocket client for Feishin Remote (`:4333`) backed by Windows Credential Manager (`advapi32.dll`).
- `browser_bridge.py` & `browser_extension/` — Localhost-only pairing server (`127.0.0.1:51839` with fallback port) and Manifest V3 extension (`v1.0.0`) for YouTube, YouTube Music, and optional 1-click site permissions.
- `network_media/` & `media_router.py` — Optional LAN adapters (Chromecast, DLNA, Kodi, Android TV) and readback receipts.
- `nat_support.py` & `nat_support_dialog.py` — Offline runtime SHA-256 verified voluntary support dialog (14 channels: Binance Pay + 13 crypto networks, embedded QR codes).
