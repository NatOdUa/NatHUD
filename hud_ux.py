"""Deterministic strip sizing and mouse intent, independent of Qt/Windows."""
from dataclasses import dataclass
from hud_geometry import resize_margin

@dataclass(frozen=True)
class StripBudget:
    margin: int
    gap: int
    top_h: int
    bottom_h: int
    side_w: int
    play_w: int
    font_px: int
    show_source: bool
    show_time: bool
    show_utilities: bool

    def seek_width(self, width):
        # 2 px outer margin; 3 gaps including between control group and seek.
        return width - 2*(resize_margin(width,self.top_h+self.bottom_h+8)+1) - 2*self.margin - 3*self.gap - 2*self.side_w - self.play_w

def strip_budget(width, height):
    w, h = int(width), int(height)
    # Minimal supported strip 64x30; at widths below it use existing Cube mode.
    tiny = w < 100
    margin = 1 if tiny else (2 if w < 180 else 4)
    gap = 1 if tiny else 2
    top = 9 if h <= 32 else (11 if h <= 40 else 15)
    bottom = min(20, max(11, h - top - 9))
    return StripBudget(margin, gap, top, bottom, 12 if tiny else 16,
                       14 if tiny else 20, min(top, 9 if h <= 32 else 11),
                       w >= 150, w >= 200, w >= 150)

def strip_cover_size(width, height, cfg=None):
    """Full-height square cover size on the left of Strip Mode (0 when too small or disabled)."""
    w, h = int(width), int(height)
    c = cfg or {}
    if h < 42 or w < 220 or not c.get('show_cover_art', True) or not c.get('btn_visible_cover', True):
        return 0
    inner_h = h - 2 * (resize_margin(w, h) + 1)
    return min(56, max(28, inner_h - 2))

def strip_time_width(width, height, measured, show_source=True, reserved_w=0, extra_btns=0):
    """Budget numeric text against the first row, leaving at least 8 px for title.
    measured is QFontMetrics.horizontalAdvance in logical pixels, not character count.
    Keep a small conservative reserve for card border and rounding.
    """
    b = strip_budget(width, height)
    extras = int(bool(show_source and b.show_source)) + 2*int(b.show_utilities) + int(extra_btns)
    available = (int(width) - 2*(resize_margin(width,height)+1+b.margin)
                 - int(reserved_w) - extras*b.top_h - (extras+1)*b.gap - 8)
    return max(1, min(available, max(48,int(width)//3,int(measured)+2)))


def wheel_action(delta, ctrl, alt, shift, source_enabled=True, volume_enabled=True):
    if not delta:
        return None
    if ctrl and alt and not shift:
        return 'source' if source_enabled else None
    if ctrl and not alt and not shift:
        return 'opacity'
    if shift and not (ctrl or alt):
        return 'seek'
    if not (ctrl or alt or shift) and volume_enabled:
        return 'volume'
    return None


def next_source(targets, current, direction=1):
    """Cycle a stable sequence of (kind,id) tuples in either direction.
    Unknown/disconnected current selects first/last; never issues media commands.
    """
    targets=list(dict.fromkeys(targets))
    if not targets:return None
    reverse=direction<0
    if current not in targets:return targets[-1 if reverse else 0]
    return targets[(targets.index(current)+(-1 if reverse else 1))%len(targets)]


def strip_extras(width,height,cfg,reserved_w=0):
    """Spend only surplus width; keep a useful seekbar before extra controls."""
    budget=strip_budget(width,height)
    remaining=budget.seek_width(width)-int(reserved_w)-100
    selected=[]
    for name,size in (('vol',64),('star',budget.side_w),('dislike',budget.side_w),('repeat',budget.side_w),('ab',24),('lyrics',budget.side_w),('speed',36),('mixer',budget.side_w),('mute',budget.side_w)):
        cost=size+budget.gap
        if name=='mute':
            allowed=cfg.get('btn_visible_vol',True) and cfg.get('btn_visible_mute',True)
        elif name=='ab':
            allowed=bool(cfg.get('btn_visible_ab',False))
        elif name=='dislike':
            allowed=bool(cfg.get('btn_visible_dislike',False))
        elif name=='mixer':
            allowed=cfg.get('audio_mixer_enabled',False) and cfg.get('btn_visible_mixer',True)
        else:
            allowed=cfg.get('btn_visible_'+name,True)
        if allowed and remaining>=cost:
            selected.append(name);remaining-=cost
    return tuple(selected)

@dataclass(frozen=True)
class CardControls:
    gap: int
    side: int
    play: int
    extras: tuple


def card_controls_budget(available, cfg):
    """Keep the full transport row whenever its actual content fits.

    Prefer smaller, usable controls over arbitrarily hiding lyrics/repeat at
    width breakpoints. All dimensions are in Qt logical px.
    """
    candidates = tuple(n for n in ('repeat','star','dislike','lyrics')
                       if cfg.get('btn_visible_'+n, False if n=='dislike' else True))
    for side,play,gap in ((26,44,8),(24,36,4),(22,32,3),(20,28,2)):
        if (2+len(candidates))*side+play+(2+len(candidates))*gap <= available:
            return CardControls(gap,side,play,candidates)
    side,play,gap=20,28,2
    remaining=available-(2*side+play+2*gap)
    extras=[]
    for name in candidates:
        if remaining>=side+gap:
            extras.append(name);remaining-=side+gap
    return CardControls(gap,side,play,tuple(extras))
