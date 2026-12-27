"""UI chrome localization. Never translate track/artist names, credentials or IDs."""
from ui_locale_uk import UK, UK_PREFIXES
from ui_locale_prefixes import PREFIXES
from ui_locale_extended import EXTENDED, EXTENDED_LANGUAGES
LANGUAGE_CODES=('ru','en','uk','de','es','fr','pl','pt','tr','zh','ja','ko')

def language_code(value):
    return value if isinstance(value,str) and value in LANGUAGE_CODES else 'ru'

# Existing 12-language I18N keys for older Russian label variants.
ALIASES={
    '🎧 Источник звука':'menu_source','Источник / выбрать плеер':'menu_source',
    '🎨 Темы оформления':'menu_themes','📌 Поверх всех окон':'menu_pin',
    'Поверх всех окон':'menu_pin','⚓ Зафиксировать положение (без переноса)':'menu_lock_pos',
    '🔒 Зафиксировать размер (без ресайза)':'menu_lock_sz','🧲 Магнит к краям (без скрытия)':'menu_snap',
    '🔊 Регулировка звука колёсиком':'menu_wheel','🖼 Показывать обложку трека':'menu_cover',
    '✨ Неоновое свечение (Ambient Glow)':'menu_glow','⌨️ Глобальные хоткеи':'menu_hotkeys',
    '🧲 Автоскрытие за край (Dock & Peek)':'menu_dock','🎚 Прозрачность':'menu_opacity',
    '📐 Пресеты размера':'menu_presets','Свернуть в трей':'menu_hide','Выход':'menu_exit',
    '🔇 Мут':'toast_muted','🔈 Звук вкл':'toast_unmuted',
}
# Complete English fallback for the primary menus and organized settings.
# The original language remains untouched. Less complete locales explicitly
# fall back to English, never claim an untranslated Russian label is translated.
_EN_ROWS = r"""
Свободный режим|Free mode
Текущий размер|Current size
Размер окна (Ш × В)|Window size (W × H)
Применить размер|Apply size
Быстрые режимы|Quick modes
Полоса (260×38)|Strip (260×38)
Плеер (340×95)|Player (340×95)
Кубик (86×86)|Cube (86×86)
Карточка (240×440)|Card (240×440)
NatHUD скрыт в трей — кликните по иконке, чтобы вернуть.|NatHUD is hidden in the tray — click the icon to restore.
Показать и вернуть HUD на экран|Show and recover HUD on screen
Сбросить размер и вернуть в центр|Reset size and center on screen
Показать / скрыть HUD|Show / hide HUD
Авто-обход иконок панели (UIA)|Auto-avoid taskbar icons (UIA)
Ручная ширина на панели (без UIA)|Manual taskbar width (no UIA)
Кубик|Cube
Карточка|Card
Полоса|Strip
Подключение без кода настроено для этого профиля.|Code-free pairing is configured for this profile.
Подключение без кода ещё не настроено.|Code-free pairing is not configured yet.
Найдена другая регистрация браузерного моста. Она не изменена.|Another browser bridge registration was found. It was not changed.
Не найден комплект расширения и nathud-nmh.exe. Доступна ручная привязка.|Extension and nathud-nmh.exe bundle not found. Manual pairing is available.
Один раз загрузите папку browser_extension в chrome://extensions или edge://extensions. На нужной вкладке откройте расширение и нажмите кнопку привязки. Код не нужен, если подключение без кода настроено.|Load the browser_extension folder once in chrome://extensions or edge://extensions. On the desired tab, open the extension and click Pair. No code is needed if code-free pairing is configured.
Настроить подключение без кода|Set up code-free pairing
Отключить подключение без кода|Disable code-free pairing
Открыть папку расширения|Open extension folder
Не удалось настроить браузерный мост. Другая регистрация не заменяется.|Could not configure the browser bridge. No other registration is replaced.
Не удалось отключить регистрацию браузерного моста.|Could not remove the browser bridge registration.
Браузер: настроить и привязать вкладку|Browser: set up and pair tab
Сила магнита (px)|Edge snap distance (px)
Все настройки…|All settings…
NatHUD — настройки|NatHUD — Settings
Общие|General
Размеры|Size
Оформление|Appearance
Кнопки|Buttons
Мышь|Mouse
Хоткеи|Hotkeys
Источники|Sources
Музыка|Music
Устройства|Devices
Дополнительно|Advanced
Язык интерфейса|Interface language
Поиск по названию настройки…|Search settings…
Готово|Done
Режим окна|Window mode
Обычное окно|Normal window
Виджет рабочего стола (Win+D)|Desktop widget (Win+D)
Поверх панели задач Windows (свободное размещение)|Above Windows taskbar (free placement)
Виджет панели Windows 11|Windows 11 taskbar widget
Слева (авто)|Left (auto)
Справа (авто)|Right (auto)
Свободное размещение|Free placement
Монитор|Monitor
Края экрана|Screen edges
Магнит (без скрытия)|Snap (no hiding)
Автоскрытие за край|Auto-hide at edge
Воспроизведение|Playback
Предыдущее медиа|Previous media
Следующее медиа|Next media
−5 секунд|−5 seconds
+5 секунд|+5 seconds
Восстановить видимость (100%)|Restore visibility (100%)
Показать HUD|Show HUD
Вернуть HUD на экран (100%)|Recover HUD on-screen (100%)
Запускать Feishin вместе с плеером|Launch Feishin with HUD
Кнопка [✕] сворачивает в трей|Close [✕] minimizes to tray
Только в трее (без панели задач)|Tray only (no taskbar)
Автоскрытие за край (Dock & Peek)|Auto-hide at edge (Dock & Peek)
↗ Обычный режим|↗ Wide mode
⏭ Следующий трек|⏭ Next track
⏮ Предыдущий трек|⏮ Previous track
⏯ Воспроизведение / Пауза|⏯ Play / Pause
▫ Компактный кубик (72×72)|▫ Compact cube (72×72)
▫ Компактный плеер (260×90)|▫ Compact player (260×90)
▫ Микро: Только трек (54×48)|▫ Micro: track only (54×48)
▫ Мини: Трек + Сикбар (64×60)|▫ Mini: track + seek bar (64×60)
▫ Тонкий плеер (280×72)|▫ Slim player (280×72)
▭ Горизонтальный плеер (340×95)|▭ Wide player (340×95)
◻ Полный кубик (86×86)|◻ Full cube (86×86)
◻ Режим кубика|◻ Cube mode
☆ Избранное (Лайк)|☆ Favorite (Like)
⚙ Настроить свою тему...|⚙ Edit custom theme...
⚡ Автоопределение (Все плееры / Web / SMTC)|⚡ Auto detect (All players / Web / SMTC)
🌐 Только Windows SMTC (Deezer / Spotify / Браузер)|🌐 Windows SMTC only (Deezer / Spotify / Browser)
🎨 Моя тема (custom_theme.json)|🎨 My theme (custom_theme.json)
🎵 Только Feishin (Navidrome)|🎵 Feishin / MPV only
👁 Показать / Скрыть плеер|👁 Show / Hide player
💊 Нано-пилюля: Только кнопки (70×34)|💊 Nano pill: controls only (70×34)
📱 Музыкальная карточка (240×440)|📱 Music card (240×440)
🔘 Нано-кнопка: Только ▶ (42×40)|🔘 Nano button: ▶ only (42×40)
🚀 Автозапуск и триггеры программ...|🚀 Startup and app triggers...
🪟 Компактная полоса (200×36)|🪟 Compact strip (200×36)
🪟 Полоса в заголовок окна (260×38)|🪟 Title-bar strip (260×38)
🪟 Широкая полоса (320×40)|🪟 Wide strip (320×40)
+0.05x Быстрее|+0.05x Faster
-0.05x Медленнее|-0.05x Slower
ВКЛ|ON
ВЫКЛ|OFF
Включить глобальные хоткеи|Enable global hotkeys
Высокая (100% – 60%)|High (100% – 60%)
Низкая (55% – 5%)|Low (55% – 5%)
⏱ Скорость воспроизведения|⏱ Playback speed
⚡ Скорость воспроизведения|⚡ Playback speed
★ Убрать из избранного|★ Remove favorite
☆ Добавить в избранное|☆ Add favorite
⚙ Открыть панель настройки кнопок...|⚙ Open button settings...
⚡ Открыть панель скорости...|⚡ Open speed controls...
⚡ Только мастхэв (Play/Стрелки/Звук)|⚡ Essentials only (Play/Skip/Volume)
✨ Включить живые караоке-строки (LRCLIB)|✨ Enable live karaoke lyrics (LRCLIB)
⭐ Избранное (Лайк)|⭐ Favorite (Like)
🎛 Все кнопки (Показывать максимум)|🎛 All controls
🎛 Настройка кнопок|🎛 Button settings
🎤 Караоке-субтитры|🎤 Karaoke lyrics
🎯 Адаптивный баланс (По умолчанию)|🎯 Adaptive balance (default)
🎵 Бейдж источника (Feishin/Web)|🎵 Source badge (Feishin/Web)
📁 Открыть custom_theme.json|📁 Open custom_theme.json
📜 Открыть полное окно текста|📜 Open full lyrics window
📜 Текст песни|📜 Lyrics
📜 Текст песни (Lyrics)|📜 Lyrics
🔁 Повтор|🔁 Repeat
🔁 Повтор (Repeat)|🔁 Repeat
🔁 Повтор: Выкл|🔁 Repeat: off
🔁 Повтор: Очередь|🔁 Repeat: queue
🔂 Повтор: Трек|🔂 Repeat: track
🔄 Сбросить размер (340x95)|🔄 Reset size (340x95)
🔊 Ползунок звука (Volume)|🔊 Volume slider
🖱 Управление мышью и жесты|🖱 Mouse controls and gestures
🖼 Обложка трека|🖼 Artwork
Без рамки (0 px)|No border (0 px)
Компактный (6 px)|Compact (6 px)
Максимальный (18 px)|Maximum (18 px)
Минимальный (4 px)|Minimum (4 px)
Полуторная (1.5 px)|Medium (1.5 px)
Прямые углы (0 px)|Square corners (0 px)
Скругленный (14 px)|Rounded (14 px)
Средний (8 px)|Medium (8 px)
Стандартный (10 px)|Standard (10 px)
Толстая (3 px)|Thick (3 px)
Тонкая (1 px) — стандарт|Thin (1 px) — standard
Четкая (2 px)|Defined (2 px)
⚙ Задать свой радиус...|⚙ Custom radius...
⚙ Задать свою толщину...|⚙ Custom thickness...
⚙ Настроить пороги авто-скругления...|⚙ Adjust automatic corner thresholds...
📏 Толщина рамки (Border)|📏 Border thickness
🔘 Радиус скругления (Corners)|🔘 Corner radius
🖼 Рамка и скругление|🖼 Border and corners
YouTube / YouTube Music (привязанная вкладка)|YouTube / YouTube Music (paired tab)
Медиа|Media
⚡ Авто (переключать по звуку)|⚡ Auto (by playback)
🎧 Активные медиа-сессии:|🎧 Active media sessions:
⚙ Настройки сетевых устройств...|⚙ Network device settings...
💻 Этот компьютер (Локальный звук)|💻 This computer (local playback)
📡 Включить сетевые устройства...|📡 Enable network devices...
Включить сетевые устройства...|Enable network devices...
📡 Сетевые устройства|📡 Network devices
🔍 Сканировать сеть|🔍 Scan network
YouTube: отключить мост|YouTube: disable bridge
YouTube: привязать вкладку (DEV)|YouTube: pair tab (DEV)
MPV (совместимость)|MPV (compatibility)
MPV pipe (точное имя)|MPV pipe (exact name)
Ctrl + Alt + колесо — источник|Ctrl + Alt + wheel — source
Ctrl + ЛКМ/ПКМ — предыдущий/следующий|Ctrl + left/right click — previous/next
Ctrl + колесо — прозрачность|Ctrl + wheel — opacity
Ctrl + среднее нажатие — mute|Ctrl + middle click — mute
Shift + колесо — перемотка|Shift + wheel — seek
ID устройства HUD|HUD device ID
URL брокера / сервера|Broker / server URL
Авто: Feishin API → MPV|Auto: Feishin API → MPV
Авторизация Feishin Remote|Feishin Remote authentication
Адаптивный|Adaptive
Без рамки|No border
В режиме рабочего стола автопоказ и автоскрытие по приложениям приостановлены.|In desktop mode, automatic show/hide by app is paused.
Введите пароль (пусто — без пароля)|Enter password (empty for no password)
Включить NatHUD Remote Bot|Enable NatHUD Remote Bot
Выбранный размер|Selected size
Выбрать цвет рамки…|Choose border color…
Выключен|Off
Глобальные хоткеи выключены.|Global hotkeys are disabled.
Громкость|Volume
Громкость Feishin|Feishin volume
Громкость браузера без расширения|Browser volume without extension
Громкость, %|Volume, %
Двойной клик|Double click
Заблокировать положение|Lock position
Заблокировать размер|Lock size
Задать логин / пароль Feishin Remote…|Set Feishin Remote username / password…
Запросить код сопряжения (/pair)|Request pairing code (/pair)
Избранное|Favorites
Индикация, мс|Feedback, ms
Источник|Source
Конфликтов регистрации нет.|No registration conflicts.
Короткое среднее нажатие — источник|Short middle click — source
Логин Feishin Remote:|Feishin Remote username:
Локальный мост браузера не включает сканирование LAN. После однократной настройки расширение переподключается автоматически.|Browser bridge does not enable LAN scanning. After one-time setup the extension reconnects automatically.
Магнит к краям (без скрытия)|Snap to edges (no hiding)
Макс. громкость бота (%)|Maximum bot volume (%)
Между двумя|Toggle between two
Микшер всего браузера (не плеер)|Whole browser mixer (not the player)
Назначения сохранены.|Bindings saved.
Не сопряжён|Not paired
Не трогать микшер|Do not change mixer
Непрозрачность рамки, %|Border opacity, %
Обложка|Artwork
Общая|Uniform
Обычное колесо — громкость|Mouse wheel — volume
Основные Prev / Play / Next и перемотка сохраняются в компактных режимах, где хватает места.|Prev / Play / Next and seek remain in compact modes when space allows.
Отключено|Disabled
Отключить локальный мост браузера|Disable local browser bridge
Офлайн-кэш текстов|Offline lyrics cache
Пароль:|Password:
Перемотка, сек|Seek, seconds
По размеру|By size
По режимам|By layout
Повтор|Repeat
Поиск Cast / DLNA в LAN|Search for Cast / DLNA on LAN
Порт Feishin Remote (localhost)|Feishin Remote port (localhost)
Привязать вкладку YouTube / YouTube Music…|Pair YouTube / YouTube Music tab…
Применить / повторить регистрацию|Apply / retry registration
Прозрачность, %|Opacity, %
Путь к Feishin.exe|Path to Feishin.exe
Navidrome пользователь|Navidrome username
Размер A|Size A
Размер B|Size B
Разрешить поверх панели задач|Allow above taskbar
Рамка / цвет|Border / color
Расширенный редактор кнопок…|Advanced button editor…
Регистрация сочетаний…|Registering shortcuts…
Режим окна → Виджет панели Windows 11: слева или справа. Если безопасного места нет, возвращается обычный размер.|Window mode → Windows 11 taskbar widget: left or right. Falls back to normal size if no safe slot is available.
Сбросить привязку (Revoke)|Revoke pairing
Скорость|Speed
Скругление|Corner radius
Следующий больший|Next larger
Следующий меньший|Next smaller
Среднее нажатие + движение — перенос|Middle click + drag — move HUD
Стандартные сочетания|Default shortcuts
Стандартные сочетания подготовлены. Нажмите «Применить».|Default shortcuts prepared. Click Apply.
Текст песни|Lyrics
Толщина|Thickness
Управление сетевыми устройствами…|Manage network devices…
Фиксированное|Fixed
Фиксированный|Fixed
Ширина виджета панели (логические px)|Taskbar widget width (logical px)
Воспроизведение / Пауза|Play / Pause
Предыдущее медиа (если поддерживается)|Previous media (if supported)
Следующий трек|Next track
Закрыть (в трей)|Close (to tray)
Закрепить поверх всех окон|Pin above all windows
Отключить / включить звук|Mute / unmute
Громкость (0-100%)|Volume (0–100%)
Обложка альбома (клик: скрыть/показать)|Album artwork (click to show/hide)
Скорость воспроизведения (клик - настроить)|Playback speed (click to configure)
Развернуть в обычный плеер|Expand to wide player
Свернуть в кубик (100x100)|Collapse to cube (100x100)
Ожидание музыки...|Waiting for media...
Повтор: Выкл|Repeat: off
Повтор: Текущий трек|Repeat: current track
Повтор: Вся очередь|Repeat: entire queue
Лайк в Navidrome|Like in Navidrome
Трек переключён|Track changed
В начало трека|Restarted current track
Переход недоступен / не подтверждён|Track change unavailable / unconfirmed
Команда не подтверждена|Command unconfirmed
Плеер недоступен / очередь занята|Player unavailable / command in progress
Feishin: точная сессия недоступна|Feishin: exact session unavailable or busy
Аудиосессия не определена однозначно|Audio session is ambiguous
Громкость конкретного видео (YouTube)|Individual video volume (YouTube)
Громкость удалённого плеера|Remote player volume
Громкость приложения (микшер Windows)|Application volume (Windows mixer)
Громкость всего браузера (микшер Windows). Для громкости одного видео привяжите вкладку|Whole browser volume (Windows mixer). Pair a tab for individual video volume.
Нативный API: включите Remote Control в Feishin (порт 4333), затем задайте логин/пароль кнопкой выше (хранится в Windows Credential Manager, не в конфиге).|Native API: enable Remote Control in Feishin (port 4333), then enter credentials above (stored in Windows Credential Manager, not config).
Введите сочетание, например Ctrl+Shift+F8. Пустое поле отключает действие. Поддерживаются Ctrl / Alt / Shift / Win, A–Z, 0–9, F1–F24 (кроме F12), стрелки, Space, Home, End, PageUp, PageDown, Grave.|Enter a shortcut, e.g. Ctrl+Shift+F8. Empty disables the action. Supports Ctrl / Alt / Shift / Win, A–Z, 0–9, F1–F24 (except F12), arrows, Space, Home, End, PageUp, PageDown, Grave.
Пароль: NATHUD_NAVIDROME_URL, NATHUD_NAVIDROME_USER и NATHUD_NAVIDROME_PASSWORD в окружении запуска (URL и пользователь должны совпасть). Старый пароль в существующем профиле поддерживается; миграция в Windows Credential Manager требует отдельной проверки.|Password: NATHUD_NAVIDROME_URL, NATHUD_NAVIDROME_USER and NATHUD_NAVIDROME_PASSWORD in the launch environment (URL and user must match). Legacy profile passwords are supported; Credential Manager migration requires separate verification.
Путь к именованному каналу MPV|MPV named pipe path
Укажите корректный канал Windows, например \\.\pipe\mpvsocket|Enter a valid Windows named pipe, e.g. \\.\pipe\mpvsocket
Разрешены только адрес 127.0.0.1 или локальный IPv4 частной сети RFC 1918.|Only 127.0.0.1 or a private RFC 1918 LAN IPv4 address is allowed.
Введите пароль HTTP для VLC (оставьте пустым для без изменения):|Enter VLC HTTP password (leave blank to keep unchanged):
Конструктор макета…|Layout Builder…
Свой макет HUD|Custom HUD layout
Диагностика подключений…|Connection diagnostics…
Полноэкранные игры|Fullscreen games
Оставлять поверх|Keep on top
Скрывать|Hide
Только с панелью задач|Only when taskbar is visible
Скрывать без панели задач (игры / фуллскрин)|Hide when taskbar is hidden (games / fullscreen)
Скрытие без панели задач: выкл|Hide without taskbar: off
Все разделы|All tabs
Боковые кнопки мыши — пред./след. трек|Side mouse buttons — prev/next track
Средняя кнопка (короткий клик)|Middle click (short)
Выключено|Off
Правая кнопка по HUD|Right click on HUD
Двойной клик по HUD|Double-click on HUD
Левая кнопка по HUD (короткий клик)|Left click on HUD (short)
Стандарт (перенос окна)|Default (drag window)
Меню настроек (стандарт)|Settings menu (default)
Следующий трек (меню: Shift+ПКМ / трей)|Next track (menu: Shift+RMB / tray)
Меню и настройки (Shift+ПКМ)|Menu and settings (Shift+RMB)
Загрузка трека…|Loading track…
Подсказка клавиш (?)|Shortcuts cheatsheet (?)
❓ Подсказка клавиш (?)|❓ Shortcuts cheatsheet (?)
❓ Кнопка шпаргалки клавиш (?)|❓ Shortcuts cheatsheet button (?)
Быстрый список актуальных жестов мыши и хоткеев|Quick list of active mouse gestures and hotkeys
Шпаргалка клавиш и мыши (ПКМ: скрыть)|Keys & mouse cheatsheet (RMB: hide)
Шпаргалка управления|Controls cheatsheet
Настройки кнопок и мыши…|Buttons & mouse settings…
Скрыть кнопку «?»|Hide "?" button
Управление NatHUD|NatHUD Controls
Мышь над HUD|Mouse over HUD
Глобальные клавиши|Global hotkeys
Колесо|Wheel
Shift + Колесо|Shift + Wheel
Ctrl + Колесо|Ctrl + Wheel
Ctrl + Alt + Колесо|Ctrl + Alt + Wheel
ЛКМ|LMB
ПКМ|RMB
Shift + ПКМ|Shift + RMB
СКМ|MMB
СКМ (удержать)|MMB (drag)
Ctrl + ЛКМ / ПКМ|Ctrl + LMB / RMB
Ctrl + СКМ|Ctrl + MMB
Боковые кнопки|Side buttons
Меню настроек|Settings menu
Перенос HUD|Move HUD
Пред. / След. трек|Prev / Next track
Инвертировать Shift + колесо (перемотка)|Invert Shift + wheel (seek)
сек|s
Трей|Tray
Прозрачность|Opacity
Сменить источник|Switch source
Тайминги и всплывающие подсказки|Timings and popups
Сообщения и тосты (мс)|Messages and toasts (ms)
Плашка громкости у HUD (мс)|HUD volume badge (ms)
Системный Volume OSD (мс)|Volume OSD popup (ms)
Задержка подсказок (мс)|Tooltip delay (ms)
Сворачивание Dynamic Pill (мс)|Dynamic Pill collapse delay (ms)
Сбросить тайминги по умолчанию|Reset timings to defaults
Тайминги сброшены|Timings reset
Пропускать клики|Click-through
Проверить обновления|Check for updates
У вас последняя версия|You are on the latest version
Не удалось проверить обновления|Could not check for updates
Конструктор макета HUD|HUD Layout Builder
Перетащите HUD в нужное место и растяните окно до нужного размера.|Move the HUD to the desired spot and resize the window as needed.
Стартовый шаблон:|Starter template:
По текущему размеру|Match current size
Полоса (Strip)|Strip
Широкий (Wide)|Wide
Карточка (Card)|Card
Пустой холст|Empty canvas
При смене размера:|On window resize:
Оставить блоки и поджать к краям|Keep blocks and clamp to edges
Масштабировать пропорционально|Scale proportionally
Зафиксировать позицию после сохранения|Lock position after saving
Зафиксировать размер после сохранения|Lock size after saving
Применить шаблон к окну|Apply template to window
Макет:|Layout:
Сохранить как…|Save as…
Удалить макет|Delete layout
Сетка 4 px|Grid 4 px
Сетка 8 px|Grid 8 px
Без сетки|No grid
Недоступные: приглушать|Unavailable: dim
Недоступные: скрывать|Unavailable: hide
Добавить блок|Add block
Выбранный блок|Selected block
Шрифт|Font
Центр Y|Center Y
Экспорт JSON…|Export JSON…
Импорт JSON…|Import JSON…
← Размер окна|← Window size
Зафиксировать → к блокам|Lock window → Blocks
Сохранить и включить|Save & Enable
Текущее окно|Current window
Шаг 1 из 2 — Позиция и размер окна|Step 1 of 2 — Window position & size
Шаг 2 из 2 — Расстановка блоков|Step 2 of 2 — Arrange blocks
Новый макет|New layout
Название макета:|Layout name:
Лимит блоков|Block limit
Экспорт макета|Export layout
Импорт макета|Import layout
Ошибка импорта|Import error
Не удалось прочитать JSON-файл макета.|Could not read layout JSON file.
Файл не соответствует формату макета NatHUD.|File does not match NatHUD layout format.
Выровнять по центру (Y)|Center vertically (Y)
Выровнять по центру (X)|Center horizontally (X)
Удалить блок|Delete block
Название|Title
Исполнитель|Artist
Название — Исполнитель|Title — Artist
Текущее время|Current time
Длительность|Duration
Время (01:23 / 03:45)|Time (01:23 / 03:45)
Назад|Previous
Плей / Пауза|Play / Pause
Вперёд|Next
Полоса перемотки|Seek bar
Звук (Mute)|Mute
Ползунок громкости|Volume slider
Громкость %|Volume %
Лайк|Like
Сеть / Устройства|Network / Devices
Поверх окон|Always on top
Диагностика подключений|Connection diagnostics
Активных сессий|Active sessions
Нет активных медиа-сессий|No active media sessions
Подключено|Connected
Не отвечает|Not responding
Мост активен|Bridge active
Мост остановлен|Bridge stopped
Вкладка браузера (Расширение)|Browser tab (Extension)
Не привязана|Not paired
Локальные плееры ПК|Local PC players
Не обнаружены|None detected
Виджет панели задач Win11|Win11 taskbar widget
Доступен|Available
Не поддерживается|Not supported
Обновить|Refresh
Включить мост|Start bridge
Зарегистрировать|Register
Папка расширения|Extension folder
Папка плагинов|Plugins folder
Настроить плееры…|Configure players…
Растягивать по ширине|Stretch to fill width
Отменить (Ctrl+Z)|Undo (Ctrl+Z)
Распределить ровно|Distribute evenly
Подключить VLC автоматически|Connect VLC automatically
Подключить браузер|Connect browser
Громкость всего Chrome|Whole Chrome volume
Мастер настройки|Setup wizard
Мастер настройки…|Setup wizard…
Тема оформления|Theme
Запускать вместе с Windows|Launch with Windows
Всё готово к работе.|Everything is ready.
← Назад|← Back
Пропустить|Skip
Далее →|Next →
Выключить звук|Mute
Переключить источник|Switch source
Предыдущий трек|Previous track
Способ размещения|Placement mode
Способ размещения на панели|Taskbar placement mode
Встроить в панель задач (SetParent)|Embed in taskbar (SetParent)
Собственное окно панели (Owned)|Owned by taskbar (Owned)
Поверх панели задач (Overlay)|Above taskbar (Overlay)
Отдельная полоса экрана (AppBar)|Dedicated screen bar (AppBar)
Ширина виджета|Widget width
Ширина на панели задач|Taskbar width mode
Заполнить свободное место|Fill available space
Фиксированная ширина|Fixed width
Край полосы AppBar|AppBar screen edge
Снизу (над панелью задач)|Bottom (above taskbar)
Сверху экрана|Top of screen
Выкл (свободно)|Off (free)
"""
EN=dict(line.split('|',1) for line in _EN_ROWS.strip().splitlines() if line)

