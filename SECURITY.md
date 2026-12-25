# Security Policy

## Credential Storage

- **Feishin Remote** credentials are stored locally via **Windows Credential Manager** (`advapi32.dll` `CredWriteW` / `CredReadW` / `CredDeleteW`, target `NatHUD/FeishinRemote/v1`) or passed transiently via environment variables (`NATHUD_FEISHIN_REMOTE_USER`, `NATHUD_FEISHIN_REMOTE_PASSWORD`). Passwords are never written to `config.json`.
- **Browser Bridge** (`127.0.0.1:51839`) binds strictly to localhost loopback and requires an ephemeral per-session pairing token entered manually into the unpacked Chrome/Edge extension popup.
- **Kodi / Remote Bot** secrets use Windows DPAPI (`CryptProtectData` / `CryptUnprotectData`).

## Reporting a Vulnerability

Please report security issues privately via GitHub Security Advisories or email `info@nat.od.ua` instead of opening a public issue.
