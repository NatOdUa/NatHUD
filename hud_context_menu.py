"""Compact HUD context menu renderer and interactive Context Menu Builder.

All Qt imports are strictly lazy so config normalization (config_support.py)
can import sanitize_context_menu_config without pulling in PySide6/PyQt6.
"""
from __future__ import annotations

MENU_PRESETS = ('compact', 'minimal', 'classic', 'custom')
VALID_PLACEMENTS = ('root', 'sub', 'hidden')
LOCKED_ITEMS = frozenset(('settings', 'exit'))
GROUP_ORDER = ('playback', 'appearance', 'tools')
FOOTER_ITEMS = frozenset(('settings', 'hide_tray', 'exit'))

GROUP_TITLES = {
    'playback': 'Воспроизведение',
    'appearance': 'Вид и окно',
    'tools': 'Инструменты',
}

PRESET_LABELS = (
    ('compact', 'Компактное (по умолч.)'),
    ('minimal', 'Минимализм'),
    ('classic', 'Классическое (развёрнутое)'),
    ('custom', 'Свой набор'),
)

# (id, label, group, locked)
MENU_ITEMS_META = (
    ('source', 'Источник / выбрать плеер', None, False),
    ('mixer', 'Микшер громкости', None, False),
    ('playback_controls', 'Воспроизведение', 'playback', False),
    ('sleep_timer', '🌙 Таймер сна', 'playback', False),
    ('speed', 'Скорость воспроизведения', 'playback', False),
    ('like_repeat', 'Избранное и повтор', 'playback', False),
    ('lyrics', 'Текст песни', 'playback', False),
    ('window_layer', 'Режим окна', 'appearance', False),
    ('size_presets', 'Пресеты размера', 'appearance', False),
    ('themes', 'Темы оформления', 'appearance', False),
    ('opacity', 'Прозрачность', 'appearance', False),
    ('locks', 'Зафиксировать позицию и размер', 'appearance', False),
    ('screen_edges', 'Края экрана', 'appearance', False),
    ('custom_layout', 'Конструктор макета', 'appearance', False),
    ('browser_network', 'Браузер и сетевые устройства', 'tools', False),
    ('diagnostics', 'Диагностика и мастер настройки', 'tools', False),
    ('recover_vis', 'Восстановить видимость (100%)', 'tools', False),
    ('language', 'Язык интерфейса', 'tools', False),
    ('about_support', 'Поддержка и о программе', 'tools', False),
    ('customize_menu', 'Настроить меню ПКМ…', 'tools', False),
    ('settings', 'Все настройки…', None, True),
    ('hide_tray', 'Свернуть в трей', None, False),
    ('exit', 'Выход', None, True),
)

ITEM_BY_ID = {item_id: (item_id, label, group, locked) for item_id, label, group, locked in MENU_ITEMS_META}
CANONICAL_ORDER = tuple(item_id for item_id, _, _, _ in MENU_ITEMS_META)

PRESET_PLACEMENTS = {
    'compact': {
        'source': 'root',
        'mixer': 'root',
        'playback_controls': 'sub',
        'sleep_timer': 'sub',
        'speed': 'sub',
        'like_repeat': 'sub',
        'lyrics': 'sub',
        'window_layer': 'sub',
        'size_presets': 'sub',
        'themes': 'sub',
        'opacity': 'sub',
        'locks': 'sub',
        'screen_edges': 'sub',
        'custom_layout': 'sub',
        'browser_network': 'sub',
        'diagnostics': 'sub',
        'recover_vis': 'sub',
        'language': 'sub',
        'about_support': 'sub',
        'customize_menu': 'sub',
        'settings': 'root',
        'hide_tray': 'root',
        'exit': 'root',
    },
    'minimal': {
        'source': 'root',
        'mixer': 'root',
        'playback_controls': 'hidden',
        'sleep_timer': 'hidden',
        'speed': 'hidden',
        'like_repeat': 'hidden',
        'lyrics': 'hidden',
        'window_layer': 'hidden',
        'size_presets': 'hidden',
        'themes': 'hidden',
        'opacity': 'hidden',
        'locks': 'hidden',
        'screen_edges': 'hidden',
        'custom_layout': 'hidden',
        'browser_network': 'hidden',
        'diagnostics': 'hidden',
        'recover_vis': 'hidden',
        'language': 'hidden',
        'about_support': 'hidden',
        'customize_menu': 'hidden',
        'settings': 'root',
        'hide_tray': 'root',
        'exit': 'root',
    },
    'classic': {
        'source': 'root',
        'mixer': 'root',
        'playback_controls': 'root',
        'sleep_timer': 'root',
        'speed': 'root',
        'like_repeat': 'root',
        'lyrics': 'root',
        'window_layer': 'root',
        'size_presets': 'root',
        'themes': 'root',
        'opacity': 'root',
        'locks': 'root',
        'screen_edges': 'sub',
        'custom_layout': 'root',
        'browser_network': 'sub',
        'diagnostics': 'root',
        'recover_vis': 'sub',
        'language': 'root',
        'about_support': 'root',
        'customize_menu': 'sub',
        'settings': 'root',
        'hide_tray': 'root',
        'exit': 'root',
    },
}