# Newly exposed core sections/controls in every advertised language.
# Columns: RU | EN | UK | DE | ES | FR | PL | PT | TR | ZH | JA | KO
_CORE_ROWS = """
Все настройки…|All settings…|Усі налаштування…|Alle Einstellungen…|Todos los ajustes…|Tous les paramètres…|Wszystkie ustawienia…|Todas as configurações…|Tüm ayarlar…|全部设置…|すべての設定…|모든 설정…
Общие|General|Загальні|Allgemein|General|Général|Ogólne|Geral|Genel|常规|一般|일반
Размеры|Size|Розміри|Größe|Tamaño|Taille|Rozmiar|Tamanho|Boyut|尺寸|サイズ|크기
Оформление|Appearance|Оформлення|Aussehen|Apariencia|Apparence|Wygląd|Aparência|Görünüm|外观|外観|모양
Кнопки|Buttons|Кнопки|Tasten|Botones|Boutons|Przyciski|Botões|Düğmeler|按钮|ボタン|버튼
Мышь|Mouse|Миша|Maus|Ratón|Souris|Mysz|Rato|Fare|鼠标|マウス|마우스
Хоткеи|Hotkeys|Гарячі клавіші|Tastenkürzel|Atajos|Raccourcis|Skróty|Atalhos|Kısayollar|快捷键|ショートカット|단축키
Источники|Sources|Джерела|Quellen|Fuentes|Sources|Źródła|Fontes|Kaynaklar|来源|ソース|소스
Музыка|Music|Музика|Musik|Música|Musique|Muzyka|Música|Müzik|音乐|音楽|음악
Устройства|Devices|Пристрої|Geräte|Dispositivos|Appareils|Urządzenia|Dispositivos|Cihazlar|设备|デバイス|기기
Дополнительно|Advanced|Додатково|Erweitert|Avanzado|Avancé|Zaawansowane|Avançado|Gelişmiş|高级|詳細|고급
Язык интерфейса|Interface language|Мова інтерфейсу|Oberflächensprache|Idioma de interfaz|Langue de l’interface|Język interfejsu|Idioma da interface|Arayüz dili|界面语言|表示言語|인터페이스 언어
Поиск по названию настройки…|Search settings…|Пошук налаштувань…|Einstellungen suchen…|Buscar ajustes…|Rechercher…|Szukaj ustawień…|Pesquisar configurações…|Ayarları ara…|搜索设置…|設定を検索…|설정 검색…
Готово|Done|Готово|Fertig|Listo|Terminé|Gotowe|Concluído|Bitti|完成|完了|완료
Режим окна|Window mode|Режим вікна|Fenstermodus|Modo de ventana|Mode de fenêtre|Tryb okna|Modo de janela|Pencere modu|窗口模式|ウィンドウモード|창 모드
Обычное окно|Normal window|Звичайне вікно|Normales Fenster|Ventana normal|Fenêtre normale|Zwykłe okno|Janela normal|Normal pencere|普通窗口|通常のウィンドウ|일반 창
Виджет рабочего стола (Win+D)|Desktop widget (Win+D)|Віджет робочого столу (Win+D)|Desktop-Widget (Win+D)|Widget de escritorio (Win+D)|Widget du bureau (Win+D)|Widżet pulpitu (Win+D)|Widget da área de trabalho (Win+D)|Masaüstü aracı (Win+D)|桌面小组件 (Win+D)|デスクトップウィジェット (Win+D)|바탕 화면 위젯 (Win+D)
Виджет панели Windows 11|Windows 11 taskbar widget|Віджет панелі Windows 11|Windows-11-Taskleistenwidget|Widget de barra de tareas de Windows 11|Widget de barre des tâches Windows 11|Widżet paska zadań Windows 11|Widget da barra de tarefas do Windows 11|Windows 11 görev çubuğu aracı|Windows 11 任务栏小组件|Windows 11 タスクバーウィジェット|Windows 11 작업 표시줄 위젯
Слева (авто)|Left (auto)|Ліворуч (авто)|Links (automatisch)|Izquierda (auto)|Gauche (auto)|Lewo (auto)|Esquerda (auto)|Sol (otomatik)|左侧（自动）|左 (自動)|왼쪽 (자동)
Справа (авто)|Right (auto)|Праворуч (авто)|Rechts (automatisch)|Derecha (auto)|Droite (auto)|Prawo (auto)|Direita (auto)|Sağ (otomatik)|右侧（自动）|右 (自動)|오른쪽 (자동)
Монитор|Monitor|Монітор|Monitor|Monitor|Écran|Monitor|Monitor|Monitör|显示器|モニター|모니터
Воспроизведение|Playback|Відтворення|Wiedergabe|Reproducción|Lecture|Odtwarzanie|Reprodução|Oynatma|播放|再生|재생
Громкость|Volume|Гучність|Lautstärke|Volumen|Volume|Głośność|Volume|Ses düzeyi|音量|音量|음량
Громкость Feishin|Feishin volume|Гучність Feishin|Feishin-Lautstärke|Volumen de Feishin|Volume Feishin|Głośność Feishin|Volume do Feishin|Feishin ses düzeyi|Feishin 音量|Feishin の音量|Feishin 음량
Предыдущее медиа|Previous media|Попереднє медіа|Vorheriges Medium|Anterior|Précédent|Poprzednie|Anterior|Önceki medya|上一个媒体|前のメディア|이전 미디어
Следующее медиа|Next media|Наступне медіа|Nächstes Medium|Siguiente|Suivant|Następne|Seguinte|Sonraki medya|下一个媒体|次のメディア|다음 미디어
Трек переключён|Track changed|Трек змінено|Titel gewechselt|Pista cambiada|Piste changée|Utwór zmieniony|Faixa alterada|Parça değiştirildi|曲目已切换|曲が切り替わりました|트랙 변경됨
В начало трека|Restarted current track|На початок треку|Titel neu gestartet|Pista reiniciada|Piste redémarrée|Utwór od początku|Faixa reiniciada|Parça yeniden başladı|从头播放当前曲目|現在の曲を最初から再生|현재 트랙 처음부터 재생
Ожидание музыки...|Waiting for media...|Очікування музики...|Warte auf Medien…|Esperando contenido…|En attente de média…|Oczekiwanie na multimedia…|Aguardando mídia…|Medya bekleniyor…|等待媒体…|メディアを待機中…|미디어 대기 중…
Инструкция по плеерам|Player setup guide|Інструкція з плеєрів|Player-Einrichtungshilfe|Guía de reproductores|Guide des lecteurs|Instrukcja odtwarzaczy|Guia de players|Oynatıcı kurulum rehberi|播放器设置指南|プレーヤー設定ガイド|플레이어 설정 가이드
Инструкция по плеерам…|Player setup guide…|Інструкція з плеєрів…|Player-Einrichtungshilfe…|Guía de reproductores…|Guide des lecteurs…|Instrukcja odtwarzaczy…|Guia de players…|Oynatıcı kurulum rehberi…|播放器设置指南…|プレーヤー設定ガイド…|플레이어 설정 가이드…
Инструкция…|Guide…|Інструкція…|Anleitung…|Guía…|Guide…|Instrukcja…|Guia…|Rehber…|指南…|ガイド…|가이드…
Проверить подключение|Test connection|Перевірити з'єднання|Verbindung testen|Probar conexión|Tester la connexion|Testuj połączenie|Testar conexão|Bağlantıyı test et|测试连接|接続テスト|연결 테스트
Подключено к Feishin Remote|Connected to Feishin Remote|Підключено до Feishin Remote|Mit Feishin Remote verbunden|Conectado a Feishin Remote|Connecté à Feishin Remote|Połączono z Feishin Remote|Conectado ao Feishin Remote|Feishin Remote bağlandı|已连接到 Feishin Remote|Feishin Remote に接続済み|Feishin Remote에 연결됨
Порт закрыт — включите Настройки → Удалённый в Feishin|Port closed — enable Settings → Remote in Feishin|Порт закритий — увімкніть Налаштування → Віддалений у Feishin|Port geschlossen — Einstellungen → Remote in Feishin aktivieren|Puerto cerrado — activa Ajustes → Remoto en Feishin|Port fermé — activez Paramètres → Distant dans Feishin|Port zamknięty — włącz Ustawienia → Zdalny w Feishin|Porta fechada — ative Configurações → Remoto no Feishin|Bağlantı noktası kapalı — Feishin'de Ayarlar → Uzaktan'ı açın|端口已关闭 — 请在 Feishin 中启用 设置 → 远程|ポートが閉じています — Feishin で 設定 → リモート を有効にしてください|포트가 닫혀 있음 — Feishin에서 설정 → 원격 활성화
Ошибка авторизации — проверьте логин и пароль|Auth failed — check username and password|Помилка авторизації — перевірте логін і пароль|Anmeldung fehlgeschlagen — Benutzername und Passwort prüfen|Error de autenticación — revisa usuario y contraseña|Échec d'authentification — vérifiez identifiant et mot de passe|Błąd uwierzytelniania — sprawdź login i hasło|Falha na autenticação — verifique usuário e senha|Kimlik doğrulama hatası — kullanıcı adı ve şifreyi kontrol edin|认证失败 — 请检查用户名和密码|認証エラー — ユーザー名とパスワードを確認してください|인증 실패 — 사용자 이름과 비밀번호 확인
Не отвечает — включите Настройки → Удалённый в Feishin|Offline — enable Settings → Remote in Feishin|Не відповідає — увімкніть Налаштування → Віддалений у Feishin|Offline — Einstellungen → Remote in Feishin aktivieren|Sin respuesta — activa Ajustes → Remoto en Feishin|Hors ligne — activez Paramètres → Distant dans Feishin|Brak odpowiedzi — włącz Ustawienia → Zdalny w Feishin|Offline — ative Configurações → Remoto no Feishin|Yanıt yok — Feishin'de Ayarlar → Uzaktan'ı açın|无响应 — 请在 Feishin 中启用 设置 → 远程|応答なし — Feishin で 設定 → リモート を有効にしてください|응답 없음 — Feishin에서 설정 → 원격 활성화
Браузер|Browser|Браузер|Browser|Navegador|Navigateur|Przeglądarka|Navegador|Tarayıcı|浏览器|ブラウザー|브라우저
Плееры и ТВ|Players & TV|Плеєри та ТБ|Player & TV|Reproductores y TV|Lecteurs et TV|Odtwarzacze i TV|Players e TV|Oynatıcılar ve TV|播放器与电视|プレーヤーと TV|플레이어 및 TV
"""
CORE={}
for row in _CORE_ROWS.strip().splitlines():
    values=row.split('|')
    if len(values)!=len(LANGUAGE_CODES):
        raise ValueError('invalid UI translation row')
    CORE[values[0]]=dict(zip(LANGUAGE_CODES,values))

def translate_text(text, lang, i18n):
    """Translate exact chrome strings, with English fallback. No fuzzy matching."""
    lang=language_code(lang)
    if lang=='ru' or not isinstance(text,str):return text
    if text in CORE:return CORE[text][lang]
    key=ALIASES.get(text)
    if key is None:
        key=next((k for k,v in i18n.get('ru',{}).items() if v==text),None)
    if key:
        return i18n.get(lang,{}).get(key,i18n.get('en',{}).get(key,text))
    if lang=='uk' and text in UK:return UK[text]
    if lang in EXTENDED_LANGUAGES and text in EXTENDED:
        return EXTENDED[text][EXTENDED_LANGUAGES.index(lang)]
    if text in EN:return EN[text]
    for source,display in EN_PREFIXES:
        if text.startswith(source):
            if lang=='uk':
                display=UK_PREFIXES.get(source,display)
            elif lang!='en':
                display=PREFIXES.get(source,{}).get(lang,display)
            # Translate the static prefix only; leave the dynamic value intact.
            if source.endswith(': ') and source[:-2] in CORE:
                display=CORE[source[:-2]][lang]+': '
            return display+text[len(source):]
    return text

def localize_property(obj, name, read, write, translate, *, literal_ampersands=False):
    """Keep original text independently of previous display language.
    If application code updates a label meanwhile, use its new source text.
    """
    current=read()
    if not isinstance(current,str) or not current:return
    previous=obj.property('_nathud_l10n_display_'+name)
    original=obj.property('_nathud_l10n_source_'+name)
    source=original if isinstance(original,str) and current==previous else current
    display=translate(source)
    # QAction and QAbstractButton interpret a single '&' as a mnemonic.
    # Our UI strings and external media names are plain text. Escape at
    # rendering time, after translation, while retaining the raw source.
    if literal_ampersands:
        display=display.replace('&','&&')
    obj.setProperty('_nathud_l10n_source_'+name,source)
    obj.setProperty('_nathud_l10n_display_'+name,display)
    if display!=current:write(display)

EN.update({
    'Ожидание ({source})...':'Waiting ({source})...',
    'Ожидание воспроизведения ({source})...':'Waiting for playback ({source})...',
    'Ожидание ({source})':'Waiting ({source})',
    'Клик: переключить активный плеер (Feishin / Chrome / Deezer / Spotify)\nПКМ: меню всех активных аудио-сессий':'Click: switch active player (Feishin / Chrome / Deezer / Spotify)\nRight-click: all media sessions',
    'Источник — ПКМ: выбрать плеер; короткий клик колесиком: следующий источник':'Source — right-click to select player; short middle click: next source',
    '📌 Закреплено поверх всех окон (Клик: открепить)':'📌 Always on top (click to unpin)',
    '📍 Обычное окно (Клик: закрепить поверх всех)':'📍 Normal window (click to pin above all)',
    'Авто: Feishin API → MPV':'Auto: Feishin API → MPV',
})
EN.update({
    'Сохранить':'Save','Сбросить':'Reset','Отмена':'Cancel',
    'Пауза / воспроизведение':'Pause / play','Громкость +':'Volume +','Громкость −':'Volume −',
    'Следующий источник':'Next source','Следующий источник (доп.)':'Next source (alternate)',
    'Предыдущий источник':'Previous source','Перемотка назад':'Seek backward','Перемотка вперёд':'Seek forward',
    'Скругление — фиксированное':'Corner radius — fixed','Скругление — большое':'Corner radius — large',
    'Скругление — среднее':'Corner radius — medium','Скругление — малое':'Corner radius — small',
    'Толщина рамки — общая':'Border thickness — uniform','Повтор (Feishin)':'Repeat (Feishin)',
    'Статус авторизации: не задана (анонимный вход, если в Feishin пустой пароль)':'Authentication: not configured (anonymous if Feishin has no password)',
    'Источник не поддерживает команду':'Source does not support this command','Ошибка команды плеера':'Player command error',
    'Громкость недоступна':'Volume unavailable','Громкость неизвестна':'Volume unknown','Громкость отправлена, ожидается состояние':'Volume sent; awaiting state',
    'Привяжите вкладку: звук браузера ≠ громкость видео':'Pair a tab: browser audio is not individual video volume',
    'Feishin Remote: проверьте сервер и авторизацию':'Feishin Remote: check server and authentication',
    'Перемотка недоступна':'Seeking unavailable','Перемотка SMTC недоступна; для YouTube привяжите вкладку':'SMTC seek unavailable; pair a YouTube tab',
    'Следующее медиа недоступно — выберите точную вкладку YouTube':'Next media unavailable — select the exact YouTube tab',
    'Предыдущее медиа недоступно — выберите точную вкладку YouTube':'Previous media unavailable — select the exact YouTube tab',
    'Активный источник: {source}\nКлик: переключить источник (Feishin / SMTC)\nПКМ: меню сессий (YouTube Music, Deezer, Spotify...)':'Active source: {source}\nClick: switch source (Feishin / SMTC)\nRight-click: sessions (YouTube Music, Deezer, Spotify...)',
    'Ctrl + Alt + Колесико: Смена источника звука':'Ctrl + Alt + wheel: change source',
    'Ctrl + Клик ЛКМ / ПКМ: Пред / След медиа':'Ctrl + left/right click: previous/next',
    'Ctrl + Клик колесиком: Mute / Unmute':'Ctrl + middle click: mute/unmute',
    'Колёсико: звук · Ctrl: прозрачность · Shift: перемотка':'Wheel: volume · Ctrl: opacity · Shift: seek',
    'Зажатие колесика: Перетаскивание (с учётом замка)':'Hold middle button: drag (respects position lock)',
    'Секрет хранится через Windows DPAPI, привязан к URL и ID устройства. Если защита недоступна — только в памяти; для восстановления /unpair ID. Сервер: постоянный реестр при включённом NATHUD_REMOTE_REGISTRY_PATH; без него регистрации только в RAM.\nУниверсальный бот управляет любым активным источником (Feishin, SMTC, Web, Cast, DLNA).\nВнешний Telegram-бот (опционально) работает независимо от HUD.':'The secret is protected by Windows DPAPI and bound to the URL and device ID. If unavailable, it is stored only in memory; use /unpair ID to recover. The server persists registrations with NATHUD_REMOTE_REGISTRY_PATH; otherwise registrations are in RAM only.\nThe universal bot controls the active source (Feishin, SMTC, Web, Cast, DLNA).\nThe optional external Telegram bot runs independently of the HUD.',
})
# Only known prefixes are translated, preserving appended values.
EN_PREFIXES=(
    ('Сейчас активен: ','Currently active: '),('Микшер браузера (Windows): ','Browser mixer (Windows): '),
    ('Микшер Windows: ','Windows mixer: '),('Перемотка: ','Seek: '),
    ('Непрозрачность: ','Opacity: '),('Ошибка: ','Error: '),
    ('Статус авторизации: из переменных среды (','Authentication: environment variables ('),
    ('Статус авторизации: сохранено в Windows Credential Manager (','Authentication: stored in Windows Credential Manager ('),
    ('◻ Свернуть обратно в кубик (','◻ Collapse to cube ('),
    ('↗ Развернуть в обычный плеер (','↗ Expand to wide player ('),
    ('Полоса минимальной высоты (','Minimum-height strip ('),
    ('🔄 Адаптивный (авто: ','🔄 Adaptive (auto: '),
    ('Толщина рамки — ','Border thickness — '),
)

