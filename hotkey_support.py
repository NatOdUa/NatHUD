"""Configurable RegisterHotKey worker. No Qt, no global keyboard hooks.
All native registration/unregistration and message pumping on one owned thread.
"""
from collections import deque
import threading
import time

MODIFIERS = {'Ctrl': 2, 'Alt': 1, 'Shift': 4, 'Win': 8}
KEYS = {**{chr(n): n for n in range(65, 91)}, **{str(n): 48+n for n in range(10)},
        **{f'F{n}': 111+n for n in range(1, 25) if n != 12},
        'Space': 32, 'Left': 37, 'Up': 38, 'Right': 39, 'Down': 40,
        'Home': 36, 'End': 35, 'PageUp': 33, 'PageDown': 34, 'Grave': 192}
DEFAULT_BINDINGS = {'play_pause':'Ctrl+Shift+Space','next':'Ctrl+Shift+Right',
                    'prev':'Ctrl+Shift+Left','vol_up':'Ctrl+Shift+Up',
                    'vol_down':'Ctrl+Shift+Down','mute':'Ctrl+Shift+M',
                    'cycle_src':'Ctrl+Shift+X','cycle_src_alt':'Ctrl+Shift+Grave',
                    'cycle_src_prev':'','seek_back':'','seek_forward':'','toggle_hud':'',
                    'toggle_mixer':'','cycle_audio_device':'','toggle_mic_mute':'','toggle_dislike':''}
ACTIONS = {k:k for k in DEFAULT_BINDINGS}; ACTIONS['cycle_src_alt']='cycle_src'
LABELS = {'play_pause':'Пауза / воспроизведение','next':'Следующее медиа','prev':'Предыдущее медиа',
          'vol_up':'Громкость +','vol_down':'Громкость −','mute':'Отключить / включить звук',
          'cycle_src':'Следующий источник','cycle_src_alt':'Следующий источник (доп.)',
          'cycle_src_prev':'Предыдущий источник','seek_back':'Перемотка назад','seek_forward':'Перемотка вперёд',
          'toggle_hud':'Показать / скрыть HUD',
          'toggle_mixer':'Открыть / закрыть микшер громкости',
          'cycle_audio_device':'Переключить аудиоустройство',
          'toggle_mic_mute':'Отключить / включить микрофон',
          'toggle_dislike':'Дизлайк / Оценка 1★'}

class BindingError(ValueError): pass

def parse_binding(text):
    if not isinstance(text,str) or len(text)>100: raise BindingError('Некорректное сочетание')
    if not text.strip(): return '',0,0
    parts=[x.strip().casefold() for x in text.split('+')]
    aliases={'control':'ctrl','~':'grave','ё':'grave','`':'grave','←':'left','→':'right','↑':'up','↓':'down','pgup':'pageup','pgdn':'pagedown'}
    parts=[aliases.get(x,x) for x in parts]
    keys={k.casefold():k for k in KEYS}; mods={k.casefold():k for k in MODIFIERS}
    key=keys.get(parts[-1]); chosen=[]
    for part in parts[:-1]:
        m=mods.get(part)
        if m is None or m in chosen: raise BindingError('Неизвестный или повторный модификатор')
        chosen.append(m)
    if key is None: raise BindingError('Клавиша не поддерживается (F12 зарезервирована Windows)')
    if not set(chosen).intersection(('Ctrl','Alt','Win')): raise BindingError('Нужен Ctrl, Alt или Win; обычный набор текста не перехватывается')
    ordered=[k for k in MODIFIERS if k in chosen]
    return '+'.join(ordered+[key]),sum(MODIFIERS[k] for k in ordered),KEYS[key]

def validate_bindings(values):
    if not isinstance(values,dict): raise BindingError('Ожидается словарь сочетаний')
    parsed={}; used={}
    for slot,default in DEFAULT_BINDINGS.items():
        text,mods,vk=parse_binding(values.get(slot,default))
        if vk:
            if (mods,vk) in used: raise BindingError(f'Конфликт: {LABELS[used[mods,vk]]} / {LABELS[slot]} ({text})')
            used[mods,vk]=slot
        parsed[slot]=text
    return parsed

def normalize_bindings(values):
    # Malformed existing config must not unexpectedly register defaults.
    try: return validate_bindings(values if values is not None else {})
    except BindingError: return dict.fromkeys(DEFAULT_BINDINGS,'')

