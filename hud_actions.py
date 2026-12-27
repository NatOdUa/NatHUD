"""Extracted menu, pin-style, and preset helpers to keep nathud.pyw maintainable."""
from __future__ import annotations

from qt_compat.QtCore import QPoint
from qt_compat.QtGui import QAction, QCursor
from qt_compat.QtWidgets import QMenu

import browser_bridge
from feishin_navigation import matches_app
from hud_theme import THEMES, get_menu_stylesheet


def build_frame_menu(self, parent_menu=None):
    sub_frame = QMenu("🖼 Рамка и скругление", self)
    if hasattr(self, 'current_theme'):
        sub_frame.setStyleSheet(get_menu_stylesheet(self.current_theme))
    sub_rad = sub_frame.addMenu("🔘 Радиус скругления (Corners)")
    sub_rad.setStyleSheet(sub_frame.styleSheet())
    curr_rad_mode = self.cfg.get('border_radius_mode', 'auto')
    curr_rad_fixed = int(self.cfg.get('border_radius_fixed', 10))
    r_l = self.cfg.get('border_radius_large', 10)
    r_m = self.cfg.get('border_radius_medium', 6)
    r_s = self.cfg.get('border_radius_small', 4)
    act_rad_auto = QAction(f"🔄 Адаптивный (авто: {r_l}px / {r_m}px / {r_s}px)", self)
    act_rad_auto.setCheckable(True)
    act_rad_auto.setChecked(curr_rad_mode == 'auto')
    act_rad_auto.triggered.connect(lambda: self._set_border_radius_mode('auto'))
    sub_rad.addAction(act_rad_auto)
    sub_rad.addSeparator()
    for r_val, r_label in (
        (0, "Прямые углы (0 px)"), (4, "Минимальный (4 px)"), (6, "Компактный (6 px)"),
        (8, "Средний (8 px)"), (10, "Стандартный (10 px)"), (14, "Скругленный (14 px)"),
        (18, "Максимальный (18 px)"),
    ):
        act_r = QAction(r_label, self)
        act_r.setCheckable(True)
        act_r.setChecked(curr_rad_mode == 'fixed' and curr_rad_fixed == r_val)
        act_r.triggered.connect(lambda _, val=r_val: self._set_border_radius_mode('fixed', val))
        sub_rad.addAction(act_r)
    sub_rad.addSeparator()
    act_r_custom = QAction("⚙ Задать свой радиус...", self)
    act_r_custom.triggered.connect(self._dialog_custom_border_radius)
    sub_rad.addAction(act_r_custom)
    act_r_tiers = QAction("⚙ Настроить пороги авто-скругления...", self)
    act_r_tiers.triggered.connect(self._dialog_configure_auto_radii)
    sub_rad.addAction(act_r_tiers)
    sub_frame.addSeparator()
    sub_bw = sub_frame.addMenu("📏 Толщина рамки (Border)")
    sub_bw.setStyleSheet(sub_frame.styleSheet())
    curr_bw = float(self.cfg.get('border_width', 1.0))
    for bw_val, bw_label in (
        (0.0, "Без рамки (0 px)"), (1.0, "Тонкая (1 px) — стандарт"),
        (1.5, "Полуторная (1.5 px)"), (2.0, "Четкая (2 px)"), (3.0, "Толстая (3 px)"),
    ):
        act_b = QAction(bw_label, self)
        act_b.setCheckable(True)
        act_b.setChecked(abs(curr_bw - bw_val) < 0.05)
        act_b.triggered.connect(lambda _, val=bw_val: self._set_border_width(val))
        sub_bw.addAction(act_b)
    sub_bw.addSeparator()
    act_bw_custom = QAction("⚙ Задать свою толщину...", self)
    act_bw_custom.triggered.connect(self._dialog_custom_border_width)
    sub_bw.addAction(act_bw_custom)
    return sub_frame


def show_sessions_menu(self, global_pos=None):
    menu = QMenu(self)
    menu.setStyleSheet(get_menu_stylesheet(self.current_theme if hasattr(self, 'current_theme') else THEMES['tokyo_night']))
    header_act = QAction("🎧 Активные медиа-сессии:", self)
    header_act.setEnabled(False)
    menu.addAction(header_act)
    menu.addSeparator()
    from mpv_support import sanitize_mpv_title
    _cur_mpv = self._mpv_poller.current()
    f_title = sanitize_mpv_title(_cur_mpv.get('metadata'), _cur_mpv.get('media-title'), _cur_mpv.get('path')) or 'Navidrome'
    act_f = QAction(f"🎵 Feishin ({f_title[:28]})", self)
    act_f.setCheckable(True)
    act_f.setChecked(not self.remote_mgr.is_remote_active and getattr(self, '_active_source', 'feishin') == 'feishin')
    act_f.triggered.connect(lambda: self._set_media_source('feishin'))
    menu.addAction(act_f)
    sessions = self.smtc.get_available_sessions() if hasattr(self, 'smtc') and self.smtc else []
    ids = [entry.get('app_id') for entry in sessions]
    binding = self._mpv_poller.current().get('_feishin_smtc_binding')
    for s in sessions:
        if not s.get('app_id') or ids.count(s['app_id']) != 1:
            continue
        if matches_app(s['app_id'], binding):
            continue
        icon = s.get('app_icon', '🌐')
        name = s.get('app_name', 'Медиа')
        track = s.get('title', '')
        label = f"{icon} {name}: {track[:25]}" if track else f"{icon} {name}"
        act_s = QAction(label, self)
        act_s.setCheckable(True)
        act_s.setChecked(getattr(self, '_active_source', '') == 'smtc' and self.smtc.selected_app_id == s['app_id'])
        app_id = s['app_id']
        act_s.triggered.connect(lambda _, aid=app_id: self._select_smtc_app(aid))
        menu.addAction(act_s)
    if self._live_browser_source():
        act_b = menu.addAction('Browser (привязанная вкладка)')
        act_b.setCheckable(True)
        dev = self.remote_mgr.active_device
        act_b.setChecked(bool(self.remote_mgr.is_remote_active and dev and dev.stable_id == browser_bridge.TARGET))
        act_b.triggered.connect(lambda: self._select_remote_target(browser_bridge.TARGET))
    self._add_browser_actions(menu)
    if self.cfg.get('user_plugins_enabled', False):
        pm = getattr(self, '_user_plugin_mgr', None)
        src_plugins = pm.get_source_plugins() if pm is not None else []
        if src_plugins:
            menu.addSeparator()
            active_pid = active_plugin_source_id(self)
            for pinfo in src_plugins:
                act_p = menu.addAction(f"{pinfo.icon} {pinfo.name}", lambda _c=False, pid=pinfo.id: select_plugin_source(self, pid))
                act_p.setCheckable(True)
                act_p.setChecked(active_pid == pinfo.id)
                if pinfo.actions:
                    sub = menu.addMenu(f"{pinfo.icon} {pinfo.name}")
                    sub.setStyleSheet(menu.styleSheet())
                    for ainfo in pinfo.actions:
                        sub.addAction(
                            ainfo['label'],
                            lambda _c=False, pid=pinfo.id, aid=ainfo['id']: dispatch_plugin_command(self, f'custom:{aid}', None, pid),
                        )
    menu.addSeparator()
    act_auto = QAction("⚡ Авто (переключать по звуку)", self)
    act_auto.setCheckable(True)
    act_auto.setChecked(self.media_source == 'auto' and self.smtc.selected_app_id is None)
    act_auto.triggered.connect(lambda: self._reset_to_auto_source())
    menu.addAction(act_auto)
    add_smtc_ignore_menu_actions(self, menu)
    pos = global_pos or QCursor.pos()
    self._localize_menu(menu)
    menu.exec(pos)


