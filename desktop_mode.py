"""Desktop HUD policy with conservative documented Win32 calls.

Desktop mode is a top-level window, not a child of undocumented shell windows.
Never inject keystrokes, activate another window or manipulate shell processes.
Native desktop behavior must be accepted on real Windows (including Win+D).
"""
from dataclasses import dataclass

MODES = ('top', 'normal', 'desktop')
DESKTOP_CLASSES = frozenset(('Progman', 'WorkerW', 'SHELLDLL_DefView'))
TRANSIENT_CLASSES = frozenset(('Shell_TrayWnd','Shell_SecondaryTrayWnd', '#32768'))


def mode_from_config(cfg):
    mode = cfg.get('window_layer_mode')
    if mode in MODES:
        return mode
    # The old free_desktop_mode managed resize, not the z-order. Do not reinterpret it.
    return 'top' if cfg.get('always_on_top', True) else 'normal'


def classify_foreground(hwnd, pid, cls, shell_pid, own_pid):
    if not hwnd or not pid:
        return 'unknown'
    if pid == own_pid:
        return 'own'
    if cls in TRANSIENT_CLASSES:
        return 'unknown'
    if cls in DESKTOP_CLASSES:
        return 'desktop' if shell_pid and pid == shell_pid else 'unknown'
    return 'app'


@dataclass(frozen=True)
class Observation:
    foreground: str = 'unknown'
    visible: bool = True
    minimized: bool = False
    cloaked: bool = False
    valid: bool = True
    shell: int = 0


class DesktopPolicy:
    """Debounce shell transitions; only one z-order change per settled transition.
    No automatic show after explicit user hide, and no cross-virtual-desktop recovery.
    """
    def __init__(self):
        self.reset()

    def reset(self):
        self.candidate = None
        self.count = 0
        self.settled = None
        self.applied = None
        self.retry_after = 0.0
        self.shell = 0

    def decide(self, mode, wanted, obs, now, interacting=False):
        if mode != 'desktop' or not wanted or obs.cloaked or not obs.valid:
            self.reset()
            return None
        if obs.shell and self.shell != obs.shell:
            self.reset()
            self.shell = obs.shell
        if obs.foreground == 'own':
            # Clicking the HUD can lift it above ordinary windows. Park again once focus leaves.
            self.applied = None
        if interacting or obs.foreground not in ('desktop', 'app'):
            self.candidate = None
            self.count = 0
            return None
        if self.candidate != obs.foreground:
            self.candidate = obs.foreground
            self.count = 1
            return None
        self.count += 1
        if self.count < 2:
            return None
        if self.settled != self.candidate:
            self.settled = self.candidate
            self.applied = None
            self.retry_after = 0.0
        action = 'desktop' if self.settled == 'desktop' else 'park'
        needs_recovery = self.settled == 'desktop' and (obs.minimized or not obs.visible)
        # Do not restore when an ordinary app is foreground. Wait for desktop.
        if action == 'park' and (obs.minimized or not obs.visible):
            return None
        if self.applied == action and not needs_recovery:
            return None
        if now < self.retry_after:
            return None
        self.retry_after = now + 2.0
        return action

    def applied_result(self, action, ok):
        if ok:
            self.applied = action


