"""Dual-target builder for NatHUD Browser Bridge (unpacked + Chrome Web Store ZIP)."""
from __future__ import annotations

import base64
import hashlib
import json
import re
import shutil
import struct
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / 'browser_extension'
DIST_DIR = ROOT / 'dist'
LEGACY_OUT_BASE = DIST_DIR / 'extension'
EXPECTED_UNPACKED_ID = 'hhclkfblgkieegmacnpcekkmoencaaka'
REQUIRED_LOCALES = ('de', 'en', 'es', 'fr', 'ja', 'ko', 'pl', 'pt_BR', 'ru', 'tr', 'uk', 'zh_CN')
REQUIRED_ICONS = {
    'icons/icon-16.png': (16, 16),
    'icons/icon-32.png': (32, 32),
    'icons/icon-48.png': (48, 48),
    'icons/icon-128.png': (128, 128),
}
INLINE_SCRIPT_RE = re.compile(r'<script(?![^>]*\bsrc=)[^>]*>', re.IGNORECASE)
INLINE_HANDLER_RE = re.compile(r'<[a-z][^>]*\bon(?:click|change|input|submit|load|error)\s*=', re.IGNORECASE)


def _derive_id(pub_b64: str) -> str:
    der = base64.b64decode(pub_b64, validate=True)
    digest = hashlib.sha256(der).hexdigest()[:32]
    return digest.translate(str.maketrans('0123456789abcdef', 'abcdefghijklmnop'))


def _iter_runtime_files(src: Path):
    for p in sorted(src.rglob('*')):
        if not p.is_file():
            continue
        if p.name.startswith('test') and p.suffix == '.cjs':
            continue
        if p.suffix in ('.md', '.zip', '.crx', '.pem') or '__pycache__' in p.parts:
            continue
        yield p


def validate_extension(src: Path = SRC) -> dict:
    manifest = json.loads((src / 'manifest.json').read_text(encoding='utf-8'))
    assert manifest.get('manifest_version') == 3
    assert isinstance(manifest.get('key'), str) and manifest['key'], 'missing unpacked key'
    derived_id = _derive_id(manifest['key'])
    assert derived_id == EXPECTED_UNPACKED_ID, f'derived ID {derived_id} != {EXPECTED_UNPACKED_ID}'

    for icon, expected_dim in REQUIRED_ICONS.items():
        p = src / icon
        assert p.is_file(), f'missing icon {icon}'
        data = p.read_bytes()
        assert data.startswith(b'\x89PNG\r\n\x1a\n') and len(data) >= 24, f'invalid PNG {icon}'
        w, h = struct.unpack('>II', data[16:24])
        assert (w, h) == expected_dim, f'icon {icon} dimensions {(w, h)} != {expected_dim}'

    popup_html = (src / 'popup.html').read_text(encoding='utf-8')
    assert not INLINE_SCRIPT_RE.search(popup_html), 'inline <script> found in popup.html'
    assert not INLINE_HANDLER_RE.search(popup_html), 'inline on* handler found in popup.html'

    for js_name in ('worker.js', 'popup.js', 'tick.js'):
        js_txt = (src / js_name).read_text(encoding='utf-8')
        assert '.then(' not in js_txt, f'.then( chain found in {js_name}'

    en = json.loads((src / '_locales' / 'en' / 'messages.json').read_text(encoding='utf-8'))
    for loc in REQUIRED_LOCALES:
        d = json.loads((src / '_locales' / loc / 'messages.json').read_text(encoding='utf-8'))
        missing = sorted(set(en) - set(d))
        extra = sorted(set(d) - set(en))
        assert not missing and not extra, f'locale {loc} mismatch missing={missing} extra={extra}'
        for k, v in d.items():
            assert isinstance(v.get('message'), str) and v['message'].strip(), f'locale {loc} empty {k}'
    return manifest


def _write_targets(unpacked: Path, cws_zip: Path, manifest: dict) -> None:
    if unpacked.exists():
        shutil.rmtree(unpacked)
    unpacked.mkdir(parents=True, exist_ok=True)
    cws_zip.parent.mkdir(parents=True, exist_ok=True)

    cws_manifest = dict(manifest)
    cws_manifest.pop('key', None)

    for p in _iter_runtime_files(SRC):
        rel = p.relative_to(SRC)
        dst = unpacked / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, dst)

    with zipfile.ZipFile(cws_zip, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for p in _iter_runtime_files(SRC):
            rel = p.relative_to(SRC).as_posix()
            if rel == 'manifest.json':
                zf.writestr(rel, json.dumps(cws_manifest, ensure_ascii=False, indent=2) + '\n')
            else:
                zf.write(p, rel)

    with zipfile.ZipFile(cws_zip, 'r') as zf:
        zip_mf = json.loads(zf.read('manifest.json').decode('utf-8'))
        assert 'key' not in zip_mf, 'CWS zip must NOT include manifest key'
        for name in zf.namelist():
            assert not (name.endswith('.cjs') or name.endswith('.md')), f'forbidden file in zip: {name}'


def build(out_base: Path = DIST_DIR) -> tuple[Path, Path]:
    manifest = validate_extension(SRC)
    unpacked = out_base / 'unpacked'
    cws_zip = out_base / 'nathud-browser-bridge-cws.zip'
    _write_targets(unpacked, cws_zip, manifest)

    # Also keep dist/extension/* in sync for existing tooling compatibility when building default target.
    if out_base == DIST_DIR:
        _write_targets(LEGACY_OUT_BASE / 'unpacked', LEGACY_OUT_BASE / 'nathud-browser-bridge-cws.zip', manifest)

    return unpacked, cws_zip


if __name__ == '__main__':
    u, z = build()
    print(f'EXTENSION_BUILD_OK unpacked={u} cws_zip={z} size={z.stat().st_size}')
