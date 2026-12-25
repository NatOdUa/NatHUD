<div align="center">

<img src="app_icon.png" alt="NatHUD Logo" width="96" height="96" />

# NatHUD

**Лёгкий парящий музыкальный HUD-оверлей без Alt-Tab для Windows 10 / Windows 11**

[![CI](https://github.com/NatOdUa/NatHUD/actions/workflows/ci.yml/badge.svg)](https://github.com/NatOdUa/NatHUD/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/NatOdUa/NatHUD?include_prereleases&label=Release)](https://github.com/NatOdUa/NatHUD/releases)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

🌐 [Сайт](https://nathud.nat.od.ua/ru/) • 🇬🇧 [English README](README.md)

</div>

---

## Скриншоты режимов

| **Обычный режим (`340×95`)** | **Карточка (`210×350`)** |
| :---: | :---: |
| ![NatHUD Wide](docs/images/hud_wide.png) | ![NatHUD Card](docs/images/hud_card.png) |

| **Полоса на панели задач Win11 (`420×48`)** | **Мини-куб (`86×86`)** |
| :---: | :---: |
| ![NatHUD Strip](docs/images/hud_strip.png) | ![NatHUD Cube](docs/images/hud_cube.png) |

| **WASAPI-аудиомикшер (`flyout`)** | **4 режима микшера, трей и Volume OSD** |
| :---: | :---: |
| ![NatHUD WASAPI Audio Mixer](docs/images/mixer_flyout.png) | ![NatHUD 4 Mixer Modes, Tray & Volume OSD](docs/images/mixer_osd_tray.png) |

---

## Браузерное расширение (`v1.0.0`)

Рядом с NatHUD находятся `nathud-nmh.exe` и расширение `browser_extension/` (`v1.0.0`) — они входят и в установщик, и в portable-сборку. Откройте **Источники → Браузер: настроить и привязать вкладку → Настроить подключение без кода** и один раз загрузите папку `browser_extension/` в Chrome/Edge.

- **Автовыбор и закрепление:** YouTube и YouTube Music подхватываются автоматически; в 1 клик подключаются **Spotify Web, Deezer, SoundCloud, Apple Music, Twitch и Tidal**, плюс универсальный HTML5-фоллбэк для любых HTTPS-страниц с видео/аудио.
- **Громкость конкретной вкладки:** не затрагивает общий микшер браузера в Windows. Поддерживаются нативная перемотка, скорость, повтор, лайки и автоматическое переподключение на динамическом порту (`127.0.0.1:51839`).

---

## Возможности

* **Новое в v2.28–v2.29:** тема **`Liquid Glass (Adaptive)`**, опциональные **`Dynamic Pill`** и **`Smart Dodge`**, **профили звука в микшере**, **безопасное 1-клик обновление с SHA-256 и автооткатом**, **таймер сна с плавным затуханием** (работает и на YouTube/в браузере), опциональный **Auto-Ducking** для Discord/Telegram/Zoom и **коды шаринга тем `NATHUD1:...`**.
* **4 режима микшера, интерактивный трей и замена Volume OSD (`v2.27.0`):** единый выбор в **Настройки → Микшер** или в подменю ПКМ:
  1. **Выключен (`0%` нагрузки):** без кнопки, иконки в трее и фоновых хуков.
  2. **Только в NatHUD *(по умолчанию)*:** ленивая загрузка строго по кнопке `🎚` или через меню (`0%` в простое).
  3. **В NatHUD + иконка в трее:** динамический значок динамика — **ЛКМ** открывает микшер у трея, **ПКМ** меню с выбором 4 режимов, **колёсико над иконкой** меняет громкость с компактным OSD у трея, **нажатие на колесо (СКМ)** переключает мут/анмут с возвратом уровня. *(Если иконка попала в «^», перетащи её на панель задач.)*
  4. **Замена стандартного HUD Windows (Win10/11):** всё из режима трея + перехват клавиш громкости через официальный Win32 `RegisterHotKey` (без инъекций в Explorer), компактный Volume OSD и возврат стандартного HUD Windows в 1 клик.
* **Система пользовательских плагинов (`v2.27.0`, выкл. по умолчанию):** `0%` нагрузки и без сканирования папки в выключенном состоянии; простой контракт `plugin.json` + `main.py`, секреты в Windows Credential Manager, изолированные фоновые потоки и пример в [`docs/plugins_sdk/`](docs/plugins_sdk/README.md).
* **Модульный аудиомикшер и переключение устройств (`v2.26.0`, ленивая загрузка):** встроенный WASAPI-микшер громкости по приложениям и переключение вывода звука в 1 клик (`IMMDeviceEnumerator` + `IPolicyConfig`). **Включён по умолчанию с `0%` нагрузки в простое** (модуль не загружается в память, пока не нажмёшь `🎚`). Включает 5 разных видов (*EarTrumpet список, студийный пульт с фейдерами, Game Bar сетка 2 колонки, горизонтальная док-полоса, нано-пилюли*), плавные 30 FPS VU-индикаторы, прозрачность `Ctrl + колесо`, свободный ресайз с сохранением размера по пресетам, закрепляемый отдельный виджет (`📌`) и полное выключение в 1 клик через меню `⋯` в микшере или **Настройки → Микшер**.
* **Управление без Alt-Tab:** пауза, переключение треков, перемотка с обратной проверкой, громкость колесом, скорость, лайки и текст песни поверх игр и любых окон.
* **4 режима панели задач Windows 10/11:** `owned` (по умолчанию, с авто-фоллбэком при XAML Mica), `embed`, `overlay`, `appbar`. Не проваливается под панель при клике на Проводник или Рабочий стол, не дёргается при смене вкладок и ширины.
* **Удобный ресайз и настройки:** 17 пресетов (`42×40` до `240×440`), прямые поля `Ш × В`, сетка `2×2` быстрых режимов, 3-точечная ручка хвата на панели задач (`64..1600 px`) + перетаскивание средней кнопкой мыши, **конструктор макета**, **11 встроенных тем** (включая *Liquid Glass (Adaptive)*) + своя тема с кодами шаринга `NATHUD1:`.
* **Мгновенный возврат:** кнопки показа/восстановления в трее и настройках, опциональный хоткей `Показать / скрыть HUD` и wake-IPC (повторный запуск `NatHUD.exe` открывает скрытое окно).
* **Универсальные источники:** Windows SMTC (Spotify, Deezer, VLC, браузеры и др.), расширение браузера `v1.0.0`, подключение **VLC** в 1 клик, опционально **Feishin + MPV** (`:4333` WS + Windows Credential Manager), а также **Chromecast / DLNA / Kodi / Android TV**.
* **12 языков интерфейса:** RU, EN, UK, DE, ES, FR, PL, PT, TR, ZH, JA, KO (809 ключей + 31 префикс, без горизонтальных скроллбаров в Настройках).
* **100% Free & Open Source (MIT + PySide6 LGPL-3.0-only):** никакой телеметрии, сторонних серверов и паролей в `config.json`. Лицензии описаны в [`THIRD_PARTY_LICENSES.txt`](THIRD_PARTY_LICENSES.txt).

---

## Потребление ресурсов (Windows 11 x64, сборка PySide6)

| Метрика | Значение |
| :--- | :--- |
| `NatHUD.exe` | ~55.5 МБ (автономная сборка PySide6 LGPL-3.0 + все мосты) |
| CPU в простое (по умолчанию) | **0%** (микшер, плагины, polish и ducking грузятся лениво) |
| Память Private (в работе) | **~102 МБ** *(Working Set ~185 МБ)* |
| Глобальные хуки (по умолчанию) | **0 хуков** (безопасно для античитов; замена OSD строго opt-in через `RegisterHotKey`) |
| Телеметрия / облако | **Нет** (100% локально, Credential Manager + DPAPI) |

---

## Установка и запуск

1. **Установщик Windows:** скачай `NatHUD_Setup_v2.29.0.exe` из [Releases](https://github.com/NatOdUa/NatHUD/releases) — установит `NatHUD.exe`, `nathud-nmh.exe`, папку `browser_extension/`, ярлыки и при желании автозапуск с Windows.
2. **Portable-версия:** распакуй `NatHUD-v2.29.0-win64-portable.zip` и запускай `START_NATHUD.cmd` (профиль в `%APPDATA%\NatHUD\config.json`).
3. **Из исходников:**
   ```powershell
   git clone https://github.com/NatOdUa/NatHUD.git
   cd NatHUD
   python -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt
   pythonw nathud.pyw
   ```

---

## Автозапуск с Windows и жесты

* **Автозапуск:** *ПКМ по HUD → `Автозапуск и триггеры программ...` → `Запускать NatHUD при старте Windows (в системный трей)`*.
* **Колесо мыши:** громкость | **`Shift + Колесо`:** перемотка | **`Ctrl + Колесо`:** прозрачность | **`Ctrl + Alt + Колесо`:** смена источника | **`Двойной клик`:** смена размера.

---

## Сборка, тесты и проверка

```powershell
python tools/audit_ui_locales.py
python tools/check_recovery_source.py --require-all
python -m unittest discover -s tests -p "test_*.py" -v

powershell -ExecutionPolicy Bypass -File .\packaging\build_release.ps1 -Version 2.29.0
```

---

## Контакты и поддержка

Разработчик: **NAT** (`nertyog`) • Почта: `info@nat.od.ua` • Реквизиты добровольной поддержки доступны офлайн внутри программы (**Меню → Поддержка**).

Лицензия: [MIT](LICENSE) • [Players Setup](docs/PLAYERS_SETUP.md) • [Troubleshooting](docs/TROUBLESHOOTING.md) • [Architecture](docs/ARCHITECTURE.md).