def sanitize_context_menu_config(cfg: dict) -> dict:
    """Validate and normalize context menu keys in-place inside cfg."""
    preset = cfg.get('context_menu_preset', 'compact')
    if not isinstance(preset, str) or preset not in MENU_PRESETS:
        preset = 'compact'
    cfg['context_menu_preset'] = preset

    raw_items = cfg.get('context_menu_items')
    clean_items = {}
    if isinstance(raw_items, dict):
        for k, v in raw_items.items():
            if k in ITEM_BY_ID and k not in LOCKED_ITEMS and isinstance(v, str) and v in VALID_PLACEMENTS:
                if ITEM_BY_ID[k][2] is None and v == 'sub':
                    v = 'root'
                clean_items[k] = v
    cfg['context_menu_items'] = clean_items

    raw_order = cfg.get('context_menu_order')
    clean_order = []
    seen = set()
    if isinstance(raw_order, list):
        for k in raw_order:
            if isinstance(k, str) and k in ITEM_BY_ID and k not in seen:
                clean_order.append(k)
                seen.add(k)
    cfg['context_menu_order'] = clean_order

    smart = cfg.get('context_menu_smart_active', True)
    cfg['context_menu_smart_active'] = smart if isinstance(smart, bool) else True
    return cfg


def _normalize_order(raw_order) -> list[str]:
    out = []
    seen = set()
    if isinstance(raw_order, (list, tuple)):
        for k in raw_order:
            if isinstance(k, str) and k in ITEM_BY_ID and k not in seen:
                out.append(k)
                seen.add(k)
    for k in CANONICAL_ORDER:
        if k not in seen:
            out.append(k)
            seen.add(k)
    return out


def resolve_menu_layout(cfg: dict, *, active_locks: bool = False, active_sleep: bool = False) -> dict:
    """Compute de-duplicated ordered placement for root, group submenus, and hidden."""
    preset = cfg.get('context_menu_preset', 'compact')
    if preset not in MENU_PRESETS:
        preset = 'compact'

    if preset == 'custom':
        placements = dict(PRESET_PLACEMENTS['compact'])
        raw_items = cfg.get('context_menu_items')
        if isinstance(raw_items, dict):
            for k, v in raw_items.items():
                if k in ITEM_BY_ID and v in VALID_PLACEMENTS:
                    placements[k] = v
    else:
        placements = dict(PRESET_PLACEMENTS[preset])

    smart_active = bool(cfg.get('context_menu_smart_active', True))
    elevated = set()
    if smart_active and preset != 'minimal':
        if active_locks and placements.get('locks') == 'sub':
            placements['locks'] = 'root'
            elevated.add('locks')
        if active_sleep and placements.get('sleep_timer') == 'sub':
            placements['sleep_timer'] = 'root'
            elevated.add('sleep_timer')

    for locked_id in LOCKED_ITEMS:
        placements[locked_id] = 'root'

    for item_id, _, group, _ in MENU_ITEMS_META:
        if group is None and placements.get(item_id) == 'sub':
            placements[item_id] = 'root'

    order = _normalize_order(cfg.get('context_menu_order'))
    root_ids: list[str] = []
    groups: dict[str, list[str]] = {g: [] for g in GROUP_ORDER}
    hidden_ids: list[str] = []

    for item_id in order:
        place = placements.get(item_id, 'sub')
        if place == 'root':
            root_ids.append(item_id)
        elif place == 'hidden':
            hidden_ids.append(item_id)
        else:
            _, _, group, _ = ITEM_BY_ID[item_id]
            if group in groups:
                groups[group].append(item_id)
            else:
                root_ids.append(item_id)

    non_empty_groups = {g: ids for g, ids in groups.items() if ids}
    return {
        'preset': preset,
        'root': root_ids,
        'groups': non_empty_groups,
        'hidden': hidden_ids,
        'placements': placements,
        'order': order,
        'elevated': elevated,
    }