# Core controls and accessible names are complete in all supported languages.
_CONTROL_ROWS = r'''
Воспроизведение / Пауза|Play / Pause|Відтворення / Пауза|Wiedergabe / Pause|Reproducir / Pausa|Lecture / Pause|Odtwarzaj / Pauza|Reproduzir / Pausar|Oynat / Duraklat|播放 / 暂停|再生 / 一時停止|재생 / 일시 정지
Перемотка|Seek|Перемотування|Spulen|Buscar posición|Position de lecture|Przewijanie|Posição de reprodução|Konuma git|跳转|シーク|탐색
Отключить / включить звук|Mute / unmute|Вимкнути / увімкнути звук|Stumm / Ton an|Silenciar / activar|Couper / rétablir le son|Wycisz / włącz dźwięk|Silenciar / ativar|Sesi kapat / aç|静音 / 取消静音|ミュート / 解除|음소거 / 해제
Лайк в Navidrome|Like in Navidrome|Вподобати в Navidrome|In Navidrome favorisieren|Me gusta en Navidrome|Favori Navidrome|Polub w Navidrome|Curtir no Navidrome|Navidrome'da beğen|在 Navidrome 中收藏|Navidrome でお気に入り|Navidrome 좋아요
Повтор|Repeat|Повтор|Wiederholen|Repetir|Répéter|Powtarzaj|Repetir|Tekrarla|重复|リピート|반복
Текст песни|Lyrics|Текст пісні|Liedtext|Letra|Paroles|Tekst utworu|Letra|Şarkı sözleri|歌词|歌詞|가사
Скорость|Speed|Швидкість|Geschwindigkeit|Velocidad|Vitesse|Prędkość|Velocidade|Hız|速度|速度|속도
Закрепить поверх всех окон|Pin above all windows|Закріпити поверх усіх вікон|Immer im Vordergrund|Mantener encima|Toujours au premier plan|Zawsze na wierzchu|Manter no topo|Her zaman üstte|窗口置顶|常に最前面|항상 위에 표시
Закрыть (в трей)|Close (to tray)|Закрити (в трей)|Schließen (Infobereich)|Cerrar (bandeja)|Fermer (zone de notification)|Zamknij (do zasobnika)|Fechar (bandeja)|Kapat (tepsiye)|关闭（到托盘）|閉じる（トレイへ）|닫기 (트레이)
Управление сетевыми устройствами…|Manage network devices…|Керування мережевими пристроями…|Netzwerkgeräte verwalten…|Administrar dispositivos de red…|Gérer les appareils réseau…|Zarządzaj urządzeniami sieciowymi…|Gerenciar dispositivos de rede…|Ağ cihazlarını yönet…|管理网络设备…|ネットワーク機器を管理…|네트워크 장치 관리…
Громкость конкретного медиаплеера вкладки|Individual tab player volume|Гучність окремого плеєра вкладки|Lautstärke des Players im Tab|Volumen del reproductor de la pestaña|Volume du lecteur de l’onglet|Głośność odtwarzacza karty|Volume do player da aba|Sekmedeki oynatıcı ses düzeyi|标签页播放器音量|タブのプレーヤー音量|탭 플레이어 음량
Медиа вкладки|Tab media|Медіа вкладки|Tab-Medien|Contenido de la pestaña|Média de l’onglet|Media karty|Mídia da aba|Sekme medyası|标签页媒体|タブのメディア|탭 미디어
'''
for row in _CONTROL_ROWS.strip().splitlines():
    values=row.split('|')
    if len(values)!=len(LANGUAGE_CODES):raise ValueError('invalid control translation row')
    CORE[values[0]]=dict(zip(LANGUAGE_CODES,values))

# Secondary dialogs, device prompts and additional feedback.
EN.update({'Browser (привязанная вкладка)': 'Browser (paired tab)',
 'Mute недоступен': 'Mute unavailable',
 'Remote Bot: включён': 'Remote Bot: enabled',
 'Remote Bot: выключен / нет URL': 'Remote Bot: disabled / no URL',
 'Remote Bot: неверный URL или конфигурация': 'Remote Bot: invalid URL or configuration',
 'Введите радиус скругления карточки (в пикселях, 0 - 40):': 'Enter the card corner radius (pixels, 0–40):',
 'Введите толщину рамки вокруг карточки (в пикселях, 0.0 - 10.0):': 'Enter the card border thickness (pixels, '
                                                                    '0.0–10.0):',
 'Включите Remote Bot и проверьте URL / текущую привязку': 'Enable Remote Bot and check the URL / current pairing',
 'Док: вкл': 'Dock: on',
 'Док: выкл': 'Dock: off',
 'Задать пароль Navidrome…': 'Set Navidrome password…',
 'Источник недоступен / очередь занята': 'Source unavailable / queue busy',
 'Не удалось сохранить пароль': 'Could not save password',
 'Нет активного секрета для отзыва': 'No active secret to revoke',
 'Обычная рабочая область': 'Normal work area',
 'Панель задач: свободное размещение': 'Taskbar: free placement',
 'Пароль': 'Password',
 'Пароль сохранён в Windows Credential Manager': 'Password saved in Windows Credential Manager',
 'Пароль хранится в Windows Credential Manager, отдельно для каждого профиля и сервера.': 'Password is stored in '
                                                                                          'Windows Credential Manager, '
                                                                                          'separately for each profile '
                                                                                          'and server.',
 'Порт 51839 занят или предыдущий мост ещё закрывается.': 'Port 51839 is in use or the previous bridge is still '
                                                          'closing.',
 'Радиус скругления углов': 'Corner radius',
 'Сначала укажите URL и пользователя Navidrome': 'Enter the Navidrome URL and username first',
 'Толщина рамки': 'Border thickness',
 'Установите расширение browser_extension в Chrome/Edge. Откройте YouTube или совместимый HTTPS-плеер, введите код (или используйте Native DEV) и нажмите «Привязать эту вкладку». Затем выберите Browser в NatHUD.': 'Install '
                                                                                                                                                                                                                      'browser_extension '
                                                                                                                                                                                                                      'in '
                                                                                                                                                                                                                      'Chrome/Edge. '
                                                                                                                                                                                                                      'Open '
                                                                                                                                                                                                                      'YouTube '
                                                                                                                                                                                                                      'or '
                                                                                                                                                                                                                      'a '
                                                                                                                                                                                                                      'compatible '
                                                                                                                                                                                                                      'HTTPS '
                                                                                                                                                                                                                      'player, '
                                                                                                                                                                                                                      'enter '
                                                                                                                                                                                                                      'the '
                                                                                                                                                                                                                      'code '
                                                                                                                                                                                                                      '(or '
                                                                                                                                                                                                                      'use '
                                                                                                                                                                                                                      'Native '
                                                                                                                                                                                                                      'DEV) '
                                                                                                                                                                                                                      'and '
                                                                                                                                                                                                                      'select '
                                                                                                                                                                                                                      'Pair '
                                                                                                                                                                                                                      'this '
                                                                                                                                                                                                                      'tab. '
                                                                                                                                                                                                                      'Then '
                                                                                                                                                                                                                      'choose '
                                                                                                                                                                                                                      'Browser '
                                                                                                                                                                                                                      'in '
                                                                                                                                                                                                                      'NatHUD.',
 '⌨ Хоткеи ВКЛ': '⌨ Hotkeys ON',
 '⌨ Хоткеи ВЫКЛ': '⌨ Hotkeys OFF',
 '⏯ Пауза/Плей': '⏯ Pause/Play',
 '★ Добавлено в избранное': '★ Added to favorites',
 '☆ Запрос уже выполняется': '☆ Request already in progress',
 '☆ Настройте Navidrome или выберите трек': '☆ Configure Navidrome or select a track',
 '☆ Не удалось подтвердить трек или ответ Navidrome': '☆ Could not verify track or Navidrome response',
 '☆ Синхронизация Navidrome...': '☆ Syncing Navidrome...',
 '☆ Трек не связан с настроенным Navidrome': '☆ Track not associated with configured Navidrome',
 '☆ Удалено из избранного': '☆ Removed from favorites',
 '⚓ Закреплено': '⚓ Locked',
 '⚡ Пресет: Только мастхэв': '⚡ Preset: essentials',
 '⚡ Скорость не поддерживается удалённым устройством': '⚡ Speed not supported by remote device',
 '⚡ Скорость не поддерживается этим плеером': '⚡ Speed not supported by this player',
 '🎛 Настройки кнопок сохранены': '🎛 Button settings saved',
 '🎛 Пресет: Все кнопки': '🎛 Preset: all controls',
 '🎤 Караоке ВКЛ': '🎤 Karaoke ON',
 '🎤 Караоке ВЫКЛ': '🎤 Karaoke OFF',
 '🎧 1 источник': '🎧 1 source',
 '🎯 Настройки триггеров сохранены': '🎯 Trigger settings saved',
 '🎯 Пресет: Адаптивный баланс': '🎯 Preset: adaptive balance',
 '🔁 Повтор доступен только в Feishin': '🔁 Repeat available only for Feishin',
 '🔁 Повтор не поддерживается источником': '🔁 Repeat not supported by this source',
 '🔊 Колёсико: Вкл': '🔊 Wheel: on',
 '🔊 Колёсико: Выкл': '🔊 Wheel: off',
 '🔒 Размер зафиксирован': '🔒 Size locked',
 '🔓 Перенос разрешен': '🔓 Movement enabled',
 '🔓 Ресайз разрешен': '🔓 Resize enabled',
 '🧲 Прилипание: Вкл': '🧲 Snap: on',
 '🧲 Прилипание: Выкл': '🧲 Snap: off',
 '   ↳ Все кнопки доступны. При уменьшении окна плеер сам умно скрывает их по приоритету.': '   ↳ All controls are '
                                                                                            'available. As the window '
                                                                                            'shrinks, controls are '
                                                                                            'hidden by priority.',
 '   ↳ Максимум места названию трека. Скрывает повтор, лайк, текст, скорость и бейдж.': '   ↳ Maximize title space. '
                                                                                        'Hide repeat, favorite, '
                                                                                        'lyrics, speed and source '
                                                                                        'badge.',
 '1. Скорость ➔ 2. Звук ➔ 3. Текст ➔ 4. Бейдж ➔ 5. Повтор ➔ 6. Лайк ➔ 7. Обложка ➔ 8. Стрелки ➔ ⏯ Play (всегда)': '1. '
                                                                                                                  'Speed '
                                                                                                                  '➔ '
                                                                                                                  '2. '
                                                                                                                  'Volume '
                                                                                                                  '➔ '
                                                                                                                  '3. '
                                                                                                                  'Lyrics '
                                                                                                                  '➔ '
                                                                                                                  '4. '
                                                                                                                  'Source '
                                                                                                                  '➔ '
                                                                                                                  '5. '
                                                                                                                  'Repeat '
                                                                                                                  '➔ '
                                                                                                                  '6. '
                                                                                                                  'Favorite '
                                                                                                                  '➔ '
                                                                                                                  '7. '
                                                                                                                  'Art '
                                                                                                                  '➔ '
                                                                                                                  '8. '
                                                                                                                  'Navigation '
                                                                                                                  '➔ ⏯ '
                                                                                                                  'Play '
                                                                                                                  '(always)',
 '<b>Палитра цветов темы</b>': '<b>Theme color palette</b>',
 'NatHUD — Настройка кнопок': 'NatHUD — Button settings',
 'Автозапуск и триггеры': 'Startup and triggers',
 'Большой плеер / карточка (Wide/Card):': 'Large player / card (Wide/Card):',
 'Быстрые пресеты:': 'Quick presets:',
 'Вернуть стандартную палитру Custom': 'Restore default custom palette',
 'Включение конкретных элементов:': 'Show individual controls:',
 'Выберите исполняемый файл игры или плеера': 'Select a game or player executable',
 'Запуск с Windows и умный показ при старте игр и плееров': 'Windows startup and smart display when games or players '
                                                            'start',
 'Исполняемые файлы (*.exe);;Все файлы (*.*)': 'Executable files (*.exe);;All files (*.*)',
 'Микро-кубик / тонкая полоса (Nano):': 'Micro cube / thin strip (Nano):',
 'Нажимайте на цветные кнопки для выбора цвета с пипеткой. Изменения видны на плеере в реальном времени!': 'Click a '
                                                                                                           'color '
                                                                                                           'button to '
                                                                                                           'use the '
                                                                                                           'color '
                                                                                                           'picker. '
                                                                                                           'Changes '
                                                                                                           'preview '
                                                                                                           'live on '
                                                                                                           'the '
                                                                                                           'player.',
 'Настройка адаптивного скругления — NatHUD': 'Adaptive corners — NatHUD',
 'Настройка кнопок': 'Button settings',
 'Нет добавленных файлов (нажмите кнопку ниже, чтобы выбрать любой .exe)': 'No added files (use the button below to '
                                                                           'select an .exe)',
 'Полоса / средний кубик (Strip/Cube):': 'Strip / medium cube (Strip/Cube):',
 'Пресеты набора кнопок и гибкое управление отображением': 'Control presets and flexible visibility',
 'Радиус скругления для градаций размера (px):': 'Corner radius by size (px):',
 '⚡ Авто-показ: разворачивать оверлей при старте любой выбранной программы': '⚡ Auto-show overlay when any selected '
                                                                             'app starts',
 '⚡ Только мастхэв (Play / Стрелки / Прогресс / Звук)': '⚡ Essentials only (Play / Navigation / Progress / Volume)',
 '⚪ Не найдено': '⚪ Not found',
 '✓ Применить': '✓ Apply',
 '➕ Добавить свой .exe с компьютера...': '➕ Add an .exe from your PC...',
 '🎛️ Все кнопки (Full — показывать максимум)': '🎛️ All controls (Full)',
 '🎧 Музыкальные плееры и браузеры:': '🎧 Media players and browsers:',
 '🎨 Настройка пользовательской темы': '🎨 Custom theme settings',
 '🎮 Игры (Авто-оверлей в рейдах и матчах):': '🎮 Games (automatic overlay in matches):',
 '🎯 Адаптивный баланс (Рекомендуемый / По умолчанию)': '🎯 Adaptive balance (recommended / default)',
 '👁 Авто-скрытие: сворачивать обратно в трей при закрытии всех программ': '👁 Auto-hide to tray when all selected apps '
                                                                          'close',
 '💾 Применить и сохранить': '💾 Apply and save',
 '📁 Свои программы (.exe, добавленные вручную):': '📁 Custom programs (manually added .exe files):',
 '📉 Умный приоритет скрытия при сжатии окна:': '📉 Control hiding priority as the window shrinks:',
 '🔄 Сброс (Баланс)': '🔄 Reset (Balance)',
 '🚀 Запускать NatHUD при старте Windows (в системный трей)': '🚀 Start NatHUD with Windows (in the tray)',
 '🛠️ Пользовательский набор (Ручной выбор)': '🛠️ Custom set (manual selection)',
 '🟢 Установлено': '🟢 Installed',
 '1.0x Сброс': '1.0x Reset',
 'Сбросить скорость на нормальную (1.0x)': 'Reset speed to normal (1.0x)',
 'Текст песни — NatHUD': 'Lyrics — NatHUD',
 'Увеличить скорость на 0.05': 'Increase speed by 0.05',
 'Уменьшить скорость на 0.05': 'Reduce speed by 0.05',
 '⚡ Скорость': '⚡ Speed',
 'IP-адрес / Хост': 'IP address / Host',
 'NatHUD — Сетевые медиаустройства': 'NatHUD — Network media devices',
 'PIN-код Android TV': 'Android TV PIN',
 'URL описания DLNA (опционально)': 'DLNA description URL (optional)',
 'Введите 6-символьный HEX PIN с экрана телевизора/проектора:': 'Enter the 6-character hex PIN shown on the '
                                                                'TV/projector:',
 'Введите IP-адрес или хост медиаустройства:': 'Enter the media device IP address or host:',
 'Введите доверенный SHA-256 отпечаток (sha256:...):': 'Enter the trusted SHA-256 fingerprint (sha256:...):',
 'Введите понятное имя устройства:': 'Enter a recognizable device name:',
 'Включить поддержку сетевых медиаустройств': 'Enable network media devices',
 'Воспроизведение через локальный плеер (Feishin / SMTC / MPV)': 'Playback through local player (Feishin / SMTC / MPV)',
 'Выберите протокол для ручного добавления:': 'Choose the protocol to add manually:',
 'Выбрать': 'Select',
 'Готов к работе.': 'Ready.',
 'Дистанционное управление плеерами (Cast / DLNA / UPnP)': 'Remote media control (Cast / DLNA / UPnP)',
 'Добавить тестовое виртуальное устройство для проверки без проектора': 'Add a test virtual device without a projector',
 'Имя пользователя (пусто — без изменения сохранённых данных):': 'Username (leave blank to keep saved credentials):',
 'Модуль отключен. Сетевые потоки, сокеты и multicast не используются.\nВсе команды воспроизведения направляются локально на ПК.': 'Module '
                                                                                                                                   'disabled. '
                                                                                                                                   'No '
                                                                                                                                   'network '
                                                                                                                                   'threads, '
                                                                                                                                   'sockets '
                                                                                                                                   'or '
                                                                                                                                   'multicast '
                                                                                                                                   'are '
                                                                                                                                   'used.\n'
                                                                                                                                   'All '
                                                                                                                                   'playback '
                                                                                                                                   'commands '
                                                                                                                                   'are '
                                                                                                                                   'sent '
                                                                                                                                   'locally.',
 'Не удалось безопасно сохранить учётные данные.': 'Could not securely save credentials.',
 'Недопустимый адрес': 'Invalid address',
 'Отмена: завершение сетевой операции…': 'Cancelling network operation…',
 'Отпечаток сертификата Android TV': 'Android TV certificate fingerprint',
 'Ошибка сопряжения': 'Pairing error',
 'Пароль (HTTP Basic Auth передаётся по LAN без TLS):': 'Password (HTTP Basic Auth is sent over LAN without TLS):',
 'Переименовать': 'Rename',
 'Полный URL description.xml (если известен, иначе оставить пустым):': 'Full description.xml URL (if known; otherwise '
                                                                       'leave blank):',
 'Порт': 'Port',
 'Порт устройства (Cast: 8009, DLNA/Kodi: 8080, Android TV: 6466):': 'Device port (Cast: 8009, DLNA/Kodi: 8080, '
                                                                     'Android TV: 6466):',
 'Протокол устройства': 'Device protocol',
 'Разрешены только локальные IPv4-адреса частной сети RFC 1918 (10.x.x.x, 172.16-31.x.x, 192.168.x.x).\nПубличные адреса, петлевые интерфейсы и доменные имена отклоняются.': 'Only '
                                                                                                                                                                              'RFC '
                                                                                                                                                                              '1918 '
                                                                                                                                                                              'private '
                                                                                                                                                                              'IPv4 '
                                                                                                                                                                              'addresses '
                                                                                                                                                                              'are '
                                                                                                                                                                              'allowed '
                                                                                                                                                                              '(10.x.x.x, '
                                                                                                                                                                              '172.16–31.x.x, '
                                                                                                                                                                              '192.168.x.x).\n'
                                                                                                                                                                              'Public '
                                                                                                                                                                              'addresses, '
                                                                                                                                                                              'loopback '
                                                                                                                                                                              'interfaces '
                                                                                                                                                                              'and '
                                                                                                                                                                              'domain '
                                                                                                                                                                              'names '
                                                                                                                                                                              'are '
                                                                                                                                                                              'rejected.',
 'Сканирование LAN (Cast / DLNA)... Найдено устройств: {count}': 'Scanning LAN (Cast / DLNA)... Devices found: {count}',
 'Сканирование завершено. Всего устройств: {count}': 'Scan complete. Total devices: {count}',
 '⏹ Остановить поиск': '⏹ Stop scan',
 '★ Запомнено': '★ Saved',
 '✏ Переименовать...': '✏ Rename...',
 '✓ Активно': '✓ Active',
 '➕ Добавить по IP': '➕ Add by IP',
 '⭐ Запомнить': '⭐ Save',
 '📡 Сетевые медиаустройства': '📡 Network media devices',
 '🗑 Забыть устройство': '🗑 Forget device',
 '🧪 Добавить Mock': '🧪 Add mock',
 '🔁 Кнопка режима повтора (Repeat)': '🔁 Repeat control',
 'Переключение: выкл / трек / плейлист': 'Cycle: off / track / playlist',
 '⭐ Кнопка избранного (Лайк)': '⭐ Favorite (like) control',
 'Лайк в активном плеере или отметка трека': 'Like in the active player or mark the track',
 '📜 Кнопка текста песни': '📜 Lyrics control',
 'Вызов окна с текстом и субтитрами': 'Open lyrics and subtitles',
 '⚡ Кнопка скорости воспроизведения': '⚡ Playback speed control',
 'Вызов панели смены скорости 0.5x–2.0x': 'Open speed panel 0.5x–2.0x',
 '🔊 Ползунок и процент громкости': '🔊 Volume slider and percent',
 'Горизонтальный слайдер звука': 'Horizontal volume slider',
 '🎵 Бейдж активного источника': '🎵 Active source badge',
 'Пилл с логотипом активного плеера': 'Pill with active player logo',
 '🖼 Обложка альбома': '🖼 Album art',
 'Квадратная обложка в широком режиме и карточке': 'Square art in wide and card modes',
 'Фон окна (Background)': 'Window background',
 'Карточка и списки (Surface)': 'Card and list surface',
 'Рамка окна (Border)': 'Window border',
 'Главный акцент / Play (Accent)': 'Main accent / Play',
 'Вторичный акцент / Прогресс (Sec Accent)': 'Secondary accent / progress',
 'Основной текст (Text Main)': 'Primary text',
 'Приглушенный текст (Muted Text)': 'Muted text',
 'Кнопки: Фон (Button BG)': 'Button background',
 'Кнопки: Рамка (Button Border)': 'Button border',
 'Символ Play (Play Text/Icon)': 'Play symbol',
 'Минимизировать в трей': 'Minimize to tray',
 'Переключить раскладку': 'Change layout',
 'Развернуть в обычный плеер': 'Expand to wide player',
 'Обложка альбома': 'Album art',
 'Удалить': 'Remove',
 'Настройки устройства': 'Device settings',
 'Параметры скорости': 'Speed settings',
 'Отвязать вкладку': 'Disconnect tab'})

EN_PREFIXES += (('Ctrl+Alt+Колесико (Источник): ', 'Ctrl+Alt+wheel (source): '), ('Ctrl+Клик: ', 'Ctrl+click: '), ('Ctrl+Колесико (Мут): ', 'Ctrl+wheel (mute): '), ('Быстро: ', 'Quick: '), ('Тянуть колесиком: ', 'Drag with middle button: '), ('▭ Плеер (', '▭ Player ('), ('◻ Кубик (', '◻ Cube ('), ('⚡ Скорость запрошена: ', '⚡ Speed requested: '), ('Сканирование LAN (Cast / DLNA)... Найдено устройств: ', 'Scanning LAN (Cast / DLNA)... Devices found: '), ('Сканирование завершено. Всего устройств: ', 'Scan complete. Total devices: '))


def dialog_translator(parent):
    """Resolve only app-owned chrome; no dependence on QApplication or host locale."""
    from ui_strings import I18N
    def translate(source):
        return translate_text(source, getattr(parent, 'current_lang', 'ru'), I18N)
    return translate

