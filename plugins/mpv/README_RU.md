# Плагин для автономного MPV и mpv.net

Обычный `mpv.exe` и `mpv.net` на Windows не включают именованный канал (IPC pipe) по умолчанию.

## Установка в 1 шаг
Скопируй `nathud_ipc.lua` в папку скриптов твоего MPV:
- `mpv`: `%APPDATA%\mpv\scripts\nathud_ipc.lua`
- `mpv.net`: `%APPDATA%\mpv.net\scripts\nathud_ipc.lua`

Либо просто допиши строку в `mpv.conf`:
```ini
input-ipc-server=\\.\pipe\mpvsocket
```

После этого в NatHUD выбери **Устройства → Добавить вручную → `MPV / mpv.net (IPC)`** и оставь путь `\\.\pipe\mpvsocket`. Работают: Play/Pause, Next/Prev, перемотка, громкость, Mute, Repeat, скорость и теги трека.
