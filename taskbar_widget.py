"""Conservative Win11 taskbar widget geometry and read-only UIA probe.

No Qt objects are passed to the worker. The native descriptor contains a real
Explorer taskbar HWND, owner PID, monitor name and physical rectangles.
Provider-specific identities are *evidence of an understood topology*, not
guesses about horizontal positions or localized labels.
"""
from dataclasses import dataclass
import math
import os
import sys
import time
from desktop_mode import taskbar_slot, rectangles_overlap

@dataclass(frozen=True)
class Bar:
    hwnd: int
    pid: int
    device: str
    rect: tuple
    monitor: tuple

@dataclass(frozen=True)
class Element:
    rect: tuple
    kind: int
    automation_id: str = ''
    class_name: str = ''
    offscreen: bool = False
    children: tuple = ()

# UIA control type constants. All other leaf nodes are reserved as well.
ACTION_TYPES = frozenset((50000,50002,50003,50004,50005,50007,50009,50011,
                         50013,50014,50015,50019,50024,50026,50028,50031))
APP_IDS = frozenset(('tasklist','tasklistbutton','mstasklistwclass','mstaskswwclass',
                     'taskbar.tasklist','taskbar.tasklistbutton','taskbar.tasklistlabeledbutton'))
TRAY_IDS = frozenset(('systemtray','systemtrayframe','traynotifywnd',
                      'notificationarea','systemtrayicon','notifyitemicon',
                      'systemtray.systemtrayframe','systemtray.notificationarea',
                      'systemtray.notifyiconview','systemtray.chevroniconview',
                      'systemtray.icontemplateview','systemtray.clockbutton',
                      'systemtray.omnibutton','systemtray.omnibuttonright',
                      'systemtray.normalbutton','systemtray.accentbutton',
                      'systemtray.showdesktopbutton',
                      'systemtray.dateTimeIcon'.casefold(),
                      'trayclockwclass','trayshowdesktopbuttonwclass','clockbutton'))

def select_bar(bars,name,screen,dpr):
    """Prefer exact native device name; unique physical origin/size is the
    only fallback for Qt versions that expose a friendly monitor name."""
    if not isinstance(name,str) or not rect_valid(screen) or not isinstance(dpr,(int,float)) or not math.isfinite(dpr) or dpr<=0:return None
    exact=[b for b in bars if b.device.casefold()==name.casefold()]
    if exact:return exact[0] if len(exact)==1 else None
    x,y,w,h=screen
    matches=[b for b in bars if b.monitor[:2]==(x,y) and abs(b.monitor[2]-w*dpr)<=2 and abs(b.monitor[3]-h*dpr)<=2]
    return matches[0] if len(matches)==1 else None

def win11_supported():
    try:return sys.platform=='win32' and sys.getwindowsversion().build>=10240
    except (AttributeError,OSError):return False

def rect_valid(r):
    return (isinstance(r,(tuple,list)) and len(r)==4 and
            all(type(i) is int for i in r) and r[2]>0 and r[3]>0)

def contained(inner,outer,tolerance=0):
    if not rect_valid(inner) or not rect_valid(outer):return False
    x,y,w,h=inner; a,b,c,d=outer
    return x>=a-tolerance and y>=b-tolerance and x+w<=a+c+tolerance and y+h<=b+d+tolerance

def occupancy(bar, root):
    """Return a conservative union of visible UIA items, or unknown.

    Require recognized app/taskbar and notification-area topology plus
    actual occupied leaves/controls in BOTH branches. Full-size visible
    unknown leaves are NOT ignored. Off-screen descendants may not be
    used to infer vacant coordinates; they are excluded by provider flag.
    """
    if not rect_valid(bar) or not contained(root.rect,bar,2) or not contained(bar,root.rect,2) or root.offscreen:return None
    blocks=[]; evidence=set(); count=0

    def visit(node,area=None,depth=0):
        nonlocal count
        count+=1
        if count>512 or depth>20:raise ValueError('UIA tree limit')
        if node.offscreen:return
        ids={node.automation_id.casefold(),node.class_name.casefold()}
        if ids & TRAY_IDS:area='tray'
        elif ids & APP_IDS:area='apps'
        # A visible control with invalid bounds is ambiguous. Structural
        # containers with zero bounds may expose valid children.
        # On Windows 10, MSTaskListWClass (50031) spans the full vacant bar while
        # its children mark the real app buttons; do not reserve the container itself.
        is_tasklist_container=(bool(node.children) and (
            node.class_name.casefold() in ('mstasklistwclass','mstaskswwclass','rebarwindow32')
            or node.automation_id.casefold() in ('tasklist','taskbar.tasklist')))
        reserve=depth>0 and not is_tasklist_container and (node.kind in ACTION_TYPES or not node.children)
        if reserve:
            if not rect_valid(node.rect):raise ValueError('unknown control bounds')
            if rectangles_overlap(node.rect,bar):
                if not contained(node.rect,bar,2):raise ValueError('overlapping popup/provider bounds')
                blocks.append(tuple(node.rect))
                if area:evidence.add(area)
            elif not contained(node.rect,bar,2):
                # Provider says visible, yet it lies outside this taskbar.
                # This may be an open flyout / stale tree: do not place.
                raise ValueError('foreign visible control')
        for child in node.children:visit(child,area,depth+1)
    try:visit(root)
    except (ValueError,AttributeError,TypeError):return None
    if evidence!={'apps','tray'} or len(blocks)<2:return None
    return tuple(sorted(set(blocks)))

