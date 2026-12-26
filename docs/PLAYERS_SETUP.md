# Players & Controls Setup Guide / Инструкция по подключению плееров

Quick step-by-step setup for every supported player in **NatHUD** (`v2.26.0+`).  
Repository: `https://github.com/NatOdUa/NatHUD` · Contact: `info@nat.od.ua`

---

## RU — Русская инструкция

### 1. Feishin Desktop (синхронный ползунок громкости `:4333`)
**Почему ползунок внутри Feishin может стоять на месте:**  
По умолчанию Remote-сервер в Feishin выключен, поэтому NatHUD меняет громкость напрямую через **MPV / микшер Windows**. Реальный звук меняется, но сам интерфейс Feishin не считывает громкость обратно из MPV.

**Как включить за 20 секунд:**
1. В **Feishin** откройте **Настройки → Удалённый** (*Settings → Remote*).
2. Включите **Удалённый сервер** на порту **`4333`** (`localhost`).
3. **Если пароль пустой** — NatHUD подключится сам (при необходимости нажмите *«Сбросить»* в окне авторизации).
4. **Если задали логин и пароль** — откройте в NatHUD **ПКМ → Настройки → Источники → «Задать логин / пароль Feishin Remote…»**, введите те же данные и нажмите **«Проверить подключение»**.
   - Учётные данные сохраняются только в **Windows Credential Manager** (не в `config.json`).

---

### 2. Браузер (Chrome / Edge / Brave — отдельная громкость вкладки)
1. В NatHUD откройте **Настройки → Источники → «Настроить беспарольное сопряжение»**.
2. В браузере откройте `chrome://extensions` (или `edge://extensions`), включите **Режим разработчика**, нажмите **Загрузить распакованное** и выберите папку `browser_extension/` рядом с `NatHUD.exe`.
3. Поддерживаются **YouTube, YouTube Music, Spotify Web, Deezer, SoundCloud, Apple Music, Twitch, Tidal** + универсальный HTML5 fallback (включая громкость **одной вкладки**, не трогая игры и Discord).

---

### 3. Локальные плееры и ТВ по сети (LAN)
- **VLC Media Player:** *Настройки → Источники → «Подключить VLC автоматически»* (1 клик, с автобэкапом конфига).
- **MPV / foobar2000 / MPC-HC / MPC-BE:** готовые скрипты и гайды лежат в папке `plugins/` рядом с `NatHUD.exe`.
- **Chromecast / DLNA / Kodi / Android TV:** включите в *Настройки → Устройства*.

---

### 4. 4 режима микшера и интерактивная иконка в трее (`v2.27.0`)
Переключается в **Настройки → Микшер → «Режим работы микшера»** или через ПКМ по иконке трея:
1. **Выключен** — `0%` нагрузки, нет кнопки, иконки и хуков.
2. **Только в NatHUD** *(по умолчанию)* — открывается лениво по кнопке `🎚` или из меню.
3. **В NatHUD + иконка в трее** — динамический значок динамика: **ЛКМ** открывает микшер рядом с треем, **ПКМ** — меню и подменю 4 режимов, **колёсико над иконкой** — громкость + OSD у трея, **нажатие колеса (СКМ)** — мут/анмут с сохранением уровня. Если Windows спрятала иконку в `^`, просто перетащите её на панель задач.
4. **Замена стандартного HUD Windows (Win10/11)** — всё из режима трея + перехват клавиш громкости (`RegisterHotKey`) и кнопка возврата стандартного HUD Windows в 1 клик.

### 5. Жесты мышкой
| Жест | Действие |
| :--- | :--- |
| **Колесо мыши** | Громкость |
| **`Shift` + Колесо** | Перемотка |
| **`Ctrl` + Колесо** | Прозрачность HUD и микшера |
| **Средний клик (СКМ)** | Переключение источника |
| **`Ctrl` + СКМ** | Mute / Unmute |
| **Двойной клик** | Быстрая смена макета |

---

## 🇬🇧 English Guide

### 1. Feishin Desktop (synced in-app volume slider on `:4333`)
Without Feishin's Remote server enabled, NatHUD falls back to **MPV IPC / Windows Mixer**: audio volume changes properly, but Feishin's own UI slider does not move.

1. In **Feishin**, open **Settings → Remote** and enable the server on port **`4333`**.
2. **No password?** NatHUD connects automatically (click *Reset* in the auth dialog if you previously saved credentials).
3. **With password:** open **Right-click → Settings → Sources → Set Feishin Remote login / password…**, enter the same credentials, and click **Test connection**.
   - Credentials are stored securely in **Windows Credential Manager**, never in plaintext `config.json`.

### 2. Browser Bridge (`v1.0.0`, Chrome / Edge / Brave)
1. Open **Settings → Sources → Set up code-free pairing**.
2. Go to `chrome://extensions` (or `edge://extensions`), enable **Developer mode**, click **Load unpacked**, and select `browser_extension/` next to `NatHUD.exe`.
3. Works out of the box with YouTube & YouTube Music, plus optional 1-click permissions for Spotify Web, Deezer, SoundCloud, Apple Music, Twitch, Tidal, and generic HTML5 video (including **per-tab volume** without touching games or Discord).

### 3. Local Players & LAN TV
- **VLC:** *Settings → Sources → Connect VLC automatically* (1-click with automatic backup).
- **MPV / foobar2000 / MPC-HC / MPC-BE:** ready-to-use helpers live in `plugins/` beside `NatHUD.exe`.
- **Chromecast / DLNA / Kodi / Android TV:** enable under *Settings → Devices*.

### 4. 4 Audio Mixer Modes & Interactive Tray Icon (`v2.27.0`)
Switch cleanly under **Settings → Mixer → Audio mixer mode** or the tray right-click submenu:
1. **Disabled** — `0%` CPU, no button, no tray icon, no hooks.
2. **NatHUD button only** *(default)* — lazy-loaded strictly when you press `🎚`.
3. **NatHUD + tray icon** — dynamic speaker icon: **LMB** opens the mixer near the tray, **RMB** opens the menu with the 4-mode submenu, **scroll wheel over the icon** adjusts volume with a tray-side OSD, and **middle-click** toggles mute/unmute while keeping the exact volume. If Windows hides the icon inside `^`, drag it onto the taskbar.
4. **Replace Windows volume HUD (Win10/11)** — everything in tray mode plus hardware volume key interception (`RegisterHotKey`) and 1-click restore to Windows default OSD.

### 5. Mouse Gestures
- **Wheel:** Volume · **`Shift` + Wheel:** Seek · **`Ctrl` + Wheel:** Opacity · **Middle-Click:** Switch source · **`Ctrl` + Middle-Click:** Mute · **Double-Click:** Toggle layout.
