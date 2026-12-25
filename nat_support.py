"""Local, read-only NAT support resources. No network or profile access."""
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit
import hashlib
import json
import re
import sys

NETWORKS = ('tron','bsc','ton','btc','xmr','eth','sol','base','arb','pol','ltc','doge','zec')
LANGUAGES = ('ru','en','uk','de','es','fr','pl','pt','tr','zh','ja','ko')
LABEL_KEYS = ('title','introduction','payment_services','cryptocurrency','network_warning','copy_hint','open_link','other_support','unavailable','open_failed')

@dataclass(frozen=True)
class Destination:
    id: str
    title: str
    assets: str
    value: str
    qr: Path | None
    link: bool = False


def resource_root():
    # Never search the working directory or user config for payment data.
    return Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parent)) / 'nat_support_assets'


def _checked_text(value):
    if not isinstance(value, str) or not value or value != value.strip() or any(ord(c) < 32 for c in value):
        raise ValueError('invalid support text')
    return value


def _url(value, host, path):
    value = _checked_text(value)
    p = urlsplit(value)
    if p.scheme != 'https' or p.netloc != host or not re.fullmatch(path, p.path) or p.query or p.fragment:
        raise ValueError('invalid support link')
    return value


def load_destinations(root=None):
    root = Path(root) if root is not None else resource_root()
    # Manifest is an integrity check for accidental partial updates, not a signature.
    manifest = json.loads((root/'integrity.json').read_text(encoding='utf-8'))
    expected = {'support_destinations.json', 'translations.json'} | {f'qr/{i}.png' for i in (*NETWORKS,'binance_pay')}
    if set(manifest) != expected:
        raise ValueError('incomplete support assets')
    for name, digest in manifest.items():
        if hashlib.sha256((root/name).read_bytes()).hexdigest() != digest:
            raise ValueError('support asset hash mismatch')
    data = json.loads((root/'support_destinations.json').read_text(encoding='utf-8'))
    if set(data) != {'binance_pay','networks'}:
        raise ValueError('invalid support schema')
    binance = _url(data['binance_pay'], 'app.binance.com', r'/uni-qr/[A-Za-z0-9]+')
    rows = [Destination('binance_pay','Binance Pay','',binance,root/'qr/binance_pay.png',True)]
    if not isinstance(data['networks'], list) or tuple(x['id'] for x in data['networks']) != NETWORKS:
        raise ValueError('invalid network list')
    for x in data['networks']:
        addr = _checked_text(x['address'])
        if not re.fullmatch(r'[A-Za-z0-9_-]{20,200}', addr):
            raise ValueError('invalid address format')
        rows.append(Destination(x['id'],_checked_text(x['network']),_checked_text(x['assets']),addr,root/f"qr/{x['id']}.png"))
    return tuple(rows)


def load_labels(root=None):
    root = Path(root) if root is not None else resource_root()
    labels = json.loads((root/'translations.json').read_text(encoding='utf-8'))
    if set(labels) != set(LANGUAGES) or any(set(v) != set(LABEL_KEYS) for v in labels.values()):
        raise ValueError('invalid translations')
    return labels


# Menu labels are intentionally independent of resource I/O; payment data is not.
MENU_LABELS = dict(zip(LANGUAGES, ('Поддержка','Support','Підтримка','Unterstützung','Apoyo','Soutien','Wsparcie','Apoio','Destek','支持','サポート','지원')))