class WindowsDesktop:
    """Own HWND only. No parenting, injection or shell mutation."""
    def __init__(self):
        import ctypes as c
        from ctypes import wintypes as w
        self.c, self.w = c, w
        self.u = c.WinDLL('user32', use_last_error=True)
        specs = {
            'GetForegroundWindow': ([], w.HWND),
            'GetShellWindow': ([], w.HWND),
            'GetWindowThreadProcessId': ([w.HWND, c.POINTER(w.DWORD)], w.DWORD),
            'GetClassNameW': ([w.HWND, w.LPWSTR, c.c_int], c.c_int),
            'GetWindow': ([w.HWND,w.UINT], w.HWND),
            'GetWindowRect': ([w.HWND,c.POINTER(w.RECT)], w.BOOL),
            'MonitorFromWindow': ([w.HWND,w.DWORD],w.HANDLE),
            'GetThreadDpiAwarenessContext': ([],w.HANDLE),
            'GetAwarenessFromDpiAwarenessContext': ([w.HANDLE],c.c_int),
            'GetWindowLongW': ([w.HWND,c.c_int], c.c_long),
            'FindWindowExW': ([w.HWND,w.HWND,w.LPCWSTR,w.LPCWSTR],w.HWND),
            'IsWindow': ([w.HWND], w.BOOL),
            'IsWindowVisible': ([w.HWND], w.BOOL),
            'IsIconic': ([w.HWND], w.BOOL),
            'ShowWindow': ([w.HWND, c.c_int], w.BOOL),
            'SetWindowPos': ([w.HWND, w.HWND, c.c_int, c.c_int, c.c_int, c.c_int, w.UINT], w.BOOL),
        }
        for name,(args,ret) in specs.items():
            f=getattr(self.u,name); f.argtypes=args; f.restype=ret
        class MONITORINFOEXW(c.Structure):
            _fields_=[('cbSize',w.DWORD),('rcMonitor',w.RECT),('rcWork',w.RECT),
                      ('dwFlags',w.DWORD),('szDevice',w.WCHAR*32)]
        self._monitor_info=MONITORINFOEXW
        self.u.GetMonitorInfoW.argtypes=[w.HANDLE,c.POINTER(MONITORINFOEXW)]
        self.u.GetMonitorInfoW.restype=w.BOOL
        self.k=c.WinDLL('kernel32',use_last_error=True)
        self.k.OpenProcess.argtypes=[w.DWORD,w.BOOL,w.DWORD];self.k.OpenProcess.restype=w.HANDLE
        self.k.QueryFullProcessImageNameW.argtypes=[w.HANDLE,w.DWORD,w.LPWSTR,c.POINTER(w.DWORD)]
        self.k.QueryFullProcessImageNameW.restype=w.BOOL
        self.k.CloseHandle.argtypes=[w.HANDLE];self.k.CloseHandle.restype=w.BOOL
        self.enum_fn=c.WINFUNCTYPE(w.BOOL,w.HWND,w.LPARAM)
        self.u.EnumWindows.argtypes=[self.enum_fn,w.LPARAM]
        self.u.EnumWindows.restype=w.BOOL
        self.dwm=c.WinDLL('dwmapi', use_last_error=True)
        self.dwm.DwmGetWindowAttribute.argtypes=[w.HWND,w.DWORD,c.c_void_p,w.DWORD]
        self.dwm.DwmGetWindowAttribute.restype=c.c_long
        import os
        self.pid = os.getpid()
        class GUITHREADINFO(c.Structure):
            _fields_=[('cbSize',w.DWORD),('flags',w.DWORD),
                      ('hwndActive',w.HWND),('hwndFocus',w.HWND),
                      ('hwndCapture',w.HWND),('hwndMenuOwner',w.HWND),
                      ('hwndMoveSize',w.HWND),('hwndCaret',w.HWND),('rcCaret',w.RECT)]
        self._gui_info_type=GUITHREADINFO
        self.u.GetGUIThreadInfo.argtypes=[w.DWORD,c.POINTER(GUITHREADINFO)]
        self.u.GetGUIThreadInfo.restype=w.BOOL
        self._event_hooks = []
        self._event_callback = None
        self._shell32 = c.WinDLL('shell32', use_last_error=True)
        self._shell32.SHQueryUserNotificationState.argtypes = [c.POINTER(c.c_int)]
        self._shell32.SHQueryUserNotificationState.restype = c.c_long
        self._hook_type = c.WINFUNCTYPE(None, w.HANDLE, w.DWORD, w.HWND,
                                        c.c_long, c.c_long, w.DWORD, w.DWORD)
        self.u.SetWinEventHook.argtypes = [w.DWORD, w.DWORD, w.HMODULE,
                                           self._hook_type, w.DWORD, w.DWORD, w.DWORD]
        self.u.SetWinEventHook.restype = w.HANDLE
        self.u.UnhookWinEvent.argtypes = [w.HANDLE]
        self.u.UnhookWinEvent.restype = w.BOOL

    def _notification_state(self):
        state = self.c.c_int()
        if self._shell32.SHQueryUserNotificationState(self.c.byref(state)) != 0:
            return None
        return state.value

    def _foreground_interaction_active(self, foreground=None, shell_pid=None):
        info=self._gui_info_type()
        info.cbSize=self.c.sizeof(info)
        if not self.u.GetGUIThreadInfo(0,self.c.byref(info)):
            return True
        fg_pid=self._pid(foreground) if foreground else 0
        if foreground is None or (shell_pid and fg_pid==shell_pid):
            fg_cls = self._class(foreground) if (foreground and hasattr(self, '_class')) else ''
            if fg_cls in EXPLORER_ALLOWED_CLASSES:
                return bool((info.flags & 0x1c) or info.hwndMenuOwner)
            return bool(info.flags & 0x1e or info.hwndMenuOwner or info.hwndCapture)
        # For ordinary apps (Chrome, Discord, etc.), ignore hwndCapture & GUI_INMOVESIZE;
        # only yield for active Win32 popup/system menu modes.
        return bool((info.flags & 0x1c) or info.hwndMenuOwner)

    @staticmethod
    def _box(r):
        return (r.left,r.top,r.right-r.left,r.bottom-r.top)

    def _monitor(self, hwnd):
        monitor=self.u.MonitorFromWindow(hwnd,0) # MONITOR_DEFAULTTONULL
        if not monitor:return None
        info=self._monitor_info();info.cbSize=self.c.sizeof(info)
        if not self.u.GetMonitorInfoW(monitor,self.c.byref(info)):return None
        return str(info.szDevice),self._box(info.rcMonitor)

    def taskbars(self):
        """Actual root Explorer taskbar HWNDs, not predicted work-area deltas."""
        from taskbar_widget import Bar
        if self.u.GetAwarenessFromDpiAwarenessContext(self.u.GetThreadDpiAwarenessContext())!=2:
            return ()
        shell_pid=self._pid(self.u.GetShellWindow())
        if not shell_pid:return ()
        found=[]
        for cls in TASKBAR_CLASSES:
            prev=None
            for _ in range(16):
                bar=self.u.FindWindowExW(None,prev,cls,None)
                if not bar:break
                prev=bar
                if self._pid(bar)!=shell_pid or not self.u.IsWindowVisible(bar) or self._cloaked(bar) is not False:
                    continue
                info=self._monitor(bar)
                r=self.w.RECT()
                if info and self.u.GetWindowRect(bar,self.c.byref(r)):
                    found.append(Bar(int(bar),shell_pid,info[0],self._box(r),info[1]))
        return tuple(found)

    def _foreground_popup_process(self, foreground):
        import ntpath
        pid=self._pid(foreground)
        if not pid:return True
        if pid==self.pid or pid==self._pid(self.u.GetShellWindow()):return False
        handle=self.k.OpenProcess(0x1000,False,pid)
        if not handle:return True
        try:
            buf=self.c.create_unicode_buffer(32768);n=self.w.DWORD(len(buf))
            if not self.k.QueryFullProcessImageNameW(handle,0,buf,self.c.byref(n)):return True
            return ntpath.basename(buf.value).casefold() in SHELL_POPUP_PROCESSES
        finally:self.k.CloseHandle(handle)

    def _foreground_fullscreen(self, foreground, own):
        # Borderless fullscreen can occur without a QUNS_D3D state. Compare
        # visible DWM bounds to the actual monitor (not work area).
        if self._pid(foreground) in (self.pid,self._pid(self.u.GetShellWindow())):return False
        mon=self._monitor(foreground);hudmon=self._monitor(own)
        if mon is None or hudmon is None:return True
        if mon[0]!=hudmon[0]:return False
        r=self.w.RECT()
        if self.dwm.DwmGetWindowAttribute(foreground,9,self.c.byref(r),self.c.sizeof(r))!=0:
            if not self.u.GetWindowRect(foreground,self.c.byref(r)):return True
        x,y,w,h=mon[1];a,b,c,d=self._box(r)
        return a<=x+2 and b<=y+2 and a+c>=x+w-2 and b+d>=y+h-2

    def taskbar_repair_allowed(self, hwnd):
        fg=self.u.GetForegroundWindow();shell=self._pid(self.u.GetShellWindow())
        if not shell or not fg:return False
        return (taskbar_foreground_allowed(self._class(fg),self._pid(fg)==shell,self._notification_state())
                and not self._foreground_interaction_active(fg, shell)
                and not self._foreground_popup_process(fg)
                and not self._foreground_fullscreen(fg,hwnd))

    def yield_topmost(self, hwnd, enabled):
        """Only own window, no activation/move/size. Avoid redundant changes."""
        if not self._owns(hwnd) or not self.u.IsWindowVisible(hwnd) or self.u.IsIconic(hwnd):return False
        if bool(self.u.GetWindowLongW(hwnd,-20)&8)==enabled:return True
        return bool(self.u.SetWindowPos(hwnd,self.w.HWND(-1 if enabled else -2),0,0,0,0,0x0001|0x0002|0x0010|0x0200))

    def start_taskbar_watch(self, notify):
        # Out-of-context callbacks run on the installing GUI thread's message
        # loop. Only schedule a coalesced check; never restack in the callback.
        if self._event_hooks:
            return True
        @self._hook_type
        def event(_hook, event_id, hwnd, object_id, child_id, _thread, _time):
            try:
                if event_id == 0x8004 and (
                    not hwnd or self._class(hwnd) not in TASKBAR_CLASSES
                    or self._pid(hwnd) != self._pid(self.u.GetShellWindow())
                ):
                    return
                notify()
            except Exception:
                pass  # Do not propagate exceptions through a native callback.
        self._event_callback = event
        for event_id in (0x0003, 0x8005, 0x8004): # foreground, focus, reorder
            hook = self.u.SetWinEventHook(event_id, event_id, None, event, 0, 0, 2)
            if hook:
                self._event_hooks.append(hook)
        return bool(self._event_hooks)

    def stop_taskbar_watch(self):
        # Retain the callback if unhooking fails; its lifetime must outlast hooks.
        self._event_hooks = [h for h in self._event_hooks if not self.u.UnhookWinEvent(h)]
        if not self._event_hooks:
            self._event_callback = None


    def _pid(self, hwnd):
        if not hwnd:return 0
        pid=self.w.DWORD(); self.u.GetWindowThreadProcessId(hwnd,self.c.byref(pid)); return pid.value

    def _class(self, hwnd):
        if not hwnd:return ''
        buf=self.c.create_unicode_buffer(256); self.u.GetClassNameW(hwnd,buf,len(buf)); return buf.value

    def _owns(self, hwnd):
        return bool(hwnd and self.u.IsWindow(hwnd) and self._pid(hwnd)==self.pid)

    def _cloaked(self, hwnd):
        value=self.w.DWORD()
        hr=self.dwm.DwmGetWindowAttribute(hwnd,14,self.c.byref(value),self.c.sizeof(value))
        return None if hr!=0 else bool(value.value)

    def observe(self, hwnd):
        if not self._owns(hwnd):return Observation(valid=False)
        cloak=self._cloaked(hwnd)
        if cloak is None:return Observation(valid=False)
        fore=self.u.GetForegroundWindow(); shell=self.u.GetShellWindow()
        kind=classify_foreground(fore,self._pid(fore),self._class(fore),self._pid(shell),self.pid)
        return Observation(kind,bool(self.u.IsWindowVisible(hwnd)),bool(self.u.IsIconic(hwnd)),cloak,shell=int(shell or 0))

    def _desktop_anchor(self):
        """Read-only search for the Explorer desktop icon host. Never reparent to it.
        Class names are implementation details: use GetShellWindow as fallback.
        """
        shell=self.u.GetShellWindow(); shell_pid=self._pid(shell)
        if not shell_pid:return None
        hosts=[]
        @self.enum_fn
        def callback(hwnd, _):
            if (self._pid(hwnd)==shell_pid and self._class(hwnd) in ('Progman','WorkerW')
                and self.u.IsWindowVisible(hwnd) and self._cloaked(hwnd) is False
                and self.u.FindWindowExW(hwnd,None,'SHELLDLL_DefView',None)):
                hosts.append(hwnd)
            return True
        self.u.EnumWindows(callback,0)
        if hosts:return hosts[0]
        if self.u.IsWindowVisible(shell) and self._cloaked(shell) is False:return shell
        return None

    def _above_desktop(self, hwnd):
        """Return a safe insertion sibling above the shell surface, beneath app windows.
        A missing/invalid anchor must not cause a permanent topmost HUD.
        """
        anchor=self._desktop_anchor()
        if not anchor or anchor==hwnd or self.u.GetWindowLongW(anchor,-20)&8:return None
        prev=self.u.GetWindow(anchor,3) # GW_HWNDPREV: previous (higher) Z sibling
        seen={anchor}
        while prev and prev not in seen and self._pid(prev)==self.pid:
            seen.add(prev); prev=self.u.GetWindow(prev,3)
        if prev in seen:return None
        if prev and not self.u.IsWindow(prev):return None
        if not prev or self.u.GetWindowLongW(prev,-20)&8:
            return 0 # HWND_TOP within the non-topmost band
        return prev

    def apply(self, hwnd, action):
        if action not in ('desktop','park') or not self._owns(hwnd):return False
        # Recheck immediately: foreground may have changed since the observation.
        obs=self.observe(hwnd)
        if not obs.valid or obs.cloaked:return False
        if action=='desktop' and obs.foreground!='desktop':return False
        if action=='park' and (obs.foreground!='app' or obs.minimized or not obs.visible):return False
        # SW_SHOWNOACTIVATE restores without stealing focus. Qt's explicit hide gate is external.
        if action=='desktop' and (obs.minimized or not obs.visible):
            self.u.ShowWindow(hwnd,4)
        # HWND_TOP (non-topmost group) / HWND_BOTTOM. Never use TOPMOST in desktop mode.
        flags=0x0001|0x0002|0x0010|0x0200 # NOSIZE|NOMOVE|NOACTIVATE|NOOWNERZORDER
        # First demote stale topmost style if mode changed while an HWND existed.
        if not self.u.SetWindowPos(hwnd,self.w.HWND(-2),0,0,0,0,flags):return False # HWND_NOTOPMOST
        after=self._above_desktop(hwnd)
        if after is None:
            # Degrade: normal window at desktop foreground, bottom when other apps active.
            after=0 if action=='desktop' else 1
        after=self.w.HWND(after)
        ok=bool(self.u.SetWindowPos(hwnd,after,0,0,0,0,flags))
        return ok and (action!='desktop' or (self.u.IsWindowVisible(hwnd) and not self.u.IsIconic(hwnd)))


    def keep_above_taskbar(self, hwnd):
        """Repair Z order only if a visible Explorer taskbar overlaps our own HWND.
        Do not steal focus, touch the shell, or compete with an active Explorer UI.
        """
        if not self._owns(hwnd) or not self.u.IsWindowVisible(hwnd) or self.u.IsIconic(hwnd):
            return False
        if self._cloaked(hwnd) is not False:
            return False
        shell_pid = self._pid(self.u.GetShellWindow())
        foreground = self.u.GetForegroundWindow()
        if not shell_pid or not foreground:
            return False
        if not taskbar_foreground_allowed(self._class(foreground),
                self._pid(foreground) == shell_pid, self._notification_state()):
            return False
        if (self._foreground_interaction_active(foreground, shell_pid) or self._foreground_popup_process(foreground)
                or self._foreground_fullscreen(foreground,hwnd)):
            return False
        rect = self.w.RECT()
        if not self.u.GetWindowRect(hwnd, self.c.byref(rect)):
            return False
        above = self.u.GetWindow(hwnd, 3)  # GW_HWNDPREV
        seen = {hwnd}
        while above and above not in seen and len(seen) < 256:
            seen.add(above)
            if (self._class(above) in TASKBAR_CLASSES
                    and self._pid(above) == shell_pid and self.u.IsWindowVisible(above)):
                bar = self.w.RECT()
                if self.u.GetWindowRect(above, self.c.byref(bar)) and rectangles_overlap(
                    (rect.left, rect.top, rect.right-rect.left, rect.bottom-rect.top),
                    (bar.left, bar.top, bar.right-bar.left, bar.bottom-bar.top)):
                    if self.u.GetForegroundWindow()!=foreground:
                        return False
                    return bool(self.u.SetWindowPos(hwnd, self.w.HWND(-1), 0, 0, 0, 0,
                                                    0x0001|0x0002|0x0010|0x0200))
            above = self.u.GetWindow(above, 3)
        return False


