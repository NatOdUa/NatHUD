"""Platform-independent geometry and gesture contracts. All values logical px."""
from dataclasses import dataclass
import math

PRESETS = ((42,40),(54,48),(64,60),(68,54),(70,34),(72,72),(86,86),(100,30),(140,32),(200,36),(260,38),(280,72),(320,40),(260,90),(340,95),(210,350),(240,440))

def resize_margin(w,h):
    return 3 if min(w,h)<75 else 5

def hit_resize_margin(w,h):
    """Pointer hit-test margin (edge, corner) wider than layout margin for easy dragging."""
    return (5,8) if min(w,h)<75 else (8,12)

def layout_mode_name(w,h):
    return ('Плеер','Кубик','Карточка','Полоса')[layout_mode(w,h)]

def nchittest_edge(lx, ly, w, h, *, taskbar_side=None, allow_both_x=False):
    """Return (Win32 HT* code, hover edge name or None) for pointer hit-testing."""
    if taskbar_side in ('left', 'right') and allow_both_x:
        if lx < 8: return (10, 'left')
        if lx >= w - 8: return (11, 'right')
        return (1, None)
    if taskbar_side == 'left':
        return (11, 'right') if lx >= w - 8 else (1, None)
    if taskbar_side == 'right':
        return (10, 'left') if lx < 8 else (1, None)
    em, cm = hit_resize_margin(w, h)
    if ly < cm and lx < cm: return (13, 'tl')
    if ly < cm and lx >= w - cm: return (14, 'tr')
    if ly >= h - cm and lx < cm: return (16, 'bl')
    if ly >= h - cm and lx >= w - cm: return (17, 'br')
    if lx < em: return (10, 'left')
    if lx >= w - em: return (11, 'right')
    if ly < em: return (12, 'top')
    if ly >= h - em: return (15, 'bottom')
    return (1, None)

def border_budget(w,h,requested):
    # Reserve at most one logical pixel at small sizes. Thick borders never steal controls.
    return min(max(0.,float(requested)), .5 if min(w,h)<46 else 1. if min(w,h)<75 else 4.)

@dataclass(frozen=True)
class CubeBudget:
    width:int; height:int; inset:int; gap:int; side:int; play:int; button_h:int; title_h:int; seek_h:int; time_h:int
    @property
    def controls_w(self):return self.play + (2*self.side+2*self.gap if self.side else 0)
    @property
    def used_h(self):
        rows=[x for x in (self.title_h,self.seek_h,self.button_h,self.time_h) if x]
        return sum(rows)+self.gap*(len(rows)-1)

def cube_budget(w,h,border=1):
    inset=resize_margin(w,h); bw=math.ceil(border_budget(w,h,border))
    # The root card border may consume space in Qt; budget it explicitly.
    ww=max(1,w-2*(inset+bw)); hh=max(1,h-2*(inset+bw)); gap=1 if w<75 else 2
    side=0; play=min(26,ww); bh=min(22,hh) if h>=75 else min(18,hh)
    if ww>=38:
        side=min(22,max(11,(ww-2*gap-4)//3)); play=min(30,ww-2*side-2*gap)
    title=11 if h>=46 and hh>=bh+12 else 0
    seek=8 if title and hh>=bh+title+8+2*gap else 0
    time=11 if h>=85 and w>=75 and hh>=bh+title+seek+11+3*gap else 0
    return CubeBudget(ww,hh,inset,gap,side,play,bh,title,seek,time)

def next_preset(w,h,mode,chosen=None,alternate=None):
    ordered=sorted(set(PRESETS),key=lambda p:(p[0]*p[1],p[1],p[0]))
    if mode=='off':return None
    if mode=='fixed':return tuple(chosen) if chosen and tuple(chosen) in PRESETS else None
    if mode=='toggle':
        if not chosen or not alternate or tuple(chosen) not in PRESETS or tuple(alternate) not in PRESETS:return None
        return tuple(alternate) if (w,h)==tuple(chosen) else tuple(chosen)
    key=(w*h,h,w)
    candidates=[p for p in ordered if (p[0]*p[1],p[1],p[0])>key] if mode=='larger' else [p for p in ordered if (p[0]*p[1],p[1],p[0])<key] if mode=='smaller' else []
    return (candidates[0] if mode=='larger' else candidates[-1]) if candidates else None

def seek_target(pos,duration,delta):
    try:
        if any(isinstance(v,bool) for v in (pos,duration,delta)):return None
        p,d,s=map(float,(pos,duration,delta))
        if not all(map(math.isfinite,(p,d,s))) or d<=0:return None
        return max(0.,min(d,p+s))
    except (ValueError,TypeError,OverflowError):return None

def status_ms(config,value=None):
    try:return max(1500,min(8000,int(value if value is not None else config.get('feedback_ms',2500))))
    except (ValueError,TypeError,OverflowError):return 2500


def layout_mode(w,h):
    """One classifier for initial restore, preset clicks and every live resize."""
    ratio=w/max(1,h)
    if h>=240 and w>=180 and ratio<1.35:return 2
    if w>=64 and h<75 and ratio>=1.35:return 3
    if h>=75 and w>=160 and ratio>=1.35:return 0
    return 1