def _cleanup_separators(menu) -> None:
    """Remove leading, trailing, and consecutive separators inside a QMenu."""
    visible_items = [a for a in menu.actions() if a.isVisible()]
    prev_sep = True
    for act in visible_items:
        if act.isSeparator():
            if prev_sep:
                menu.removeAction(act)
            else:
                prev_sep = True
        else:
            prev_sep = False
    # Remove any trailing separator among remaining visible actions
    for act in reversed(menu.actions()):
        if not act.isVisible():
            continue
        if act.isSeparator():
            menu.removeAction(act)
        else:
            break


def _has_visible_content(menu) -> bool:
    for act in menu.actions():
        if not act.isSeparator() and act.isVisible():
            return True
    return False


def _collect_legacy_actions(legacy) -> dict[str, list]:
    buckets: dict[str, list] = {
        'size_presets': [],
        'themes': [],
        'speed': [],
        'opacity': [],
        'locks': [],
        'like_repeat': [],
        'lyrics': [],
    }
    for act in legacy.actions():
        if act.isSeparator():
            continue
        t = act.text().lower()
        if 'пресеты размера' in t:
            buckets['size_presets'].append(act)
        elif 'темы оформления' in t:
            buckets['themes'].append(act)
        elif 'скорость воспроизведения' in t:
            buckets['speed'].append(act)
        elif 'прозрачность' in t:
            buckets['opacity'].append(act)
        elif 'поверх всех окон' in t or 'зафиксировать' in t:
            buckets['locks'].append(act)
        elif 'избранн' in t or 'дизлайк' in t or 'повтор' in t:
            if act.isVisible():
                buckets['like_repeat'].append(act)
        elif 'текст песни' in t:
            buckets['lyrics'].append(act)
    return buckets


def _sleep_timer_active(ctrl) -> bool:
    st = getattr(ctrl, '_sleep_timer_ctrl', None)
    if st is None:
        return False
    fn = getattr(st, 'is_active', None)
    if callable(fn):
        try:
            return bool(fn())
        except Exception:
            return False
    return False


