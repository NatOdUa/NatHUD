# Changelog

## [2.33.0] - 2026-12-27

### Added
- **Opt-In Dislike / 1★ Rating Button (`👎`) (`feishin_remote.py`, `native_volume_pool.py`, `music_support.py`, `hud_actions.py`, `hud_layouts.py`, `hud_custom_layout.py`):**
  - **Feishin Remote WebSocket (`:4333`):** Sends and confirms native `event: "rating"` (`1` or `0` to clear), listens to live `rating` broadcasts via `FeishinRemoteWatcher.rating_snapshot()`, and clears `userFavorite` when rating `1★`.
  - **Navidrome / Subsonic REST API:** Fallback via `/rest/setRating` and `/rest/getSong` (`userRating`) with confirmed state readback and automatic unstar when rating `1★`.
  - **Browser Extension (`worker.js`, `browser_bridge.py`, `network_media/adapters/browser.py`):** Adds `Capability.DISLIKE` / `set_dislike` (`protocol == 2` + strict `bool` guard) for **YouTube**, **YouTube Music**, **Deezer**, **Apple Music**, and **Tidal**.
  - **Off by default (`btn_visible_dislike: False`):** Enable in **Settings → Buttons**, Advanced Button Editor, or Custom Layout Builder. Automatically hides when the active player does not support rating/dislike (e.g., plain Windows SMTC).
  - **Optional Auto-Skip (`dislike_auto_skip: False`):** Automatically skips to the next track after a confirmed `1★` / dislike.
  - **Global Hotkey Slot (`toggle_dislike`):** Assignable in **Settings → Hotkeys** and mirrored in the `?` cheatsheet.
- **Scoop Bucket & Release Tooling (`packaging/build_release.ps1`, `NatOdUa/scoop-bucket`):** `build_release.ps1` now auto-reads `BUILD_ID` from `recovery_version.py`; `bucket/nathud.json` published to `NatOdUa/scoop-bucket`.

## [2.32.0] - 2026-12-27

### Added
- **Edge Dock & Peek v2 (`hud_dock.py`, `desktop_mode.py`):** Extracted docking out of `nathud.pyw` into a dedicated module. Now supports **left, right, and top screen edges** (with multi-monitor and top-bar protection), configurable reveal triggers (**On mouse hover / On pull-tab click / Both**), sleek directional pull-tab (`‹ › ⌄ ⌃`), works even with `lock_position` enabled, persists docked edge/screen across restarts, and peeks automatically for `3.5s` on track changes.
- **Smooth UI Animations & Opt-In Marquee (`hud_dock.py`, `hud_polish.py`, `hud_widgets.py`):** 140–150ms `OutCubic` `QPropertyAnimation` for Dock & Peek, Dynamic Pill, Smart Dodge, and Volume OSD (automatically honors Windows `SPI_GETCLIENTAREAANIMATION` and `enable_animations`). Opt-in smooth marquee scrolling for long track titles in `StripTitleLabel` (`0% CPU` when disabled, paused, hidden, or text fits).
- **Idle / Pause Auto-Hide & Track-Change Pill Peek (`hud_polish.py`):** Optional `idle_autohide_sec` hides the HUD (including taskbar widget mode) after inactivity/pause and brings it back immediately on playback. Dynamic Pill peeks on track change when `edge_dock_peek_on_track` is enabled.
- **Light Themes, Auto Windows Theme & Safe Win11 Acrylic (`hud_theme.py`, `win_backdrop.py`, `volume_osd_hook.py`):** Added **Fluent Light** and **Catppuccin Latte** themes, optional Windows light/dark auto-switching (`AppsUseLightTheme` / `SystemUsesLightTheme`), adaptive dark speaker tray icon on light taskbars, and safe Win11 DWM rounded corners + Acrylic blur for Liquid Glass (automatically disabled during drag and never applied to embedded `WS_CHILD` taskbar windows).
- **1-Click SMTC App Blacklist (`smtc_controller.py`, `hud_actions.py`, `hud_settings.py`):** Ignore noisy apps (Discord, Telegram, WhatsApp, etc.) directly from the source switcher menu (`Ignore <app>`) or in **Settings → Sources** (`smtc_ignored_apps`), with quick restore submenu.
- **Microphone Control in Mixer + Mic Mute Hotkey (`mixer_backend.py`, `hud_mixer_popover.py`, `hotkey_support.py`):** Compact capture device footer bar (`🎙` mute + slider + `%`) inside the audio mixer when a microphone is present, plus optional `toggle_mic_mute` global hotkey slot.
- **External Hardware Volume Monitor (`volume_osd_hook.py`):** Opt-in WASAPI `IAudioEndpointVolumeCallback` listener in Mode 4 (`replace_volume_osd`) displays the themed OSD when volume changes via Bluetooth headsets or USB DAC knobs.
- **Taskbar Monitor Picker (`hud_settings.py`):** Select a specific monitor for the Windows 11 taskbar strip directly in **Settings → Size**.

