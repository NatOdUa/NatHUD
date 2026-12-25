# Chrome Web Store Review Justifications - NatHUD Browser Bridge

## Single Purpose
Synchronizes playback state (title, artist, album, position, duration, volume, mute, repeat, speed, like status, artwork thumbnail) and executes explicit playback commands between one browser media tab and the local NatHUD Windows desktop mini-player (`127.0.0.1`).

## Permissions & Host Access
- **`storage`**: Stores the user's mode preference (`auto` / `pin` and `autoPaused`) in `chrome.storage.local` and ephemeral session pairing data (`tab`, `token`, `epoch`, `port`, `expiresAt`) in `chrome.storage.session`.
- **`scripting`**: Injects the lightweight state-sync helper (`tick.js`) and fixed media control functions (`pageOp` / `genericPageOp`) strictly into the paired or user-selected top-level HTTPS tab after origin verification. No remote code is ever fetched or executed.
- **`activeTab`**: Lets the user pair any arbitrary HTTPS media page on explicit popup click without requesting `<all_urls>`.
- **`nativeMessaging` (optional permission)**: Requested only when the user clicks "Pair this tab" / "Connect automatically" without a manual code, allowing automatic token retrieval from the local NatHUD Windows host (`ua.od.nat.nathud`).
- **`http://127.0.0.1/*` (`host_permissions`)**: Used strictly for local loopback HTTP `/exchange`, `/claim`, and `/disconnect` calls to the user's running NatHUD desktop app. Zero external hosts are ever contacted.
- **`https://www.youtube.com/*`, `https://music.youtube.com/*` (`host_permissions`)**: Enables out-of-the-box Auto-follow on YouTube and YouTube Music without requiring `<all_urls>`.
- **`optional_host_permissions`** (`open.spotify.com`, `www.deezer.com`, `soundcloud.com`, `music.apple.com`, `www.twitch.tv`, `listen.tidal.com`): Requested individually in 1 click only when the user enables automatic tab switching for that service in the popup.

## Privacy Practices Disclosure (CWS Form)
- **Does the extension collect user data?** No
- **Remote Code:** No - all logic is bundled inside the extension package (`v1.0.0`).
- **Homepage URL:** `https://github.com/NatOdUa/NatHUD`
- **Privacy Policy URL:** `https://github.com/NatOdUa/NatHUD/blob/main/cws_package/PRIVACY_POLICY.md`

## CRITICAL POST-PUBLISH STEP (`native_registration.py`)
After submitting and obtaining the permanent Chrome Web Store Extension ID from the Developer Console:
1. Open `native_registration.py` in `NatHUD-Public`.
2. Add `'chrome-extension://<NEW_CWS_EXTENSION_ID>/'` as a second entry inside `allowed_origins` alongside `EXTENSION_ORIGIN` (`chrome-extension://hhclkfblgkieegmacnpcekkmoencaaka/`).
3. That ensures Native Messaging (`ua.od.nat.nathud`) works seamlessly for **both** Chrome Web Store installs and unpacked local installs.