def _render_item(item_id: str, target_menu, ctrl, legacy_buckets: dict[str, list], support_cb, *, in_group: bool = False) -> None:
    from hud_actions import build_sleep_timer_submenu, is_audio_mixer_enabled, toggle_audio_mixer
    from ui_strings import LANGUAGES, tr

    if item_id == 'source':
        from qt_compat.QtGui import QCursor
        target_menu.addAction('Источник / выбрать плеер', lambda: ctrl._show_sessions_menu(QCursor.pos()))
    elif item_id == 'mixer':
        if is_audio_mixer_enabled(ctrl):
            target_menu.addAction('Микшер громкости', lambda: toggle_audio_mixer(ctrl))
    elif item_id == 'playback_controls':
        if in_group:
            for title, fn in (
                ('Предыдущее медиа', ctrl._on_prev_clicked),
                ('Play / Pause', ctrl._toggle_play_pause),
                ('Следующее медиа', ctrl._on_next_clicked),
                ('−5 секунд', lambda: ctrl._step_seek(-5)),
                ('+5 секунд', lambda: ctrl._step_seek(5)),
                ('Mute', ctrl._toggle_mute),
            ):
                target_menu.addAction(title, fn)
            target_menu.addSeparator()
        else:
            transport = target_menu.addMenu('Воспроизведение')
            transport.setStyleSheet(target_menu.styleSheet())
            for title, fn in (
                ('Предыдущее медиа', ctrl._on_prev_clicked),
                ('Play / Pause', ctrl._toggle_play_pause),
                ('Следующее медиа', ctrl._on_next_clicked),
                ('−5 секунд', lambda: ctrl._step_seek(-5)),
                ('+5 секунд', lambda: ctrl._step_seek(5)),
                ('Mute', ctrl._toggle_mute),
            ):
                transport.addAction(title, fn)
    elif item_id == 'sleep_timer':
        build_sleep_timer_submenu(ctrl, target_menu)
    elif item_id in ('speed', 'size_presets', 'themes', 'opacity', 'locks', 'like_repeat', 'lyrics'):
        for act in legacy_buckets.get(item_id, ()):
            if act.isVisible() or item_id in ('size_presets', 'themes', 'opacity', 'locks', 'lyrics'):
                target_menu.addAction(act)
    elif item_id == 'window_layer':
        ctrl._add_window_layer_menu(target_menu)
    elif item_id == 'screen_edges':
        edge = target_menu.addMenu('Края экрана')
        edge.setStyleSheet(target_menu.styleSheet())
        for title, checked, callback in (
            ('Магнит (без скрытия)', bool(getattr(ctrl, 'snap_to_edges', True)), ctrl._toggle_snap_to_edges),
            ('Автоскрытие за край', bool(ctrl.cfg.get('edge_dock_enabled', False)), ctrl._toggle_edge_dock),
        ):
            a = edge.addAction(title)
            a.setCheckable(True)
            a.setChecked(checked)
            a.triggered.connect(callback)
    elif item_id == 'custom_layout':
        target_menu.addAction('Конструктор макета…', ctrl._open_custom_layout_wizard)
        act_cl = target_menu.addAction('Свой макет HUD')
        act_cl.setCheckable(True)
        act_cl.setChecked(bool(ctrl.cfg.get('custom_layout_enabled', False)))
        act_cl.triggered.connect(ctrl._toggle_custom_layout)
    elif item_id == 'browser_network':
        ctrl._add_browser_actions(target_menu)
        ctrl._build_network_media_submenu(target_menu)
    elif item_id == 'diagnostics':
        target_menu.addAction('Диагностика подключений…', lambda: __import__('hud_diagnostics').open_diagnostics_dialog(ctrl))
        target_menu.addAction('Мастер настройки…', lambda: __import__('hud_onboarding').open_onboarding_wizard(ctrl))
    elif item_id == 'recover_vis':
        target_menu.addAction('Восстановить видимость (100%)', lambda: ctrl._set_opacity(1.0))
    elif item_id == 'language':
        lang_menu = target_menu.addMenu(tr('menu_lang', 'ru'))
        lang_menu.setStyleSheet(target_menu.styleSheet())
        cur_lang = getattr(ctrl, 'current_lang', 'ru')
        for code, name in LANGUAGES:
            act = lang_menu.addAction(name)
            act.setCheckable(True)
            act.setChecked(code == cur_lang)
            act.setProperty('nathud_language_option', code)
            act.triggered.connect(lambda checked=False, c=code: ctrl._set_language(c))
    elif item_id == 'about_support':
        cb = support_cb if support_cb is not None else ctrl._open_support_dialog
        target_menu.addAction(tr('about_support', 'ru'), cb)
        target_menu.addAction(tr('menu_about', 'ru'), ctrl._open_about_dialog)
    elif item_id == 'customize_menu':
        target_menu.addAction('Настроить меню ПКМ…', lambda: open_context_menu_builder_dialog(ctrl))
    elif item_id == 'settings':
        target_menu.addAction('Все настройки…', ctrl._open_organized_settings)
    elif item_id == 'hide_tray':
        target_menu.addAction('Свернуть в трей', ctrl._manual_hide)
    elif item_id == 'exit':
        target_menu.addAction('Выход', ctrl._quit_app)