# Secondary navigation, accessible actions and frequently visible status in all 12 locales.
_R4_CORE_ROWS = 'Медиаплеер|Media player|Медіаплеєр|Mediaplayer|Reproductor|Lecteur multimédia|Odtwarzacz|Reprodutor|Medya oynatıcı|媒体播放器|メディアプレーヤー|미디어 플레이어\nОфлайн|Offline|Офлайн|Offline|Sin conexión|Hors ligne|Offline|Offline|Çevrimdışı|离线|オフライン|오프라인\nПодключение...|Connecting...|Підключення...|Verbindung…|Conectando…|Connexion…|Łączenie…|Conectando…|Bağlanıyor…|正在连接…|接続中…|연결 중…\nПароль|Password|Пароль|Passwort|Contraseña|Mot de passe|Hasło|Senha|Parola|密码|パスワード|비밀번호\nКопировать код привязки|Copy pairing code|Копіювати код прив’язки|Kopplungscode kopieren|Copiar código de vinculación|Copier le code d’association|Kopiuj kod parowania|Copiar código de pareamento|Eşleştirme kodunu kopyala|复制配对码|ペアリングコードをコピー|페어링 코드 복사\nМинимизировать в трей|Minimize to tray|Згорнути до трея|In Infobereich minimieren|Minimizar en bandeja|Réduire dans la zone de notification|Minimalizuj do zasobnika|Minimizar na bandeja|Tepsiye küçült|最小化到托盘|トレイに最小化|트레이로 최소화\nПереключить раскладку|Change layout|Змінити компонування|Layout wechseln|Cambiar diseño|Changer la disposition|Zmień układ|Mudar layout|Düzeni değiştir|切换布局|レイアウト変更|레이아웃 변경\nРазвернуть в обычный плеер|Expand to wide player|Розгорнути у звичайний плеєр|Zum breiten Player erweitern|Ampliar reproductor|Agrandir le lecteur|Rozwiń odtwarzacz|Expandir reprodutor|Geniş oynatıcıya geç|展开播放器|ワイドプレーヤーに展開|넓은 플레이어로 펼치기\nОбложка альбома|Album art|Обкладинка альбому|Albumcover|Carátula del álbum|Pochette d’album|Okładka albumu|Capa do álbum|Albüm kapağı|专辑封面|アルバムアート|앨범 표지\nУдалить|Remove|Видалити|Entfernen|Eliminar|Supprimer|Usuń|Remover|Kaldır|删除|削除|삭제\nНастройки устройства|Device settings|Налаштування пристрою|Geräteeinstellungen|Ajustes del dispositivo|Paramètres de l’appareil|Ustawienia urządzenia|Configurações do dispositivo|Cihaz ayarları|设备设置|デバイス設定|기기 설정\nПараметры скорости|Speed settings|Параметри швидкості|Geschwindigkeitseinstellungen|Ajustes de velocidad|Paramètres de vitesse|Ustawienia prędkości|Configurações de velocidade|Hız ayarları|速度设置|速度設定|속도 설정\nОтвязать вкладку|Disconnect tab|Від’єднати вкладку|Tab trennen|Desvincular pestaña|Dissocier l’onglet|Rozłącz kartę|Desconectar aba|Sekmeyi ayır|断开标签页|タブを切断|탭 연결 해제\nСохранить|Save|Зберегти|Speichern|Guardar|Enregistrer|Zapisz|Salvar|Kaydet|保存|保存|저장\nСбросить|Reset|Скинути|Zurücksetzen|Restablecer|Réinitialiser|Resetuj|Redefinir|Sıfırla|重置|リセット|초기화\nОтмена|Cancel|Скасувати|Abbrechen|Cancelar|Annuler|Anuluj|Cancelar|İptal|取消|キャンセル|취소\n✓ Применить|✓ Apply|✓ Застосувати|✓ Anwenden|✓ Aplicar|✓ Appliquer|✓ Zastosuj|✓ Aplicar|✓ Uygula|✓ 应用|✓ 適用|✓ 적용\nВыбрать|Select|Вибрати|Auswählen|Seleccionar|Sélectionner|Wybierz|Selecionar|Seç|选择|選択|선택\n✓ Активно|✓ Active|✓ Активно|✓ Aktiv|✓ Activo|✓ Actif|✓ Aktywne|✓ Ativo|✓ Etkin|✓ 已启用|✓ 有効|✓ 활성\nГотов к работе.|Ready.|Готово до роботи.|Bereit.|Listo.|Prêt.|Gotowe.|Pronto.|Hazır.|就绪。|準備完了。|준비 완료.\nПереименовать|Rename|Перейменувати|Umbenennen|Renombrar|Renommer|Zmień nazwę|Renomear|Yeniden adlandır|重命名|名前を変更|이름 변경\nОшибка сопряжения|Pairing error|Помилка сполучення|Kopplungsfehler|Error de vinculación|Erreur d’association|Błąd parowania|Erro de pareamento|Eşleştirme hatası|配对错误|ペアリングエラー|페어링 오류\nНедопустимый адрес|Invalid address|Неприпустима адреса|Ungültige Adresse|Dirección no válida|Adresse invalide|Nieprawidłowy adres|Endereço inválido|Geçersiz adres|地址无效|無効なアドレス|잘못된 주소\nПорт|Port|Порт|Port|Puerto|Port|Port|Porta|Port|端口|ポート|포트\nIP-адрес / Хост|IP address / Host|IP-адреса / Хост|IP-Adresse / Host|Dirección IP / Host|Adresse IP / Hôte|Adres IP / Host|Endereço IP / Host|IP adresi / Ana makine|IP 地址 / 主机|IP アドレス / ホスト|IP 주소 / 호스트\nРадиус скругления углов|Corner radius|Радіус заокруглення|Eckenradius|Radio de esquina|Rayon des coins|Promień zaokrąglenia|Raio dos cantos|Köşe yarıçapı|圆角半径|角の半径|모서리 반경\nТолщина рамки|Border thickness|Товщина рамки|Rahmenstärke|Grosor del borde|Épaisseur de bordure|Grubość ramki|Espessura da borda|Kenarlık kalınlığı|边框粗细|枠の太さ|테두리 두께\nАвтозапуск и триггеры|Startup and triggers|Автозапуск і тригери|Autostart und Auslöser|Inicio y activadores|Démarrage et déclencheurs|Autostart i wyzwalacze|Inicialização e gatilhos|Başlangıç ve tetikleyiciler|自动启动和触发器|自動起動とトリガー|자동 시작 및 트리거\nНастройка кнопок|Button settings|Налаштування кнопок|Tasteneinstellungen|Ajustes de botones|Paramètres des boutons|Ustawienia przycisków|Configurações dos botões|Düğme ayarları|按钮设置|ボタン設定|버튼 설정\nБыстрые пресеты:|Quick presets:|Швидкі пресети:|Schnellvorgaben:|Preajustes rápidos:|Préréglages rapides :|Szybkie ustawienia:|Predefinições rápidas:|Hızlı ön ayarlar:|快速预设：|クイックプリセット：|빠른 프리셋:\n📡 Сетевые медиаустройства|📡 Network media devices|📡 Мережеві медіапристрої|📡 Netzwerk-Mediengeräte|📡 Dispositivos multimedia de red|📡 Appareils multimédias réseau|📡 Sieciowe urządzenia multimedialne|📡 Dispositivos de mídia na rede|📡 Ağ medya cihazları|📡 网络媒体设备|📡 ネットワークメディア機器|📡 네트워크 미디어 기기\n➕ Добавить по IP|➕ Add by IP|➕ Додати за IP|➕ Per IP hinzufügen|➕ Añadir por IP|➕ Ajouter par IP|➕ Dodaj przez IP|➕ Adicionar por IP|➕ IP ile ekle|➕ 通过 IP 添加|➕ IP で追加|➕ IP로 추가\n🗑 Забыть устройство|🗑 Forget device|🗑 Забути пристрій|🗑 Gerät vergessen|🗑 Olvidar dispositivo|🗑 Oublier l’appareil|🗑 Zapomnij urządzenie|🗑 Esquecer dispositivo|🗑 Cihazı unut|🗑 忘记设备|🗑 デバイスを削除|🗑 기기 삭제\n🟢 Установлено|🟢 Installed|🟢 Встановлено|🟢 Installiert|🟢 Instalado|🟢 Installé|🟢 Zainstalowano|🟢 Instalado|🟢 Yüklü|🟢 已安装|🟢 インストール済み|🟢 설치됨\n⚪ Не найдено|⚪ Not found|⚪ Не знайдено|⚪ Nicht gefunden|⚪ No encontrado|⚪ Introuvable|⚪ Nie znaleziono|⚪ Não encontrado|⚪ Bulunamadı|⚪ 未找到|⚪ 見つかりません|⚪ 찾을 수 없음\n🎨 Настройка пользовательской темы|🎨 Custom theme settings|🎨 Налаштування власної теми|🎨 Eigene Theme-Einstellungen|🎨 Ajustes del tema personalizado|🎨 Paramètres du thème personnalisé|🎨 Ustawienia własnego motywu|🎨 Configurações do tema personalizado|🎨 Özel tema ayarları|🎨 自定义主题设置|🎨 カスタムテーマ設定|🎨 사용자 테마 설정\n⚡ Скорость|⚡ Speed|⚡ Швидкість|⚡ Geschwindigkeit|⚡ Velocidad|⚡ Vitesse|⚡ Prędkość|⚡ Velocidade|⚡ Hız|⚡ 速度|⚡ 速度|⚡ 속도\nТекст песни — Feishin|Lyrics — NatHUD|Текст пісні — NatHUD|Liedtext — NatHUD|Letra — NatHUD|Paroles — NatHUD|Tekst utworu — NatHUD|Letra — NatHUD|Şarkı sözleri — NatHUD|歌词 — NatHUD|歌詞 — NatHUD|가사 — NatHUD\nКоманда не подтверждена|Command not confirmed|Команду не підтверджено|Befehl nicht bestätigt|Comando no confirmado|Commande non confirmée|Polecenie niepotwierdzone|Comando não confirmado|Komut doğrulanmadı|命令未确认|コマンド未確認|명령 미확인\nГромкость недоступна|Volume unavailable|Гучність недоступна|Lautstärke nicht verfügbar|Volumen no disponible|Volume indisponible|Głośność niedostępna|Volume indisponível|Ses düzeyi kullanılamıyor|音量不可用|音量変更不可|음량 조절 불가\nПеремотка недоступна|Seeking unavailable|Перемотування недоступне|Spulen nicht verfügbar|Búsqueda no disponible|Déplacement indisponible|Przewijanie niedostępne|Busca indisponível|Konum değiştirme kullanılamıyor|无法跳转|シーク不可|탐색 불가\n'
for _row in _R4_CORE_ROWS.strip().splitlines():
    _values=_row.split("|")
    if len(_values)!=len(LANGUAGE_CODES):raise ValueError("invalid R4 translation row")
    CORE[_values[0]]=dict(zip(LANGUAGE_CODES,_values))

EN.update({'Медиаплеер': 'Media player',
 'Офлайн': 'Offline',
 'Подключение...': 'Connecting...',
 'Копировать код привязки': 'Copy pairing code',
 'Browser (вкладка)': 'Browser (tab)',
 'Browser (точный плеер)': 'Browser (exact player)',
 'Микшер Windows': 'Windows mixer',
 'Микшер браузера (Windows)': 'Browser mixer (Windows)',
 'Плеер': 'Player',
 'Видео (YouTube)': 'Video (YouTube)',
 'Бейдж источника': 'Source badge',
 'Кнопки углов кубика': 'Cube corner buttons',
 'Звук': 'Sound',
 'Текст': 'Lyrics',
 'Авто': 'Auto',
 'Непрозрачность': 'Opacity',
 'Выбор цвета: ': 'Choose color: ',
 'Текст для этого трека отсутствует в тегах аудиофайла.': 'No lyrics in the audio tags for this track.',
 'MAC: не предоставлен': 'MAC: not provided',
 'Неверный PIN или ошибка проверки сертификата.': 'Wrong PIN or certificate verification failed.',
 'Подключение к Android TV (TLS)...': 'Connecting to Android TV (TLS)...',
 'Проверка PIN-кода Android TV...': 'Verifying Android TV PIN...',
 'Устройство отклонило запрос сопряжения.': 'Device rejected pairing request.',
 '🔍 Загрузка текста из LRCLIB...': '🔍 Loading lyrics from LRCLIB...',
 'Виджет рабочего стола': 'Desktop widget'})

EN_PREFIXES += (('Выбор цвета: ', 'Choose color: '), ('Медиа вкладки: ', 'Tab media: '), ('Видео (YouTube): ', 'Video (YouTube): '), ('Плеер: ', 'Player: '), ('Виджет панели: ', 'Taskbar widget: '), ('Источник: ', 'Source: '), ('Активно: ', 'Active: '), ('Не зарегистрированы: ', 'Not registered: '))

# Frequently used actions and placement controls: translate in every supported
# locale. Keep the translation key stable; never pass song names into this table.
_MORE_CORE_ROWS = """
NatHUD — настройки|NatHUD — Settings|NatHUD — Налаштування|NatHUD — Einstellungen|NatHUD — Ajustes|NatHUD — Paramètres|NatHUD — Ustawienia|NatHUD — Configurações|NatHUD — Ayarlar|NatHUD — 设置|NatHUD — 設定|NatHUD — 설정
Свободное размещение|Free placement|Вільне розміщення|Freie Platzierung|Posición libre|Placement libre|Dowolne położenie|Posição livre|Serbest yerleşim|自由放置|自由配置|자유 배치
Края экрана|Screen edges|Краї екрана|Bildschirmränder|Bordes de pantalla|Bords de l’écran|Krawędzie ekranu|Bordas da tela|Ekran kenarları|屏幕边缘|画面の端|화면 가장자리
Магнит (без скрытия)|Snap (no hiding)|Прив’язка (без приховування)|Einrasten (nicht ausblenden)|Ajustar (sin ocultar)|Ancrage (sans masquer)|Przyciąganie (bez ukrywania)|Encaixar (sem ocultar)|Yapış (gizleme yok)|吸附（不隐藏）|吸着（非表示なし）|스냅(숨기지 않음)
Автоскрытие за край|Auto-hide at edge|Автоприховування за край|Am Rand ausblenden|Ocultar en el borde|Masquer au bord|Ukrywanie przy krawędzi|Ocultar na borda|Kenarda gizle|边缘自动隐藏|端で自動的に隠す|가장자리 자동 숨김
Показать HUD|Show HUD|Показати HUD|HUD anzeigen|Mostrar HUD|Afficher le HUD|Pokaż HUD|Mostrar HUD|HUD’u göster|显示 HUD|HUD を表示|HUD 표시
Включить глобальные хоткеи|Enable global hotkeys|Увімкнути глобальні гарячі клавіші|Globale Tastenkürzel aktivieren|Activar atajos globales|Activer les raccourcis globaux|Włącz globalne skróty|Ativar atalhos globais|Genel kısayolları etkinleştir|启用全局快捷键|グローバルショートカットを有効化|전역 단축키 사용
Запускать Feishin вместе с плеером|Launch Feishin with HUD|Запускати Feishin разом із HUD|Feishin mit HUD starten|Iniciar Feishin con HUD|Lancer Feishin avec le HUD|Uruchamiaj Feishin z HUD|Iniciar Feishin com HUD|Feishin’i HUD ile başlat|随 HUD 启动 Feishin|HUD と一緒に Feishin を起動|HUD와 함께 Feishin 실행
Кнопка [✕] сворачивает в трей|Close [✕] minimizes to tray|Кнопка [✕] згортає у трей|Schließen [✕] minimiert in den Infobereich|Cerrar [✕] minimiza a la bandeja|Fermer [✕] réduit dans la zone de notification|Zamknij [✕] minimalizuje do zasobnika|Fechar [✕] minimiza para a bandeja|Kapat [✕] tepsiye küçültür|关闭 [✕] 最小化到托盘|閉じる [✕] でトレイに格納|닫기 [✕] 시 트레이로 최소화
Только в трее (без панели задач)|Tray only (no taskbar)|Лише у треї (без панелі завдань)|Nur Infobereich (keine Taskleiste)|Solo bandeja (sin barra de tareas)|Zone de notification uniquement|Tylko zasobnik (bez paska zadań)|Só bandeja (sem barra de tarefas)|Yalnızca tepsi (görev çubuğu yok)|仅托盘（无任务栏）|トレイのみ（タスクバーなし）|트레이만(작업 표시줄 없음)
Браузер: привязать вкладку (DEV)|Browser: pair tab (DEV)|Браузер: прив’язати вкладку (DEV)|Browser: Tab koppeln (DEV)|Navegador: vincular pestaña (DEV)|Navigateur : associer un onglet (DEV)|Przeglądarka: połącz kartę (DEV)|Navegador: vincular aba (DEV)|Tarayıcı: sekmeyi eşleştir (DEV)|浏览器：配对标签页（DEV）|ブラウザー：タブをペアリング (DEV)|브라우저: 탭 연결 (DEV)
Браузер: отключить мост|Browser: disconnect bridge|Браузер: вимкнути міст|Browser: Verbindung trennen|Navegador: desconectar puente|Navigateur : déconnecter le pont|Przeglądarka: rozłącz most|Navegador: desconectar ponte|Tarayıcı: köprüyü kes|浏览器：断开桥接|ブラウザー：ブリッジを切断|브라우저: 브리지 연결 해제
Поверх панели задач Windows (свободное размещение)|Above Windows taskbar (free placement)|Над панеллю завдань Windows (вільне розміщення)|Über der Windows-Taskleiste (freie Platzierung)|Sobre la barra de tareas de Windows (posición libre)|Au-dessus de la barre des tâches Windows (placement libre)|Nad paskiem zadań Windows (dowolne położenie)|Sobre a barra de tarefas do Windows (posição livre)|Windows görev çubuğu üzerinde (serbest yerleşim)|Windows 任务栏上方（自由放置）|Windows タスクバーの上（自由配置）|Windows 작업 표시줄 위(자유 배치)
Команда не подтверждена|Command unconfirmed|Команду не підтверджено|Befehl nicht bestätigt|Comando sin confirmar|Commande non confirmée|Polecenie niepotwierdzone|Comando não confirmado|Komut doğrulanmadı|命令未经确认|コマンド未確認|명령 미확인
Перемотка недоступна|Seeking unavailable|Перемотування недоступне|Spulen nicht verfügbar|Búsqueda no disponible|Déplacement indisponible|Przewijanie niedostępne|Busca indisponível|Sarma kullanılamıyor|无法跳转|シーク不可|탐색 불가
Mute недоступен|Mute unavailable|Вимкнення звуку недоступне|Stummschaltung nicht verfügbar|Silencio no disponible|Muet indisponible|Wyciszenie niedostępne|Silenciar indisponível|Sessize alma kullanılamıyor|无法静音|ミュート不可|음소거 불가
Микшер Windows|Windows mixer|Мікшер Windows|Windows-Mixer|Mezclador de Windows|Mixeur Windows|Mikser Windows|Mixer do Windows|Windows mikseri|Windows 混音器|Windows ミキサー|Windows 믹서
Микшер браузера (Windows)|Browser mixer (Windows)|Мікшер браузера (Windows)|Browser-Mixer (Windows)|Mezclador del navegador (Windows)|Mixeur du navigateur (Windows)|Mikser przeglądarki (Windows)|Mixer do navegador (Windows)|Tarayıcı mikseri (Windows)|浏览器混音器（Windows）|ブラウザーミキサー (Windows)|브라우저 믹서(Windows)
Медиа вкладки|Tab media|Медіа вкладки|Tab-Medien|Medios de la pestaña|Média de l’onglet|Multimedia karty|Mídia da aba|Sekme medyası|标签页媒体|タブのメディア|탭 미디어
Плеер|Player|Плеєр|Player|Reproductor|Lecteur|Odtwarzacz|Reprodutor|Oynatıcı|播放器|プレーヤー|플레이어
Офлайн|Offline|Офлайн|Offline|Sin conexión|Hors ligne|Offline|Offline|Çevrimdışı|离线|オフライン|오프라인
Подключение...|Connecting...|Підключення...|Verbindung wird hergestellt...|Conectando...|Connexion...|Łączenie...|Conectando...|Bağlanıyor...|正在连接…|接続中…|연결 중…
Выбрать цвет рамки…|Choose border color…|Вибрати колір рамки…|Rahmenfarbe wählen…|Elegir color del borde…|Choisir la couleur de bordure…|Wybierz kolor obramowania…|Escolher cor da borda…|Kenarlık rengini seç…|选择边框颜色…|枠の色を選択…|테두리 색 선택…
Непрозрачность|Opacity|Непрозорість|Deckkraft|Opacidad|Opacité|Krycie|Opacidade|Opaklık|不透明度|不透明度|불투명도
Скорость воспроизведения|Playback speed|Швидкість відтворення|Wiedergabegeschwindigkeit|Velocidad de reproducción|Vitesse de lecture|Prędkość odtwarzania|Velocidade de reprodução|Oynatma hızı|播放速度|再生速度|재생 속도
"""
for _row in _MORE_CORE_ROWS.strip().splitlines():
    _values=_row.split('|')
    if len(_values)!=len(LANGUAGE_CODES):
        raise ValueError('invalid additional translation row')
    CORE[_values[0]]=dict(zip(LANGUAGE_CODES,_values))

# Equivalent chrome labels used by different layouts/menus. These aliases are
# deliberately exact: there is no fuzzy translation of user-supplied content.
_CHROME_VARIANTS = {
    '⏭ Следующий трек': ('⏭ ', 'Следующее медиа'),
    '⏮ Предыдущий трек': ('⏮ ', 'Предыдущее медиа'),
    '⏱ Скорость воспроизведения': ('⏱ ', 'Скорость воспроизведения'),
    '⚡ Скорость воспроизведения': ('⚡ ', 'Скорость воспроизведения'),
    '🔁 Повтор': ('🔁 ', 'Повтор'),
    '📜 Текст песни': ('📜 ', 'Текст песни'),
    '🖼 Обложка трека': ('🖼 ', 'Обложка альбома'),
    '🖼 Обложка альбома': ('🖼 ', 'Обложка альбома'),
    'Автоскрытие за край (Dock & Peek)': ('', 'Автоскрытие за край'),
}
for _variant, (_prefix, _key) in _CHROME_VARIANTS.items():
    if _key in CORE:
        CORE[_variant] = {lang: (_variant if lang=='ru' else _prefix+value)
                          for lang,value in CORE[_key].items()}