def logical_slot(bar, occupied, screen_rect, dpr, side, desired=420, minimum=64):
    """Map physical Win32/UIA rectangles to Qt logical coordinates exactly once.

    Monitor origins need not be scaled like monitor dimensions on Windows.
    Validate the real monitor-to-QScreen size relation first; inward round
    the resulting slot so a fractional DPI cannot expand over a control.
    """
    if side not in ('left','right') or not rect_valid(screen_rect) or not rect_valid(bar.rect) or not rect_valid(bar.monitor):
        return None
    if not isinstance(dpr,(int,float)) or isinstance(dpr,bool) or not math.isfinite(dpr) or not .75<=dpr<=4:return None
    if type(desired) is not int or type(minimum) is not int or not 64<=minimum<=desired<=2400:return None
    sx,sy,sw,sh=screen_rect; mx,my,mw,mh=bar.monitor
    bx,by,bw,bh=bar.rect
    if abs(sw*dpr-mw)>2 or abs(sh*dpr-mh)>2 or not contained(bar.rect,bar.monitor):return None
    # Horizontal bar must sit at monitor edge, not be an offscreen
    # auto-hide sliver or an arbitrary floating shell surface.
    if bx!=mx or bw!=mw or (by!=my and by+bh!=my+mh) or not 30<=bh/dpr<75:return None
    if not occupied or any(not rect_valid(r) or not contained(r,bar.rect,2) for r in occupied):return None
    pad=0 if dpr==1 else 2
    min_phys=math.ceil((minimum+pad)*dpr)
    pref_phys=max(min_phys,math.floor(desired*dpr))
    slot=taskbar_slot(bar.rect,occupied,pref_phys,min_phys,right=side=='right',gap=math.ceil(5*dpr))
    if not slot:return None
    x,y,w,h=slot
    l=math.ceil((x-mx)/dpr)+sx;t=math.ceil((y-my)/dpr)+sy
    r=math.floor((x+w-mx)/dpr)+sx;b=math.floor((y+h-my)/dpr)+sy
    if r-l>desired:
        if side=='right':l=r-desired
        else:r=l+desired
    result=(l,t,r-l,b-t)
    return result if result[2]>=minimum and result[3]>=30 and contained(result,screen_rect) else None

class SlotPolicy:
    """Two matching fresh observations before entering/moving the widget.

    First placement/large changes require two samples. A fresh safe rectangle
    within 8px of a confirmed same-size slot can move directly. Unknown/stale
    geometry releases the old slot; never retain an overlap.
    """
    def __init__(self,max_age=4.5):
        self.max_age=max_age
        self.reset()
    def reset(self):
        self.key=None;self.candidate=None;self.count=0;self.confirmed=None;self.last=None
    def observe(self,key,slot,at,now,*,previous_safe=None):
        if slot is None or at>now or now-at>self.max_age:
            self.reset();return None
        if key==self.key and self.last is not None and at<=self.last:return self.current(key,now)
        if key!=self.key or slot!=self.candidate:
            previous=(self.confirmed if key==self.key else None) or previous_safe
            # A fresh, independently safe small move need not leave the taskbar.
            # Never retain the old rectangle if it now overlaps shell controls.
            small=(previous is not None and slot[2:]==previous[2:]
                   and abs(slot[0]-previous[0])<=8 and abs(slot[1]-previous[1])<=8)
            self.key=key;self.candidate=slot;self.count=2 if small else 1
            self.confirmed=slot if small else None
        else:
            self.count+=1
            if self.count>=2:self.confirmed=slot
        self.last=at
        return self.confirmed
    def awaiting_confirmation(self,key,now):
        return (key==self.key and self.candidate is not None and self.confirmed is None
                and self.last is not None and 0<=now-self.last<=self.max_age)
    def current(self,key,now):
        if key!=self.key or self.last is None or now-self.last>self.max_age:
            self.reset();return None
        return self.confirmed

def _cached_rect(el):
    r=el.CachedBoundingRectangle
    return (int(r.left),int(r.top),int(r.right-r.left),int(r.bottom-r.top))