def build_hud_context_menu(ctrl, *, support_cb=None):
    """Build the themed right-click QMenu according to the user's layout settings."""
    from qt_compat.QtCore import Qt
    from qt_compat.QtWidgets import QMenu
    from hud_theme import get_menu_stylesheet

    cfg = getattr(ctrl, 'cfg', {}) or {}
    active_locks = bool(getattr(ctrl, 'lock_position', False) or getattr(ctrl, 'lock_size', False))
    active_sleep = _sleep_timer_active(ctrl)
    layout = resolve_menu_layout(cfg, active_locks=active_locks, active_sleep=active_sleep)

    menu = QMenu(ctrl)
    menu.setStyleSheet(get_menu_stylesheet(getattr(ctrl, 'current_theme', {})))

    legacy = ctrl._build_full_settings_menu()
    legacy.setParent(menu, Qt.WindowType.Popup)
    legacy.hide()
    legacy_buckets = _collect_legacy_actions(legacy)

    top_root = [i for i in layout['root'] if i not in FOOTER_ITEMS]
    footer_root = [i for i in layout['root'] if i in FOOTER_ITEMS]

    for item_id in top_root:
        _render_item(item_id, menu, ctrl, legacy_buckets, support_cb)

    group_menus = []
    for g_id in GROUP_ORDER:
        ids = layout['groups'].get(g_id)
        if not ids:
            continue
        sub = QMenu(GROUP_TITLES[g_id], menu)
        sub.setStyleSheet(menu.styleSheet())
        for item_id in ids:
            _render_item(item_id, sub, ctrl, legacy_buckets, support_cb, in_group=True)
        _cleanup_separators(sub)
        if _has_visible_content(sub):
            group_menus.append(sub)
        else:
            sub.deleteLater()

    if group_menus:
        menu.addSeparator()
        for sub in group_menus:
            menu.addMenu(sub)

    if footer_root:
        menu.addSeparator()
        for item_id in footer_root:
            _render_item(item_id, menu, ctrl, legacy_buckets, support_cb)

    _cleanup_separators(menu)
    if hasattr(ctrl, '_localize_menu'):
        ctrl._localize_menu(menu)
    return menu