# R8: commonly visible playback/tooltips, not a claim of full translation.
# Exact keys preserve track metadata; placeholders remain literal.
_R8_PLAYBACK_ROWS = """
Ожидание ({source})|Waiting ({source})|Очікування ({source})|Warten ({source})|En espera ({source})|En attente ({source})|Oczekiwanie ({source})|Aguardando ({source})|Bekleniyor ({source})|等待（{source}）|待機中（{source}）|대기 중 ({source})
Ожидание ({source})...|Waiting ({source})...|Очікування ({source})...|Warten ({source})…|En espera ({source})…|En attente ({source})…|Oczekiwanie ({source})…|Aguardando ({source})…|Bekleniyor ({source})…|等待（{source}）…|待機中（{source}）…|대기 중 ({source})…
Ожидание воспроизведения ({source})...|Waiting for playback ({source})...|Очікування відтворення ({source})...|Warten auf Wiedergabe ({source})…|Esperando reproducción ({source})…|En attente de lecture ({source})…|Oczekiwanie na odtwarzanie ({source})…|Aguardando reprodução ({source})…|Oynatma bekleniyor ({source})…|等待播放（{source}）…|再生待機中（{source}）…|재생 대기 중 ({source})…
Повтор (Feishin)|Repeat (Feishin)|Повтор (Feishin)|Wiederholen (Feishin)|Repetir (Feishin)|Répéter (Feishin)|Powtarzanie (Feishin)|Repetir (Feishin)|Tekrar (Feishin)|循环播放（Feishin）|リピート（Feishin）|반복 (Feishin)
Повтор: Вся очередь|Repeat: All|Повтор: Уся черга|Wiederholen: ganze Warteschlange|Repetir: toda la cola|Répéter : toute la file|Powtarzanie: cała kolejka|Repetir: toda a fila|Tekrar: tüm sıra|循环：整个队列|リピート：キュー全体|반복: 전체 대기열
Повтор: Выкл|Repeat: Off|Повтор: вимкнено|Wiederholen: Aus|Repetir: no|Répéter : désactivé|Powtarzanie: wyłączone|Repetir: desativado|Tekrar: kapalı|循环：关闭|リピート：オフ|반복: 끔
Повтор: Текущий трек|Repeat: Current track|Повтор: поточний трек|Wiederholen: aktueller Titel|Repetir: pista actual|Répéter : titre en cours|Powtarzanie: bieżący utwór|Repetir: faixa atual|Tekrar: geçerli parça|循环：当前曲目|リピート：現在の曲|반복: 현재 곡
Громкость (0-100%)|Volume (0–100%)|Гучність (0–100%)|Lautstärke (0–100 %)|Volumen (0–100 %)|Volume (0–100 %)|Głośność (0–100%)|Volume (0–100%)|Ses düzeyi (%0–100)|音量（0–100%）|音量（0–100%）|볼륨 (0–100%)
Избранное|Favorites|Вибране|Favoriten|Favoritos|Favoris|Ulubione|Favoritos|Favoriler|收藏|お気に入り|즐겨찾기
Обложка альбома (клик: скрыть/показать)|Album cover (click to hide/show)|Обкладинка альбому (клік: приховати/показати)|Albumcover (Klick: aus-/einblenden)|Portada del álbum (clic: ocultar/mostrar)|Pochette (clic : masquer/afficher)|Okładka albumu (kliknij: ukryj/pokaż)|Capa do álbum (clique: ocultar/mostrar)|Albüm kapağı (tıklayın: gizle/göster)|专辑封面（点击隐藏/显示）|アルバムアート（クリックで表示切替）|앨범 표지 (클릭: 숨기기/표시)
Предыдущее медиа (если поддерживается)|Previous media (if supported)|Попереднє медіа (якщо підтримується)|Vorheriges Medium (falls unterstützt)|Medio anterior (si es compatible)|Média précédent (si pris en charge)|Poprzednie medium (jeśli obsługiwane)|Mídia anterior (se compatível)|Önceki medya (destekleniyorsa)|上一个媒体（若支持）|前のメディア（対応時）|이전 미디어 (지원되는 경우)
Следующий трек|Next track|Наступний трек|Nächster Titel|Siguiente pista|Titre suivant|Następny utwór|Próxima faixa|Sonraki parça|下一曲|次の曲|다음 곡
Свернуть в кубик (100x100)|Shrink to cube (100x100)|Згорнути в куб (100x100)|Zum Würfel verkleinern (100x100)|Reducir a cubo (100x100)|Réduire en cube (100x100)|Zmniejsz do kostki (100x100)|Reduzir a cubo (100x100)|Küp boyutuna küçült (100x100)|缩为方块（100x100）|キューブに縮小（100x100）|큐브로 축소 (100x100)
Скорость воспроизведения (клик - настроить)|Playback speed (click to adjust)|Швидкість відтворення (клік — налаштувати)|Wiedergabegeschwindigkeit (Klick: einstellen)|Velocidad de reproducción (clic: ajustar)|Vitesse de lecture (clic : régler)|Prędkość odtwarzania (kliknij, aby ustawić)|Velocidade de reprodução (clique: ajustar)|Oynatma hızı (ayarlamak için tıklayın)|播放速度（点击调整）|再生速度（クリックで調整）|재생 속도 (클릭하여 조정)
1.0x Сброс|1.0x Reset|1.0x Скинути|1.0x Zurücksetzen|1.0x Restablecer|1.0x Réinitialiser|1.0x Resetuj|1.0x Redefinir|1.0x Sıfırla|1.0x 重置|1.0x リセット|1.0x 초기화
Сбросить скорость на нормальную (1.0x)|Reset to normal speed (1.0x)|Скинути швидкість до нормальної (1.0x)|Auf Normalgeschwindigkeit zurücksetzen (1.0x)|Restablecer la velocidad normal (1.0x)|Rétablir la vitesse normale (1.0x)|Przywróć normalną prędkość (1.0x)|Redefinir para a velocidade normal (1.0x)|Normal hıza dön (1.0x)|恢复正常速度（1.0x）|標準速度に戻す（1.0x）|정상 속도로 복원 (1.0x)
Увеличить скорость на 0.05|Increase speed by 0.05|Збільшити швидкість на 0.05|Geschwindigkeit um 0,05 erhöhen|Aumentar velocidad en 0,05|Augmenter la vitesse de 0,05|Zwiększ prędkość o 0,05|Aumentar velocidade em 0,05|Hızı 0,05 artır|速度增加 0.05|速度を0.05上げる|속도 0.05 증가
Уменьшить скорость на 0.05|Decrease speed by 0.05|Зменшити швидкість на 0.05|Geschwindigkeit um 0,05 senken|Reducir velocidad en 0,05|Réduire la vitesse de 0,05|Zmniejsz prędkość o 0,05|Reduzir velocidade em 0,05|Hızı 0,05 azalt|速度减少 0.05|速度を0.05下げる|속도 0.05 감소
Авторизация Feishin Remote|Feishin Remote authentication|Авторизація Feishin Remote|Feishin Remote-Anmeldung|Autenticación de Feishin Remote|Authentification Feishin Remote|Uwierzytelnianie Feishin Remote|Autenticação do Feishin Remote|Feishin Remote kimlik doğrulama|Feishin Remote 身份验证|Feishin Remote 認証|Feishin Remote 인증
Логин Feishin Remote:|Feishin Remote username:|Логін Feishin Remote:|Feishin Remote-Benutzername:|Usuario de Feishin Remote:|Identifiant Feishin Remote :|Login Feishin Remote:|Usuário do Feishin Remote:|Feishin Remote kullanıcı adı:|Feishin Remote 用户名：|Feishin Remote ユーザー名：|Feishin Remote 사용자 이름:
Пароль:|Password:|Пароль:|Passwort:|Contraseña:|Mot de passe :|Hasło:|Senha:|Parola:|密码：|パスワード：|비밀번호:
Введите пароль (пусто — без пароля)|Enter password (empty means no password)|Введіть пароль (порожньо — без пароля)|Passwort eingeben (leer = kein Passwort)|Introduce la contraseña (vacío = sin contraseña)|Saisir le mot de passe (vide = aucun)|Wpisz hasło (puste = bez hasła)|Digite a senha (vazio = sem senha)|Parola girin (boş = parola yok)|输入密码（留空表示无密码）|パスワードを入力（空欄はパスワードなし）|비밀번호 입력 (비어 있으면 없음)
"""
for _row in _R8_PLAYBACK_ROWS.strip().splitlines():
    _values = _row.split('|')
    if len(_values) != len(LANGUAGE_CODES):
        raise ValueError('invalid R8 playback translation row')
    CORE[_values[0]] = dict(zip(LANGUAGE_CODES, _values))

