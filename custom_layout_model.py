"""Pure Python model for NatHUD's 2-step custom block HUD layout constructor.

Zero Qt or OS imports so layout math, snapping, clamping, resize scaling, and
JSON import/export validation remain deterministically testable.
"""
from __future__ import annotations

import copy
import math
import uuid
from dataclasses import dataclass

SCHEMA_VERSION = 1
MAX_BLOCKS = 40
CANVAS_MIN_W, CANVAS_MAX_W = 80, 2400
CANVAS_MIN_H, CANVAS_MAX_H = 28, 1200
VALID_GRID_STEPS = (0, 4, 8)
VALID_UNSUPPORTED_POLICIES = ('dim', 'hide')
VALID_ALIGNS = ('left', 'center', 'right')
ELASTIC_KINDS = frozenset(('title', 'artist', 'title_artist', 'seek'))


@dataclass(frozen=True)
class BlockSpec:
    kind: str
    category: str
    default_w: int
    default_h: int
    min_w: int
    min_h: int
    label_ru: str
    default_font: int = 0


# Single catalog of placeable HUD blocks.
BLOCK_CATALOG: dict[str, BlockSpec] = {
    'cover':        BlockSpec('cover',        'info',     40, 40, 18, 18, 'Обложка'),
    'title':        BlockSpec('title',        'info',    160, 20, 40, 14, 'Название', 10),
    'artist':       BlockSpec('artist',       'info',    140, 18, 36, 12, 'Исполнитель', 8),
    'title_artist': BlockSpec('title_artist', 'info',    220, 20, 50, 14, 'Название — Исполнитель', 9),
    'time_cur':     BlockSpec('time_cur',     'info',     42, 16, 28, 12, 'Текущее время', 8),
    'time_total':   BlockSpec('time_total',   'info',     42, 16, 28, 12, 'Длительность', 8),
    'time_pair':    BlockSpec('time_pair',    'info',     78, 16, 48, 12, 'Время (01:23 / 03:45)', 8),
    'prev':         BlockSpec('prev',         'control',  26, 24, 16, 16, 'Назад', 10),
    'play':         BlockSpec('play',         'control',  34, 26, 18, 18, 'Плей / Пауза', 11),
    'next':         BlockSpec('next',         'control',  26, 24, 16, 16, 'Вперёд', 10),
    'seek':         BlockSpec('seek',         'control', 140, 14, 40, 10, 'Полоса перемотки'),
    'mute':         BlockSpec('mute',         'audio',    24, 22, 16, 16, 'Звук (Mute)', 10),
    'vol_slider':   BlockSpec('vol_slider',   'audio',    80, 14, 36, 10, 'Ползунок громкости'),
    'vol_pct':      BlockSpec('vol_pct',      'audio',    36, 16, 24, 12, 'Громкость %', 8),
    'like':         BlockSpec('like',         'extra',    24, 22, 16, 16, 'Лайк', 10),
    'dislike':      BlockSpec('dislike',      'extra',    24, 22, 16, 16, 'Дизлайк (1★)', 10),
    'repeat':       BlockSpec('repeat',       'extra',    24, 22, 16, 16, 'Повтор', 10),
    'ab_loop':      BlockSpec('ab_loop',      'extra',    32, 22, 24, 16, 'Повтор A–B', 8),
    'speed':        BlockSpec('speed',        'extra',    38, 22, 26, 16, 'Скорость', 8),
    'lyrics':       BlockSpec('lyrics',       'extra',    24, 22, 16, 16, 'Текст песни', 10),
    'source_badge': BlockSpec('source_badge', 'utility',  84, 20, 40, 16, 'Источник', 8),
    'cast':         BlockSpec('cast',         'utility',  24, 20, 16, 16, 'Сеть / Устройства', 9),
    'pin':          BlockSpec('pin',          'utility',  22, 20, 16, 16, 'Поверх окон', 9),
    'close':        BlockSpec('close',        'utility',  22, 20, 16, 16, 'Закрыть', 9),
}