def update_pin_style(self):
    acc = self.current_theme.get('accent', '#00f2fe') if hasattr(self, 'current_theme') else '#00f2fe'
    for btn_attr in ('pin_btn', 'card_pin_btn', 'strip_pin_btn'):
        if hasattr(self, btn_attr):
            btn = getattr(self, btn_attr)
            if self.pinned:
                btn.setText("📌")
                self._set_ui_tooltip(btn, "📌 Закреплено поверх всех окон (Клик: открепить)")
                btn.setStyleSheet(
                    f"QPushButton {{ background: rgba(0, 242, 254, 0.35); border: 1.5px solid {acc}; border-radius: 4px; font-size: 11px; padding: 0px; }}"
                    "QPushButton:hover { background: rgba(0, 242, 254, 0.55); }"
                )
            else:
                btn.setText("📍")
                self._set_ui_tooltip(btn, "📍 Обычное окно (Клик: закрепить поверх всех)")
                btn.setStyleSheet(
                    "QPushButton { background: rgba(255, 255, 255, 0.05); border: 1px solid rgba(255, 255, 255, 0.12); border-radius: 4px; font-size: 11px; padding: 0px; }"
                    "QPushButton:hover { background: rgba(255, 255, 255, 0.15); border-color: rgba(255, 255, 255, 0.25); }"
                )
    cp = getattr(self, 'custom_page', None)
    st = getattr(self, 'stack', None)
    if cp is not None and st is not None and st.currentIndex() == 4 and getattr(cp, '_last_state', None):
        cp.apply_state(cp._last_state)


def _populate_remote_menu(self, menu):
    net_enabled = self.cfg.get('network_media_enabled', False)
    if not net_enabled:
        act_turn_on = QAction("📡 Включить сетевые устройства...", self)
        act_turn_on.triggered.connect(self._show_network_device_dialog)
        menu.addAction(act_turn_on)
        return
    is_local = not (hasattr(self, 'remote_mgr') and self.remote_mgr.is_remote_active)
    act_local = QAction("💻 Этот компьютер (Локальный звук)", self)
    act_local.setCheckable(True)
    act_local.setChecked(is_local)
    act_local.triggered.connect(self._select_local_target)
    menu.addAction(act_local)
    menu.addSeparator()
    devices = self.remote_mgr.registry.get_all() if hasattr(self, 'remote_mgr') else []
    active_dev = self.remote_mgr.active_device if hasattr(self, 'remote_mgr') else None
    for dev in devices:
        if dev.protocol == 'browser':
            continue
        is_cur = (active_dev is not None and active_dev.stable_id == dev.stable_id)
        act_dev = QAction(f"[{dev.protocol.upper()}] {dev.display_name}", self)
        act_dev.setCheckable(True)
        act_dev.setChecked(is_cur)
        act_dev.triggered.connect(lambda _, sid=dev.stable_id: self._select_remote_target(sid))
        menu.addAction(act_dev)
    menu.addSeparator()
    act_scan = QAction("🔍 Сканировать сеть", self)
    act_scan.triggered.connect(lambda: self.remote_mgr.scan())
    menu.addAction(act_scan)
    act_cfg = QAction("⚙ Настройки сетевых устройств...", self)
    act_cfg.triggered.connect(self._show_network_device_dialog)
    menu.addAction(act_cfg)


def show_target_menu(self, global_pos=None):
    if global_pos is None:
        sender = self.sender()
        if sender and hasattr(sender, 'mapToGlobal'):
            global_pos = sender.mapToGlobal(QPoint(0, sender.height()))
        else:
            global_pos = self.cursor().pos()
    menu = QMenu(self)
    menu.setStyleSheet(get_menu_stylesheet(self.current_theme))
    _populate_remote_menu(self, menu)
    self._localize_menu(menu)
    menu.exec(global_pos)


def build_network_media_submenu(self, parent_menu):
    sub_net = parent_menu.addMenu("📡 Сетевые устройства")
    sub_net.setStyleSheet(parent_menu.styleSheet())
    _populate_remote_menu(self, sub_net)
    return sub_net


def apply_ui_preset(self, preset_key, save_config_fn):
    self.cfg['ui_preset'] = preset_key
    if preset_key == 'must_have':
        for k in ('btn_visible_repeat', 'btn_visible_ab', 'btn_visible_star', 'btn_visible_dislike', 'btn_visible_lyrics', 'btn_visible_speed', 'btn_visible_source', 'show_cube_corner_buttons'):
            self.cfg[k] = False
        self.cfg['btn_visible_vol'] = True
        self.cfg['btn_visible_cover'] = True
        self._show_toast("⚡ Пресет: Только мастхэв")
    elif preset_key in ('balanced', 'full'):
        for k in ('btn_visible_repeat', 'btn_visible_ab', 'btn_visible_star', 'btn_visible_lyrics', 'btn_visible_speed', 'btn_visible_source', 'btn_visible_vol', 'btn_visible_cover'):
            self.cfg[k] = True
        self.cfg['btn_visible_dislike'] = (preset_key == 'full')
        self.cfg['show_cube_corner_buttons'] = False
        self._show_toast("🎯 Пресет: Адаптивный баланс" if preset_key == 'balanced' else "🎛 Пресет: Все кнопки")
    save_config_fn(self.cfg)
    self._refresh_responsive_layout()


MIXER_MODES = ('off', 'hud', 'tray', 'replace')


def get_audio_mixer_mode(cfg) -> str:
    if not cfg.get('audio_mixer_enabled', False):
        return 'off'
    if cfg.get('replace_volume_osd', False):
        return 'replace'
    if cfg.get('mixer_tray_icon', False):
        return 'tray'
    return 'hud'


def set_audio_mixer_mode(self, mode: str, save_config_fn=None) -> str:
    if mode not in MIXER_MODES:
        mode = 'hud'
    enabled = (mode != 'off')
    self.cfg['audio_mixer_enabled'] = enabled
    self.cfg['mixer_tray_icon'] = mode in ('tray', 'replace')
    self.cfg['replace_volume_osd'] = (mode == 'replace')
    persist = save_config_fn or (lambda c: self._persist_settings() if hasattr(self, '_persist_settings') else None)
    set_audio_mixer_enabled(self, enabled, persist)
    sync_volume_osd(self)
    return mode


def is_audio_mixer_enabled(self) -> bool:
    return bool(self.cfg.get('audio_mixer_enabled', False))


def teardown_audio_mixer(self):
    win = getattr(self, '_audio_mixer_win', None)
    if win is not None:
        try:
            win.close()
            win.deleteLater()
        except Exception:
            pass
        self._audio_mixer_win = None


def set_audio_mixer_enabled(self, enabled: bool, save_config_fn):
    self.cfg['audio_mixer_enabled'] = bool(enabled)
    save_config_fn(self.cfg)
    if not enabled:
        teardown_audio_mixer(self)
    for act_name in ('_tray_mixer_act', '_tray_device_act'):
        act = getattr(self, act_name, None)
        if act is not None:
            act.setVisible(bool(enabled))
    if hasattr(self, '_refresh_responsive_layout'):
        self._refresh_responsive_layout()


