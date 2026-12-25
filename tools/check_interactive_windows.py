"""Read-only acceptance probe. Run on the actual WinSta0\\Default desktop.

No account access, keyboard injection, process killing, or registry changes.
Reports exact executable + visible HWND and real shell evidence, not just PID.
Exit 0: visible HUD on interactive desktop, 3: blocked, 4: HUD not visible.
"""
import argparse
import json
import os
import sys
from pathlib import Path
import tempfile

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))


def verdict(station,desktop,shell,windows):
    if station.casefold()!='winsta0' or desktop.casefold()!='default' or not shell:
        return 'BLOCKED',3
    if not any(w['main_window'] and w['on_screen'] and w['visible'] and not w['cloaked'] and not w['minimized']
               and w['rect'][2]>0 and w['rect'][3]>0 for w in windows):
        return 'FAIL_NOT_VISIBLE',4
    return 'PASS_VISIBLE_HWND',0


def collect(exe):
    import ctypes as c
    from ctypes import wintypes as w
    from desktop_mode import WindowsDesktop
    u=c.WinDLL('user32',use_last_error=True)
    k=c.WinDLL('kernel32',use_last_error=True)
    # This standalone probe affects only its own DPI context.
    dpi=u.SetProcessDpiAwarenessContext
    dpi.argtypes=[w.HANDLE];dpi.restype=w.BOOL
    dpi(w.HANDLE(-4))
    u.GetProcessWindowStation.restype=w.HANDLE
    u.GetThreadDesktop.argtypes=[w.DWORD];u.GetThreadDesktop.restype=w.HANDLE
    k.GetCurrentThreadId.restype=w.DWORD
    u.GetUserObjectInformationW.argtypes=[w.HANDLE,c.c_int,c.c_void_p,w.DWORD,c.POINTER(w.DWORD)]
    u.GetUserObjectInformationW.restype=w.BOOL
    def name(handle):
        buf=c.create_unicode_buffer(256);needed=w.DWORD()
        return buf.value if u.GetUserObjectInformationW(handle,2,buf,c.sizeof(buf),c.byref(needed)) else ''
    station=name(u.GetProcessWindowStation())
    desktop=name(u.GetThreadDesktop(k.GetCurrentThreadId()))
    native=WindowsDesktop()
    native.u.GetWindowTextW.argtypes=[w.HWND,w.LPWSTR,c.c_int]
    native.u.GetWindowTextW.restype=c.c_int
    shell=int(native.u.GetShellWindow() or 0)
    expected=os.path.normcase(os.path.realpath(exe))
    found=[]
    @native.enum_fn
    def enum(hwnd,_):
        # Exact executable path, not a process-name match.
        pid=native._pid(hwnd)
        handle=native.k.OpenProcess(0x1000,False,pid)
        if not handle:return True
        try:
            buf=c.create_unicode_buffer(32768);n=w.DWORD(len(buf))
            if not native.k.QueryFullProcessImageNameW(handle,0,buf,c.byref(n)):return True
            if os.path.normcase(os.path.realpath(buf.value))!=expected:return True
        finally:native.k.CloseHandle(handle)
        rect=w.RECT()
        if not native.u.GetWindowRect(hwnd,c.byref(rect)):return True
        title=c.create_unicode_buffer(256)
        native.u.GetWindowTextW(hwnd,title,len(title))
        found.append(dict(pid=pid,hwnd=int(hwnd),main_window=title.value=='NatHUD',
                          on_screen=native._monitor(hwnd) is not None,visible=bool(native.u.IsWindowVisible(hwnd)),
                          cloaked=native._cloaked(hwnd) is not False,
                          minimized=bool(native.u.IsIconic(hwnd)),rect=native._box(rect)))
        return True
    native.u.EnumWindows(enum,0)
    bars=native.taskbars() if shell else ()
    status,exit_code=verdict(station,desktop,shell,found)
    result=dict(status=status,desktop_is_default=desktop.casefold()=='default',
                station_is_interactive=station.casefold()=='winsta0',shell_present=bool(shell),
                taskbars=[dict(hwnd=b.hwnd,rect=b.rect,monitor=b.monitor) for b in bars],
                windows=found,limitations='This probe does not exercise Alt+Tab, Win+D, UIA occupancy or browser media controls.')
    return result,exit_code


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--exe',required=True,type=Path)
    parser.add_argument('--report',required=True,type=Path)
    args=parser.parse_args()
    if not args.exe.is_file():parser.error('exact existing EXE required')
    if os.name!='nt':
        data,code={'status':'BLOCKED','reason':'Windows required'},3
    else:
        try:data,code=collect(args.exe.resolve())
        except (OSError,AttributeError,ValueError) as exc:
            data,code={'status':'BLOCKED','reason':type(exc).__name__},3
    args.report.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile('w',encoding='utf-8',dir=args.report.parent,
                                     prefix=args.report.name+'.',delete=False) as f:
        json.dump(data,f,ensure_ascii=False,indent=2);temp=f.name
    os.replace(temp,args.report)
    print(data['status'])
    return code


if __name__=='__main__':raise SystemExit(main())