# Additional strings found by opening the real Qt settings/menu fixture.
for row in (
    '1x (Обычная)|1x (Normal)|1x (Звичайна)|1x (Normal)|1x (Normal)|1x (Normale)|1x (Normalna)|1x (Normal)|1x (Normal)|1x（正常）|1x（標準）|1x (보통)',
    'Толщина рамки — общая (px)|Border thickness — uniform (px)|Товщина рамки — загальна (px)|Rahmenstärke – einheitlich (px)|Grosor del borde – uniforme (px)|Épaisseur de bordure – uniforme (px)|Grubość ramki – wspólna (px)|Espessura da borda – uniforme (px)|Kenarlık kalınlığı – genel (px)|边框统一粗细 (px)|枠の共通の太さ (px)|테두리 공통 두께 (px)',
    'Возможно, заняты другой программой (1409). Проверьте сочетания и повторите.|Possibly in use by another app (1409). Check shortcuts and retry.|Можливо, зайняті іншою програмою (1409). Перевірте сполучення та повторіть.|Möglicherweise durch ein anderes Programm belegt (1409). Prüfen Sie die Tastenkürzel und versuchen Sie es erneut.|Posiblemente usados por otra aplicación (1409). Compruebe los atajos y vuelva a intentarlo.|Peut-être utilisés par une autre application (1409). Vérifiez les raccourcis et réessayez.|Być może używane przez inny program (1409). Sprawdź skróty i spróbuj ponownie.|Possivelmente usados por outro app (1409). Verifique os atalhos e tente novamente.|Başka bir uygulama kullanıyor olabilir (1409). Kısayolları kontrol edip tekrar deneyin.|可能被其他应用占用 (1409)。请检查快捷键后重试。|別のアプリが使用中の可能性があります (1409)。ショートカットを確認して再試行してください。|다른 앱에서 사용 중일 수 있습니다 (1409). 단축키를 확인하고 다시 시도하세요.',
    'Микшер|Mixer|Мікшер|Mixer|Mezclador|Mixeur|Mikser|Mixer|Mikser|混音器|ミキサー|믹서',
    'Микшер громкости|Volume mixer|Мікшер гучності|Lautstärkemixer|Mezclador de volumen|Mélangeur de volume|Mikser głośności|Mixer de volume|Ses mikseri|音量合成器|音量ミキサー|볼륨 믹서',
    '🎚 Микшер громкости|🎚 Volume mixer|🎚 Мікшер гучності|🎚 Lautstärkemixer|🎚 Mezclador de volumen|🎚 Mélangeur de volume|🎚 Mikser głośności|🎚 Mixer de volume|🎚 Ses mikseri|🎚 音量合成器|🎚 音量ミキサー|🎚 볼륨 믹서',
    '🔊 Переключить аудиоустройство|🔊 Switch audio device|🔊 Перемкнути аудіопристрій|🔊 Audiogerät wechseln|🔊 Cambiar dispositivo de audio|🔊 Changer de périphérique audio|🔊 Przełącz urządzenie audio|🔊 Trocar dispositivo de áudio|🔊 Ses cihazını değiştir|🔊 切换音频设备|🔊 オーディオデバイスを切り替え|🔊 오디오 장치 전환',
    'Открыть / закрыть микшер громкости|Open / close volume mixer|Відкрити / закрити мікшер гучності|Lautstärkemixer öffnen / schließen|Abrir / cerrar mezclador de volumen|Ouvrir / fermer le mélangeur de volume|Otwórz / zamknij mikser głośności|Abrir / fechar mixer de volume|Ses mikserini aç / kapat|打开 / 关闭音量合成器|音量ミキサーを開く / 閉じる|볼륨 믹서 열기 / 닫기',
    'Переключить аудиоустройство|Switch audio device|Перемкнути аудіопристрій|Audiogerät wechseln|Cambiar dispositivo de audio|Changer de périphérique audio|Przełącz urządzenie audio|Trocar dispositivo de áudio|Ses cihazını değiştir|切换音频设备|オーディオデバイスを切り替え|오디오 장치 전환',
    'Нет другого аудиоустройства|No other audio device|Немає іншого аудіопристрою|Kein anderes Audiogerät|No hay otro dispositivo de audio|Aucun autre périphérique audio|Brak innego urządzenia audio|Nenhum outro dispositivo de áudio|Başka ses cihazı yok|没有其他音频设备|他のオーディオデバイスがありません|다른 오디오 장치가 없습니다',
    'Включить микшер приложений и устройств (WASAPI)|Enable app & device mixer (WASAPI)|Увімкнути мікшер застосунків і пристроїв (WASAPI)|App- & Gerätemixer aktivieren (WASAPI)|Activar mezclador de apps y dispositivos (WASAPI)|Activer le mixeur applis et périphériques (WASAPI)|Włącz mikser aplikacji i urządzeń (WASAPI)|Ativar mixer de apps e dispositivos (WASAPI)|Uygulama ve cihaz mikserini etkinleştir (WASAPI)|启用应用与设备混音器 (WASAPI)|アプリ・デバイスミキサーを有効化 (WASAPI)|앱 및 장치 믹서 사용 (WASAPI)',
    'Вид микшера|Mixer layout|Вид мікшера|Mixer-Layout|Diseño del mezclador|Disposition du mixeur|Układ miksera|Layout do mixer|Mikser görünümü|混音器外观|ミキサーレイアウト|믹서 레이아웃',
    'Классический список (EarTrumpet)|Classic list (EarTrumpet)|Класичний список (EarTrumpet)|Klassische Liste (EarTrumpet)|Lista clásica (EarTrumpet)|Liste classique (EarTrumpet)|Klasyczna lista (EarTrumpet)|Lista clássica (EarTrumpet)|Klasik liste (EarTrumpet)|经典列表 (EarTrumpet)|クラシックリスト (EarTrumpet)|클래식 목록 (EarTrumpet)',
    'Студийный пульт (Фейдеры)|Studio console (Faders)|Студійний пульт (Фейдери)|Studio-Konsole (Fader)|Consola de estudio (Faders)|Console studio (Faders)|Konsola studyjna (Fadery)|Console de estúdio (Faders)|Stüdyo konsolu (Fader)|录音室调音台 (推子)|スタジオコンソール (フェーダー)|스튜디오 콘솔 (페이더)',
    'Игровая панель (Game Bar)|Game Bar (2-col grid)|Ігрова панель (Game Bar)|Game Bar (2-Spalten)|Panel de juegos (Game Bar)|Barre de jeu (Game Bar)|Panel gry (Game Bar)|Barra de jogos (Game Bar)|Oyun paneli (Game Bar)|游戏栏 (双列网格)|ゲームバー (2列グリッド)|게임 바 (2열 그리드)',
    'Горизонтальная полоса (Док)|Horizontal strip (Dock)|Горизонтальна смуга (Док)|Horizontale Leiste (Dock)|Franja horizontal (Dock)|Bandeau horizontal (Dock)|Poziomy pasek (Dok)|Barra horizontal (Dock)|Yatay şerit (Dock)|横向停靠栏 (Dock)|水平ストリップ (ドック)|가로 스트립 (도크)',
    'Нано-пилюли (Минимализм)|Nano pills (Minimal)|Нано-пігулки (Мінімалізм)|Nano-Pills (Minimal)|Nano-píldoras (Minimalista)|Nano-pilules (Minimal)|Nano-pigułki (Minimalizm)|Nano-pílulas (Minimalista)|Nano kapsüller (Minimal)|纳米胶囊 (极简)|ナノピル (ミニマル)|나노 필 (미니멀)',
    'Показывать неактивные приложения|Show inactive apps|Показувати неактивні застосунки|Inaktive Apps anzeigen|Mostrar apps inactivas|Afficher les applis inactives|Pokaż nieaktywne aplikacje|Mostrar apps inativos|Etkin olmayan uygulamaları göster|显示不活跃应用|非アクティブなアプリを表示|비활성 앱 표시',
    'Показывать индикаторы уровня (VU)|Show level meters (VU)|Показувати індикатори рівня (VU)|Pegelanzeigen (VU) anzeigen|Mostrar medidores de nivel (VU)|Afficher les vumètres (VU)|Pokaż wskaźniki poziomu (VU)|Mostrar medidores de nível (VU)|Seviye göstergelerini (VU) göster|显示电平表 (VU)|レベルメーター (VU) を表示|레벨 미터 (VU) 표시',
    'Открыть микшер сейчас|Open mixer now|Відкрити мікшер зараз|Mixer jetzt öffnen|Abrir mezclador ahora|Ouvrir le mixeur maintenant|Otwórz mikser teraz|Abrir mixer agora|Mikseri şimdi aç|立即打开混音器|今すぐミキサーを開く|지금 믹서 열기',
    'Сбросить скрытые приложения и устройства|Reset hidden apps & devices|Скинути приховані застосунки й пристрої|Ausgeblendete Apps & Geräte zurücksetzen|Restablecer apps y dispositivos ocultos|Réinitialiser applis et périphériques masqués|Zresetuj ukryte aplikacje i urządzenia|Redefinir apps e dispositivos ocultos|Gizli uygulama ve cihazları sıfırla|重置已隐藏的应用和设备|非表示のアプリとデバイスをリセット|숨긴 앱 및 장치 초기화',
    'Скрытые элементы сброшены|Hidden items reset|Приховані елементи скинуто|Ausgeblendete Elemente zurückgesetzt|Elementos ocultos restablecidos|Éléments masqués réinitialisés|Ukryte elementy zresetowane|Itens ocultos redefinidos|Gizli öğeler sıfırlandı|已重置隐藏项|非表示項目をリセットしました|숨긴 항목이 초기화되었습니다',
    'По умолчанию выключен (0% нагрузки и модуль не загружается в память). Даже при включении опрос WASAPI запускается только пока окно микшера открыто.|Disabled by default (0% overhead; module is never loaded into memory). Even when enabled, WASAPI polling runs only while the mixer window is visible.|За замовчуванням вимкнений (0% навантаження, модуль не завантажується в пам’ять). Навіть коли увімкнений, опитування WASAPI працює лише поки відкрито вікно мікшера.|Standardmäßig aus (0 % Last; Modul wird nicht geladen). Selbst aktiviert läuft WASAPI-Polling nur, solange das Mixer-Fenster sichtbar ist.|Desactivado por defecto (0 % carga; el módulo no se carga). Incluso activo, el sondeo WASAPI solo corre mientras el mezclador está visible.|Désactivé par défaut (0 % charge ; module non chargé). Même activé, l’interrogation WASAPI ne tourne que lorsque le mixeur est visible.|Domyślnie wyłączony (0% obciążenia; moduł nie jest ładowany). Nawet po włączeniu odpytywanie WASAPI działa tylko gdy okno miksera jest widoczne.|Desativado por padrão (0% carga; módulo não é carregado). Mesmo ativado, a leitura WASAPI roda apenas enquanto o mixer está visível.|Varsayılan olarak kapalıdır (%0 yük; modül belleğe yüklenmez). Etkinleştirilse bile WASAPI sorgusu yalnızca mikser penceresi açıkken çalışır.|默认关闭（0% 负载，模块不会加载进内存）。即使开启，也仅在混音器窗口可见时才轮询 WASAPI。|デフォルトでオフ（負荷0%、モジュールは読み込まれません）。有効時でもミキサー表示中のみ WASAPI を監視します。|기본적으로 꺼져 있습니다 (부하 0%, 모듈이 메모리에 로드되지 않음). 켜도 믹서 창이 열려 있을 때만 WASAPI를 조회합니다.',
    '🎚 Кнопка микшера громкости|🎚 Volume mixer button|🎚 Кнопка мікшера гучності|🎚 Lautstärkemixer-Schaltfläche|🎚 Botón del mezclador de volumen|🎚 Bouton du mélangeur de volume|🎚 Przycisk miksera głośności|🎚 Botão do mixer de volume|🎚 Ses mikseri düğmesi|🎚 音量合成器按钮|🎚 音量ミキサーボタン|🎚 볼륨 믹서 버튼',
    'Открывает WASAPI-микшер (если включён в Настройках)|Opens the WASAPI mixer (when enabled in Settings)|Відкриває WASAPI-мікшер (якщо увімкнений у Налаштуваннях)|Öffnet den WASAPI-Mixer (wenn in den Einstellungen aktiviert)|Abre el mezclador WASAPI (si está activado en Ajustes)|Ouvre le mixeur WASAPI (si activé dans Paramètres)|Otwiera mikser WASAPI (gdy włączony w Ustawieniach)|Abre o mixer WASAPI (se ativado nas Configurações)|WASAPI mikserini açar (Ayarlarda etkinse)|打开 WASAPI 混音器（需在设置中启用）|WASAPI ミキサーを開きます（設定で有効時）|WASAPI 믹서를 엽니다 (설정에서 사용 시)',
    'Закрепить как отдельный виджет|Pin as standalone widget|Закріпити як окремий віджет|Als eigenes Widget anheften|Fijar como widget independiente|Épingler comme widget indépendant|Przypnij jako osobny widżet|Fixar como widget independente|Bağımsız araç olarak sabitle|固定为独立小组件|独立ウィジェットとして固定|독립 위젯으로 고정',
    'Общая громкость|Master volume|Загальна гучність|Gesamtlautstärke|Volumen general|Volume principal|Głośność główna|Volume principal|Ana ses düzeyi|主音量|マスター音量|마스터 볼륨',
    'Нет активных аудиоприложений|No active audio apps|Немає активних аудіозастосунків|Keine aktiven Audio-Apps|No hay apps de audio activas|Aucune appli audio active|Brak aktywnych aplikacji audio|Nenhum app de áudio ativo|Etkin ses uygulaması yok|没有活跃的音频应用|アクティブなオーディオアプリはありません|활성 오디오 앱이 없습니다',
    'Включить звук|Unmute|Увімкнути звук|Ton einschalten|Activar sonido|Réactiver le son|Włącz dźwięk|Ativar som|Sesi aç|取消静音|ミュート解除|음소거 해제',
    'Отключить звук|Mute|Вимкнути звук|Stummschalten|Silenciar|Couper le son|Wycisz|Silenciar|Sessize al|静音|ミュート|음소거',
    'Закрепить сверху|Pin on top|Закріпити зверху|Immer im Vordergrund|Fijar arriba|Épingler au-dessus|Przypnij na wierzchu|Fixar no topo|Üstte sabitle|置顶|常に手前に表示|항상 위 고정',
    'Открепить сверху|Unpin from top|Відкріпити зверху|Fixierung lösen|Desfijar de arriba|Détacher du premier plan|Odepnij z wierzchu|Desafixar do topo|Üstten çöz|取消置顶|手前固定を解除|항상 위 해제',
    'Скрыть из микшера|Hide from mixer|Приховати з мікшера|Im Mixer ausblenden|Ocultar del mezclador|Masquer du mixeur|Ukryj w mikserze|Ocultar do mixer|Mikserden gizle|从混音器隐藏|ミキサーから隠す|믹서에서 숨기기',
    'Показать все скрытые|Show all hidden|Показати всі приховані|Alle ausgeblendeten anzeigen|Mostrar todos los ocultos|Afficher tout ce qui est masqué|Pokaż wszystkie ukryte|Mostrar todos os ocultos|Tüm gizlileri göster|显示全部已隐藏项|非表示をすべて表示|숨긴 항목 모두 표시',
    'Выбрать по умолчанию|Set as default|Вибрати за замовчуванням|Als Standard festlegen|Establecer como predeterminado|Définir par défaut|Ustaw jako domyślne|Definir como padrão|Varsayılan olarak ayarla|设为默认|既定に設定|기본값으로 설정',
    'Скрыть из переключения|Hide from cycle list|Приховати з перемикання|Aus Wechsel ausblenden|Ocultar del cambio rápido|Masquer du cycle|Ukryj z przełączania|Ocultar da alternância|Geçişten gizle|从切换列表中隐藏|切り替えリストから隠す|전환 목록에서 숨기기',
    'Показывать при переключении|Show in cycle list|Показувати під час перемикання|Beim Wechsel anzeigen|Mostrar en el cambio rápido|Afficher dans le cycle|Pokaż przy przełączaniu|Mostrar na alternância|Geçişte göster|在切换列表中显示|切り替えリストに表示|전환 목록에 표시',
    'Закрыть|Close|Закрити|Schließen|Cerrar|Fermer|Zamknij|Fechar|Kapat|关闭|閉じる|닫기',
    'Повтор A–B|A–B loop|Повтор A–B|A–B-Schleife|Bucle A–B|Boucle A–B|Pętla A–B|Loop A–B|A–B döngüsü|A–B 循环|A–B リピート|A–B 구간 반복',
    'Повтор A–B: Выкл|A–B loop: off|Повтор A–B: Вимк|A–B-Schleife: Aus|Bucle A–B: Desactivado|Boucle A–B : Désactivée|Pętla A–B: Wył.|Loop A–B: Desativado|A–B döngüsü: Kapalı|A–B 循环：关|A–B リピート: オフ|A–B 구간 반복: 끔',
    '🔁 Повтор отрезка A–B|🔁 A–B segment loop|🔁 Повтор відрізка A–B|🔁 A–B-Abschnittswiederholung|🔁 Bucle de segmento A–B|🔁 Boucle de segment A–B|🔁 Pętla fragmentu A–B|🔁 Loop de trecho A–B|🔁 A–B bölüm döngüsü|🔁 A–B 片段循环|🔁 A–B 区間リピート|🔁 A–B 구간 반복',
    '🔁 Кнопка повтора A–B|🔁 A–B loop button|🔁 Кнопка повтору A–B|🔁 A–B-Schleife-Taste|🔁 Botón de bucle A–B|🔁 Bouton boucle A–B|🔁 Przycisk pętli A–B|🔁 Botão de loop A–B|🔁 A–B döngü düğmesi|🔁 A–B 循环按钮|🔁 A–B リピートボタン|🔁 A–B 구간 반복 버튼',
    'Цикл отрезка внутри трека или видео|Loop a segment within a track or video|Цикл відрізка всередині треку або відео|Einen Abschnitt im Titel oder Video wiederholen|Repetir un segmento dentro de la pista o vídeo|Répéter un segment dans un titre ou une vidéo|Zapętl fragment w utworze lub wideo|Repetir um trecho na faixa ou vídeo|Parça veya video içindeki bir bölümü tekrarla|循环播放曲目或视频内的片段|曲や動画内の区間をループ再生|트랙 또는 동영상의 일부 구간 반복',
    'Повтор A–B недоступен для этого источника|A–B loop unavailable for this source|Повтор A–B недоступний для цього джерела|A–B-Schleife für diese Quelle nicht verfügbar|Bucle A–B no disponible para esta fuente|Boucle A–B indisponible pour cette source|Pętla A–B niedostępna dla tego źródła|Loop A–B indisponível para esta fonte|A–B döngüsü bu kaynak için kullanılamıyor|此来源不支持 A–B 循环|このソースでは A–B リピートを利用できません|이 소스에서는 A–B 구간 반복을 사용할 수 없습니다',
    'A–B: точка A|A–B: point A|A–B: точка A|A–B: Punkt A|A–B: punto A|A–B : point A|A–B: punkt A|A–B: ponto A|A–B: A noktası|A–B：起点 A|A–B: ポイント A|A–B: 지점 A',
    'A–B: интервал слишком короткий|A–B: segment is too short|A–B: інтервал занадто короткий|A–B: Abschnitt zu kurz|A–B: intervalo demasiado corto|A–B : segment trop court|A–B: odcinek jest za krótki|A–B: trecho muito curto|A–B: aralık çok kısa|A–B：片段过短|A–B: 区間が短すぎます|A–B: 구간이 너무 짧습니다',
    'Меню микшера|Mixer menu|Меню мікшера|Mixer-Menü|Menú del mezclador|Menu du mixeur|Menu miksera|Menu do mixer|Mikser menüsü|混音器菜单|ミキサーメニュー|믹서 메뉴',
    'Настройки микшера…|Mixer settings…|Налаштування мікшера…|Mixer-Einstellungen…|Ajustes del mezclador…|Paramètres du mixeur…|Ustawienia miksera…|Configurações do mixer…|Mikser ayarları…|混音器设置…|ミキサー設定…|믹서 설정…',
    'Сбросить размер|Reset size|Скинути розмір|Größe zurücksetzen|Restablecer tamaño|Réinitialiser la taille|Resetuj rozmiar|Redefinir tamanho|Boyutu sıfırla|重置大小|サイズをリセット|크기 초기화',
    'Сбросить размеры микшера|Reset mixer sizes|Скинути розміри мікшера|Mixer-Größen zurücksetzen|Restablecer tamaños del mezclador|Réinitialiser les tailles du mixeur|Resetuj rozmiary miksera|Redefinir tamanhos do mixer|Mikser boyutlarını sıfırla|重置混音器大小|ミキサーサイズをリセット|믹서 크기 초기화',
    'Размеры микшера сброшены|Mixer sizes reset|Розміри мікшера скинуто|Mixer-Größen zurückgesetzt|Tamaños del mezclador restablecidos|Tailles du mixeur réinitialisées|Rozmiary miksera zresetowane|Tamanhos do mixer redefinidos|Mikser boyutları sıfırlandı|已重置混音器大小|ミキサーサイズをリセットしました|믹서 크기가 초기화되었습니다',
    'Выключить микшер полностью|Disable mixer completely|Вимкнути мікшер повністю|Mixer vollständig deaktivieren|Desactivar mezclador por completo|Désactiver complètement le mixeur|Wyłącz mikser całkowicie|Desativar mixer completamente|Mikseri tamamen devre dışı bırak|完全关闭混音器|ミキサーを完全にオフにする|믹서 완전히 끄기',
    'Микшер отключён (вернуть: Настройки → Микшер)|Mixer disabled (re-enable: Settings → Mixer)|Мікшер вимкнено (повернути: Налаштування → Мікшер)|Mixer deaktiviert (reaktivieren: Einstellungen → Mixer)|Mezclador desactivado (reactivar: Ajustes → Mezclador)|Mixeur désactivé (réactiver : Paramètres → Mixeur)|Mikser wyłączony (włącz: Ustawienia → Mikser)|Mixer desativado (reativar: Configurações → Mixer)|Mikser kapatıldı (açmak için: Ayarlar → Mikser)|混音器已关闭（可在 设置 → 混音器 中重新开启）|ミキサーをオフにしました（設定 → ミキサー で再有効化）|믹서를 껐습니다 (설정 → 믹서에서 다시 켜기)',
    'Прозрачность микшера (%)|Mixer opacity (%)|Прозорість мікшера (%)|Mixer-Deckkraft (%)|Opacidad del mezclador (%)|Opacité du mixeur (%)|Krycie miksera (%)|Opacidade do mixer (%)|Mikser opaklığı (%)|混音器不透明度 (%)|ミキサーの不透明度 (%)|믹서 투명도 (%)',
    'Сохранять тон (Pitch)|Keep pitch|Зберігати тон (Pitch)|Tonhöhe erhalten (Pitch)|Mantener tono (Pitch)|Conserver la hauteur (Pitch)|Zachowaj wysokość (Pitch)|Manter tom (Pitch)|Perdeyi koru (Pitch)|保持音调 (Pitch)|音程を保持 (Pitch)|음높이 유지 (Pitch)',
    'Выключите для чистого ускорения музыки без артефактов (как TikTok sped up / винил)|Turn off for clean music speedup without artifacts (like TikTok sped up / vinyl)|Вимкніть для чистого прискорення музики без артефактів (як TikTok sped up / вініл)|Ausschalten für sauberes Beschleunigen ohne Artefakte (wie TikTok sped up / Vinyl)|Desactívalo para acelerar música sin artefactos (como TikTok sped up / vinilo)|Désactivez pour une accélération musicale sans artefacts (style TikTok sped up / vinyle)|Wyłącz, aby czysto przyspieszać muzykę bez artefaktów (jak TikTok sped up / winyl)|Desative para acelerar músicas sem artefatos (estilo TikTok sped up / vinil)|Artifakt olmadan temiz hızlandırma için kapatın (TikTok sped up / plak gibi)|关闭即可无失真加速音乐（类似 TikTok 倍速/黑胶）|オフにすると劣化なしで音楽を倍速再生（TikTok 倍速/レコード風）|끄면 왜곡 없이 깔끔하게 배속 재생 (TikTok 배속/바이닐 스타일)',
    '🎵 Сохранять тон (Pitch): Вкл|🎵 Keep pitch: On|🎵 Зберігати тон (Pitch): Увімк|🎵 Tonhöhe erhalten (Pitch): Ein|🎵 Mantener tono (Pitch): Activado|🎵 Conserver la hauteur (Pitch) : Activé|🎵 Zachowaj wysokość (Pitch): Wł.|🎵 Manter tom (Pitch): Ligado|🎵 Perdeyi koru (Pitch): Açık|🎵 保持音调 (Pitch)：开|🎵 音程を保持 (Pitch): オン|🎵 음높이 유지 (Pitch): 켜짐',
    '🎵 Без коррекции тона (Vinyl)|🎵 No pitch correction (Vinyl)|🎵 Без корекції тону (Vinyl)|🎵 Ohne Tonhöhenkorrektur (Vinyl)|🎵 Sin corrección de tono (Vinyl)|🎵 Sans correction de hauteur (Vinyl)|🎵 Bez korekcji wysokości (Vinyl)|🎵 Sem correção de tom (Vinyl)|🎵 Perde düzeltme yok (Vinyl)|🎵 无音调校正 (Vinyl)|🎵 ピッチ補正なし (Vinyl)|🎵 음높이 보정 끔 (Vinyl)',
    'Микшер загружается лениво (0% нагрузки и 0 потоков пока окно закрыто). Опрос WASAPI работает только пока микшер открыт; отключить полностью можно здесь или через меню «⋯» в микшере.|Lazy-loaded (0% CPU and 0 threads while closed). WASAPI polling runs only while the mixer window is open; disable completely here or from the “⋯” menu inside the mixer.|Мікшер завантажується ліниво (0% навантаження та 0 потоків поки вікно закрите). Опитування WASAPI працює лише поки мікшер відкритий; повністю вимкнути можна тут або через меню «⋯» у мікшері.|Wird bei Bedarf geladen (0 % Last und 0 Threads solange geschlossen). WASAPI-Polling läuft nur bei offenem Mixer; hier oder über das „⋯“-Menü komplett abschaltbar.|Carga diferida (0 % CPU y 0 hilos mientras está cerrado). El sondeo WASAPI solo corre con la ventana abierta; desactívalo aquí o desde el menú “⋯” del mezclador.|Chargé à la demande (0 % CPU et 0 thread fermé). L’interrogation WASAPI ne tourne que fenêtre ouverte ; désactivable ici ou via le menu « ⋯ » du mixeur.|Ładowany na żądanie (0% CPU i 0 wątków po zamknięciu). Odpytywanie WASAPI działa tylko przy otwartym oknie; wyłącz tutaj lub przez menu „⋯” w mikserze.|Carregado sob demanda (0% CPU e 0 threads fechado). A leitura WASAPI roda apenas com a janela aberta; desative aqui ou pelo menu “⋯” no mixer.|İsteğe bağlı yüklenir (kapalıyken %0 CPU ve 0 iş parçacığı). WASAPI sorgusu yalnızca pencere açıkken çalışır; buradan veya mikserdeki “⋯” menüsünden tamamen kapatılabilir.|按需加载（关闭时 0% 负载、0 线程）。仅在窗口打开时轮询 WASAPI；可在此处或混音器“⋯”菜单中完全关闭。|オンデマンド読み込み（閉じている間は負荷0%・スレッド0）。表示中のみ WASAPI を監視し、ここまたはミキサー内の「⋯」メニューから完全に無効化できます。|필요할 때만 로드됩니다 (닫혀 있을 때 부하 0%, 스레드 0). 창이 열려 있을 때만 WASAPI를 조회하며 여기 또는 믹서 내 “⋯” 메뉴에서 완전히 끌 수 있습니다.',
    'Заменять системный HUD громкости (Win10/11)|Replace Windows volume OSD (Win10/11)|Замінювати системний HUD гучності (Win10/11)|Windows-Lautstärke-OSD ersetzen (Win10/11)|Reemplazar OSD de volumen de Windows (Win10/11)|Remplacer l’OSD de volume Windows (Win10/11)|Zastąp OSD głośności Windows (Win10/11)|Substituir OSD de volume do Windows (Win10/11)|Windows ses OSD’sini değiştir (Win10/11)|替换 Windows 音量 OSD (Win10/11)|Windows 音量 OSD を置き換え (Win10/11)|Windows 볼륨 OSD 대체 (Win10/11)',
    'Поведение клавиш громкости|Volume key behavior|Поведінка клавіш гучності|Verhalten der Lautstärketasten|Comportamiento de teclas de volumen|Comportement des touches de volume|Zachowanie klawiszy głośności|Comportamento das teclas de volume|Ses tuşları davranışı|音量键行为|音量キーの動作|볼륨 키 동작',
    'Компактный Volume OSD|Compact Volume OSD|Компактний Volume OSD|Kompaktes Volume-OSD|OSD de volumen compacto|OSD de volume compact|Kompaktowy Volume OSD|OSD de volume compacto|Kompakt ses OSD|精简音量 OSD|コンパクト音量 OSD|간편 볼륨 OSD',
    'Открывать микшер|Open mixer|Відкривати мікшер|Mixer öffnen|Abrir mezclador|Ouvrir le mixeur|Otwórz mikser|Abrir mixer|Mikseri aç|打开混音器|ミキサーを開く|믹서 열기',
    'Шаг громкости клавиш (%)|Volume key step (%)|Крок гучності клавіш (%)|Lautstärkeschritt (%)|Paso de volumen (%)|Pas du volume (%)|Krok głośności (%)|Passo de volume (%)|Ses adımı (%)|音量步进 (%)|音量ステップ (%)|볼륨 단계 (%)',
    'Иконка микшера в трее|Mixer tray icon|Іконка мікшера в треї|Mixer-Tray-Symbol|Icono del mezclador en la bandeja|Icône du mixeur dans la barre|Ikona miksera w zasobniku|Ícone do mixer na bandeja|Tepsi mikser simgesi|托盘混音器图标|トレイにミキサーアイコン|트레이 믹서 아이콘',
    'Вернуть стандартный HUD Windows|Restore Windows default HUD|Повернути стандартний HUD Windows|Standard-Windows-HUD wiederherstellen|Restaurar HUD predeterminado de Windows|Restaurer le HUD Windows par défaut|Przywróć domyślny HUD Windows|Restaurar HUD padrão do Windows|Varsayılan Windows HUD’unu geri yükle|恢复 Windows 默认 HUD|Windows 標準 HUD を復元|Windows 기본 HUD 복원',
    'Восстановлен стандартный HUD громкости Windows|Windows default volume OSD restored|Відновлено стандартний HUD гучності Windows|Standard-Windows-Lautstärke-OSD wiederhergestellt|OSD de volumen de Windows restaurado|OSD de volume Windows restauré|Przywrócono domyślny OSD głośności Windows|OSD de volume do Windows restaurado|Varsayılan Windows ses OSD’si geri yüklendi|已恢复 Windows 默认音量 OSD|Windows 標準の音量 OSD を復元しました|Windows 기본 볼륨 OSD가 복원되었습니다',
    'Плагины|Plugins|Плагіни|Plugins|Complementos|Extensions|Wtyczki|Plugins|Eklentiler|插件|プラグイン|플러그인',
    'Включить пользовательские плагины|Enable user plugins|Увімкнути користувацькі плагіни|Benutzer-Plugins aktivieren|Activar complementos de usuario|Activer les extensions utilisateur|Włącz wtyczki użytkownika|Ativar plugins do usuário|Kullanıcı eklentilerini etkinleştir|启用用户插件|ユーザープラグインを有効化|사용자 플러그인 활성화',
    'Открыть папку плагинов|Open plugins folder|Відкрити папку плагінів|Plugin-Ordner öffnen|Abrir carpeta de complementos|Ouvrir le dossier des extensions|Otwórz folder wtyczek|Abrir pasta de plugins|Eklenti klasörünü aç|打开插件文件夹|プラグインフォルダを開く|플러그인 폴더 열기',
    'Обновить список плагинов|Refresh plugin list|Оновити список плагінів|Plugin-Liste aktualisieren|Actualizar lista de complementos|Actualiser la liste des extensions|Odśwież listę wtyczek|Atualizar lista de plugins|Eklenti listesini yenile|刷新插件列表|プラグイン一覧を更新|플러그인 목록 새로고침',
    'Плагины не найдены|No plugins found|Плагіни не знайдено|Keine Plugins gefunden|No se encontraron complementos|Aucune extension trouvée|Nie znaleziono wtyczek|Nenhum plugin encontrado|Eklenti bulunamadı|未找到插件|プラグインが見つかりません|플러그인을 찾을 수 없습니다',
    'Плагины выключены по умолчанию (0% нагрузки и без сканирования папки). Подключайте только плагины, которым доверяете.|Plugins are disabled by default (0% CPU and no folder scan). Only install plugins you trust.|Плагіни вимкнено за замовчуванням (0% навантаження і без сканування папки). Підключайте лише плагіни, яким довіряєте.|Plugins sind standardmäßig aus (0 % Last, kein Ordner-Scan). Nur vertrauenswürdige Plugins nutzen.|Los complementos están desactivados por defecto (0 % CPU, sin escaneo). Instala solo complementos de confianza.|Extensions désactivées par défaut (0 % CPU, aucun scan). Installez uniquement des extensions de confiance.|Wtyczki są domyślnie wyłączone (0% CPU, brak skanowania). Instaluj tylko zaufane wtyczki.|Plugins ficam desativados por padrão (0% CPU, sem varredura). Instale apenas plugins confiáveis.|Eklentiler varsayılan olarak kapalıdır (%0 CPU, klasör taraması yok). Yalnızca güvendiğiniz eklentileri kurun.|插件默认关闭（0% 负载且不扫描目录）。仅安装您信任的插件。|プラグインは既定で無効（負荷0%・フォルダ走査なし）。信頼できるプラグインのみ導入してください。|플러그인은 기본 꺼짐(부하 0%, 폴더 스캔 안 함). 신뢰할 수 있는 플러그인만 설치하세요.',
    'Настроить…|Configure…|Налаштувати…|Konfigurieren…|Configurar…|Configurer…|Konfiguruj…|Configurar…|Yapılandır…|配置…|設定…|설정…',
    'Выбрать источником|Use as source|Обрати джерелом|Als Quelle wählen|Usar como fuente|Utiliser comme source|Użyj jako źródło|Usar como fonte|Kaynak olarak seç|设为音源|ソースに選択|소스로 선택',
    'Действия|Actions|Дії|Aktionen|Acciones|Actions|Akcje|Ações|Eylemler|操作|アクション|작업',
    'Ошибка команды плагина|Plugin command failed|Помилка команди плагіна|Plugin-Befehl fehlgeschlagen|Error en comando del complemento|Échec de la commande de l’extension|Błąd polecenia wtyczki|Falha no comando do plugin|Eklenti komutu başarısız|插件命令失败|プラグインコマンド失敗|플러그인 명령 실패',
    'Режим микшера|Mixer mode|Режим мікшера|Mixer-Modus|Modo del mezclador|Mode du mixeur|Tryb miksera|Modo do mixer|Mikser modu|混音器模式|ミキサーモード|믹서 모드',
    'Режим работы микшера|Audio mixer mode|Режим роботи мікшера|Audio-Mixer-Modus|Modo del mezclador de audio|Mode du mixeur audio|Tryb pracy miksera|Modo do mixer de áudio|Ses mikseri modu|混音器工作模式|ミキサー動作モード|믹서 작동 모드',
    'Выключен (0% нагрузки)|Disabled (0% CPU)|Вимкнено (0% навантаження)|Deaktiviert (0 % Last)|Desactivado (0 % CPU)|Désactivé (0 % CPU)|Wyłączony (0% CPU)|Desativado (0% CPU)|Kapalı (%0 CPU)|已关闭（0% 负载）|オフ（負荷 0%）|꺼짐 (부하 0%)',
    'Только в NatHUD (по кнопке)|NatHUD button only|Лише в NatHUD (по кнопці)|Nur im NatHUD (per Taste)|Solo en NatHUD (botón)|Uniquement dans NatHUD (bouton)|Tylko w NatHUD (przycisk)|Apenas no NatHUD (botão)|Yalnızca NatHUD (düğme)|仅在 NatHUD 内（按钮）|NatHUD 内のみ（ボタン）|NatHUD 내부 전용 (버튼)',
    'В NatHUD + иконка в трее|NatHUD + tray icon|У NatHUD + іконка в треї|NatHUD + Tray-Symbol|NatHUD + icono en bandeja|NatHUD + icône dans la barre|NatHUD + ikona w zasobniku|NatHUD + ícone na bandeja|NatHUD + tepsi simgesi|NatHUD + 托盘图标|NatHUD + トレイアイコン|NatHUD + 트레이 아이콘',
    'В NatHUD + иконка в трее (клик / колесо / мут)|NatHUD + tray icon (click / wheel / mute)|У NatHUD + іконка в треї (клік / колесо / мут)|NatHUD + Tray-Symbol (Klick / Rad / Stumm)|NatHUD + icono en bandeja (clic / rueda / silenciar)|NatHUD + icône barre (clic / molette / muet)|NatHUD + ikona w zasobniku (klik / kółko / mute)|NatHUD + ícone na bandeja (clique / roda / mudo)|NatHUD + tepsi simgesi (tık / teker / sessiz)|NatHUD + 托盘图标（点击 / 滚轮 / 静音）|NatHUD + トレイアイコン（クリック / ホイール / ミュート）|NatHUD + 트레이 아이콘 (클릭 / 휠 / 음소거)',
    'Замена стандартного HUD Windows (Win10/11)|Replace Windows volume HUD (Win10/11)|Заміна стандартного HUD Windows (Win10/11)|Standard-Windows-HUD ersetzen (Win10/11)|Reemplazar HUD de volumen de Windows (Win10/11)|Remplacer le HUD volume Windows (Win10/11)|Zastąp standardowy HUD Windows (Win10/11)|Substituir HUD de volume do Windows (Win10/11)|Varsayılan Windows HUD değiştirme (Win10/11)|替换 Windows 默认音量 HUD (Win10/11)|Windows 標準音量 HUD 置き換え (Win10/11)|Windows 기본 볼륨 HUD 대체 (Win10/11)',
    'В режиме трея: ЛКМ — микшер, ПКМ — меню, колёсико — громкость, нажатие колеса — мут. Если иконка скрыта в «^», перетащите её на панель задач.|Tray mode: LMB opens mixer, RMB opens menu, scroll wheel changes volume, middle-click toggles mute. If hidden inside “^”, drag it onto the taskbar.|У режимі трею: ЛКМ — мікшер, ПКМ — меню, коліщатко — гучність, натискання колеса — мут. Якщо іконка схована у «^», перетягніть її на панель завдань.|Tray-Modus: LMT öffnet Mixer, RMT Menü, Mausrad Lautstärke, Mittelklick Stumm. Falls unter „^“ versteckt, auf die Taskleiste ziehen.|Modo bandeja: clic izq. mezclador, der. menú, rueda volumen, clic medio silencio. Si está oculto en “^”, arrástralo a la barra.|Mode barre : clic G mixeur, clic D menu, molette volume, clic milieu muet. Si caché dans « ^ », glissez-le sur la barre.|Tryb zasobnika: LPM mikser, PPM menu, kółko głośność, środkowy klik wyciszenie. Jeśli ukryta w „^”, przeciągnij na pasek.|Modo bandeja: botão esq. mixer, dir. menu, roda volume, clique do meio mudo. Se oculto em “^”, arraste para a barra.|Tepsi modu: sol tık mikser, sağ tık menü, teker ses, orta tık sessiz. “^” içinde gizliyse görev çubuğuna sürükleyin.|托盘模式：左键打开混音器，右键菜单，滚轮调音量，中键静音。若隐藏在“^”内，请拖到任务栏。|トレイモード: 左クリックでミキサー、右クリックでメニュー、ホイールで音量、中クリックでミュート。「^」に隠れている場合はタスクバーへドラッグしてください。|트레이 모드: 좌클릭 믹서, 우클릭 메뉴, 휠 볼륨 조절, 휠 클릭 음소거. “^” 안에 숨겨져 있으면 작업 표시줄로 끌어오세요.',
    'Режим Dynamic Pill (капсула сверху)|Dynamic Pill mode (top capsule)|Режим Dynamic Pill (капсула зверху)|Dynamic-Pill-Modus (Kapsel oben)|Modo Dynamic Pill (cápsula superior)|Mode Dynamic Pill (capsule en haut)|Tryb Dynamic Pill (kapsuła u góry)|Modo Dynamic Pill (cápsula no topo)|Dynamic Pill modu (üst kapsül)|灵动胶囊模式（顶部）|ダイナミックピルモード（上部）|다이나믹 필 모드 (상단 캡슐)',
    'Умное скрытие от окон (Smart Dodge)|Smart window dodge|Розумне приховування від вікон (Smart Dodge)|Intelligentes Ausweichen (Smart Dodge)|Ocultación inteligente (Smart Dodge)|Esquive intelligente (Smart Dodge)|Inteligentne unikanie okien (Smart Dodge)|Ocultação inteligente (Smart Dodge)|Akıllı pencere kaçınma (Smart Dodge)|智能避让窗口 (Smart Dodge)|ウィンドウ自動回避 (Smart Dodge)|스마트 창 회피 (Smart Dodge)',
    '🎛 Профили звука|🎛 Audio profiles|🎛 Профілі звуку|🎛 Audioprofile|🎛 Perfiles de audio|🎛 Profils audio|🎛 Profile dźwięku|🎛 Perfis de áudio|🎛 Ses profilleri|🎛 音频配置文件|🎛 オーディオプロファイル|🎛 오디오 프로필',
    '💾 Сохранить профиль звука…|💾 Save audio profile…|💾 Зберегти профіль звуку…|💾 Audioprofil speichern…|💾 Guardar perfil de audio…|💾 Enregistrer le profil audio…|💾 Zapisz profil dźwięku…|💾 Salvar perfil de áudio…|💾 Ses profilini kaydet…|💾 保存音频配置文件…|💾 オーディオプロファイルを保存…|💾 오디오 프로필 저장…',
    '🗑 Удалить профиль|🗑 Delete profile|🗑 Видалити профіль|🗑 Profil löschen|🗑 Eliminar perfil|🗑 Supprimer le profil|🗑 Usuń profil|🗑 Excluir perfil|🗑 Profili sil|🗑 删除配置文件|🗑 プロファイルを削除|🗑 프로필 삭제',
    'Профилей пока нет|No profiles yet|Профілів ще немає|Noch keine Profile|Aún no hay perfiles|Aucun profil pour l’instant|Brak profili|Nenhum perfil ainda|Henüz profil yok|暂无配置文件|プロファイルはまだありません|아직 프로필이 없습니다',
    'Название профиля звука:|Audio profile name:|Назва профілю звуку:|Name des Audioprofils:|Nombre del perfil de audio:|Nom du profil audio :|Nazwa profilu dźwięku:|Nome do perfil de áudio:|Ses profili adı:|音频配置文件名称：|オーディオプロファイル名：|오디오 프로필 이름:',
    'Профиль звука сохранён|Audio profile saved|Профіль звуку збережено|Audioprofil gespeichert|Perfil de audio guardado|Profil audio enregistré|Profil dźwięku zapisany|Perfil de áudio salvo|Ses profili kaydedildi|音频配置文件已保存|オーディオプロファイルを保存しました|오디오 프로필이 저장되었습니다',
    'Профиль звука применён|Audio profile applied|Профіль звуку застосовано|Audioprofil angewendet|Perfil de audio aplicado|Profil audio appliqué|Profil dźwięku zastosowany|Perfil de áudio aplicado|Ses profili uygulandı|音频配置文件已应用|オーディオプロファイルを適用しました|오디오 프로필이 적용되었습니다',
    'Доступно обновление|Update available|Доступне оновлення|Update verfügbar|Actualización disponible|Mise à jour disponible|Dostępna aktualizacja|Atualização disponível|Güncelleme mevcut|发现新版本|アップデートがあります|업데이트 가능',
    'Обновить сейчас (1 клик)|Update now (1 click)|Оновити зараз (1 клік)|Jetzt aktualisieren (1 Klick)|Actualizar ahora (1 clic)|Mettre à jour (1 clic)|Zaktualizuj teraz (1 klik)|Atualizar agora (1 clique)|Şimdi güncelle (1 tık)|立即更新（一键）|今すぐ更新（1クリック）|지금 업데이트 (1클릭)',
    'Открыть на GitHub|Open on GitHub|Відкрити на GitHub|Auf GitHub öffnen|Abrir en GitHub|Ouvrir sur GitHub|Otwórz na GitHubie|Abrir no GitHub|GitHub’da aç|在 GitHub 打开|GitHub で開く|GitHub에서 열기',
    'Загрузка и проверка SHA-256…|Downloading and verifying SHA-256…|Завантаження та перевірка SHA-256…|Herunterladen und SHA-256 prüfen…|Descargando y verificando SHA-256…|Téléchargement et vérification SHA-256…|Pobieranie i sprawdzanie SHA-256…|Baixando e verificando SHA-256…|İndiriliyor ve SHA-256 doğrulanıyor…|正在下载并校验 SHA-256…|ダウンロードと SHA-256 検証中…|다운로드 및 SHA-256 검증 중…',
    'Ошибка проверки SHA-256|SHA-256 verification failed|Помилка перевірки SHA-256|SHA-256-Prüfung fehlgeschlagen|Error de verificación SHA-256|Échec de la vérification SHA-256|Błąd weryfikacji SHA-256|Falha na verificação SHA-256|SHA-256 doğrulaması başarısız|SHA-256 校验失败|SHA-256 の検証に失敗しました|SHA-256 검증 실패',
    '🌙 Таймер сна|🌙 Sleep timer|🌙 Таймер сну|🌙 Schlaf-Timer|🌙 Temporizador|🌙 Minuteur de veille|🌙 Wyłącznik czasowy|🌙 Temporizador|🌙 Uyku zamanlayıcısı|🌙 睡眠定时器|🌙 スリープタイマー|🌙 취침 타이머',
    '15 мин|15 min|15 хв|15 Min.|15 min|15 min|15 min|15 min|15 dk|15 分钟|15 分|15분',
    '30 мин|30 min|30 хв|30 Min.|30 min|30 min|30 min|30 min|30 dk|30 分钟|30 分|30분',
    '45 мин|45 min|45 хв|45 Min.|45 min|45 min|45 min|45 min|45 dk|45 分钟|45 分|45분',
    '60 мин|60 min|60 хв|60 Min.|60 min|60 min|60 min|60 min|60 dk|60 分钟|60 分|60분',
    '⏹ Отменить таймер|⏹ Cancel timer|⏹ Скасувати таймер|⏹ Timer abbrechen|⏹ Cancelar temporizador|⏹ Annuler le minuteur|⏹ Anuluj wyłącznik|⏹ Cancelar temporizador|⏹ Zamanlayıcıyı iptal et|⏹ 取消定时器|⏹ タイマーを解除|⏹ 타이머 취소',
    'Таймер сна включён|Sleep timer started|Таймер сну увімкнено|Schlaf-Timer gestartet|Temporizador iniciado|Minuteur démarré|Wyłącznik włączony|Temporizador iniciado|Zamanlayıcı başlatıldı|睡眠定时器已开启|スリープタイマーを開始しました|취침 타이머가 시작되었습니다',
    'Таймер сна отменён|Sleep timer cancelled|Таймер сну скасовано|Schlaf-Timer abgebrochen|Temporizador cancelado|Minuteur annulé|Wyłącznik anulowany|Temporizador cancelado|Zamanlayıcı iptal edildi|睡眠定时器已取消|スリープタイマーを解除しました|취침 타이머가 취소되었습니다',
    'Таймер сна завершён|Sleep timer finished — paused|Таймер сну завершено|Schlaf-Timer abgelaufen|Temporizador finalizado|Minuteur terminé|Wyłącznik zakończony|Temporizador concluído|Zamanlayıcı tamamlandı|睡眠定时器已结束|スリープタイマーが完了しました|취침 타이머가 종료되었습니다',
    'Приглушать музыку при голосе (Discord / Zoom)|Auto-duck music on voice (Discord / Zoom)|Приглушувати музику при голосі (Discord / Zoom)|Musik bei Sprache absenken (Discord / Zoom)|Atenuar música con voz (Discord / Zoom)|Baisser la musique en appel (Discord / Zoom)|Ścisz muzykę przy głosie (Discord / Zoom)|Atenuar música em voz (Discord / Zoom)|Konuşmada müziği kıs (Discord / Zoom)|语音时自动压低音乐 (Discord / Zoom)|通話時に音楽を自動減衰 (Discord / Zoom)|음성 감지 시 음악 자동 줄임 (Discord / Zoom)',
    'Сила приглушения (%)|Ducking reduction (%)|Сила приглушення (%)|Absenkung (%)|Reducción (%)|Réduction (%)|Tłumienie (%)|Redução (%)|Kısma oranı (%)|压低幅度 (%)|減衰率 (%)|줄임 비율 (%)',
    '📋 Скопировать код темы|📋 Copy theme code|📋 Скопіювати код теми|📋 Theme-Code kopieren|📋 Copiar código de tema|📋 Copier le code du thème|📋 Kopiuj kod motywu|📋 Copiar código do tema|📋 Tema kodunu kopyala|📋 复制主题代码|📋 テーマコードをコピー|📋 테마 코드 복사',
    '📥 Вставить код темы…|📥 Paste theme code…|📥 Вставити код теми…|📥 Theme-Code einfügen…|📥 Pegar código de tema…|📥 Coller le code du thème…|📥 Wklej kod motywu…|📥 Colar código do tema…|📥 Tema kodu yapıştır…|📥 粘贴主题代码…|📥 テーマコードを貼り付け…|📥 테마 코드 붙여넣기…',
    'Код темы скопирован в буфер|Theme code copied to clipboard|Код теми скопійовано в буфер|Theme-Code kopiert|Código de tema copiado|Code du thème copié|Kod motywu skopiowany|Código do tema copiado|Tema kodu kopyalandı|主题代码已复制|テーマコードをコピーしました|테마 코드가 복사되었습니다',
    'Вставьте код NATHUD1:...:|Paste NATHUD1:... code:|Вставте код NATHUD1:...:|NATHUD1:...-Code einfügen:|Pega el código NATHUD1:...:|Collez le code NATHUD1:... :|Wklej kod NATHUD1:...:|Cole o código NATHUD1:...:|NATHUD1:... kodunu yapıştırın:|粘贴 NATHUD1:... 代码：|NATHUD1:... コードを入力：|NATHUD1:... 코드 입력:',
    'Тема импортирована и применена|Theme imported and applied|Тему імпортовано й застосовано|Theme importiert und angewendet|Tema importado y aplicado|Thème importé et appliqué|Motyw zaimportowany|Tema importado e aplicado|Tema içe aktarıldı|主题已导入并应用|テーマを適用しました|테마가 적용되었습니다',
    'Неверный код темы|Invalid theme code|Невірний код теми|Ungültiger Theme-Code|Código de tema inválido|Code de thème invalide|Nieprawidłowy kod motywu|Código de tema inválido|Geçersiz tema kodu|主题代码无效|無効なテーマコード|잘못된 테마 코드',
    'Вид и окно|View & window|Вигляд і вікно|Ansicht & Fenster|Vista y ventana|Affichage et fenêtre|Widok i okno|Exibição e janela|Görünüm ve pencere|视图与窗口|表示とウィンドウ|보기 및 창',
    'Инструменты|Tools|Інструменти|Werkzeuge|Herramientas|Outils|Narzędzia|Ferramentas|Araçlar|工具|ツール|도구',
    'Избранное и повтор|Favorites & repeat|Вибране та повтор|Favoriten & Wiederholen|Favoritos y repetición|Favoris et répétition|Ulubione i powtarzanie|Favoritos e repetição|Favoriler ve tekrar|收藏与循环|お気に入りとリピート|즐겨찾기 및 반복',
    'Зафиксировать позицию и размер|Lock position & size|Зафіксувати позицію та розмір|Position & Größe sperren|Bloquear posición y tamaño|Verrouiller position et taille|Zablokuj pozycję i rozmiar|Bloquear posição e tamanho|Konum ve boyutu kilitle|锁定位置与大小|位置とサイズを固定|위치 및 크기 고정',
    'Конструктор макета|Layout builder|Конструктор макета|Layout-Builder|Constructor de diseño|Créateur de disposition|Kreator układu|Construtor de layout|Düzen oluşturucu|布局编辑器|レイアウトビルダー|레이아웃 빌더',
    'Браузер и сетевые устройства|Browser & network devices|Браузер і мережеві пристрої|Browser & Netzwerkgeräte|Navegador y dispositivos de red|Navigateur et appareils réseau|Przeglądarka i urządzenia sieciowe|Navegador e dispositivos de rede|Tarayıcı ve ağ cihazları|浏览器与网络设备|ブラウザーとネットワーク機器|브라우저 및 네트워크 장치',
    'Диагностика и мастер настройки|Diagnostics & setup wizard|Діагностика та майстер налаштування|Diagnose & Einrichtungsassistent|Diagnóstico y asistente|Diagnostics et assistant|Diagnostyka i kreator|Diagnóstico e assistente|Tanılama ve kurulum sihirbazı|诊断与设置向导|診断とセットアップウィザード|진단 및 설정 마법사',
    'Поддержка и о программе|Support & about|Підтримка та про програму|Support & Info|Soporte y acerca de|Support et à propos|Wsparcie i o programie|Suporte e sobre|Destek ve hakkında|支持与关于|サポートとアプリ情報|지원 및 정보',
    'Настроить меню ПКМ…|Customize context menu…|Налаштувати меню ПКМ…|Kontextmenü anpassen…|Personalizar menú contextual…|Personnaliser le menu contextuel…|Dostosuj menu kontekstowe…|Personalizar menu de contexto…|Sağ tık menüsünü özelleştir…|自定义右键菜单…|右クリックメニューをカスタマイズ…|우클릭 메뉴 사용자 지정…',
    'Меню ПКМ|Context menu|Меню ПКМ|Kontextmenü|Menú contextual|Menu contextuel|Menu kontekstowe|Menu de contexto|Sağ tık menüsü|右键菜单|右クリックメニュー|우클릭 메뉴',
    'Конструктор меню ПКМ|Context Menu Builder|Конструктор меню ПКМ|Kontextmenü-Editor|Editor de menú contextual|Éditeur de menu contextuel|Kreator menu kontekstowego|Construtor de menu de contexto|Sağ tık menü düzenleyici|右键菜单编辑器|右クリックメニューエディター|우클릭 메뉴 빌더',
    'Пресет меню:|Menu preset:|Пресет меню:|Menü-Voreinstellung:|Preajuste de menú:|Préréglage du menu :|Preset menu:|Predefinição do menu:|Menü ön ayarı:|菜单预设：|メニュープリセット:|메뉴 프리셋:',
    'Компактное (по умолч.)|Compact (default)|Компактне (за замовч.)|Kompakt (Standard)|Compacto (predeterminado)|Compact (par défaut)|Kompaktowe (domyślne)|Compacto (padrão)|Kompakt (varsayılan)|精简（默认）|コンパクト（既定）|간편 (기본값)',
    'Минимализм|Minimal|Мінімалізм|Minimal|Minimalista|Minimal|Minimalistyczne|Minimalista|Minimal|极简|ミニマル|미니멀',
    'Классическое (развёрнутое)|Classic (expanded)|Класичне (розгорнуте)|Klassisch (erweitert)|Clásico (expandido)|Classique (développé)|Klasyczne (rozwinięte)|Clássico (expandido)|Klasik (genişletilmiş)|经典（展开）|クラシック（展開）|클래식 (확장)',
    'Свой набор|Custom|Свій набір|Benutzerdefiniert|Personalizado|Personnalisé|Własny zestaw|Personalizado|Özel|自定义|カスタム|사용자 지정',
    'Показывать активные замки и таймер сна в корне|Show active locks & sleep timer in root|Показувати активні замки та таймер сну в корені|Aktive Sperren & Schlaf-Timer oben zeigen|Mostrar bloqueos y temporizador activos en la raíz|Afficher verrous et minuteur actifs à la racine|Pokaż aktywne blokady i timer na głównym poziomie|Mostrar bloqueios e timer ativos na raiz|Etkin kilitleri ve uyku zamanlayıcısını kökte göster|在顶层显示已启用的锁定和睡眠定时器|有効なロックとスリープタイマーを直下に表示|활성 잠금 및 취침 타이머를 루트에 표시',
    'В корне|In root|У корені|Im Hauptmenü|En la raíz|À la racine|Na głównym|Na raiz|Kökte|顶层|直下|루트',
    'В подменю|In submenu|У підменю|Im Untermenü|En submenú|Dans un sous-menu|W podmenu|No submenu|Alt menüde|子菜单|サブメニュー|하위 메뉴',
    'Скрыт|Hidden|Приховано|Ausgeblendet|Oculto|Masqué|Ukryty|Oculto|Gizli|隐藏|非表示|숨김',
    'Обязательно|Required|Обов’язково|Erforderlich|Obligatorio|Obligatoire|Wymagane|Obrigatório|Zorunlu|必选|必須|필수',
    'Сбросить по умолчанию|Reset to defaults|Скинути за замовчуванням|Auf Standard zurücksetzen|Restablecer valores|Réinitialiser par défaut|Przywróć domyślne|Restaurar padrão|Varsayılana sıfırla|恢复默认|既定に戻す|기본값으로 초기화',
    'Меню ПКМ сохранено|Context menu saved|Меню ПКМ збережено|Kontextmenü gespeichert|Menú contextual guardado|Menu contextuel enregistré|Menu kontekstowe zapisane|Menu de contexto salvo|Sağ tık menüsü kaydedildi|右键菜单已保存|右クリックメニューを保存しました|우클릭 메뉴가 저장되었습니다',
    'Масштаб текста|Text scale|Масштаб тексту|Textgröße|Escala de texto|Échelle du texte|Skala tekstu|Escala do texto|Metin ölçeği|文字缩放|文字サイズ|텍스트 크기',
    'Закрепить поверх (не скрывать)|Pin on top (keep open)|Закріпити зверху (не ховати)|Oben anheften (offen halten)|Fijar encima (no ocultar)|Épingler au-dessus (garder ouvert)|Przypnij na wierzchu (nie ukrywaj)|Fixar no topo (manter aberto)|Üstte sabitle (gizleme)|置顶固定（不自动隐藏）|最前面に固定（閉じない）|항상 위에 고정 (숨기지 않음)',
    'Уменьшить текст (Ctrl+−)|Smaller text (Ctrl+−)|Зменшити текст (Ctrl+−)|Text verkleinern (Strg+−)|Reducir texto (Ctrl+−)|Réduire le texte (Ctrl+−)|Zmniejsz tekst (Ctrl+−)|Diminuir texto (Ctrl+−)|Metni küçült (Ctrl+−)|缩小文字 (Ctrl+−)|文字を縮小 (Ctrl+−)|텍스트 축소 (Ctrl+−)',
    'Увеличить текст (Ctrl++)|Larger text (Ctrl++)|Збільшити текст (Ctrl++)|Text vergrößern (Strg++)|Aumentar texto (Ctrl++)|Agrandir le texte (Ctrl++)|Powiększ tekst (Ctrl++)|Aumentar texto (Ctrl++)|Metni büyüt (Ctrl++)|放大文字 (Ctrl++)|文字を拡大 (Ctrl++)|텍스트 확대 (Ctrl++)',
    'Меню шпаргалки|Cheatsheet menu|Меню шпаргалки|Spickzettel-Menü|Menú de la guía|Menu de l’aide-mémoire|Menu ściągawki|Menu do guia|Kısayol rehberi menüsü|快捷键面板菜单|ショートカット一覧メニュー|단축키 안내 메뉴',
    'Привязать к HUD (сбросить позицию)|Snap to HUD (reset position)|Прив’язати до HUD (скинути позицію)|An HUD ausrichten (Position zurücksetzen)|Alinear al HUD (restablecer posición)|Ancrer au HUD (réinitialiser position)|Przypnij do HUD (resetuj pozycję)|Alinhar ao HUD (redefinir posição)|HUD’a hizala (konumu sıfırla)|贴合到 HUD（重置位置）|HUD にスナップ（位置をリセット）|HUD에 맞춤 (위치 초기화)',
    'Сбросить размер и вид шпаргалки|Reset cheatsheet size & view|Скинути розмір і вигляд шпаргалки|Größe & Ansicht zurücksetzen|Restablecer tamaño y vista de la guía|Réinitialiser la taille et l’affichage|Resetuj rozmiar i widok ściągawki|Redefinir tamanho e visual do guia|Rehber boyut ve görünümünü sıfırla|重置快捷键面板大小和外观|サイズと表示をリセット|안내 창 크기 및 보기 초기화',
    'Сбросить окно шпаргалки|Reset cheatsheet window|Скинути вікно шпаргалки|Spickzettel-Fenster zurücksetzen|Restablecer ventana de la guía|Réinitialiser la fenêtre d’aide|Resetuj okno ściągawki|Redefinir janela do guia|Kısayol penceresini sıfırla|重置快捷键窗口|ショートカットウィンドウをリセット|단축키 창 초기화',
    'Прозрачность шпаргалки (%)|Cheatsheet opacity (%)|Прозорість шпаргалки (%)|Transparenz des Spickzettels (%)|Opacidad de la guía (%)|Opacité de l’aide-mémoire (%)|Przezroczystość ściągawki (%)|Opacidade do guia (%)|Kısayol penceresi opaklığı (%)|快捷键面板不透明度 (%)|ショートカット一覧の不透明度 (%)|단축키 창 투명도 (%)',
    'Масштаб шпаргалки (%)|Cheatsheet scale (%)|Масштаб шпаргалки (%)|Skalierung des Spickzettels (%)|Escala de la guía (%)|Échelle de l’aide-mémoire (%)|Skala ściągawki (%)|Escala do guia (%)|Kısayol penceresi ölçeği (%)|快捷键面板缩放 (%)|ショートカット一覧の倍率 (%)|단축키 창 배율 (%)',
    'Окно шпаргалки сброшено|Cheatsheet window reset|Вікно шпаргалки скинуто|Spickzettel-Fenster zurückgesetzt|Ventana de la guía restablecida|Fenêtre d’aide réinitialisée|Okno ściągawki zresetowane|Janela do guia redefinida|Kısayol penceresi sıfırlandı|快捷键窗口已重置|ショートカットウィンドウをリセットしました|단축키 창이 초기화되었습니다',
    'Набор: по умолчанию (стандартные сочетания)|Preset: default (standard shortcuts)|Набір: за замовчуванням (стандартні сполучення)|Profil: Standard (Standardtastenkürzel)|Perfil: predeterminado (atajos estándar)|Préréglage : par défaut (raccourcis standard)|Zestaw: domyślny (standardowe skróty)|Predefinição: padrão (atalhos padrão)|Ön ayar: varsayılan (standart kısayollar)|预设：默认（标准快捷键）|プリセット：既定（標準ショートカット）|프리셋: 기본값 (표준 단축키)',
    'Набор: свои сочетания (отличаются от стандартных)|Preset: custom (differs from defaults)|Набір: власні сполучення (відрізняються від стандартних)|Profil: benutzerdefiniert (weicht vom Standard ab)|Perfil: personalizado (difiere de los predeterminados)|Préréglage : personnalisé (diffère des défauts)|Zestaw: własny (różni się od domyślnych)|Predefinição: personalizada (difere do padrão)|Ön ayar: özel (varsayılanlardan farklı)|预设：自定义（与默认不同）|プリセット：カスタム（既定と異なります）|프리셋: 사용자 지정 (기본값과 다름)',
    'При включении сразу активируются стандартные сочетания (Ctrl+Shift+Space / стрелки / M / X). Системные медиа-клавиши клавиатуры работают независимо от этой опции.|Enabling activates the default shortcuts immediately (Ctrl+Shift+Space / arrows / M / X). Hardware media keys work independently of this toggle.|При увімкненні одразу активуються стандартні сполучення (Ctrl+Shift+Space / стрілки / M / X). Системні медіаклавіші клавіатури працюють незалежно від цієї опції.|Beim Aktivieren gelten sofort die Standardkürzel (Ctrl+Shift+Space / Pfeile / M / X). System-Medientasten funktionieren unabhängig davon.|Al activar se habilitan de inmediato los atajos estándar (Ctrl+Shift+Space / flechas / M / X). Las teclas multimedia del sistema funcionan de forma independiente.|L’activation applique aussitôt les raccourcis par défaut (Ctrl+Shift+Space / flèches / M / X). Les touches multimédia système fonctionnent indépendamment.|Po włączeniu od razu działają standardowe skróty (Ctrl+Shift+Space / strzałki / M / X). Klawisze multimedialne systemu działają niezależnie od tej opcji.|Ao ativar, os atalhos padrão (Ctrl+Shift+Space / setas / M / X) são ativados na hora. As teclas de mídia do sistema funcionam de forma independente.|Etkinleştirildiğinde varsayılan kısayollar hemen devreye girer (Ctrl+Shift+Space / oklar / M / X). Sistem medya tuşları bundan bağımsız çalışır.|启用后将立即生效默认快捷键（Ctrl+Shift+Space / 方向键 / M / X）。系统媒体键不受此开关影响。|有効化すると既定のショートカット（Ctrl+Shift+Space / 矢印 / M / X）がすぐ有効になります。システムのメディアキーはこの設定に関係なく動作します。|켜면 기본 단축키(Ctrl+Shift+Space / 방향키 / M / X)가 즉시 활성화됩니다. 시스템 미디어 키는 이 설정과 무관하게 작동합니다.',
    'Вернуть стандартные (1 клик)|Restore defaults (1 click)|Повернути стандартні (1 клік)|Standard wiederherstellen (1 Klick)|Restaurar estándar (1 clic)|Rétablir les défauts (1 clic)|Przywróć domyślne (1 klik)|Restaurar padrão (1 clique)|Varsayılanları geri yükle (1 tık)|恢复默认（一键）|既定に戻す（1クリック）|기본값 복원 (1클릭)',
    'Стандартные сочетания восстановлены и применены.|Default shortcuts restored and applied.|Стандартні сполучення відновлено й застосовано.|Standardtastenkürzel wiederhergestellt und angewendet.|Atajos estándar restaurados y aplicados.|Raccourcis par défaut rétablis et appliqués.|Standardowe skróty przywrócone i zastosowane.|Atalhos padrão restaurados e aplicados.|Varsayılan kısayollar geri yüklendi ve uygulandı.|默认快捷键已恢复并应用。|既定のショートカットを復元して適用しました。|기본 단축키를 복원하고 적용했습니다.',
    'Есть несохранённые изменения — нажмите «Применить».|Unsaved changes — click Apply.|Є незбережені зміни — натисніть «Застосувати».|Ungespeicherte Änderungen — auf „Anwenden“ klicken.|Cambios sin guardar — pulsa Aplicar.|Modifications non enregistrées — cliquez sur Appliquer.|Niezapisane zmiany — kliknij Zastosuj.|Alterações não salvas — clique em Aplicar.|Kaydedilmemiş değişiklikler var — Uygula’ya tıklayın.|有未保存的更改——请点击“应用”。|未保存の変更があります。「適用」を押してください。|저장되지 않은 변경 사항이 있습니다. 적용을 누르세요.',
    'Способ раскрытия дока|Dock reveal trigger|Спосіб розкриття доку|Dock-Einblendung|Activación del dock|Déclenchement du dock|Sposób wysuwania doku|Gatilho de exibição do dock|Yuva açma yöntemi|停靠展开方式|ドック表示方法|도크 펼침 방식',
    'При наведении мыши|On mouse hover|При наведенні миші|Bei Mausbewegung|Al pasar el ratón|Au survol de la souris|Po najechaniu myszą|Ao passar o mouse|Fare üzerine gelince|鼠标悬停时|マウスホバー時|마우스 올릴 때',
    'По клику на язычок|On pull-tab click|За кліком на язичок|Per Klick auf Lasche|Al pulsar la pestaña|Au clic sur l’onglet|Po kliknięciu uchwytu|Ao clicar na aba|Sekmeye tıklayınca|点击拉手时|タブをクリック|탭 클릭 시',
    'Оба (наведение + закрепление)|Both (hover + pin)|Обидва (наведення + закріплення)|Beides (Hover + Anpinnen)|Ambos (hover + fijar)|Les deux (survol + épingler)|Oba (najechanie + przypięcie)|Ambos (hover + fixar)|Her ikisi (üzerine gel + sabitle)|两者兼有（悬停 + 固定）|両方（ホバー＋固定）|모두 (호버 + 고정)',
    'Показывать при смене трека|Peek on track change|Показувати при зміні треку|Bei Titelwechsel zeigen|Mostrar al cambiar pista|Afficher au changement de piste|Pokaż przy zmianie utworu|Mostrar ao trocar faixa|Parça değişince göster|切歌时临时弹出|曲変更時に表示|트랙 변경 시 미리보기',
    'Автоскрытие при паузе / простое|Auto-hide when idle / paused|Автоприховування при паузі / простої|Bei Pause / Leerlauf ausblenden|Ocultar al pausar / inactividad|Masquer en pause / inactivité|Autoukrywanie w pauzie / bezczynności|Ocultar ao pausar / ocioso|Duraklatınca / boşta gizle|暂停或空闲时自动隐藏|一時停止・待機時に自動非表示|일시정지 / 유휴 시 자동 숨김',
    '15 сек|15 s|15 с|15 Sek.|15 s|15 s|15 s|15 s|15 sn|15 秒|15 秒|15초',
    '30 сек|30 s|30 с|30 Sek.|30 s|30 s|30 s|30 s|30 sn|30 秒|30 秒|30초',
    '60 сек|60 s|60 с|60 Sek.|60 s|60 s|60 s|60 s|60 sn|60 秒|60 秒|60초',
    '2 мин|2 min|2 хв|2 Min.|2 min|2 min|2 min|2 min|2 dk|2 分钟|2 分|2분',
    '5 мин|5 min|5 хв|5 Min.|5 min|5 min|5 min|5 min|5 dk|5 分钟|5 分|5분',
    'Монитор панели задач|Taskbar monitor|Монітор панелі завдань|Taskleisten-Monitor|Monitor de barra de tareas|Moniteur de la barre des tâches|Monitor paska zadań|Monitor da barra de tarefas|Görev çubuğu monitörü|任务栏显示器|タスクバーのモニター|작업 표시줄 모니터',
    'Авто-тема по Windows (светлая / тёмная)|Follow Windows theme (light / dark)|Авто-тема за Windows (світла / темна)|Windows-Design folgen (hell / dunkel)|Seguir tema de Windows (claro / oscuro)|Suivre le thème Windows (clair / sombre)|Dopasuj do motywu Windows (jasny / ciemny)|Seguir tema do Windows (claro / escuro)|Windows temasını izle (açık / koyu)|跟随 Windows 主题（浅色/深色）|Windows テーマに連動（ライト/ダーク）|Windows 테마 자동 연동 (라이트/다크)',
    'Тёмная тема (авто)|Dark theme (auto)|Темна тема (авто)|Dunkles Design (Auto)|Tema oscuro (auto)|Thème sombre (auto)|Ciemny motyw (auto)|Tema escuro (auto)|Koyu tema (otomatik)|深色主题（自动）|ダークテーマ（自動）|다크 테마 (자동)',
    'Светлая тема (авто)|Light theme (auto)|Світла тема (авто)|Helles Design (Auto)|Tema claro (auto)|Thème clair (auto)|Jasny motyw (auto)|Tema claro (auto)|Açık tema (otomatik)|浅色主题（自动）|ライトテーマ（自動）|라이트 테마 (자동)',
    'Плавные анимации интерфейса|Smooth UI animations|Плавні анімації інтерфейсу|Flüssige Animationen|Animaciones fluidas|Animations fluides|Płynne animacje interfejsu|Animações suaves|Akıcı arayüz animasyonları|平滑界面动画|滑らかなアニメーション|부드러운 UI 애니메이션',
    'Системное размытие Acrylic (Win11)|System Acrylic blur (Win11)|Системне розмиття Acrylic (Win11)|System-Acrylic-Unschärfe (Win11)|Desenfoque Acrylic del sistema (Win11)|Flou Acrylic système (Win11)|Rozmycie Acrylic systemu (Win11)|Desfoque Acrylic do sistema (Win11)|Sistem Acrylic bulanıklığı (Win11)|系统 Acrylic 磨砂模糊 (Win11)|システム Acrylic ぼかし (Win11)|시스템 Acrylic 블러 (Win11)',
    'Бегущая строка длинного названия|Scroll long track titles (marquee)|Біжучий рядок довгої назви|Laufschrift für lange Titel|Desplazar títulos largos (marquee)|Défiler les titres longs|Przewijaj długie tytuły|Rolar títulos longos|Uzun başlıkları kaydır|长标题滚动显示（跑马灯）|長いタイトルをスクロール表示|긴 제목 자동 스크롤',
    'Клик по обложке|Cover art click|Клік по обкладинці|Klick auf Albumcover|Clic en la portada|Clic sur la pochette|Kliknięcie okładki|Clique na capa|Kapağa tıklama|点击封面|カバークリック時|앨범 표지 클릭',
    'Открыть плеер|Focus player window|Відкрити плеєр|Player-Fenster öffnen|Abrir reproductor|Afficher le lecteur|Otwórz odtwarzacz|Abrir reprodutor|Oynatıcıyı öne getir|切换到播放器窗口|プレーヤーを表示|플레이어 창 열기',
    'Крупное превью|Large cover preview|Велике прев’ю|Große Cover-Vorschau|Vista previa grande|Aperçu agrandi|Duży podgląd|Prévia ampliada|Büyük önizleme|大图预览|拡大プレビュー|큰 미리보기',
    'Скрыть / показать обложку|Hide / show cover art|Приховати / показати обкладинку|Cover aus- / einblenden|Ocultar / mostrar portada|Masquer / afficher pochette|Ukryj / pokaż okładkę|Ocultar / mostrar capa|Kapağı gizle / göster|隐藏/显示封面|カバー表示切替|표지 숨기기 / 표시',
    'Обложка альбома (клик: открыть плеер)|Album art (click: open player)|Обкладинка альбому (клік: відкрити плеєр)|Albumcover (Klick: Player öffnen)|Portada del álbum (clic: abrir reproductor)|Pochette (clic : ouvrir le lecteur)|Okładka (kliknij: otwórz odtwarzacz)|Capa (clique: abrir reprodutor)|Albüm kapağı (tıkla: oynatıcıyı aç)|专辑封面（点击打开播放器）|アルバムアート（クリックで表示）|앨범 표지 (클릭: 플레이어 열기)',
    'Игнорируемые приложения SMTC|Ignored SMTC apps|Ігноровані програми SMTC|Ignorierte SMTC-Apps|Apps SMTC ignoradas|Applications SMTC ignorées|Ignorowane aplikacje SMTC|Apps SMTC ignorados|Yok sayılan SMTC uygulamaları|忽略的 SMTC 应用|無視する SMTC アプリ|무시할 SMTC 앱',
    'Очистить чёрный список SMTC|Clear SMTC ignore list|Очистити чорний список SMTC|SMTC-Sperrliste leeren|Limpiar lista SMTC ignorada|Vider la liste SMTC ignorée|Wyczyść listę ignorowanych SMTC|Limpar lista SMTC ignorada|SMTC yok sayma listesini temizle|清空 SMTC 忽略列表|SMTC 無視リストをクリア|SMTC 무시 목록 비우기',
    'Игнорировать|Ignore|Ігнорувати|Ignorieren|Ignorar|Ignorer|Ignoruj|Ignorar|Yok say|忽略|無視|무시',
    'Игнорируется|Ignored|Ігнорується|Ignoriert|Ignorado|Ignoré|Ignorowany|Ignorado|Yok sayılıyor|已忽略|無視中|무시됨',
    'Восстановить игнорируемые|Restore ignored apps|Відновити ігноровані|Ignorierte wiederherstellen|Restaurar ignoradas|Restaurer les ignorées|Przywróć ignorowane|Restaurar ignorados|Yok sayılanları geri al|恢复已忽略应用|無視アプリを復元|무시된 앱 복원',
    'Восстановлен|Restored|Відновлено|Wiederhergestellt|Restaurado|Restauré|Przywrócono|Restaurado|Geri yüklendi|已恢复|復元しました|복원됨',
    'Очистить список|Clear list|Очистити список|Liste leeren|Limpiar lista|Vider la liste|Wyczyść listę|Limpar lista|Listeyi temizle|清空列表|リストをクリア|목록 비우기',
    'Список очищен|List cleared|Список очищено|Liste geleert|Lista vaciada|Liste vidée|Lista wyczyszczona|Lista limpa|Liste temizlendi|列表已清空|リストをクリアしました|목록이 비워졌습니다',
    'OSD при внешней громкости (Bluetooth / ЦАП)|OSD on external volume (Bluetooth / DAC)|OSD при зовнішній гучності (Bluetooth / ЦАП)|OSD bei externer Lautstärke (Bluetooth / DAC)|OSD con volumen externo (Bluetooth / DAC)|OSD au volume externe (Bluetooth / DAC)|OSD dla głośności zewn. (Bluetooth / DAC)|OSD no volume externo (Bluetooth / DAC)|Harici ses değişiminde OSD (Bluetooth / DAC)|外部音量变化时显示 OSD（蓝牙/DAC）|外部音量変更時の OSD（Bluetooth/DAC）|외부 볼륨 변경 시 OSD (블루투스/DAC)',
    'Микрофон|Microphone|Мікрофон|Mikrofon|Micrófono|Microphone|Mikrofon|Microfone|Mikrofon|麦克风|マイク|마이크',
    'Отключить / включить микрофон|Mute / unmute microphone|Вимкнути / увімкнути мікрофон|Mikrofon stummschalten|Silenciar / activar micrófono|Couper / activer le micro|Wycisz / włącz mikrofon|Silenciar / ativar microfone|Mikrofonu sessize al / aç|静音/取消静音麦克风|マイクのミュート切替|마이크 음소거 전환',
    '🎙 Микрофон выключен|🎙 Microphone muted|🎙 Мікрофон вимкнено|🎙 Mikrofon stumm|🎙 Micrófono silenciado|🎙 Micro coupé|🎙 Mikrofon wyciszony|🎙 Microfone mudo|🎙 Mikrofon sessize alındı|🎙 麦克风已静音|🎙 マイクをミュートしました|🎙 마이크 음소거됨',
    '🎙 Микрофон включён|🎙 Microphone unmuted|🎙 Мікрофон увімкнено|🎙 Mikrofon aktiv|🎙 Micrófono activado|🎙 Micro activé|🎙 Mikrofon włączony|🎙 Microfone ativado|🎙 Mikrofon açıldı|🎙 麦克风已开启|🎙 マイクを有効にしました|🎙 마이크 켜짐',
    'Микрофон не найден|Microphone not found|Мікрофон не знайдено|Mikrofon nicht gefunden|Micrófono no encontrado|Micro introuvable|Nie znaleziono mikrofonu|Microfone não encontrado|Mikrofon bulunamadı|未找到麦克风|マイクが見つかりません|마이크를 찾을 수 없음',
    'Дизлайк|Dislike|Дизлайк|Gefällt mir nicht|No me gusta|Je n’aime pas|Nie lubię|Não curti|Beğenme|踩|低評価|싫어요',
    'Дизлайк (1★)|Dislike (1★)|Дизлайк (1★)|Bewertung 1★ / Ablehnen|No me gusta (1★)|Je n’aime pas (1★)|Nie lubię (1★)|Não gostei (1★)|Beğenme (1★)|点踩（1★）|低評価（1★）|싫어요 (1★)',
    '👎 Дизлайк (1★)|👎 Dislike (1★)|👎 Дизлайк (1★)|👎 1★ / Ablehnen|👎 No me gusta (1★)|👎 Je n’aime pas (1★)|👎 Nie lubię (1★)|👎 Não gostei (1★)|👎 Beğenme (1★)|👎 点踩（1★）|👎 低評価（1★）|👎 싫어요 (1★)',
    '👎 Снять дизлайк (1★)|👎 Remove dislike (1★)|👎 Зняти дизлайк (1★)|👎 1★ entfernen|👎 Quitar no me gusta (1★)|👎 Retirer je n’aime pas (1★)|👎 Usuń nie lubię (1★)|👎 Remover não gostei (1★)|👎 Beğenmemeyi kaldır (1★)|👎 取消点踩（1★）|👎 低評価を解除（1★）|👎 싫어요 취소 (1★)',
    'Оценка 1★ / Дизлайк|1★ rating / Dislike|Оцінка 1★ / Дизлайк|1★-Bewertung / Ablehnen|Calificación 1★ / No me gusta|Note 1★ / Je n’aime pas|Ocena 1★ / Nie lubię|Avaliação 1★ / Não gostei|1★ puan / Beğenme|1★ 评分 / 点踩|1★ 評価 / 低評価|1★ 평점 / 싫어요',
    'Оценка 1★ в Navidrome|1★ rating in Navidrome|Оцінка 1★ у Navidrome|1★-Bewertung in Navidrome|Calificación 1★ en Navidrome|Note 1★ dans Navidrome|Ocena 1★ w Navidrome|Avaliação 1★ no Navidrome|Navidrome’da 1★ ver|在 Navidrome 中评 1★|Navidrome で 1★ 評価|Navidrome에서 1★ 평점',
    '👎 Дизлайк / Оценка 1★|👎 Dislike / 1★ rating|👎 Дизлайк / Оцінка 1★|👎 Ablehnen / 1★-Bewertung|👎 No me gusta / 1★|👎 Je n’aime pas / 1★|👎 Nie lubię / 1★|👎 Não gostei / 1★|👎 Beğenme / 1★|👎 点踩 / 1★ 评分|👎 低評価 / 1★ 評価|👎 싫어요 / 1★ 평점',
    'Оценка 1★ в Feishin/Navidrome или дизлайк в YouTube / YTM / Deezer|1★ rating in Feishin/Navidrome or dislike in YouTube / YTM / Deezer|Оцінка 1★ у Feishin/Navidrome або дизлайк у YouTube / YTM / Deezer|1★-Bewertung in Feishin/Navidrome oder Ablehnen in YouTube / YTM / Deezer|Calificación 1★ en Feishin/Navidrome o no me gusta en YouTube / YTM / Deezer|Note 1★ dans Feishin/Navidrome ou je n’aime pas sur YouTube / YTM / Deezer|Ocena 1★ w Feishin/Navidrome lub nie lubię w YouTube / YTM / Deezer|Avaliação 1★ no Feishin/Navidrome ou não gostei no YouTube / YTM / Deezer|Feishin/Navidrome’da 1★ veya YouTube / YTM / Deezer’da beğenme|在 Feishin/Navidrome 评 1★ 或在 YouTube/YTM/Deezer 点踩|Feishin/Navidrome の 1★ 評価または YouTube/YTM/Deezer の低評価|Feishin/Navidrome 1★ 또는 YouTube/YTM/Deezer 싫어요',
    'Авто-скип на след. трек при дизлайке|Auto-skip to next track on dislike|Авто-перехід на наст. трек при дизлайку|Bei Ablehnung automatisch weiterschalten|Saltar automáticamente al dar no me gusta|Passer au titre suivant si je n’aime pas|Automatycznie pomiń po kliknięciu nie lubię|Pular faixa automaticamente ao dar não gostei|Beğenmemede sonraki parçaya geç|点踩后自动切到下一首|低評価時に次の曲へ自動スキップ|싫어요 시 다음 트랙으로 자동 건너뛰기',
    'Дизлайк / Оценка 1★|Dislike / 1★ rating|Дизлайк / Оцінка 1★|Ablehnen / 1★-Bewertung|No me gusta / 1★|Je n’aime pas / 1★|Nie lubię / 1★|Não gostei / 1★|Beğenme / 1★|点踩 / 1★ 评分|低評価 / 1★ 評価|싫어요 / 1★ 평점',
    '👎 Оценка 1★ (дизлайк)|👎 Rated 1★ (disliked)|👎 Оцінка 1★ (дизлайк)|👎 Mit 1★ bewertet|👎 Calificado 1★|👎 Noté 1★|👎 Ocena 1★|👎 Avaliado 1★|👎 1★ verildi|👎 已评 1★（点踩）|👎 1★（低評価）|👎 1★ 평가됨 (싫어요)',
    '👎 Дизлайк снят|👎 Dislike removed|👎 Дизлайк знято|👎 Ablehnung entfernt|👎 No me gusta quitado|👎 Je n’aime pas retiré|👎 Usunięto nie lubię|👎 Não gostei removido|👎 Beğenmeme kaldırıldı|👎 已取消点踩|👎 低評価を解除しました|👎 싫어요 취소됨',
    '👎 Запрос уже выполняется|👎 Request already in progress|👎 Запит уже виконується|👎 Anfrage läuft bereits|👎 Solicitud en curso|👎 Requête déjà en cours|👎 Żądanie jest w toku|👎 Solicitação em andamento|👎 İstek zaten sürüyor|👎 请求正在进行中|👎 リクエスト処理中|👎 요청이 이미 진행 중입니다',
    '👎 Настройте Navidrome или выберите трек|👎 Configure Navidrome or select a track|👎 Налаштуйте Navidrome або виберіть трек|👎 Navidrome einrichten oder Titel wählen|👎 Configura Navidrome o elige una pista|👎 Configurez Navidrome ou choisissez un titre|👎 Skonfiguruj Navidrome lub wybierz utwór|👎 Configure o Navidrome ou selecione uma faixa|👎 Navidrome’u yapılandırın veya parça seçin|👎 请先配置 Navidrome 或选择曲目|👎 Navidrome を設定するか曲を選択してください|👎 Navidrome을 설정하거나 트랙을 선택하세요',
    '👎 Трек не связан с настроенным Navidrome|👎 Track not linked to configured Navidrome|👎 Трек не пов’язаний із налаштованим Navidrome|👎 Titel nicht mit Navidrome verknüpft|👎 Pista no vinculada a Navidrome|👎 Titre non lié à Navidrome|👎 Utwór nie jest powiązany z Navidrome|👎 Faixa não vinculada ao Navidrome|👎 Parça yapılandırılan Navidrome’a bağlı değil|👎 当前曲目未关联到已配置的 Navidrome|👎 この曲は設定済みの Navidrome に紐付いていません|👎 설정된 Navidrome과 연결되지 않은 트랙입니다',
    '👎 Синхронизация оценки 1★...|👎 Syncing 1★ rating...|👎 Синхронізація оцінки 1★...|👎 Synchronisiere 1★-Bewertung...|👎 Sincronizando 1★...|👎 Synchronisation 1★...|👎 Synchronizacja oceny 1★...|👎 Sincronizando 1★...|👎 1★ puan eşitleniyor...|👎 正在同步 1★ 评分…|👎 1★ 評価を同期中…|👎 1★ 평점 동기화 중…',
    '👎 Не удалось подтвердить оценку 1★|👎 Could not confirm 1★ rating|👎 Не вдалося підтвердити оцінку 1★|👎 1★-Bewertung nicht bestätigt|👎 No se pudo confirmar 1★|👎 Impossible de confirmer 1★|👎 Nie udało się potwierdzić oceny 1★|👎 Não foi possível confirmar 1★|👎 1★ puan doğrulanamadı|👎 无法确认 1★ 评分|👎 1★ 評価を確認できませんでした|👎 1★ 평점을 확인할 수 없습니다',
):
    values = row.split('|')
    if len(values) != len(LANGUAGE_CODES):
        raise ValueError('invalid UI translation row')
    CORE[values[0]] = dict(zip(LANGUAGE_CODES,values))