def toggle_audio_mixer(self, anchor: str = 'hud', force_open: bool = False):
    """Strictly lazy: does not import mixer_backend or hud_mixer_popover when disabled."""
    if not is_audio_mixer_enabled(self):
        return
    import time
    win = getattr(self, '_audio_mixer_win', None)
    if win is None:
        from hud_mixer_popover import AudioMixerWidget
        win = AudioMixerWidget(self)
        self._audio_mixer_win = win
    if win.isVisible():
        win._last_deact_hide_ts = 0.0
        win._suppress_next_toggle_until = 0.0
        win.hide()
        return
    if not force_open:
        now = time.monotonic()
        suppress_until = float(getattr(win, '_suppress_next_toggle_until', 0.0) or 0.0)
        deact_ts = float(getattr(win, '_last_deact_hide_ts', 0.0) or 0.0)
        if (suppress_until and now <= suppress_until) or (deact_ts and (now - deact_ts) < 0.35):
            win._last_deact_hide_ts = 0.0
            win._suppress_next_toggle_until = 0.0
            return
    win._last_deact_hide_ts = 0.0
    win._suppress_next_toggle_until = 0.0
    try:
        win.show_smart(anchor=anchor)
    except TypeError:
        win.show_smart()


def cycle_audio_device(self):
    """Cycle default playback device on demand and release COM immediately."""
    if not is_audio_mixer_enabled(self):
        return
    from mixer_backend import WinAudioMixerBackend
    backend = WinAudioMixerBackend()
    try:
        dev = backend.cycle_device(self.cfg.get('mixer_hidden_devices', []))
    finally:
        backend.release()
    if dev is not None:
        self._show_toast(f'🔊 {dev.name}')
        win = getattr(self, '_audio_mixer_win', None)
        if win is not None and win.isVisible():
            win.refresh_from_backend()
    else:
        self._show_toast(self.ui('Нет другого аудиоустройства'))


def apply_mixer_preset(self, preset: str, save_config_fn=None):
    if preset not in ('flyout', 'console', 'gamebar', 'strip', 'compact'):
        return
    self.cfg['mixer_preset'] = preset
    if save_config_fn is not None:
        save_config_fn(self.cfg)
    elif hasattr(self, '_persist_settings'):
        self._persist_settings()
    win = getattr(self, '_audio_mixer_win', None)
    if win is not None:
        win.set_preset(preset)


def disable_audio_mixer(self, save_config_fn=None):
    """Turn mixer completely off in 1 click: close, release COM, hide button & tray actions."""
    self.cfg['mixer_tray_icon'] = False
    self.cfg['replace_volume_osd'] = False
    if hasattr(self, '_set_audio_mixer_enabled'):
        self._set_audio_mixer_enabled(False)
    elif save_config_fn is not None:
        set_audio_mixer_enabled(self, False, save_config_fn)
    else:
        set_audio_mixer_enabled(self, False, lambda c: self._persist_settings() if hasattr(self, '_persist_settings') else None)
    sync_volume_osd(self)
    if hasattr(self, '_show_toast'):
        tr = self.ui if hasattr(self, 'ui') else (lambda s: s)
        self._show_toast(tr('Микшер отключён (вернуть: Настройки → Микшер)'))


def build_mixer_mode_submenu(self, parent_menu):
    from qt_compat.QtGui import QActionGroup
    tr = self.ui if hasattr(self, 'ui') else (lambda s: s)
    sub = parent_menu.addMenu(tr('Режим микшера'))
    sub.setStyleSheet(parent_menu.styleSheet())
    grp = QActionGroup(sub)
    grp.setExclusive(True)
    cur = get_audio_mixer_mode(self.cfg)
    for label, mode in (
        ('Выключен', 'off'),
        ('Только в NatHUD (по кнопке)', 'hud'),
        ('В NatHUD + иконка в трее', 'tray'),
        ('Замена стандартного HUD Windows (Win10/11)', 'replace'),
    ):
        act = sub.addAction(tr(label))
        act.setCheckable(True)
        act.setChecked(cur == mode)
        act.setData(mode)
        grp.addAction(act)
        act.triggered.connect(lambda checked, m=mode: set_audio_mixer_mode(self, m) if checked else None)
    return sub


def show_mixer_button_menu(self, global_pos):
    """Right-click menu on the HUD 🎚 mixer button with quick 1-click full disable."""
    from qt_compat.QtWidgets import QMenu
    from hud_theme import get_menu_stylesheet
    tr = self.ui if hasattr(self, 'ui') else (lambda s: s)
    menu = QMenu(self)
    menu.setStyleSheet(get_menu_stylesheet(getattr(self, 'current_theme', {})))
    menu.addAction(tr('🎚 Микшер громкости'), lambda: toggle_audio_mixer(self))
    menu.addAction(tr('🔊 Переключить аудиоустройство'), lambda: cycle_audio_device(self))
    build_mixer_mode_submenu(self, menu)
    if hasattr(self, '_open_organized_settings'):
        menu.addAction(tr('Настройки микшера…'), lambda: self._open_organized_settings())
    if self.cfg.get('replace_volume_osd', False) or self.cfg.get('mixer_tray_icon', False):
        menu.addAction(tr('Вернуть стандартный HUD Windows'), lambda: restore_windows_volume_osd(self))
    menu.addSeparator()
    menu.addAction(tr('Выключить микшер полностью'), lambda: disable_audio_mixer(self))
    menu.exec(global_pos)


def init_optional_extensions(self):
    """Strictly lazy startup hook: imports no extension modules when flags are False."""
    if self.cfg.get('replace_volume_osd', False) or self.cfg.get('mixer_tray_icon', False):
        sync_volume_osd(self)
    if self.cfg.get('user_plugins_enabled', False):
        sync_user_plugins(self)
    if self.cfg.get('dynamic_pill_enabled', False) or self.cfg.get('smart_dodge_enabled', False) or int(self.cfg.get('idle_autohide_sec', 0) or 0) > 0:
        sync_hud_polish(self)
    if self.cfg.get('edge_dock_enabled', False) and self.cfg.get('edge_dock_saved_side', ''):
        dc = getattr(self, '_dock_ctrl', None)
        if dc is not None:
            dc.restore_saved()
    if self.cfg.get('auto_windows_theme', False):
        sync_effective_theme_state(self)
    if self.cfg.get('auto_ducking_enabled', False):
        sync_auto_ducking(self)


def sync_auto_ducking(self):
    want = bool(self.cfg.get('auto_ducking_enabled', False))
    ctrl = getattr(self, '_auto_ducking_ctrl', None)
    if not want:
        if ctrl is not None:
            ctrl.apply_config()
        return
    if ctrl is None:
        from hud_extras import AutoDuckingController
        ctrl = AutoDuckingController(self)
        self._auto_ducking_ctrl = ctrl
    ctrl.apply_config()


def teardown_auto_ducking(self):
    ctrl = getattr(self, '_auto_ducking_ctrl', None)
    if ctrl is not None:
        try:
            ctrl.teardown()
        except Exception:
            pass
        self._auto_ducking_ctrl = None


def get_sleep_timer(self):
    ctrl = getattr(self, '_sleep_timer_ctrl', None)
    if ctrl is None:
        from hud_extras import SleepTimerController
        ctrl = SleepTimerController(self)
        self._sleep_timer_ctrl = ctrl
    return ctrl


def teardown_sleep_timer(self):
    ctrl = getattr(self, '_sleep_timer_ctrl', None)
    if ctrl is not None:
        try:
            ctrl.teardown()
        except Exception:
            pass
        self._sleep_timer_ctrl = None


