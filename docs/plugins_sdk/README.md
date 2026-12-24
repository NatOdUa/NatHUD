# NatHUD User Plugins SDK

User plugins are **disabled by default** (`user_plugins_enabled: false`). When disabled, NatHUD never scans the plugins folder and imports zero plugin code.

## Directory Layout
Place each plugin in its own folder under `%APPDATA%\NatHUD\user_plugins\<plugin_id>\`:

```
user_plugins/
  example_http_player/
    plugin.json
    main.py
```

`plugin_id` must match `^[a-z0-9][a-z0-9_-]{1,47}$` and equal the directory name.

## `plugin.json`
```json
{
  "id": "example_http_player",
  "name": "Example HTTP Player",
  "version": "1.0.0",
  "description": "Minimal HTTP JSON player bridge example",
  "icon": "🧩",
  "provides_source": true,
  "settings": [
    { "key": "url", "label": "Server URL", "type": "url", "default": "http://127.0.0.1:8080" },
    { "key": "token", "label": "Bearer Token", "type": "str", "secret": true }
  ]
}
```
Fields with `"secret": true` are stored in **Windows Credential Manager**, never in `config.json`.

## `main.py` Contract
Export a class `Plugin(api)`:
- `on_load()` *(optional)* — called when enabled.
- `on_unload()` *(optional)* — called when disabled or shutting down.
- `get_state() -> dict` *(called in background thread every ~1s)*:
  - `connected` (bool), `title`, `artist`, `album`, `art_url` (`http(s)` only),
  - `position` (sec), `duration` (sec), `is_playing` (bool),
  - `volume` (`0..150`), `is_muted` (bool), `capabilities` (list of strings).
- `get_actions() -> list[dict]` *(optional)*:
  - `[{"id": "sound_horn", "label": "Airhorn", "group": "Soundboard"}]`.
- `on_command(action: str, value=None) -> bool | tuple[bool, str]`:
  - Standard actions: `play_pause`, `next`, `prev`, `volume`, `mute`, `seek`.
  - Custom actions: `custom:<action_id>`.

All calls run off the Qt GUI thread inside `try/except`.
