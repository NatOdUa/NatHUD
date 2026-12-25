# Подключение Foobar2000 (и DeaDBeeF) к NatHUD через Beefweb

У Foobar2000 есть стандартный REST-плагин **`foo_beefweb`** (официальная страница: <https://github.com/hyperblast/beefweb/releases>).

## Настройка
1. Скачай `foo_beefweb.fb2k-component` и установи двойным кликом (или через `Preferences → Components → Install`).
2. По умолчанию плагин слушает `http://127.0.0.1:8880` (проверь в `Preferences → Tools → Beefweb`).
3. В NatHUD выбери **Устройства → Добавить вручную → `Foobar2000 (Beefweb)`**, адрес `127.0.0.1`, порт `8880`.

## Что работает
- Play / Pause / Stop / Next / Prev / Seek / Громкость (точная dB → %) / Mute / Repeat / Теги.
- Работает также и по локальной сети (RFC 1918), если в настройках Beefweb разрешены подключения из LAN.