TASKBAR_CLASSES = frozenset(('Shell_TrayWnd', 'Shell_SecondaryTrayWnd'))
EXPLORER_ALLOWED_CLASSES = TASKBAR_CLASSES | DESKTOP_CLASSES | frozenset(('CabinetWClass',))
# Class names are shell implementation details, not a stable allowlist of
# all popups. Unknown Explorer foreground windows are also excluded.
SHELL_POPUP_CLASSES = frozenset((
    'XamlExplorerHostIslandWindow', 'Windows.UI.Core.CoreWindow',
    'Windows.UI.Composition.DesktopWindowContentBridge',
    'Microsoft.UI.Content.DesktopChildSiteBridge',
    'ImmersiveLauncher', 'SearchPane', 'Shell_TrayWndOverflow',
    'NotifyIconOverflowWindow', 'TopLevelWindowForOverflowXamlIsland',
    'ControlCenterWindow', 'MultitaskingViewFrame', 'TaskListThumbnailWnd',
    '#32768',
))

SHELL_POPUP_PROCESSES=frozenset(('startmenuexperiencehost.exe','searchhost.exe','searchapp.exe',
                                 'shellexperiencehost.exe','shellhost.exe','textinputhost.exe'))

def taskbar_foreground_allowed(window_class, explorer_owned, notification_state):
    # QUNS: unknown/error, NOT_PRESENT, BUSY, D3D_FULL_SCREEN and
    # PRESENTATION_MODE all suppress repair. QUIET_TIME (6) and
    # APP (7) do not by themselves establish an exclusive fullscreen app.
    return (notification_state in (5, 6, 7) and bool(window_class)
            and window_class not in SHELL_POPUP_CLASSES
            and (not explorer_owned or window_class in EXPLORER_ALLOWED_CLASSES))