### Fixed
- **Useful Cover Art Click (`hud_actions.py`, `hud_layouts.py`):** Left-clicking cover art now **focuses the active player window** (falling back to a crisp 260×260 rounded cover preview popup) instead of hiding the cover art itself. Configurable in **Settings → Mouse → Cover art click** (`focus` / `preview` / `toggle_cover` / `off`).

## [2.31.12] - 2026-12-27

### Fixed
- **SMTC & Chrome/YouTube Cover Art Race Conditions (`smtc_controller.py`):** Added a 6-second post-track-change settle window (`0.8s` recheck interval) so when Chrome/YouTube/Electron updates the track title before its thumbnail, NatHUD automatically replaces the stale image once the new cover arrives (stops immediately once a new digest lands). Replaced instant 30s thumbnail read lockouts with progressive backoff (`0.7s → 1.2s → 2.0s → 4.0s → 15s`).
- **Keep Real Low-Res Covers (`hud_render.py`):** Changed `make_rounded_pixmap()` minimum dimension guard from `min(w, h) < size / 2` to `min(w, h) < 32` so valid Chrome `150×83` YouTube SMTC thumbnails render in Card (`180–240 px`) and HiDPI Wide layouts instead of falling back to `💿`.
- **Progressive Artwork Fetch Backoff & Strip Sync (`nathud.pyw`):** `_sync_cover_art` now retries failed artwork loads with `1.0s → 2.5s → 6.0s → 20.0s` backoff instead of a 30s lockout, and immediately calls `_sync_strip_cover_pixmap()` on cover updates/resets.
- **Feishin Local SMTC & Remote Cover Matching (`artwork_support.py`, `feishin_remote.py`):** Normalized multi-artist separators (`;`, `/`, `\`) in `matches_local_track()` and `native_song_matches()`, checked `artistName` in Feishin Remote, allowed `title + album` SMTC fallback when duration is omitted, and resolved relative `/rest/getCoverArt.view` URLs strictly same-origin against `stream_path`.

## [2.31.11] - 2026-12-27

### Fixed & Polished
- **Fast Double-Click on HUD Buttons/Sliders Preserved (`nathud.pyw`):** Returning `True` on `QEvent.Type.MouseButtonDblClick` for `QPushButton` / `QSlider` swallowed the 2nd click of rapid button presses (e.g., quickly clicking **Next** twice to skip two tracks). `eventFilter` now returns `False` for buttons/sliders so every click registers while still preventing propagation to `NatHUDWindow.mouseDoubleClickEvent`, and keeps swallowing double-clicks on album cover labels.
- **Shortcuts Cheatsheet Polish (`hud_shortcuts_popup.py`, `config_support.py`):**
  - Rounded `shortcuts_opacity` cleanly to 2 decimals on save and normalization (eliminates floating-point drift such as `0.8099999999999998`).
  - Scaling text (`A−` / `A+` / `Ctrl + − / + / 0`) now smoothly auto-resizes the popup when no custom size is saved and shows a quick percentage tooltip.
  - Wrapped `show()` inside `_applying_geometry` so initial DPI/layout `resizeEvent`s never save a spurious `shortcuts_size` before the user manually resizes.

## [2.31.10] - 2026-12-27

### Improved
- **Explicit Default Hotkeys Preset Status & True 1-Click Rollback (`hud_settings.py`, `ui_locale.py`):**
  - Added a live preset badge on **Settings → Hotkeys** clearly stating whether the bindings are **default (`DEFAULT_BINDINGS`)** or **custom**.
  - Added a clear note when global hotkeys are OFF explaining that enabling immediately activates the standard `Ctrl+Shift+...` bindings and that hardware/OS media keys work independently.
  - Upgraded **Restore defaults (1 click)** (`resetGlobalHotkeys`) to immediately restore, save, apply, and re-register `DEFAULT_BINDINGS` (and refresh an open `?` cheatsheet). Automatically enabled only when bindings differ from defaults (saved or unsaved).
  - Updated translations across all 12 languages (`903/903` exact keys, `31/31` prefixes, `0` RU flags).

## [2.31.9] - 2026-12-27

### Improved
- **Resizable, Draggable, Scalable `?` Shortcuts Cheatsheet (`hud_shortcuts_popup.py`, `hud_settings.py`, `config_support.py`, `nathud.pyw`):**
  - Expanded default width (`332px` → `440px`), relaxed height limits, and added full 8-edge Win32 `WM_NCHITTEST` + `QSizeGrip` resizing (`320×220` to `960×900`) with comfortable scaled typography (`Segoe UI` 11–13px at `100%`).
  - Added free LMB dragging from any empty area/label inside the popup with persistent position/size (`shortcuts_pos`, `shortcuts_size`), **`Ctrl + Wheel`** live opacity adjustment (`30–100%`, `shortcuts_opacity`), **`A−` / `A+`** and **`Ctrl + − / + / 0`** text scaling (`80–150%`, `shortcuts_scale`), **`📌` pin-on-top** (`shortcuts_pinned`, prevents auto-hide on blur), and **`⋯` / RMB context menu** with opacity/scale presets, Snap to HUD, and Reset.
  - Added **Cheatsheet opacity (%)**, **Cheatsheet scale (%)**, and **Reset cheatsheet window** controls in **Settings → Buttons** (all live-synced with zero idle load; `hud_shortcuts_popup` stays lazily loaded). Translated across all 12 languages (`897` exact keys, `0` RU flags).

## [2.31.8] - 2026-12-27

### Added
- **Default Double-Click → Play / Pause (`double_click_action`, `hud_actions.py`, `hud_settings.py`, `config_support.py`, `nathud.pyw`):** Double-clicking empty HUD space or track title now toggles **Play / Pause** by default (works in taskbar mode too; buttons, sliders, and album cover toggles are ignored). Configurable in **Settings → Mouse → Double-click on HUD** (`Play / Pause`, `Mute / Unmute`, `Next track`, `Previous track`, `Switch source`, `Off`). If a size-preset `double_click_mode` is enabled outside the taskbar, size switching takes priority. Reflected live in the `?` shortcuts cheatsheet and translated across all 12 languages (`886` exact keys, `0` RU flags).

## [2.31.7] - 2026-12-27

### Fixed
- **Zero Timecode & Seekbar Jitter When Seeking In Place (`hud_state_view.py`, `nathud.pyw`, `hud_layouts.py`, `hud_widgets.py`):**
  - Added optimistic seek preview (`_preview_seek_delta`), immediate drag timecode updates (`_on_seek_slider_moved`), and stale-poll shielding (`_confirmed_seek_override`) so rapid `Shift + Wheel` ticks and seekbar drags never snap the timecode or slider backward before MPV/browser ACKs catch up.
  - Stabilized Strip/Taskbar time label measurement using a fixed digit template (`re.sub(r'\d', '8', ...)`) so proportional digits (`1` ↔ `8`) never jitter the label width or shift adjacent buttons.
  - Protected active `show_value_tooltip()` seek popups from delayed `QEvent.Type.ToolTip` overwrites and scoped their hover rect across the full slider width while keeping `mouseMoveEvent` scrubbing instantaneous.

## [2.31.6] - 2026-12-27

### Added & Fixed
- **Quick Shortcuts & Gestures Button (`?`, `hud_shortcuts_popup.py`, `hud_layouts.py`, `hud_actions.py`, `hud_settings.py`, `hud_dialogs.py`):** Enabled by default (`btn_visible_help = True`) in the top-right utility corner of Strip/Taskbar, Wide, and Card layouts (hideable from **Settings → Buttons**, **Buttons Editor**, or **RMB → Hide "?" button**). Opens a lazy-loaded themed flyout listing only currently active mouse gestures (with live step sizes, actions, and seek direction) and global hotkeys (with conflict `1409` flags), plus compact footer buttons (`Mouse` / `Hotkeys` / `Buttons`) jumping straight to that tab via `_open_organized_settings(initial_tab=...)`.
- **Natural `Shift + Wheel` Horizontal Seek Direction + Invert Toggle (`nathud.pyw`, `hud_settings.py`):** Default `Shift + Wheel Down` now seeks forward (`+step`) and `Shift + Wheel Up` seeks backward (`-step`) matching standard horizontal scrolling across Windows/Chrome/editors, with `angleDelta().x()` fallback. Added **Settings → Mouse → Invert Shift + wheel (seek)** (`invert_wheel_seek`) for users who prefer Up=forward.
- **Sanitized Subsonic/Navidrome `stream.view` Fallback URLs (`mpv_support.py`, `hud_state_view.py`, `nathud.pyw`, `hud_actions.py`):** Added `sanitize_mpv_title()` so transient raw `stream.view?id=...&u=...&t=...` URLs emitted by `mpv.exe` during track switches never appear in the HUD, tooltip, LRCLIB lookup, or Remote Bot (shows `Loading track…` cleanly until tags arrive).
- **12-language localization:** `885/885 × 12` exact entries, `31/31` dynamic prefixes, `0` RU flags.

## [2.31.5] - 2026-12-27

### Fixed & Added
- **Fixed `Shift + RMB` Context Menu When `right_click_action = "next"` (`nathud.pyw`):** `eventFilter` previously swallowed `Shift + RightButton` as a generic modifier gesture and set `_suppress_next_context_menu = True`, blocking the context menu. `Shift + RMB` now cleanly opens the HUD menu while plain `RMB` and `Ctrl + RMB` still skip to the next track.
- **Dedicated `⚙` Menu Button in RMB-Next Mode (`hud_actions.py`, `hud_layouts.py`):** Added a compact `⚙` button (`strip_menu_btn`, `wide_menu_btn`, `card_menu_btn`) that appears automatically whenever `right_click_action == "next"` (including Windows taskbar widget mode where pin/close are hidden). Both LMB and RMB on `⚙` open the full HUD context menu and settings. Translated across all 12 languages (`853` exact keys, `0` RU flags).

## [2.31.4] - 2026-12-27

### Added
- **Optional Left-Click Action (`left_click_action`, `hud_actions.py`, `hud_settings.py`, `nathud.pyw`):** Added a separate **Settings → Mouse → Left click on HUD (short)** setting (`Default (drag window)` / `Previous track` / `Next track` / `Play / Pause`). Short LMB clicks on empty HUD areas or title trigger the chosen action (works in taskbar and locked-position modes too) without affecting buttons, sliders, cover-art toggle, dragging past `startDragDistance()`, modifiers, or double-click presets. Pairs cleanly with `Right click on HUD → Next track` for LMB-prev / RMB-next control. Translated across all 12 languages (`852` exact keys, `0` RU flags).

## [2.31.3] - 2026-12-26

### Fixed
- **Feishin Previous / Next via Remote WebSocket API (`feishin_remote.py`, `feishin_navigation.py`, `nathud.pyw`):** When Feishin uses the MPV backend with a 2-entry `[current, next]` queue, SMTC `prev` hits `mpv.exe` at `playlist-pos=0` and does nothing. `local_navigation()` now tries localhost Feishin Remote (`127.0.0.1:4333`, with track match guard & Windows Credential Manager auth) first, sending `previous` / `next` directly to Feishin's queue, and falls back safely to SMTC/MPV only on pre-write unavailability. Also tightened `prev` restart detection (`initial_pos > 2.0` → `< min(1.5, initial_pos - 1.0)`).
- **Seek Tooltip Jump & Rapid-Click Jitter (`hud_widgets.py`, `hud_state_view.py`, `nathud.pyw`):** Clicking/dragging the seek bar no longer rips the global `QToolTip` from the cursor to the window center with a delayed `"Перемотка: ..."` toast. Intermediate queued seek ACKs are suppressed, keyboard/`Shift+Wheel` seek tooltips anchor cleanly at the target position on the seek bar, taskbar-docked tooltips clamp to full screen geometry so they stay above the bar, and `_clear_temp_cube_status` preserves active slider hover tooltips.

## [2.31.2] - 2026-12-26

### Fixed
- **Volume Slider Snap-Back / Jitter Across All Sources (`hud_state_view.py`, `nathud.pyw`, `hud_mixer_popover.py`):**
  - Added `_confirmed_volume_override()` so stale background polls (MPV `_mpv_poller`, SMTC/Windows Mixer, Browser/Remote snapshots) started before a confirmed volume ACK can no longer snap the volume bar back to the old level.
  - Suppressed premature `_vol_hold` clearing while local or browser volume commands are still in flight (`_has_pending_volume()` / `_has_pending_browser_volume()`).
  - Settled final browser volume ACKs cleanly onto `_last_confirmed_vol` and widgets/badge (instead of flashing intermediate statuses).
  - Added a `0.65 s` per-channel write hold inside `AudioMixerWidget` (`_effective_polled_volume`) so the 700 ms WASAPI poll never snaps sliders/faders back while scrolling the wheel.

## [2.31.1] - 2026-12-26

### Fixed & Polished
- **No Nested `Playback → Playback` Submenu (`hud_context_menu.py`):** Transport actions (`Prev / Play-Pause / Next / ±5s / Mute`) render flat inside the grouped `Playback` submenu instead of repeating a nested `Playback` submenu.
- **Truthful Context Menu Builder (`hud_context_menu.py`):** Root-only items (`source`, `mixer`, `hide_tray`) only allow `In root / Hidden` (and `sanitize_context_menu_config` normalizes `'sub'` to `'root'`); live preview counter reports actual root rows (`8` in default compact); footer items (`Settings`, `Hide to tray`, `Exit`) stay separated below a divider matching the real rendered menu.
- **Compact Tray Menu (`hud_settings.py`):** Grouped the tray right-click menu into clean `Playback / View & window / Tools` submenus while preserving all tray hooks and attributes.
- **Updated Docs (`README.md`, `README.ru.md`):** Synced download/build versions to `v2.31.1`, `850` locale keys, `~99 MB` Private RAM, and `v2.30–v2.31` highlights.

## [2.31.0] - 2026-12-26

### Added
- **Compact Context Menu (`hud_context_menu.py`):** Default right-click menu reduced to ~8–10 clean rows (`source`, `mixer`, 3 grouped submenus `Playback / View & window / Tools`, `Settings`, `Hide to tray`, `Exit`) with zero empty submenus and zero duplicate separators.
- **Interactive Context Menu Builder (`Settings → Buttons → Customize context menu…`):** 4 presets (`compact`, `minimal`, `classic`, `custom`), 3-state placement per item (`root / sub / hidden` — zero duplicates), `↑ / ↓` ordering, locked mandatory items (`Settings`, `Exit`), smart auto-elevation of active locks / sleep timer into root, and live root/submenu/hidden counter.
- **12-Language Localization:** Added all 23 new context menu and builder labels across all 12 supported locales (`850/850` exact entries, `31/31` dynamic prefixes, `RU` notation only).

## v2.30.0 (2026-12-26)

### Added
- **Follow Taskbar Visibility Mode (`fullscreen_mode.py`, opt-in):** Keep NatHUD on top while the taskbar is visible and automatically hide it whenever the taskbar is hidden or covered (fullscreen/borderless games, fullscreen video, or Windows auto-hide taskbar). Toggle from **Window Mode** menu, **Settings → Size**, or **Settings → General → Fullscreen games**.
- **Smart Progressive Disclosure Settings (`hud_settings.py`):** Sub-settings for disabled features now cleanly hide (`setRowVisible`) instead of filling tabs with grayed-out rows, and a **Simple / All tabs** toggle (`Все разделы`) keeps the 6 core tabs up front while automatically surfacing any tab with an active feature (search always scans all 13 tabs).
- **Flexible Mouse Navigation (`hud_actions.py`, `nathud.pyw`):** Side mouse buttons (`Back / Forward`) now switch Prev / Next track (`mouse_xbtn_nav`, enabled by default); short middle click is configurable (`source / next / play_pause / mute / off`); optional right-click Next track mode keeps the context menu on `Shift+RMB` and tray icon.
- **Advanced Popup & Toast Timings (`hud_settings.py`, `hud_theme.py`, `hud_polish.py`, `volume_osd_hook.py`):** Configure durations for toasts (`feedback_ms`), HUD volume badge (`vol_badge_ms`), Volume OSD (`volume_osd_ms`), tooltip delay (`tooltip_delay_ms`, live update), and Dynamic Pill collapse delay (`pill_collapse_ms`) inside **Settings → Advanced**, with 1-click reset.

### Improved & Fixed
- **Mixer Second-Click Toggle Fix (`hud_mixer_popover.py`, `hud_actions.py`, `volume_osd_hook.py`):** Clicking the mixer button while the popover is open now reliably closes it instead of deactivating and immediately reopening on mouse release.
- **Lazy-Load Startup (`nathud.pyw`, `hud_state_view.py`):** `LyricsWindow`, `KaraokeRibbon`, and `hud_dialogs` are now loaded/created strictly on first use.
- **Dev Cleanup & Localization:** Internal mock-device button is hidden unless `NATHUD_DEV=1`; replaced Russian flag emoji with `RU` across docs and UI (`RU Русский`); removed broken CI badge from READMEs; fixed PySide6 teardown in `test_volume_hud_badge_qt_headless`.

## v2.29.0 (2026-12-25)

### Added
- **Sleep Timer with Smooth Fade-Out (`hud_extras.py`, tray menu `🌙 Sleep timer`):** Choose `15 / 30 / 45 / 60 min` on any active player (including YouTube & browsers). Smoothly fades volume down during the final `30 s`, pauses playback, restores the original volume level for next launch, and supports 1-click cancel.
- **Auto-Ducking for Voice & Calls (`hud_extras.py`, opt-in, off by default):** Strictly lazy-loaded (`0` imports/timers when disabled). Monitors voice apps (Discord, Telegram, Zoom, Teams, Slack, etc.) via WASAPI peak levels, ducks active music apps by `10..85%` (default `50%`), and smoothly restores original volume after `1.5 s` of silence.
- **Shareable Theme & Layout Codes (`NATHUD1:...`, `hud_extras.py`):** Copy and paste compact zlib-compressed theme codes directly from the **Themes** menu, with strict `#RRGGBB` hex sanitization and zip-bomb bounds (`<= 8 KB` encoded / `<= 32 KB` decoded).
- **Resource Footprint Table (`README.md`, `README.ru.md`, website):** Real measured binary size, RAM, CPU, and hook posture.

## v2.28.0 (2026-12-25)

### Added
- **Liquid Glass (Adaptive) Theme (`hud_theme.py`):** Frosted dark glass palette with specular gradient highlight and luminous rim border that subtly tints and adapts its accent color to the active track's album cover (without mutating base themes; menus keep crisp solid readability).
- **Dynamic Pill Mode (`hud_polish.py`, opt-in, disabled by default):** Top-edge centered capsule (`188×36`) that smoothly expands on hover into the full `340×95` player and collapses back `1.2 s` after the pointer leaves — restoring your previous geometry when turned off.
- **Smart Window Dodge (`hud_polish.py`, opt-in, disabled by default):** Gently dims the floating HUD to a translucent peek (`16%`) whenever an active foreground window overlaps it, ignoring desktop/taskbar/minimized windows, and snaps back to full opacity on hover or when uncovered.
- **Mixer Audio Profiles (`hud_polish.py`, `hud_mixer_popover.py`):** Save, apply, and delete up to 12 named audio snapshots (output device + master volume/mute + per-app levels) from the mixer's `⋯ → 🎛 Audio profiles` menu.
- **1-Click Safe Self-Update with SHA-256 & Automatic Rollback (`update_checker.py`, `hud_dialogs.py`):** Checks GitHub Releases metadata and assets (`https://github.com/` / GitHub release hosts only), streams the installer with live progress, strictly verifies SHA-256 before executing, keeps `NatHUD.exe.prev` backup, and automatically rolls back if the new build fails to start.

## v2.27.0 (2026-12-24)

### Added
- **4-Mode Audio Mixer Switcher & Interactive Tray Icon (`hud_actions.py`, `volume_osd_hook.py`, `hud_mixer_popover.py`, `hud_settings.py`):** Unified mode dropdown (`off`, `hud` default, `tray`, `replace`) plus a 4-mode right-click submenu. Tray mode adds a dynamic vector speaker icon (muted / 25% / 55% / 90%), LMB opens the mixer anchored near the tray, hover mouse wheel adjusts master volume with a tray-side OSD (`TrayWheelHook` strictly active only while the tray icon is visible), and middle-click toggles mute/unmute while preserving the exact volume.
- **Smooth Wheel Volume & `VolumeHudBadge`:** Added click-through `168×36` live volume readout badge, same-batch result coalescing, stale `_mixer_job` overwrite protection, and uniform `QToolTip` styling across themes.
- **Optional Windows 10/11 Volume OSD Replacement (`volume_osd_hook.py`, disabled by default):** Intercepts strictly `VK_VOLUME_MUTE / DOWN / UP` via official Win32 `RegisterHotKey` (zero `WH_KEYBOARD_LL` hooks, zero DLL injection into Explorer), shows a compact themed `VolumeOsdPopup` (or opens the mixer), hides Win10 `NativeHWNDHost` safely with `atexit` restore, and restores Windows defaults in 1 click. Subprocess-verified `0%` overhead when disabled.
- **Opt-in User Plugins Engine & SDK (`user_plugins.py`, `docs/plugins_sdk/`, disabled by default):** Zero folder scan and zero imports while `user_plugins_enabled: false`. Adds **Settings → Plugins** with manifest discovery, per-plugin toggle, auto-generated config forms, Windows Credential Manager secret storage (`PluginSecretStore`), isolated background polling/command worker threads, source selection + custom actions menu, and clean `example_http_player` template.

### Improved & Fixed
- **Taskbar Widget Polish (Win10/11):** Lowered mini-width down to `64 px` (`80 / 140 / 200...` presets), added free horizontal middle-button dragging inside the vacant taskbar gap (`taskbar_widget_offset_x`) with dual-side resize handles, expanded UIA support to Windows 10 (`build >= 10240`, `MSTaskListWClass` container skip), fixed `logical_slot()` at `64–65 px` across integer/fractional DPIs, and added rolling `10 s` UIA grace to prevent tab-switch size jumps.
- **SMTC Auto-Mode & Stability:** Automatically releases stale `_auto_hold_app` / `selected_app_id` when another player or Chrome/YouTube starts playing in `auto` mode, and stops thumbnail-race track switches from flashing `Waiting (NatHUD)...`.

## v2.26.0 (2026-12-23)

### Added
- **Modular WASAPI App Mixer & Audio Output Device Switcher (enabled by default, strictly lazy-loaded):**
  - **0% idle overhead:** Even with `audio_mixer_enabled: true` by default, `mixer_backend.py` and `hud_mixer_popover.py` are never imported until you open the mixer (`🎚`), and can be completely disabled in 1 click from the mixer's `⋯` menu, right-click on `🎚`, or **Settings → Mixer**.
  - **Cached COM Handles & Silky 30 FPS VU Meters:** Two-speed active-only polling — 33 ms (~30 FPS) `poll_peaks()` reads cached `IAudioMeterInformation` pointers with studio-style attack/decay ballistics (zero enumeration/psutil overhead), while 700 ms structural refresh pauses during slider drags. Instant cached writes for `ISimpleAudioVolume` / `IAudioEndpointVolume`.
  - **Opacity & Free Per-Preset Resize:** Adjustable `mixer_opacity` (`Ctrl + Wheel` anywhere over the mixer including sliders, plus Settings spinbox) and native `WM_NCHITTEST` border/corner resizing persisted per preset (`mixer_sizes`) with 1-click size reset.
  - **5 Distinct Visual Presets:** `flyout` (EarTrumpet list), `console` (Studio vertical faders), `gamebar` (2-column Game Bar grid + 1-click device pills), `strip` (scrollable horizontal dock ribbon), and `compact` (Nano-Pills interactive progress-bar sliders).
  - **Popover & Standalone Pinned Widget (`📌`):** Use integrated with the main HUD or pin as a draggable standalone widget (`mixer_detached_pos`), even when the main HUD is hidden.
  - **Fast Tooltips (`180 ms`):** `install_fast_tooltips` (`QProxyStyle('Fusion')`) cuts tooltip delay across the HUD, mixer, and settings.
  - **Timeline Hover Timestamp, A–B Loop & Strip Square Cover:** Hovering/dragging any seekbar shows exact time flush above the taskbar; capability-gated A–B loop (`ab_loop.py`) with range markers; 3-state repeat (`off/track/playlist`) on VLC/MPV/Foobar2000; full-height square cover art on the left of Strip Mode (`h ≥ 42`, `w ≥ 220`).
  - **12-Language Localization:** Full coverage across all 12 languages (`738` audited keys + `31` dynamic prefixes).

## v2.25.0 (2026-12-22)

### Added
- **Universal Browser Bridge Extension (`v1.0.0`):** Supports YouTube & YouTube Music by default, optional 1-click auto-follow permissions for Spotify Web, Deezer, SoundCloud, Apple Music, Twitch, and Tidal, plus universal HTML5 media fallback on any HTTPS page. Includes per-tab volume, native likes, open media tabs switcher, `Auto-follow` / `Pin tab` modes, dynamic localhost port fallback (`127.0.0.1:51839`), and automatic reconnect across restarts.
- **4 Selectable Windows 11 Taskbar Backends:** `owned` (default with automatic Win11 XAML Mica fallback from `embed`), `embed` (Win10/StartAllBack `SetParent`), `overlay`, and `appbar` (reserved edge strip). Includes auto-fill width mode and inner-edge resizing up to `1600 px` with a subtle 3-dot grip and `WM_SIZING` icon-overlap clamp.
- **Custom Block Layout Constructor:** 2-step drag-and-resize editor with Undo, presets, and proportional scaling.
- **1-Click Recovery & Single-Instance Wake IPC:** Recover a hidden HUD from the top of the tray menu, Settings, optional `toggle_hud` hotkey, or by launching `NatHUD.exe` again (`config.json.wake`).
- **Direct Size Controls & Quick Modes:** Live `W × H` display, spinboxes, apply button, and `2×2` quick mode buttons in *Settings → Size*.
- **1-Click VLC Setup, Diagnostics Hub & First-Run Wizard:** Streamlined onboarding and connection diagnostics across local/browser/network players.
- **PySide6 (`LGPL-3.0-only`) Default Distribution & `THIRD_PARTY_LICENSES.txt`:** Full MIT compatibility for binary distributions while keeping optional `PyQt6` development compatibility.

### Fixed
- **Zero-Jump Windows 11 Taskbar Stability:** Allowed Explorer (`CabinetWClass`) and Desktop (`Progman`/`WorkerW`/`SHELLDLL_DefView`) foreground focus without suspending the owned HUD; skipped redundant `SetWindowPos` calls in steady state; excluded NatHUD's own PID from UIA occupancy scans; fixed `meta[:4]` width-change grace handling (`12 s` grace on transient UIA popups).
- **Zero Horizontal Overflow in Settings (`132/132`):** Resized Settings to `840×560` with `2×2` Quick Modes grid and compact `QComboBox` policies — zero horizontal scrollbars across all 11 tabs × 12 languages (`686` keys + `31` dynamic prefixes).
- **Public Open-Source Cleanup:** Renamed main controller class to `NatHUDWindow` (`NatHUD_*` dev profiles, player-neutral lyrics title), removed internal docs and personal links, updated Privacy Policy and CWS manifests to match `v1.0.0`.
- **Windows 11 Taskbar UIA COM (`RPC_E_CHANGED_MODE`):** Gracefully handles pre-initialized COM apartments without returning `None` or uninitializing foreign apartments.

## v2.24.0 (2026-11-26)

### Added
- Initial Windows 11 Taskbar Overlay mode, Windows Credential Manager integration for Feishin Remote (`:4333`), initial Browser Bridge (`:51839`), Inno Setup installer script, and GitHub Actions CI/CD workflows.
- `WM_SIZING` 33 ms coalescing and serialized MPV IPC readback.