class WinHotkeyAPI:
    def __init__(self):
        import ctypes
        from ctypes import wintypes
        self.ctypes=ctypes;self.msg=wintypes.MSG(); self.u=ctypes.WinDLL('user32',use_last_error=True)
        self.u.RegisterHotKey.argtypes=[wintypes.HWND,ctypes.c_int,wintypes.UINT,wintypes.UINT]
        self.u.RegisterHotKey.restype=wintypes.BOOL
        self.u.UnregisterHotKey.argtypes=[wintypes.HWND,ctypes.c_int];self.u.UnregisterHotKey.restype=wintypes.BOOL
        self.u.PeekMessageW.argtypes=[ctypes.POINTER(wintypes.MSG),wintypes.HWND,wintypes.UINT,wintypes.UINT,wintypes.UINT]
        self.u.PeekMessageW.restype=wintypes.BOOL
    def register(self,hid,mods,vk):
        self.ctypes.set_last_error(0)
        return 0 if self.u.RegisterHotKey(None,hid,mods|0x4000,vk) else (self.ctypes.get_last_error() or -1)
    def unregister(self,hid): self.u.UnregisterHotKey(None,hid)
    def take(self):
        if self.u.PeekMessageW(self.ctypes.byref(self.msg),None,0x0312,0x0312,1): return int(self.msg.wParam)
        return None

class GlobalHotkeyListener:
    def __init__(self,bindings=None,api_factory=WinHotkeyAPI,clock=time.monotonic):
        self._bindings=normalize_bindings(bindings);self._api_factory=api_factory;self._clock=clock
        self._lock=threading.Lock();self._wake=threading.Event();self._enabled=False;self._revision=0
        self._events=deque(maxlen=32);self._status={};self.thread=None
    def _change(self):
        # Called with lock. Existing worker handles reconfiguration; never join in GUI.
        self._revision+=1;self._events.clear();self._status={};self._wake.set()
        if self._enabled and self.thread is None:
            self.thread=threading.Thread(target=self._loop,name='NatHUD global hotkeys',daemon=True);self.thread.start()
    def start(self):
        with self._lock:
            if self._enabled and self.thread is not None:return
            self._enabled=True;self._change()
    def stop(self):
        with self._lock:
            if self._enabled:self._enabled=False;self._change()
    def configure(self,bindings):
        values=validate_bindings(bindings)
        with self._lock:
            self._bindings=values;self._change()
    def status(self):
        with self._lock:return self._enabled,dict(self._status)
    def drain(self):
        with self._lock:
            now=self._clock();out=[a for a,t in self._events if self._enabled and now-t<=1.0];self._events.clear();return out
    def _loop(self):
        api=None;active={};applied=-1;hid=100
        try:
            api=self._api_factory()
            while True:
                with self._lock: revision=self._revision;enabled=self._enabled;bindings=dict(self._bindings)
                if revision!=applied:
                    for old in active:api.unregister(old)
                    active.clear(); status={}
                    # IDs change for each registration, so queued old messages cannot fire a new action.
                    for _ in range(256):
                        if api.take() is None:break
                    if enabled:
                        for slot,text in bindings.items():
                            _,mods,vk=parse_binding(text)
                            if not vk:status[slot]='';continue
                            hid=100+(hid-99)%48000
                            error=api.register(hid,mods,vk)
                            if error==0:active[hid]=ACTIONS[slot];status[slot]='ok'
                            else:status[slot]=f'error:{error}'
                    applied=revision
                    with self._lock:
                        if self._revision!=revision:continue
                        self._status=status
                        if not enabled:self.thread=None;return
                for _ in range(64):
                    key=api.take()
                    if key is None:break
                    action=active.get(key)
                    if action:
                        with self._lock:
                            if self._enabled and self._revision==applied:self._events.append((action,self._clock()))
                self._wake.wait(.025);self._wake.clear()
        except Exception:
            with self._lock:
                if self._enabled:self._status={slot:'error:worker' for slot,text in self._bindings.items() if text}
        finally:
            if api is not None:
                for old in active:
                    try:api.unregister(old)
                    except Exception:pass
            with self._lock:
                if self.thread is threading.current_thread():self.thread=None