def taskbar_slot(bar, occupied, preferred_width, minimum_width, *, right=False, gap=4):
    """Allocate within verified horizontal taskbar bounds, in one coordinate space.

    None means no safe slot. An empty/unavailable occupancy reading must not
    be treated as a completely empty taskbar. Caller supplies actual bounds
    of Start, Widgets, pinned/running apps, tray and other reserved areas.
    """
    if occupied is None or not occupied:
        return None
    x,y,w,h = bar
    if w <= 0 or h <= 0 or w <= h or not 0 < minimum_width <= preferred_width or gap < 0:
        return None
    intervals=[]
    for ox,oy,ow,oh in occupied:
        if ow<=0 or oh<=0:
            return None
        if rectangles_overlap(bar,(ox,oy,ow,oh)):
            intervals.append((max(x,ox-gap),min(x+w,ox+ow+gap)))
    if not intervals:
        return None
    free=[]
    cursor=x
    for start,end in sorted(intervals):
        if start>cursor:free.append((cursor,start))
        cursor=max(cursor,end)
    if cursor<x+w:free.append((cursor,x+w))
    candidates=[(a,b) for a,b in free if b-a>=minimum_width]
    if not candidates:return None
    a,b=(candidates[-1] if right else candidates[0])
    size=min(preferred_width,b-a)
    return (b-size if right else a,y,size,h)