def _cached_tree(el,started,depth=0,counter=None,exclude_pid=0):
    if counter is None:counter=[0]
    counter[0]+=1
    if depth>20 or counter[0]>512 or time.monotonic()-started>2.5:raise TimeoutError('UIA tree budget')
    if depth>0 and exclude_pid and int(getattr(el,'CachedProcessId',0) or 0)==exclude_pid:
        return None
    # Query only cached properties and cached children. Do not call patterns
    # (no Invoke/Focus), inspect arbitrary desktop windows, or log names.
    off=bool(el.CachedIsOffscreen)
    rect=_cached_rect(el)
    children=[]
    if not off:
        arr=el.GetCachedChildren()
        if arr:
            if arr.Length>512-counter[0]:raise ValueError('UIA child budget')
            for i in range(arr.Length):
                child=_cached_tree(arr.GetElement(i),started,depth+1,counter,exclude_pid)
                if child is not None:
                    children.append(child)
    return Element(rect,int(el.CachedControlType),str(el.CachedAutomationId or ''),
                   str(el.CachedClassName or ''),off,tuple(children))

def read_occupancy(bar):
    """Background-only, fail closed. Returns (monotonic timestamp, blocks).

    UI AutomationCore is supplied by Windows. Request an element-only
    caching tree confined to the selected shell HWND; use a single COM
    transaction with provider timeout. SingleFlight prevents piling up
    additional workers even if an OS provider stalls.
    """
    if not win11_supported():return None
    import ctypes
    from ctypes import wintypes as w
    from comtypes import CoInitializeEx, CoUninitialize, COINIT_MULTITHREADED
    import comtypes.client
    started=time.monotonic()
    initialized=False
    automation=root=cached=request=None
    try:
        try:
            CoInitializeEx(COINIT_MULTITHREADED);initialized=True
        except OSError as exc:
            # Worker threads may already share an STA (e.g. Qt/comtypes import);
            # continue in the existing apartment without calling CoUninitialize().
            if getattr(exc,'winerror',None)!=-2147417850 and (not exc.args or exc.args[0]!=-2147417850):
                raise
        # UIA returns physical coordinates. A DPI-virtualized Win32
        # descriptor must not be combined with them.
        u=ctypes.WinDLL('user32',use_last_error=True)
        u.GetThreadDpiAwarenessContext.restype=w.HANDLE
        u.GetAwarenessFromDpiAwarenessContext.argtypes=[w.HANDLE]
        u.GetAwarenessFromDpiAwarenessContext.restype=ctypes.c_int
        if u.GetAwarenessFromDpiAwarenessContext(u.GetThreadDpiAwarenessContext())!=2:return None
        u.GetWindowThreadProcessId.argtypes=[w.HWND,ctypes.POINTER(w.DWORD)]
        u.GetWindowThreadProcessId.restype=w.DWORD
        u.GetWindowRect.argtypes=[w.HWND,ctypes.POINTER(w.RECT)]
        u.GetWindowRect.restype=w.BOOL
        u.IsWindowVisible.argtypes=[w.HWND];u.IsWindowVisible.restype=w.BOOL
        def same_bar():
            pid=w.DWORD();r=w.RECT()
            return (u.GetWindowThreadProcessId(bar.hwnd,ctypes.byref(pid)) and pid.value==bar.pid
                    and u.IsWindowVisible(bar.hwnd) and u.GetWindowRect(bar.hwnd,ctypes.byref(r))
                    and (r.left,r.top,r.right-r.left,r.bottom-r.top)==bar.rect)
        if not same_bar():return None
        # Absolute trusted Windows system DLL path, never search cwd.
        kernel=ctypes.WinDLL('kernel32',use_last_error=True)
        kernel.GetSystemDirectoryW.argtypes=[w.LPWSTR,w.UINT];kernel.GetSystemDirectoryW.restype=w.UINT
        path=ctypes.create_unicode_buffer(32768)
        n=kernel.GetSystemDirectoryW(path,len(path))
        if not n or n>=len(path):return None
        mod=comtypes.client.GetModule(os.path.join(path.value,'UIAutomationCore.dll'))
        automation=comtypes.client.CreateObject(mod.CUIAutomation8,interface=mod.IUIAutomation2)
        automation.ConnectionTimeout=1500
        automation.TransactionTimeout=1500
        root=automation.ElementFromHandle(bar.hwnd)
        request=automation.CreateCacheRequest()
        request.TreeScope=5 # TreeScope_Element | TreeScope_Descendants
        request.TreeFilter=automation.ControlViewCondition
        request.AutomationElementMode=0 # AutomationElementMode_None (cached data only)
        for prop in (30001,30002,30003,30011,30012,30022): # bounding rect, pid, type, id, class, offscreen
            request.AddProperty(prop)
        cached=root.BuildUpdatedCache(request)
        tree=_cached_tree(cached,started,exclude_pid=os.getpid())
        if tree is None:return None
        if time.monotonic()-started>3 or not same_bar():return None
        blocks=occupancy(bar.rect,tree)
        return (time.monotonic(),blocks) if blocks else None
    except Exception:
        return None
    finally:
        # Release COM proxies on the owning worker before apartment cleanup.
        cached=root=request=automation=None
        if initialized:CoUninitialize()
