# Privacy Policy - NatHUD Browser Bridge

- **Last Updated:** December 22, 2026
- **Canonical URL:** https://github.com/NatOdUa/NatHUD/blob/main/cws_package/PRIVACY_POLICY.md
- **Contact:** info@nat.od.ua

## Overview
**NatHUD Browser Bridge** links playback state and controls (Play/Pause, Seek, Volume, Mute, Speed, Repeat, Next/Previous, Like) between a paired HTTPS media tab and the local **NatHUD** Windows desktop application on `127.0.0.1`.

## Data Collection
- **Zero data collection:** We do not collect, log, sell, or share browsing history, cookies, personal identifiers, or analytics.
- **Zero external servers:** No remote APIs, crash reporters, or third-party SDKs exist in the extension. All HTTP traffic goes exclusively to `http://127.0.0.1/*` with a session-scoped bearer token.

## Permissions Used
- `storage`: Stores Auto/Pin mode preference and ephemeral local session state.
- `scripting` + `activeTab`: Reads player state and executes user-initiated playback commands strictly on the paired top-level HTTPS tab.
- `nativeMessaging` (optional): Requests a one-time loopback token from local `ua.od.nat.nathud` without manual code copy-paste.
- `host_permissions` (`127.0.0.1`, `www.youtube.com`, `music.youtube.com`) + `optional_host_permissions` (Spotify, Deezer, SoundCloud, Apple Music, Twitch, Tidal): Grants automatic tab switching only on sites explicitly permitted by the user.