def rectangles_overlap(a, b):
    x,y,w,h=a; sx,sy,sw,sh=b
    return min(x+w,sx+sw)>max(x,sx) and min(y+h,sy+sh)>max(y,sy)


def clamp_position(rect, area):
    """Bring an overlay back inside ordinary work area when explicitly disabled."""
    x,y,w,h=rect; sx,sy,sw,sh=area
    return max(sx,min(x,sx+max(0,sw-w))), max(sy,min(y,sy+max(0,sh-h)))


def recover_position(rect, screens, primary=None, visible_min=18):
    """Return a reachable position only if the HUD is effectively offscreen.

    rect and screens are (x,y,w,h) logical Qt pixels; supports negative coordinates.
    An intentionally edge-docked HUD can pass visible_min=6. No size change.
    """
    x,y,w,h=rect
    screens=[s for s in screens if s[2]>0 and s[3]>0]
    if not screens or w<=0 or h<=0:return None
    for sx,sy,sw,sh in screens:
        iw=max(0,min(x+w,sx+sw)-max(x,sx))
        ih=max(0,min(y+h,sy+sh)-max(y,sy))
        if iw>=min(visible_min,w,sw) and ih>=min(visible_min,h,sh):return None
    sx,sy,sw,sh=primary if primary in screens else screens[0]
    return (sx+max(0,(sw-w)//2),sy+max(0,(sh-h)//2))


def snap_position(rect, workarea, enabled, distance=16):
    """Snap to work-area edges while dragging, never hide the window."""
    x,y,w,h=rect
    if not enabled: return x,y
    sx,sy,sw,sh=workarea
    if w <= sw:
        x_edges=(sx,sx+sw-w)
        closest=min(x_edges,key=lambda edge:abs(x-edge))
        if abs(x-closest)<=distance: x=closest
    if h <= sh:
        y_edges=(sy,sy+sh-h)
        closest=min(y_edges,key=lambda edge:abs(y-edge))
        if abs(y-closest)<=distance: y=closest
    return x,y


def dock_side(rect, workarea, distance=16, allow_top=True):
    """Only dock when the full window is near an actual left/right/top alignment."""
    x,y,w,h=rect; sx,sy,sw,sh=workarea
    if w<=6 or w>=sw or h>sh or y+h<=sy or y>=sy+sh: return None
    candidates=[('left', abs(x-sx)), ('right', abs(x+w-(sx+sw)))]
    if allow_top and h<sh:
        candidates.append(('top', abs(y-sy)))
    side, dist = min(candidates, key=lambda item: item[1])
    if dist>distance: return None
    return side


def dock_position(rect, workarea, side, hidden, peek=12):
    """Keep an accessible strip on the selected display; no mixed screen coordinates."""
    x,y,w,h=rect; sx,sy,sw,sh=workarea
    if side not in ('left','right','top'): return x,y
    if side=='top':
        x=max(sx,min(x,sx+max(0,sw-w)))
        y=sy-h+min(h,peek) if hidden else sy
        return x,y
    y=max(sy,min(y,sy+max(0,sh-h)))
    if side=='left': x=sx-w+min(w,peek) if hidden else sx
    else: x=sx+sw-min(w,peek) if hidden else sx+sw-w
    return x,y


def can_hide_at_edge(rect, area, screen, others, side):
    """Do not move the hidden portion onto an adjacent monitor or under a taskbar."""
    ax,ay,aw,ah=area; sx,sy,sw,sh=screen
    if side not in ('left','right','top'):return False
    if side=='left' and ax!=sx:return False
    if side=='right' and ax+aw!=sx+sw:return False
    if side=='top' and ay!=sy:return False
    x,y=dock_position(rect,area,side,True); w,h=rect[2:]
    return not any(min(x+w,ox+ow)>max(x,ox) and min(y+h,oy+oh)>max(y,oy) for ox,oy,ow,oh in others)