def build_sleep_timer_submenu(self, parent_menu):
    from hud_theme import get_menu_stylesheet
    tr = self.ui if hasattr(self, 'ui') else (lambda s: s)
    sub = parent_menu.addMenu(tr('🌙 Таймер сна'))
    sub.setStyleSheet(parent_menu.styleSheet() or get_menu_stylesheet(getattr(self, 'current_theme', {})))
    def _populate():
        sub.clear()
        for mins, label in ((15, '15 мин'), (30, '30 мин'), (45, '45 мин'), (60, '60 мин')):
            sub.addAction(tr(label), lambda _c=False, m=mins: get_sleep_timer(self).start(m))
        existing = getattr(self, '_sleep_timer_ctrl', None)
        if existing is not None and existing.is_active():
            sub.addSeparator()
            rem_m = max(1, (existing.remaining_seconds() + 59) // 60)
            unit = tr('15 мин').replace('15', '').strip() or 'm'
            sub.addAction(f"{tr('⏹ Отменить таймер')} ({rem_m} {unit})", lambda: existing.cancel())
    sub.aboutToShow.connect(_populate)
    _populate()
    return sub


def copy_theme_share_code(self):
    from qt_compat.QtWidgets import QApplication
    from hud_extras import encode_share_code
    from hud_theme import DEFAULT_CUSTOM_THEME
    tr = self.ui if hasattr(self, 'ui') else (lambda s: s)
    cur = dict(getattr(self, 'current_theme', {}) or DEFAULT_CUSTOM_THEME)
    # Build clean hex palette (skip rgba glass bases by falling back to DEFAULT_CUSTOM_THEME)
    payload = {'name': str(cur.get('name') or 'NatHUD Theme')[:40]}
    for k, dv in DEFAULT_CUSTOM_THEME.items():
        if k == 'name':
            continue
        v = str(cur.get(k) or dv).strip()
        payload[k] = v if v.startswith('#') and len(v) == 7 else dv
    code = encode_share_code('theme', payload)
    cb = QApplication.clipboard()
    if cb is not None:
        cb.setText(code)
    if hasattr(self, '_show_toast'):
        self._show_toast(tr('Код темы скопирован в буфер'))
    return code


def import_theme_share_code(self):
    from qt_compat.QtWidgets import QInputDialog
    from hud_extras import decode_share_code
    tr = self.ui if hasattr(self, 'ui') else (lambda s: s)
    text, ok = QInputDialog.getText(self, 'NatHUD', tr('Вставьте код NATHUD1:...:'))
    if not ok or not (text or '').strip():
        return False
    try:
        kind, data = decode_share_code(text)
        if kind != 'theme':
            raise ValueError('Not a theme code')
    except Exception:
        if hasattr(self, '_show_toast'):
            self._show_toast(tr('Неверный код темы'))
        return False
    if hasattr(self, 'save_custom_theme'):
        self.save_custom_theme(data)
    if hasattr(self, '_show_toast'):
        self._show_toast(tr('Тема импортирована и применена'))
    return True


def sync_hud_polish(self):
    want = bool(
        self.cfg.get('dynamic_pill_enabled', False)
        or self.cfg.get('smart_dodge_enabled', False)
        or int(self.cfg.get('idle_autohide_sec', 0) or 0) > 0
    )
    ctrl = getattr(self, '_hud_polish_ctrl', None)
    if not want:
        if ctrl is not None:
            ctrl.apply_config()
        return
    if ctrl is None:
        from hud_polish import HudPolishController
        ctrl = HudPolishController(self)
        self._hud_polish_ctrl = ctrl
    ctrl.apply_config()


def notify_playback_view_state(self, title: str, is_playing: bool):
    """Lightweight hook from renderer for marquee, track-change peek & idle auto-hide."""
    marquee_on = bool(self.cfg.get('enable_title_marquee', False))
    for attr in ('strip_title_lbl', 'title_lbl', 'card_title_lbl'):
        lbl = getattr(self, attr, None)
        if lbl is not None and hasattr(lbl, 'set_marquee_enabled'):
            lbl.set_marquee_enabled(marquee_on)
            lbl.set_marquee_playing(bool(is_playing))
    t_str = str(title or '').strip()
    prev_t = getattr(self, '_last_peek_track_title', None)
    self._last_peek_track_title = t_str
    if t_str and prev_t is not None and t_str != prev_t:
        dc = getattr(self, '_dock_ctrl', None)
        if dc is not None and dc.side:
            dc.notify_track_change()
        pc = getattr(self, '_hud_polish_ctrl', None)
        if pc is not None:
            pc.notify_track_change()
    pc = getattr(self, '_hud_polish_ctrl', None)
    if pc is not None:
        pc.update_playback_activity(bool(is_playing))
    elif int(self.cfg.get('idle_autohide_sec', 0) or 0) > 0:
        sync_hud_polish(self)
        pc = getattr(self, '_hud_polish_ctrl', None)
        if pc is not None:
            pc.update_playback_activity(bool(is_playing))


def teardown_hud_polish(self):
    ctrl = getattr(self, '_hud_polish_ctrl', None)
    if ctrl is not None:
        try:
            ctrl.teardown()
        except Exception:
            pass
        self._hud_polish_ctrl = None


def sync_volume_osd(self):
    want = bool(self.cfg.get('replace_volume_osd', False) or self.cfg.get('mixer_tray_icon', False))
    ctrl = getattr(self, '_volume_osd_ctrl', None)
    if not want:
        if ctrl is not None:
            ctrl.restore_windows_default()
        return
    if ctrl is None:
        from volume_osd_hook import VolumeOsdController
        ctrl = VolumeOsdController(self)
        self._volume_osd_ctrl = ctrl
    ctrl.apply_config()


def restore_windows_volume_osd(self, save_config_fn=None):
    self.cfg['replace_volume_osd'] = False
    self.cfg['mixer_tray_icon'] = False
    if save_config_fn is not None:
        save_config_fn(self.cfg)
    elif hasattr(self, '_persist_settings'):
        self._persist_settings()
    ctrl = getattr(self, '_volume_osd_ctrl', None)
    if ctrl is not None:
        ctrl.restore_windows_default()
    if hasattr(self, '_show_toast'):
        tr = self.ui if hasattr(self, 'ui') else (lambda s: s)
        self._show_toast(tr('Восстановлен стандартный HUD громкости Windows'))


def teardown_volume_osd(self):
    ctrl = getattr(self, '_volume_osd_ctrl', None)
    if ctrl is not None:
        try:
            ctrl.teardown()
        except Exception:
            pass
        self._volume_osd_ctrl = None


def sync_user_plugins(self):
    if not self.cfg.get('user_plugins_enabled', False):
        teardown_user_plugins(self)
        self.cfg['active_plugin_source'] = ''
        return None
    pm = getattr(self, '_user_plugin_mgr', None)
    if pm is None:
        from user_plugins import PluginManager, plugins_root_dir
        cfg_path = getattr(self, '_config_path', None)
        if not cfg_path:
            import nathud as _nh
            cfg_path = getattr(_nh, 'CONFIG_PATH', '')
        pm = PluginManager(
            plugins_root_dir(cfg_path),
            toast_cb=(lambda m: self._show_toast(m)) if hasattr(self, '_show_toast') else None,
        )
        self._user_plugin_mgr = pm
    pm.sync_from_config(self.cfg)
    active = str(self.cfg.get('active_plugin_source') or '')
    if active and pm.get_plugin(active) is None:
        self.cfg['active_plugin_source'] = ''
    return pm


def teardown_user_plugins(self):
    pm = getattr(self, '_user_plugin_mgr', None)
    if pm is not None:
        try:
            pm.unload_all()
        except Exception:
            pass
        self._user_plugin_mgr = None


def teardown_all_extensions(self):
    teardown_audio_mixer(self)
    teardown_volume_osd(self)
    teardown_user_plugins(self)
    teardown_hud_polish(self)
    teardown_auto_ducking(self)
    teardown_sleep_timer(self)


def active_plugin_source_id(self) -> str:
    if not self.cfg.get('user_plugins_enabled', False):
        return ''
    pid = str(self.cfg.get('active_plugin_source') or '')
    if not pid:
        return ''
    pm = getattr(self, '_user_plugin_mgr', None)
    if pm is None or not any(p.id == pid for p in pm.get_source_plugins()):
        return ''
    return pid


def get_plugin_source_state(self, plugin_id: str) -> dict:
    pm = getattr(self, '_user_plugin_mgr', None)
    if pm is None or not plugin_id:
        return {'connected': False}
    return pm.get_source_state(plugin_id)


def select_plugin_source(self, plugin_id: str):
    if not self.cfg.get('user_plugins_enabled', False):
        return
    pm = getattr(self, '_user_plugin_mgr', None)
    if pm is None:
        return
    info = pm.get_plugin(plugin_id)
    if info is None:
        return
    if hasattr(self, 'remote_mgr') and self.remote_mgr.is_remote_active:
        self._select_local_target()
    self.cfg['active_plugin_source'] = plugin_id
    if hasattr(self, '_persist_settings'):
        self._persist_settings()
    if hasattr(self, '_show_toast'):
        self._show_toast(f"{info.icon} {info.name}")


def dispatch_plugin_command(self, action: str, value=None, plugin_id: str = ''):
    pid = plugin_id or active_plugin_source_id(self)
    pm = getattr(self, '_user_plugin_mgr', None)
    if not pid or pm is None:
        return False

    def _done(ok: bool, msg: str):
        if msg and hasattr(self, '_show_toast'):
            self._show_toast(msg)
        elif not ok and hasattr(self, '_show_toast'):
            tr = self.ui if hasattr(self, 'ui') else (lambda s: s)
            self._show_toast(tr('Ошибка команды плагина'))

    return pm.dispatch_command(pid, action, value, callback=_done)


def toggle_follow_taskbar(self, checked: bool, save_config_fn):
    import fullscreen_mode
    self.cfg['fullscreen_behavior'] = 'follow_taskbar' if checked else 'keep'
    save_config_fn(self.cfg)
    fullscreen_mode.apply_fullscreen_tick(self)
    tr = self.ui if hasattr(self, 'ui') else (lambda s: s)
    if hasattr(self, '_show_toast'):
        self._show_toast(tr('Только с панелью задач' if checked else 'Скрытие без панели задач: выкл'))


def open_support_dialog(self):
    from nat_support_dialog import NatSupportDialog
    NatSupportDialog(self, getattr(self, 'current_lang', 'ru'), self.current_theme, self.t).exec()


def open_about_dialog(self, icon_path: str):
    from hud_dialogs import NatAboutDialog
    NatAboutDialog(self, lang=getattr(self, 'current_lang', 'ru'), icon_path=icon_path, cfg=self.cfg).exec()


def open_smart_launch_dialog(self, icon_path: str, save_config_fn, autostart_get, autostart_set):
    from hud_dialogs import NatSmartLaunchDialog
    dlg = NatSmartLaunchDialog(self, cfg=self.cfg, icon_path=icon_path, on_save=save_config_fn, autostart_get=autostart_get, autostart_set=autostart_set)
    if dlg.exec() and hasattr(self, '_show_toast'):
        self._show_toast("🎯 Настройки триггеров сохранены")


def open_button_config_dialog(self, icon_path: str, save_config_fn):
    from hud_dialogs import NatButtonConfigDialog
    dlg = NatButtonConfigDialog(self, cfg=self.cfg, icon_path=icon_path, on_save=save_config_fn)
    if dlg.exec():
        if hasattr(self, '_refresh_responsive_layout'):
            self._refresh_responsive_layout()
        if hasattr(self, '_show_toast'):
            self._show_toast("🎛 Настройки кнопок сохранены")


def open_custom_theme_dialog(self, cur_custom):
    from hud_dialogs import CustomThemeDialog
    CustomThemeDialog(self, cur_custom).exec()


def dialog_configure_auto_radii(self, save_config_fn):
    from hud_dialogs import AutoRadiiDialog
    AutoRadiiDialog(self, on_save=save_config_fn).exec()


def handle_xbutton_press(self, btn) -> bool:
    if not self.cfg.get('mouse_xbtn_nav', True):
        return False
    from qt_compat.QtCore import Qt
    if btn == Qt.MouseButton.BackButton:
        self._on_prev_clicked()
        return True
    if btn == Qt.MouseButton.ForwardButton:
        self._on_next_clicked()
        return True
    return False


def resolve_middle_click_action(cfg) -> str:
    val = cfg.get('middle_click_action')
    if val in ('source', 'next', 'play_pause', 'mute', 'off'):
        return val
    return 'source' if cfg.get('middle_click_source', True) else 'off'


def run_middle_click_action(self) -> bool:
    act = resolve_middle_click_action(self.cfg)
    if act == 'source':
        self._cycle_active_source()
        return True
    if act == 'next':
        self._on_next_clicked()
        return True
    if act == 'play_pause':
        self._toggle_play_pause()
        return True
    if act == 'mute':
        self._toggle_mute()
        return True
    return False


def resolve_left_click_action(cfg) -> str:
    val = cfg.get('left_click_action')
    return val if val in ('off', 'prev', 'next', 'play_pause') else 'off'


def run_left_click_action(self) -> bool:
    act = resolve_left_click_action(self.cfg)
    if act == 'prev':
        self._on_prev_clicked()
        return True
    if act == 'next':
        self._on_next_clicked()
        return True
    if act == 'play_pause':
        self._toggle_play_pause()
        return True
    return False


def handle_left_press(self, e) -> bool:
    from qt_compat.QtCore import Qt
    mods = e.modifiers()
    gpos = e.globalPosition().toPoint()
    self._left_press_origin = gpos
    self._left_drag_moved = False
    self._left_click_armed = (
        mods == Qt.KeyboardModifier.NoModifier
        and resolve_left_click_action(self.cfg) != 'off'
    )
    if not getattr(self, 'lock_position', False) and not self._taskbar_widget_active():
        self._drag_pos = gpos - self.pos()
    else:
        self._drag_pos = None
    if self._left_click_armed:
        e.accept()
        return True
    return False


def _drag_threshold() -> int:
    from qt_compat.QtWidgets import QApplication
    return QApplication.startDragDistance() if QApplication.instance() is not None else 10


def handle_left_move(self, e) -> bool:
    from qt_compat.QtCore import Qt
    has_left = bool(e.buttons() & Qt.MouseButton.LeftButton)
    thresh = _drag_threshold()
    if getattr(self, '_left_click_armed', False) and has_left:
        origin = getattr(self, '_left_press_origin', None)
        if origin is not None and (e.globalPosition().toPoint() - origin).manhattanLength() >= thresh:
            self._left_click_armed = False
    if getattr(self, 'lock_position', False) or self._taskbar_widget_active():
        return False
    drag_pos = getattr(self, '_drag_pos', None)
    if drag_pos is not None and has_left:
        cursor = e.globalPosition().toPoint()
        origin = getattr(self, '_left_press_origin', cursor)
        if not getattr(self, '_left_drag_moved', False) and (cursor - origin).manhattanLength() < thresh:
            return True
        self._left_drag_moved = True
        self._left_click_armed = False
        if not getattr(self, '_is_dragging_window', False):
            self._is_dragging_window = True
            sync_effective_theme_state(self)
        if getattr(self, '_docked_side', None):
            self._clear_dock()
        self.move(self._snap_drag_position(cursor - drag_pos, cursor))
        return True
    return False


def handle_left_release(self, e) -> bool:
    from qt_compat.QtCore import Qt
    armed = bool(getattr(self, '_left_click_armed', False))
    origin = getattr(self, '_left_press_origin', None)
    moved = (
        getattr(self, '_drag_pos', None) is not None
        and bool(getattr(self, '_left_drag_moved', False))
        and not getattr(self, 'lock_position', False)
    )
    self._left_click_armed = False
    self._drag_pos = None
    self._left_drag_moved = False
    self._left_press_origin = None
    if moved:
        self._is_dragging_window = False
        sync_effective_theme_state(self)
        if hasattr(self, '_persist_timer'):
            self._persist_timer.stop()
        self._check_edge_dock(e.globalPosition().toPoint())
        self._persist_geometry()
        return False
    if armed and getattr(self, '_custom_editor_step', 0) != 2 and e.modifiers() == Qt.KeyboardModifier.NoModifier:
        if origin is not None and hasattr(e, 'globalPosition'):
            if (e.globalPosition().toPoint() - origin).manhattanLength() >= _drag_threshold():
                return False
        if run_left_click_action(self):
            e.accept()
            return True
    return False


def resolve_double_click_action(cfg) -> str:
    val = cfg.get('double_click_action', 'play_pause')
    return val if val in ('play_pause', 'mute', 'next', 'prev', 'source', 'off') else 'play_pause'


def run_double_click_action(self) -> bool:
    act = resolve_double_click_action(self.cfg)
    if act == 'play_pause':
        self._toggle_play_pause()
        return True
    if act == 'mute':
        self._toggle_mute()
        return True
    if act == 'next':
        self._on_next_clicked()
        return True
    if act == 'prev':
        self._on_prev_clicked()
        return True
    if act == 'source':
        self._cycle_active_source()
        return True
    return False


def handle_left_double_click(self, e) -> bool:
    from qt_compat.QtCore import Qt
    from hud_geometry import next_preset
    if getattr(self, '_custom_editor_step', 0) == 2:
        e.accept()
        return True
    self._left_click_armed = False
    if e.modifiers() == Qt.KeyboardModifier.NoModifier:
        if not getattr(self, 'lock_size', False) and not self._taskbar_widget_active():
            target = next_preset(
                self.width(),
                self.height(),
                self.cfg.get('double_click_mode', 'off'),
                self.cfg.get('double_click_preset'),
                self.cfg.get('double_click_alternate'),
            )
            if target:
                self._set_preset_size(*target)
                e.accept()
                return True
        run_double_click_action(self)
    e.accept()
    return True


def should_right_click_next(self, mods) -> bool:
    from qt_compat.QtCore import Qt
    return self.cfg.get('right_click_action', 'menu') == 'next' and mods == Qt.KeyboardModifier.NoModifier


def open_hud_menu_from_button(self, btn):
    from qt_compat.QtCore import QPoint
    menu = __import__('hud_context_menu').build_hud_context_menu(self, support_cb=self._open_support_dialog)
    pos = btn.mapToGlobal(QPoint(0, btn.height()))
    menu.exec(pos)
    menu.deleteLater()


def toggle_shortcuts_popup(self, anchor_btn=None):
    import time
    pop = getattr(self, '_shortcuts_popup', None)
    if pop is not None and pop.isVisible():
        pop.hide()
        return
    if pop is not None and (time.monotonic() - getattr(pop, '_last_deactivated_at', 0.0)) < 0.25:
        return
    if pop is None:
        pop = __import__('hud_shortcuts_popup').build_shortcuts_popup(self)
        self._shortcuts_popup = pop
    pop.show_near(anchor_btn)


def show_help_button_menu(self, global_pos):
    from qt_compat.QtWidgets import QMenu
    from hud_theme import get_menu_stylesheet
    tr = self.ui if hasattr(self, 'ui') else (lambda s: s)
    menu = QMenu(self)
    menu.setStyleSheet(get_menu_stylesheet(getattr(self, 'current_theme', {})))
    menu.addAction(tr('Шпаргалка управления'), lambda: toggle_shortcuts_popup(self))
    if hasattr(self, '_open_organized_settings'):
        menu.addAction(tr('Настройки кнопок и мыши…'), lambda: self._open_organized_settings('Мышь'))
    menu.addSeparator()
    if hasattr(self, '_toggle_button_visible'):
        menu.addAction(tr('Скрыть кнопку «?»'), lambda: self._toggle_button_visible('btn_visible_help', False))
    menu.exec(global_pos)
    menu.deleteLater()


def add_follow_taskbar_menu_action(self, menu, save_config_fn):
    import sys
    act = menu.addAction('Скрывать без панели задач (игры / фуллскрин)')
    act.setCheckable(True)
    act.setEnabled(sys.platform == 'win32')
    act.setChecked(self.cfg.get('fullscreen_behavior', 'keep') == 'follow_taskbar')
    act.triggered.connect(lambda checked: toggle_follow_taskbar(self, checked, save_config_fn))
    menu.aboutToShow.connect(lambda: act.setChecked(self.cfg.get('fullscreen_behavior', 'keep') == 'follow_taskbar'))
    return act


def toggle_cover_preview(self):
    """Lazy 280x280 rounded cover art preview popup (closes on click/Esc/blur)."""
    from qt_compat.QtCore import Qt, QEvent
    from qt_compat.QtWidgets import QFrame, QLabel, QVBoxLayout, QWidget
    from hud_render import create_default_cover_pixmap, make_rounded_pixmap

    pop = getattr(self, '_cover_preview_popup', None)
    if pop is not None and pop.isVisible():
        pop.hide()
        return

    if pop is None:
        class _CoverPreviewPopup(QWidget):
            def __init__(self, ctrl):
                super().__init__(None)
                self.ctrl = ctrl
                self.setWindowFlags(
                    Qt.WindowType.Tool
                    | Qt.WindowType.FramelessWindowHint
                    | Qt.WindowType.WindowStaysOnTopHint
                )
                self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
                outer = QVBoxLayout(self)
                outer.setContentsMargins(0, 0, 0, 0)
                self.card = QFrame(self)
                self.card.setObjectName('CoverPreviewCard')
                lay = QVBoxLayout(self.card)
                lay.setContentsMargins(10, 10, 10, 10)
                lay.setSpacing(6)
                self.img = QLabel()
                self.img.setAlignment(Qt.AlignmentFlag.AlignCenter)
                self.img.setFixedSize(260, 260)
                self.title = QLabel('')
                self.title.setAlignment(Qt.AlignmentFlag.AlignCenter)
                self.title.setWordWrap(True)
                self.artist = QLabel('')
                self.artist.setAlignment(Qt.AlignmentFlag.AlignCenter)
                self.artist.setWordWrap(True)
                lay.addWidget(self.img)
                lay.addWidget(self.title)
                lay.addWidget(self.artist)
                outer.addWidget(self.card)

            def mousePressEvent(self, _e):
                self.hide()

            def keyPressEvent(self, e):
                if e.key() == Qt.Key.Key_Escape:
                    self.hide()
                    e.accept()
                    return
                super().keyPressEvent(e)

            def changeEvent(self, e):
                if e.type() == QEvent.Type.WindowDeactivate and self.isVisible():
                    self.hide()
                super().changeEvent(e)

        pop = _CoverPreviewPopup(self)
        self._cover_preview_popup = pop

    t = getattr(self, 'current_theme', {}) or {}
    pop.card.setStyleSheet(
        f"#CoverPreviewCard {{ background: {t.get('surface', '#171826')}; "
        f"border: 1px solid {t.get('accent', '#7aa2f7')}; border-radius: 12px; }}"
        f"QLabel {{ color: {t.get('text', '#eef2ff')}; background: transparent; border: none; }}"
    )
    pix = getattr(self, '_current_full_pixmap', None)
    if pix is not None and not pix.isNull():
        pop.img.setPixmap(make_rounded_pixmap(pix, 260, 10, self.devicePixelRatioF()))
    else:
        pop.img.setPixmap(create_default_cover_pixmap(260, 10, self.devicePixelRatioF()))
    st = getattr(self, '_last_rendered_state', None) or {}
    pop.title.setText(str(st.get('title') or getattr(self, '_current_title', '') or 'NatHUD'))
    pop.artist.setText(str(st.get('artist') or getattr(self, '_current_artist', '') or ''))
    pop.artist.setStyleSheet(f"color: {t.get('text_muted', '#8893b8')}; font-size: 11px;")
    pop.title.setStyleSheet(f"color: {t.get('text', '#eef2ff')}; font-size: 12px; font-weight: bold;")
    pop.adjustSize()
    scr = self.screen() or __import__('qt_compat.QtWidgets', fromlist=['QApplication']).QApplication.primaryScreen()
    if scr is not None:
        ag = scr.availableGeometry()
        x = max(ag.left() + 8, min(self.x() + (self.width() - pop.width()) // 2, ag.right() - pop.width() - 8))
        y = self.y() - pop.height() - 8
        if y < ag.top() + 8:
            y = min(ag.bottom() - pop.height() - 8, self.y() + self.height() + 8)
        pop.move(x, y)
    pop.show()
    pop.raise_()
    pop.activateWindow()


def handle_cover_click(self):
    """Handle LMB click on cover art across Wide, Card, and Strip layouts."""
    action = str(self.cfg.get('cover_click_action', 'focus') or 'focus')
    if action == 'off':
        return
    if action == 'toggle_cover':
        self._toggle_show_cover()
        return
    if action == 'preview':
        toggle_cover_preview(self)
        return
    # Default: focus the active player window, falling back to cover preview
    hint = ''
    smtc = getattr(self, 'smtc', None) or getattr(self, 'smtc_ctrl', None)
    if smtc is not None:
        st = smtc.get_state() or {}
        hint = str(st.get('app_id') or st.get('app_name') or '')
    if not hint:
        hint = str(getattr(self, '_active_app_name', '') or '')
    from win_backdrop import focus_window_for_app
    if not focus_window_for_app(hint):
        toggle_cover_preview(self)


def toggle_mic_mute(self):
    """Lazy-load WASAPI backend to toggle default microphone mute and show toast."""
    try:
        from mixer_backend import WinAudioMixerBackend
        backend = WinAudioMixerBackend()
        try:
            muted = backend.toggle_mic_mute()
        finally:
            backend.release()
        if muted is None:
            self._show_toast('Микрофон не найден')
        else:
            self._show_toast('🎙 Микрофон выключен' if muted else '🎙 Микрофон включён')
        mw = getattr(self, '_audio_mixer_win', None)
        if mw is not None and mw.isVisible():
            mw.refresh_from_backend()
    except Exception:
        self._show_toast('Микрофон не найден')


def set_smtc_ignored_apps(self, apps):
    """Normalize, persist, and immediately push SMTC ignore list to SmtcController."""
    clean = []
    seen = set()
    for item in apps or ():
        s = str(item or '').strip()
        low = s.casefold()
        if s and low not in seen:
            seen.add(low)
            clean.append(s)
    self.cfg['smtc_ignored_apps'] = clean
    smtc = getattr(self, 'smtc', None) or getattr(self, 'smtc_ctrl', None)
    if smtc is not None and hasattr(smtc, 'set_ignored_apps'):
        smtc.set_ignored_apps(clean)
    if hasattr(self, '_persist_settings'):
        self._persist_settings()
    return clean


def add_smtc_ignore_menu_actions(self, menu):
    """Append 1-click SMTC blacklist/restore entries to the source switcher menu."""
    tr = self.ui if hasattr(self, 'ui') else (lambda s: s)
    ignored = list(self.cfg.get('smtc_ignored_apps') or [])
    cur_name = ''
    cur_id = ''
    smtc = getattr(self, 'smtc', None) or getattr(self, 'smtc_ctrl', None)
    if smtc is not None:
        st = smtc.get_state() or {}
        if st.get('has_session'):
            cur_id = str(st.get('app_id') or '')
            cur_name = str(st.get('app_name') or cur_id)
    if cur_name or ignored:
        menu.addSeparator()
    if cur_name:
        target = cur_name or cur_id
        def _ignore_cur():
            cur_list = list(self.cfg.get('smtc_ignored_apps') or [])
            cur_list.append(target)
            set_smtc_ignored_apps(self, cur_list)
            self._show_toast(f"{tr('Игнорируется')}: {target}")
        menu.addAction(f"🚫 {tr('Игнорировать')}: {target}", _ignore_cur)
    if ignored:
        sub = menu.addMenu(f"{tr('Восстановить игнорируемые')} ({len(ignored)})")
        sub.setStyleSheet(menu.styleSheet())
        for name in ignored:
            def _restore(_c=False, n=name):
                nxt = [x for x in (self.cfg.get('smtc_ignored_apps') or []) if x.casefold() != n.casefold()]
                set_smtc_ignored_apps(self, nxt)
                self._show_toast(f"{tr('Восстановлен')}: {n}")
            sub.addAction(name, _restore)
        sub.addSeparator()
        sub.addAction(tr('Очистить список'), lambda: (set_smtc_ignored_apps(self, []), self._show_toast(tr('Список очищен'))))


def toggle_dislike(self):
    """Toggle 1-star rating / dislike via active browser target, Feishin Remote, or Navidrome."""
    from music_support import SingleFlight, NavidromeClient, toggle_confirmed_dislike
    from feishin_remote import feishin_remote_toggle_dislike
    from network_media.models import Capability, Command, ConnectionState
    if hasattr(self, 'remote_mgr') and self.remote_mgr.is_remote_active:
        snap = self.remote_mgr.last_snapshot
        if (snap and snap.connection_state == ConnectionState.READY and not snap.is_stale
                and Capability.DISLIKE in snap.capabilities and type(snap.disliked) is bool):
            self.remote_mgr.dispatch(Command(
                target_id=snap.target_id, action='set_dislike',
                args={'disliked': not snap.disliked},
                generation=snap.generation, session_id=snap.session_id,
            ))
        return
    identity = getattr(self, '_dislike_identity', None) or getattr(self, '_star_identity', None)
    if self._command_source() != 'feishin' or not identity or identity[0] != 'feishin' or not self._local_target_key():
        return
    self._dislike_identity = identity
    job = getattr(self, '_dislike_job', None)
    if job is None:
        job = SingleFlight()
        self._dislike_job = job
    cur_rating = int(getattr(self, '_dislike_rating', 1 if getattr(self, '_disliked', False) else 0) or 0)
    desired = 0 if cur_rating == 1 else 1
    remote_id = getattr(self, '_remote_dislike_song_id', None) or getattr(self, '_remote_star_song_id', None)
    if remote_id and self.cfg.get('feishin_native_volume', False):
        if job.busy:
            self._show_toast("👎 Запрос уже выполняется")
            return
        epoch = self._local_nav_epoch
        valid = lambda: self._local_nav_epoch == epoch and getattr(self, '_dislike_identity', None) == identity
        meta, mt = getattr(self, '_feishin_remote_star_meta', (None, ''))
        port = int(self.cfg.get('feishin_remote_port', 4333))
        job.submit(
            ('toggle_remote', identity),
            lambda: feishin_remote_toggle_dislike(port, remote_id, desired, meta, mt, valid, clear_favorite=True),
        )
        return
    client = NavidromeClient(dict(self.cfg))
    if not identity or not client.configured:
        self._show_toast("👎 Настройте Navidrome или выберите трек")
        return
    if job.busy:
        self._show_toast("👎 Запрос уже выполняется")
        return
    src, _app_id, song_id, title, artist, _, _, album, duration = identity
    if src == 'feishin' and not song_id:
        self._show_toast("👎 Трек не связан с настроенным Navidrome")
        return
    epoch = self._local_nav_epoch
    valid = lambda: self._local_nav_epoch == epoch and getattr(self, '_dislike_identity', None) == identity
    if job.submit(('toggle', identity), toggle_confirmed_dislike, client, song_id, title, artist, album, duration, valid, True):
        self._show_toast("👎 Синхронизация оценки 1★...")


def _apply_dislike_success(self, rating_val: int, *, show_toast: bool = True, auto_skip: bool = False):
    disliked = (int(rating_val or 0) == 1)
    self._dislike_rating = int(rating_val or 0)
    self._disliked = disliked
    if disliked and getattr(self, '_starred', False):
        self._starred = False
        if hasattr(self, '_update_star_btn'):
            self._update_star_btn()
    if show_toast:
        self._show_toast("👎 Оценка 1★ (дизлайк)" if disliked else "👎 Дизлайк снят")
    if disliked and auto_skip and self.cfg.get('dislike_auto_skip', False):
        try:
            from qt_compat.QtCore import QTimer
            QTimer.singleShot(150, self._on_next_clicked)
        except Exception:
            self._on_next_clicked()


def sync_dislike_state(self, identity):
    """Synchronize 1-star/dislike state from live Feishin WS watcher or Navidrome."""
    import time
    from music_support import SingleFlight, NavidromeClient
    from feishin_remote import feishin_remote_rating_state
    job = getattr(self, '_dislike_job', None)
    if job is None:
        job = SingleFlight()
        self._dislike_job = job
    if identity != getattr(self, '_dislike_identity', None):
        self._dislike_identity = identity
        self._disliked = False
        self._dislike_rating = 0
        self._dislike_checked = False
        self._remote_dislike_tried = False
        self._remote_dislike_song_id = None
        self._dislike_retry_after = 0.0
    result = job.take()
    if result is not None:
        (operation, result_identity), value = result
        if result_identity == identity:
            if operation == 'check_remote':
                if isinstance(value, tuple) and len(value) == 2:
                    self._remote_dislike_song_id = value[0]
                    self._dislike_rating = int(value[1] or 0)
                    self._disliked = (self._dislike_rating == 1)
                    self._dislike_checked = True
                else:
                    self._remote_dislike_song_id = None
                    self._remote_dislike_tried = True
                    if not NavidromeClient(self.cfg).configured:
                        self._dislike_retry_after = time.monotonic() + 15
            elif value is not None:
                self._dislike_checked = True
                if operation in ('toggle', 'toggle_remote'):
                    _apply_dislike_success(self, int(value), show_toast=True, auto_skip=True)
                else:
                    self._dislike_rating = int(value)
                    self._disliked = (self._dislike_rating == 1)
            else:
                self._dislike_retry_after = time.monotonic() + 15
                if operation == 'toggle_remote':
                    self._show_toast("Команда не подтверждена")
                elif operation == 'toggle':
                    self._show_toast("👎 Не удалось подтвердить оценку 1★")
    live = getattr(self, '_feishin_remote_rating_live', None)
    if live and not job.busy and identity and identity[0] == 'feishin':
        self._remote_dislike_song_id = live[0]
        self._dislike_rating = int(live[1] or 0)
        self._disliked = (self._dislike_rating == 1)
        self._dislike_checked = True
    if identity and identity[0] == 'feishin' and not getattr(self, '_dislike_checked', False) and time.monotonic() >= getattr(self, '_dislike_retry_after', 0.0):
        if self.cfg.get('feishin_native_volume', False) and getattr(self, '_feishin_remote_star_binding', False) and not getattr(self, '_remote_dislike_tried', False):
            meta, mt = getattr(self, '_feishin_remote_star_meta', (None, ''))
            job.submit(('check_remote', identity), feishin_remote_rating_state, int(self.cfg.get('feishin_remote_port', 4333)), meta, mt)
        elif identity[2]:
            client = NavidromeClient(dict(self.cfg))
            if client.configured:
                job.submit(('check', identity), client.rating, identity[2])
    update_dislike_btn(self)


def update_dislike_btn(self):
    """Update visual style of dislike button across Wide, Card, Strip, and tray."""
    from ui_locale import localize_property
    disliked = bool(getattr(self, '_disliked', False))
    theme = getattr(self, 'current_theme', {}) or {}
    red = theme.get('accent_danger', '#f7768e')
    muted = theme.get('text_muted', '#565f89')
    col = red if disliked else muted
    bg_card = 'rgba(247, 118, 142, 0.16)' if disliked else 'transparent'
    if hasattr(self, 'dislike_btn'):
        style = f'QPushButton {{ color: {col}; font-size: 11px; }}'
        if self.dislike_btn.styleSheet() != style:
            self.dislike_btn.setStyleSheet(style)
    if hasattr(self, 'card_dislike_btn'):
        style = f'QPushButton {{ background: {bg_card}; color: {col}; font-size: 12px; border-radius: 6px; }}'
        if self.card_dislike_btn.styleSheet() != style:
            self.card_dislike_btn.setStyleSheet(style)
    strip_btn = (getattr(self, '_strip_extras', None) or {}).get('dislike')
    if strip_btn is not None:
        style = f'QPushButton {{ color: {col}; font-size: 11px; }}'
        if strip_btn.styleSheet() != style:
            strip_btn.setStyleSheet(style)
    if hasattr(self, 'tray_dislike_act'):
        source = "👎 Снять дизлайк (1★)" if disliked else "👎 Дизлайк (1★)"
        if self.tray_dislike_act.property('_nathud_l10n_source_text') != source:
            self.tray_dislike_act.setText(source)
            if hasattr(self, 'ui'):
                localize_property(self.tray_dislike_act, 'text', self.tray_dislike_act.text, self.tray_dislike_act.setText, self.ui)


def sync_effective_theme_state(self):
    """Apply Win11 Acrylic/DWM corners safely (never on embedded WS_CHILD or during drag)."""
    try:
        from win_backdrop import apply_win11_backdrop
        hwnd = int(self.winId())
        is_glass = bool((getattr(self, 'current_theme', {}) or {}).get('is_glass', False))
        is_light = bool((getattr(self, 'current_theme', {}) or {}).get('is_light', False))
        tb_backend = str(self.cfg.get('taskbar_widget_backend', 'owned') or 'owned')
        is_tb = bool(hasattr(self, '_taskbar_widget_active') and self._taskbar_widget_active())
        is_embedded = is_tb and tb_backend == 'embed'
        dragging = bool(getattr(self, '_is_dragging_window', False))
        want_acrylic = is_glass and bool(self.cfg.get('enable_acrylic_blur', True)) and not is_embedded and not dragging
        apply_win11_backdrop(hwnd, enable_acrylic=want_acrylic, is_light=is_light, rounded=True, is_embedded_child=is_embedded)
    except Exception:
        pass