def open_context_menu_builder_dialog(ctrl, parent=None):
    """Open the interactive Context Menu Builder dialog and persist on Save."""
    from qt_compat.QtCore import Qt
    from qt_compat.QtWidgets import (
        QCheckBox, QComboBox, QDialog, QFrame, QHBoxLayout, QLabel, QPushButton,
        QScrollArea, QSizePolicy, QVBoxLayout, QWidget,
    )

    ui = ctrl.ui if hasattr(ctrl, 'ui') else (lambda s: s)
    cfg = getattr(ctrl, 'cfg', {}) or {}
    sanitize_context_menu_config(cfg)

    dlg = QDialog(parent or ctrl)
    dlg.setWindowTitle(ui('Конструктор меню ПКМ'))
    dlg.resize(620, 540)
    dlg.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
    dlg.setStyleSheet(
        'QDialog,QScrollArea,QScrollArea>QWidget>QWidget{background:#151925;color:#dce3f5;}'
        'QLabel,QCheckBox{color:#dce3f5;}'
        'QPushButton,QComboBox{background:#252c3c;color:#e1e7fa;border:1px solid #414b63;border-radius:4px;padding:4px 7px;}'
        'QPushButton:hover{background:#34405a;}'
        'QPushButton:disabled{color:#6f7890;background:#1d2230;}'
        'QComboBox QAbstractItemView{background:#252c3c;color:#e1e7fa;selection-background-color:#3c577d;}'
    )

    state = {
        'preset': cfg.get('context_menu_preset', 'compact'),
        'smart': bool(cfg.get('context_menu_smart_active', True)),
        'order': _normalize_order(cfg.get('context_menu_order')),
        'placements': {},
    }
    init_layout = resolve_menu_layout(cfg)
    state['placements'] = dict(init_layout['placements'])

    root_lay = QVBoxLayout(dlg)
    root_lay.setSpacing(8)

    top_row = QHBoxLayout()
    lbl_preset = QLabel(ui('Пресет меню:'))
    top_row.addWidget(lbl_preset)
    preset_cb = QComboBox()
    preset_cb.setObjectName('contextMenuPresetCombo')
    for p_val, p_label in PRESET_LABELS:
        preset_cb.addItem(ui(p_label), p_val)
    preset_cb.setCurrentIndex(max(0, preset_cb.findData(state['preset'])))
    top_row.addWidget(preset_cb, 1)
    root_lay.addLayout(top_row)

    smart_chk = QCheckBox(ui('Показывать активные замки и таймер сна в корне'))
    smart_chk.setObjectName('contextMenuSmartActive')
    smart_chk.setChecked(state['smart'])
    root_lay.addWidget(smart_chk)

    preview_lbl = QLabel('')
    preview_lbl.setObjectName('contextMenuPreviewLabel')
    preview_lbl.setStyleSheet('color:#9fb0d4;padding:2px 0;')
    root_lay.addWidget(preview_lbl)

    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    host = QWidget()
    rows_lay = QVBoxLayout(host)
    rows_lay.setContentsMargins(4, 4, 4, 4)
    rows_lay.setSpacing(4)
    scroll.setWidget(host)
    root_lay.addWidget(scroll, 1)

    def _partition_order(order_list: list[str]) -> tuple[list[str], list[str]]:
        top = [k for k in order_list if k not in FOOTER_ITEMS]
        bot = [k for k in order_list if k in FOOTER_ITEMS]
        return top, bot

    def _update_preview():
        lay = resolve_menu_layout({
            'context_menu_preset': 'custom' if state['preset'] == 'custom' else state['preset'],
            'context_menu_items': dict(state['placements']),
            'context_menu_order': list(state['order']),
            'context_menu_smart_active': bool(smart_chk.isChecked()),
        })
        n_root_rows = len(lay['root']) + len(lay['groups'])
        n_sub_items = sum(len(v) for v in lay['groups'].values())
        preview_lbl.setText(
            f"{ui('В корне')}: {n_root_rows} · {ui('В подменю')}: {n_sub_items} · {ui('Скрыт')}: {len(lay['hidden'])}"
        )

    def _set_preset_combo(p_val: str):
        prev = preset_cb.blockSignals(True)
        try:
            preset_cb.setCurrentIndex(max(0, preset_cb.findData(p_val)))
        finally:
            preset_cb.blockSignals(prev)
        state['preset'] = p_val

    def _render_builder_row(item_id: str, idx: int, section_list: list[str], is_footer: bool):
        _, label, group, locked = ITEM_BY_ID[item_id]
        row = QWidget()
        row.setObjectName(f'menuBuilderRow_{item_id}')
        rl = QHBoxLayout(row)
        rl.setContentsMargins(4, 2, 4, 2)
        rl.setSpacing(6)

        name_lbl = QLabel(ui(label))
        name_lbl.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        rl.addWidget(name_lbl, 1)

        if locked:
            badge = QLabel(ui('Обязательно'))
            badge.setObjectName(f'menuBuilderLocked_{item_id}')
            badge.setStyleSheet('color:#9ece6a;padding:2px 8px;border:1px solid #3f5d45;border-radius:4px;')
            rl.addWidget(badge)
        else:
            cb = QComboBox()
            cb.setObjectName(f'menuBuilderPlace_{item_id}')
            choices = (('root', 'В корне'), ('hidden', 'Скрыт')) if group is None else (('root', 'В корне'), ('sub', 'В подменю'), ('hidden', 'Скрыт'))
            for pv, pl in choices:
                cb.addItem(ui(pl), pv)
            cur_place = state['placements'].get(item_id, 'root' if group is None else 'sub')
            if group is None and cur_place == 'sub':
                cur_place = 'root'
                state['placements'][item_id] = 'root'
            cb.setCurrentIndex(max(0, cb.findData(cur_place)))
            def _on_place(_i, iid=item_id, box=cb):
                state['placements'][iid] = box.currentData()
                _set_preset_combo('custom')
                _update_preview()
            cb.currentIndexChanged.connect(_on_place)
            rl.addWidget(cb)

        btn_up = QPushButton('↑')
        btn_up.setObjectName(f'menuBuilderUp_{item_id}')
        btn_up.setFixedWidth(28)
        btn_up.setEnabled(idx > 0)
        btn_up.clicked.connect(lambda _c=False, i=idx, f=is_footer: _move_in_section(f, i, -1))
        rl.addWidget(btn_up)

        btn_dn = QPushButton('↓')
        btn_dn.setObjectName(f'menuBuilderDown_{item_id}')
        btn_dn.setFixedWidth(28)
        btn_dn.setEnabled(idx < len(section_list) - 1)
        btn_dn.clicked.connect(lambda _c=False, i=idx, f=is_footer: _move_in_section(f, i, 1))
        rl.addWidget(btn_dn)

        return row

    def _rebuild_rows():
        while rows_lay.count():
            it = rows_lay.takeAt(0)
            w = it.widget()
            if w is not None:
                w.deleteLater()
        top_ids, bot_ids = _partition_order(state['order'])
        state['order'] = top_ids + bot_ids
        for idx, item_id in enumerate(top_ids):
            rows_lay.addWidget(_render_builder_row(item_id, idx, top_ids, False))
        if top_ids and bot_ids:
            sep = QFrame()
            sep.setObjectName('menuBuilderFooterSeparator')
            sep.setFrameShape(QFrame.Shape.HLine)
            sep.setStyleSheet('color:#394257;background:#394257;max-height:1px;margin:4px 0;')
            rows_lay.addWidget(sep)
        for idx, item_id in enumerate(bot_ids):
            rows_lay.addWidget(_render_builder_row(item_id, idx, bot_ids, True))
        rows_lay.addStretch(1)
        _update_preview()

    def _move_in_section(is_footer: bool, index: int, delta: int):
        top_ids, bot_ids = _partition_order(state['order'])
        target = bot_ids if is_footer else top_ids
        new_index = index + delta
        if 0 <= new_index < len(target):
            target[index], target[new_index] = target[new_index], target[index]
            state['order'] = top_ids + bot_ids
            _set_preset_combo('custom')
            _rebuild_rows()

    def _on_preset_changed(_idx: int):
        p_val = preset_cb.currentData()
        state['preset'] = p_val
        if p_val in PRESET_PLACEMENTS:
            state['placements'] = dict(PRESET_PLACEMENTS[p_val])
            for lid in LOCKED_ITEMS:
                state['placements'][lid] = 'root'
            _rebuild_rows()
        else:
            _update_preview()

    def _on_reset():
        state['preset'] = 'compact'
        state['smart'] = True
        state['order'] = list(CANONICAL_ORDER)
        state['placements'] = dict(PRESET_PLACEMENTS['compact'])
        _set_preset_combo('compact')
        prev = smart_chk.blockSignals(True)
        try:
            smart_chk.setChecked(True)
        finally:
            smart_chk.blockSignals(prev)
        _rebuild_rows()

    def _on_save():
        cfg['context_menu_preset'] = state['preset']
        cfg['context_menu_smart_active'] = bool(smart_chk.isChecked())
        cfg['context_menu_order'] = list(state['order'])
        if state['preset'] == 'custom':
            cfg['context_menu_items'] = {
                k: v for k, v in state['placements'].items()
                if k not in LOCKED_ITEMS and v in VALID_PLACEMENTS
            }
        else:
            cfg['context_menu_items'] = {}
        sanitize_context_menu_config(cfg)
        if hasattr(ctrl, '_persist_settings'):
            ctrl._persist_settings()
        if hasattr(ctrl, '_show_toast'):
            ctrl._show_toast(ui('Меню ПКМ сохранено'))
        dlg.accept()

    preset_cb.currentIndexChanged.connect(_on_preset_changed)
    smart_chk.toggled.connect(lambda v: state.__setitem__('smart', bool(v)))

    btn_row = QHBoxLayout()
    btn_reset = QPushButton(ui('Сбросить по умолчанию'))
    btn_reset.setObjectName('contextMenuResetBtn')
    btn_reset.clicked.connect(_on_reset)
    btn_cancel = QPushButton(ui('Отмена'))
    btn_cancel.clicked.connect(dlg.reject)
    btn_save = QPushButton(ui('Сохранить'))
    btn_save.setObjectName('contextMenuSaveBtn')
    btn_save.clicked.connect(_on_save)
    btn_row.addWidget(btn_reset)
    btn_row.addStretch(1)
    btn_row.addWidget(btn_cancel)
    btn_row.addWidget(btn_save)
    root_lay.addLayout(btn_row)

    _rebuild_rows()
    dlg.state = state  # exposed cleanly for tests
    dlg.exec()
    dlg.deleteLater()
    return dlg