def _make_block(kind: str, x: int, y: int, w: int | None = None, h: int | None = None,
                *, block_id: str | None = None, font_px: int | None = None,
                align: str = 'left', canvas_w: int = 400, canvas_h: int = 80, pad: int = 2) -> dict:
    spec = BLOCK_CATALOG[kind]
    bw = spec.default_w if w is None else int(w)
    bh = spec.default_h if h is None else int(h)
    cx, cy, cw, ch = clamp_rect(x, y, bw, bh, canvas_w, canvas_h, spec.min_w, spec.min_h, pad=pad)
    return {
        'id': block_id or f'{kind}_{uuid.uuid4().hex[:6]}',
        'type': kind,
        'x': cx,
        'y': cy,
        'w': cw,
        'h': ch,
        'font_px': int(spec.default_font if font_px is None else font_px),
        'align': align if align in VALID_ALIGNS else 'left',
        'elastic': kind in ELASTIC_KINDS,
    }


def _int_clamped(val, lo: int, hi: int, fallback: int) -> int:
    if isinstance(val, bool) or not isinstance(val, (int, float)) or not math.isfinite(val):
        return fallback
    return max(lo, min(hi, int(round(val))))


def clamp_rect(x: int, y: int, w: int, h: int, canvas_w: int, canvas_h: int,
               min_w: int = 16, min_h: int = 12, pad: int = 4) -> tuple[int, int, int, int]:
    """Keep a block strictly within the canvas bounds with safe minimums."""
    cw = max(CANVAS_MIN_W, int(canvas_w))
    ch = max(CANVAS_MIN_H, int(canvas_h))
    p = max(0, min(int(pad), min(cw, ch) // 6))
    avail_w = max(1, cw - 2 * p)
    avail_h = max(1, ch - 2 * p)
    eff_min_w = min(max(1, int(min_w)), avail_w)
    eff_min_h = min(max(1, int(min_h)), avail_h)
    rw = max(eff_min_w, min(avail_w, int(round(w))))
    rh = max(eff_min_h, min(avail_h, int(round(h))))
    rx = max(p, min(cw - p - rw, int(round(x))))
    ry = max(p, min(ch - p - rh, int(round(y))))
    return rx, ry, rw, rh


def snap_rect(rect: tuple[int, int, int, int], siblings: list[dict],
              canvas_w: int, canvas_h: int, grid: int = 4, guide_tol: int = 5,
              min_w: int = 16, min_h: int = 12, pad: int = 4
              ) -> tuple[tuple[int, int, int, int], list[tuple[str, int]]]:
    """Snap a block rect to grid and sibling edges/centers, returning smart guides."""
    x, y, w, h = rect
    guides: list[tuple[str, int]] = []
    if grid in (4, 8):
        x = round(x / grid) * grid
        y = round(y / grid) * grid
    tol = max(0, int(guide_tol))
    if tol > 0:
        # Compare raw/grid position against sibling edges and centers (prefer exact left/top edge ties).
        v_targets = [pad, canvas_w // 2, canvas_w - pad]
        h_targets = [pad, canvas_h // 2, canvas_h - pad]
        for sb in siblings:
            sx, sy, sw, sh = int(sb['x']), int(sb['y']), int(sb['w']), int(sb['h'])
            v_targets.extend((sx, sx + sw // 2, sx + sw))
            h_targets.extend((sy, sy + sh // 2, sy + sh))

        best_vx = None
        for anchor_val, offset in ((x, 0), (x + w // 2, -w // 2), (x + w, -w)):
            for tgt in v_targets:
                diff = abs(anchor_val - tgt)
                if diff <= tol and (best_vx is None or diff < best_vx[0]):
                    best_vx = (diff, tgt + offset, tgt)
        if best_vx is not None:
            x = best_vx[1]
            guides.append(('v', best_vx[2]))

        best_hy = None
        for anchor_val, offset in ((y, 0), (y + h // 2, -h // 2), (y + h, -h)):
            for tgt in h_targets:
                diff = abs(anchor_val - tgt)
                if diff <= tol and (best_hy is None or diff < best_hy[0]):
                    best_hy = (diff, tgt + offset, tgt)
        if best_hy is not None:
            y = best_hy[1]
            guides.append(('h', best_hy[2]))

    clamped = clamp_rect(x, y, w, h, canvas_w, canvas_h, min_w=min_w, min_h=min_h, pad=pad)
    return clamped, guides


def find_overlaps(blocks: list[dict]) -> set[str]:
    """Return block IDs whose rectangles strictly intersect another block."""
    overlaps: set[str] = set()
    n = len(blocks)
    for i in range(n):
        a = blocks[i]
        ax1, ay1 = int(a['x']), int(a['y'])
        ax2, ay2 = ax1 + int(a['w']), ay1 + int(a['h'])
        for j in range(i + 1, n):
            b = blocks[j]
            bx1, by1 = int(b['x']), int(b['y'])
            bx2, by2 = bx1 + int(b['w']), by1 + int(b['h'])
            if ax1 < bx2 and ax2 > bx1 and ay1 < by2 and ay2 > by1:
                overlaps.add(str(a['id']))
                overlaps.add(str(b['id']))
    return overlaps


def resize_canvas_blocks(layout: dict, new_w: int, new_h: int, mode: str = 'clamp') -> dict:
    """Update canvas size while either clamping blocks or proportionally scaling them."""
    res = copy.deepcopy(layout)
    old_w = max(CANVAS_MIN_W, int(res.get('canvas_w', new_w)))
    old_h = max(CANVAS_MIN_H, int(res.get('canvas_h', new_h)))
    nw = _int_clamped(new_w, CANVAS_MIN_W, CANVAS_MAX_W, old_w)
    nh = _int_clamped(new_h, CANVAS_MIN_H, CANVAS_MAX_H, old_h)
    sx = nw / old_w if mode == 'scale' else 1.0
    sy = nh / old_h if mode == 'scale' else 1.0
    updated = []
    for blk in res.get('blocks', []):
        spec = BLOCK_CATALOG.get(blk.get('type', ''))
        if spec is None:
            continue
        bx = blk['x'] * sx
        by = blk['y'] * sy
        bw = blk['w'] * sx
        bh = blk['h'] * sy
        cx, cy, cw, ch = clamp_rect(bx, by, bw, bh, nw, nh, spec.min_w, spec.min_h, pad=2)
        updated.append({**blk, 'x': cx, 'y': cy, 'w': cw, 'h': ch})
    res['canvas_w'] = nw
    res['canvas_h'] = nh
    res['blocks'] = updated
    return res


def default_layout_for_size(w: int, h: int, template: str = 'auto') -> dict:
    """Generate a clean, non-overlapping starter layout matching the target size."""
    cw = _int_clamped(w, CANVAS_MIN_W, CANVAS_MAX_W, 380)
    ch = _int_clamped(h, CANVAS_MIN_H, CANVAS_MAX_H, 92)
    tpl = template
    if tpl == 'auto':
        if ch <= 58:
            tpl = 'strip'
        elif ch >= 160 and cw <= max(280, int(ch * 1.15)):
            tpl = 'card'
        else:
            tpl = 'wide'

    blocks: list[dict] = []
    if tpl == 'empty':
        blocks = []
    elif tpl == 'strip':
        cy = max(2, (ch - 24) // 2)
        cov_s = max(20, min(ch - 8, 36))
        x = 6
        if cw >= 220:
            blocks.append(_make_block('cover', x, (ch - cov_s) // 2, cov_s, cov_s, canvas_w=cw, canvas_h=ch))
            x += cov_s + 6
        right_x = cw - 6
        for kind, bw in (('close', 20), ('pin', 20)):
            if right_x - bw > x + 60:
                right_x -= bw
                blocks.append(_make_block(kind, right_x, (ch - 20) // 2, bw, 20, canvas_w=cw, canvas_h=ch))
                right_x -= 4
        if cw >= 360:
            blocks.append(_make_block('vol_slider', right_x - 68, (ch - 14) // 2, 68, 14, canvas_w=cw, canvas_h=ch))
            right_x -= 72
            blocks.append(_make_block('mute', right_x - 22, (ch - 22) // 2, 22, 22, canvas_w=cw, canvas_h=ch))
            right_x -= 28
        if cw >= 460:
            for kind in ('lyrics', 'repeat', 'like'):
                blocks.append(_make_block(kind, right_x - 22, (ch - 22) // 2, 22, 22, canvas_w=cw, canvas_h=ch))
                right_x -= 26
        for kind, bw in (('prev', 24), ('play', 28), ('next', 24)):
            blocks.append(_make_block(kind, x, cy, bw, 24, canvas_w=cw, canvas_h=ch))
            x += bw + 3
        rem = right_x - x - 6
        if rem >= 70:
            if ch >= 40:
                blocks.append(_make_block('title_artist', x + 4, 4, rem, 16, canvas_w=cw, canvas_h=ch))
                blocks.append(_make_block('seek', x + 4, ch - 18, rem, 12, canvas_w=cw, canvas_h=ch))
            else:
                blocks.append(_make_block('title_artist', x + 4, (ch - 18) // 2, rem, 18, canvas_w=cw, canvas_h=ch))
    elif tpl == 'card':
        pad = 10
        inner_w = max(60, cw - 2 * pad)
        blocks.append(_make_block('source_badge', pad, 6, min(110, inner_w - 52), 20, canvas_w=cw, canvas_h=ch))
        blocks.append(_make_block('pin', cw - pad - 46, 6, 20, 20, canvas_w=cw, canvas_h=ch))
        blocks.append(_make_block('close', cw - pad - 22, 6, 20, 20, canvas_w=cw, canvas_h=ch))
        cov_s = max(48, min(inner_w, ch - 140))
        blocks.append(_make_block('cover', (cw - cov_s) // 2, 32, cov_s, cov_s, canvas_w=cw, canvas_h=ch))
        y = 38 + cov_s
        blocks.append(_make_block('title', pad, y, inner_w, 20, align='center', canvas_w=cw, canvas_h=ch))
        y += 22
        blocks.append(_make_block('artist', pad, y, inner_w, 16, align='center', canvas_w=cw, canvas_h=ch))
        y += 20
        blocks.append(_make_block('seek', pad, min(ch - 56, y), inner_w, 14, canvas_w=cw, canvas_h=ch))
        ctrl_y = ch - 36
        cx = cw // 2
        blocks.append(_make_block('prev', cx - 48, ctrl_y, 26, 26, canvas_w=cw, canvas_h=ch))
        blocks.append(_make_block('play', cx - 17, ctrl_y - 2, 34, 30, canvas_w=cw, canvas_h=ch))
        blocks.append(_make_block('next', cx + 22, ctrl_y, 26, 26, canvas_w=cw, canvas_h=ch))
    else:  # 'wide'
        cov_s = max(40, min(ch - 16, 68))
        blocks.append(_make_block('cover', 8, (ch - cov_s) // 2, cov_s, cov_s, canvas_w=cw, canvas_h=ch))
        left = cov_s + 16
        right_w = max(80, cw - left - 8)
        blocks.append(_make_block('pin', cw - 52, 6, 20, 20, canvas_w=cw, canvas_h=ch))
        blocks.append(_make_block('close', cw - 28, 6, 20, 20, canvas_w=cw, canvas_h=ch))
        blocks.append(_make_block('title', left, 6, max(60, right_w - 56), 20, canvas_w=cw, canvas_h=ch))
        blocks.append(_make_block('artist', left, 27, max(60, right_w - 92), 16, canvas_w=cw, canvas_h=ch))
        if right_w >= 170:
            blocks.append(_make_block('source_badge', cw - 92, 26, 84, 18, canvas_w=cw, canvas_h=ch))
        seek_y = max(46, ch - 46)
        blocks.append(_make_block('time_cur', left, seek_y, 38, 14, canvas_w=cw, canvas_h=ch))
        blocks.append(_make_block('time_total', cw - 46, seek_y, 38, 14, align='right', canvas_w=cw, canvas_h=ch))
        seek_w = max(40, cw - left - 96)
        blocks.append(_make_block('seek', left + 42, seek_y, seek_w, 14, canvas_w=cw, canvas_h=ch))
        ctrl_y = ch - 28
        cx = left
        for kind, bw in (('prev', 26), ('play', 32), ('next', 26)):
            blocks.append(_make_block(kind, cx, ctrl_y, bw, 22, canvas_w=cw, canvas_h=ch))
            cx += bw + 4
        for kind in ('like', 'repeat', 'lyrics'):
            if cx + 26 < cw - 110:
                blocks.append(_make_block(kind, cx, ctrl_y, 24, 22, canvas_w=cw, canvas_h=ch))
                cx += 28
        if cw - cx >= 110:
            blocks.append(_make_block('mute', cw - 110, ctrl_y, 22, 22, canvas_w=cw, canvas_h=ch))
            blocks.append(_make_block('vol_slider', cw - 84, ctrl_y + 4, 76, 14, canvas_w=cw, canvas_h=ch))

    return {
        'version': SCHEMA_VERSION,
        'canvas_w': cw,
        'canvas_h': ch,
        'grid_step': 4,
        'unsupported_policy': 'dim',
        'blocks': blocks,
    }


def validate_layout(raw) -> dict | None:
    """Validate and normalize an untrusted custom layout dict (config or JSON import)."""
    if not isinstance(raw, dict):
        return None
    ver = raw.get('version', SCHEMA_VERSION)
    if type(ver) is not int or ver != SCHEMA_VERSION:
        return None
    cw = _int_clamped(raw.get('canvas_w'), CANVAS_MIN_W, CANVAS_MAX_W, 0)
    ch = _int_clamped(raw.get('canvas_h'), CANVAS_MIN_H, CANVAS_MAX_H, 0)
    if cw == 0 or ch == 0:
        return None
    grid_step = raw.get('grid_step', 4)
    if grid_step not in VALID_GRID_STEPS:
        grid_step = 4
    policy = raw.get('unsupported_policy', 'dim')
    if policy not in VALID_UNSUPPORTED_POLICIES:
        policy = 'dim'
    raw_blocks = raw.get('blocks')
    if not isinstance(raw_blocks, list) or len(raw_blocks) > MAX_BLOCKS:
        return None
    blocks: list[dict] = []
    seen_ids: set[str] = set()
    for item in raw_blocks:
        if not isinstance(item, dict):
            return None
        kind = item.get('type')
        if kind not in BLOCK_CATALOG:
            return None
        spec = BLOCK_CATALOG[kind]
        bid = item.get('id')
        if not isinstance(bid, str) or not bid or len(bid) > 64 or bid in seen_ids:
            bid = f'{kind}_{uuid.uuid4().hex[:6]}'
        seen_ids.add(bid)
        cx, cy, bw, bh = clamp_rect(
            item.get('x', 4), item.get('y', 4),
            item.get('w', spec.default_w), item.get('h', spec.default_h),
            cw, ch, spec.min_w, spec.min_h, pad=2,
        )
        font_px = _int_clamped(item.get('font_px', spec.default_font), 0, 36, spec.default_font)
        align = item.get('align', 'left')
        if align not in VALID_ALIGNS:
            align = 'left'
        blocks.append({
            'id': bid,
            'type': kind,
            'x': cx,
            'y': cy,
            'w': bw,
            'h': bh,
            'font_px': font_px,
            'align': align,
            'elastic': bool(item.get('elastic', False)) and kind in ELASTIC_KINDS,
        })
    res = {
        'version': SCHEMA_VERSION,
        'canvas_w': cw,
        'canvas_h': ch,
        'grid_step': grid_step,
        'unsupported_policy': policy,
        'blocks': blocks,
    }
    ww = _int_clamped(raw.get('window_w'), CANVAS_MIN_W, CANVAS_MAX_W, 0)
    wh = _int_clamped(raw.get('window_h'), CANVAS_MIN_H, CANVAS_MAX_H, 0)
    if ww and wh:
        res['window_w'] = ww
        res['window_h'] = wh
    return res


def resolve_elastic_blocks(layout: dict, canvas_w: int, pad: int = 4) -> list[dict]:
    """Expand elastic blocks horizontally into free space before the right neighbor."""
    blocks = [dict(b) for b in layout.get('blocks', [])]
    cw = max(CANVAS_MIN_W, int(canvas_w))
    for i, b in enumerate(blocks):
        if not b.get('elastic') or b.get('type') not in ELASTIC_KINDS:
            continue
        by1, by2 = int(b['y']), int(b['y']) + int(b['h'])
        bx1 = int(b['x'])
        limit = cw - pad
        for j, other in enumerate(blocks):
            if i == j:
                continue
            oy1, oy2 = int(other['y']), int(other['y']) + int(other['h'])
            ox1 = int(other['x'])
            if oy1 < by2 and oy2 > by1 and ox1 > bx1:
                limit = min(limit, ox1 - 4)
        spec = BLOCK_CATALOG.get(b['type'])
        min_w = spec.min_w if spec else 40
        target_w = max(min_w, limit - bx1)
        if target_w > int(b['w']):
            b['w'] = target_w
    return blocks


def distribute_blocks_horizontally(blocks: list[dict], canvas_w: int, pad: int = 6) -> list[dict]:
    """Sort blocks left-to-right and space them evenly across [pad, canvas_w - pad]."""
    if len(blocks) < 3:
        return [dict(b) for b in blocks]
    cw = max(CANVAS_MIN_W, int(canvas_w))
    ordered = sorted((dict(b) for b in blocks), key=lambda b: (int(b['x']), int(b['y'])))
    total_w = sum(int(b['w']) for b in ordered)
    avail = max(0, cw - 2 * pad - total_w)
    gap = avail / max(1, len(ordered) - 1)
    cursor = float(pad)
    for b in ordered:
        b['x'] = max(pad, min(cw - pad - int(b['w']), int(round(cursor))))
        cursor += int(b['w']) + gap
    return ordered
