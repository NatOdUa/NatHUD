"""Menus and settings views, separate from player transport and persistence.

The controller provides the configuration path, saves settings, and implements
media commands; this module never imports the entrypoint.
"""
import sys
import time
from qt_compat.QtCore import Qt,QTimer
from qt_compat.QtGui import QAction,QColor,QCursor
from qt_compat.QtWidgets import (QCheckBox,QColorDialog,QComboBox,QDialog,QDoubleSpinBox,
    QFormLayout,QFrame,QGridLayout,QHBoxLayout,QInputDialog,QLabel,QMenu,QPushButton,QScrollArea,
    QSizePolicy,QSpinBox,QTabWidget,QToolButton,QVBoxLayout,QWidget)
from hotkey_support import DEFAULT_BINDINGS,LABELS as HOTKEY_LABELS,normalize_bindings,validate_bindings,BindingError
from ui_strings import LANGUAGES,tr
from ui_locale import localize_property
from hud_geometry import PRESETS, layout_mode_name
from hud_theme import THEMES,get_menu_stylesheet
from recovery_version import BUILD_ID
from recovery_logging import safe_failure
from navidrome_credentials import read_password,write_password,target_for
from feishin_remote import clear_remote_credentials,load_remote_credentials,probe_feishin_remote_sync,save_remote_credentials
from taskbar_widget import win11_supported

class HudSettings:
    def _build_tray_menu(self):
        menu = QMenu()
        menu.setStyleSheet(get_menu_stylesheet(self.current_theme))

        self.tray_title_act = QAction(f"🎵 NatHUD {BUILD_ID}", self)
        self.tray_title_act.setEnabled(False)
        menu.addAction(self.tray_title_act)
        menu.addSeparator()

        act_vis = QAction("👁 Показать / Скрыть плеер", self)
        act_vis.triggered.connect(self._toggle_visible)
        self.tray_vis_act = act_vis
        def _sync_vis_act():
            hidden = bool(getattr(self, '_explicit_hidden', False) or not self.isVisible() or self.isMinimized())
            act_vis.setText("Показать HUD" if hidden else "Свернуть в трей")
            localize_property(act_vis, 'text', act_vis.text, act_vis.setText, self.ui, literal_ampersands=True)
        menu.aboutToShow.connect(_sync_vis_act)
        menu.addAction(act_vis)
        menu.addAction('Вернуть HUD на экран (100%)', self._recover_from_tray)
        menu.addSeparator()

        _mx_on = bool(self.cfg.get('audio_mixer_enabled', False))
        self._tray_mixer_act = menu.addAction("🎚 Микшер громкости", self._toggle_audio_mixer)
        self._tray_mixer_act.setVisible(_mx_on)
        self._tray_device_act = menu.addAction("🔊 Переключить аудиоустройство", self._cycle_audio_device)
        self._tray_device_act.setVisible(_mx_on)

        # Playback submenu
        sub_play = menu.addMenu("Воспроизведение")
        sub_play.setStyleSheet(menu.styleSheet())
        act_pp = QAction("⏯ Воспроизведение / Пауза", self)
        act_pp.triggered.connect(self._toggle_play_pause)
        sub_play.addAction(act_pp)
        act_next = QAction("⏭ Следующий трек", self)
        act_next.triggered.connect(self._on_next_clicked)
        sub_play.addAction(act_next)
        act_prev = QAction("⏮ Предыдущий трек", self)
        act_prev.triggered.connect(self._on_prev_clicked)
        sub_play.addAction(act_prev)
        act_star = QAction("☆ Избранное (Лайк)", self)
        act_star.triggered.connect(self._toggle_star)
        self.tray_star_act = act_star
        act_star.setVisible(getattr(self,'_cap_vis',(False,False,False))[0])
        sub_play.addAction(act_star)
        act_dislike = QAction("👎 Дизлайк (1★)", self)
        act_dislike.triggered.connect(self._toggle_dislike)
        self.tray_dislike_act = act_dislike
        _cv = getattr(self, '_cap_vis', (False,))
        act_dislike.setVisible(bool(_cv[7] if len(_cv) >= 8 else _cv[0]))
        sub_play.addAction(act_dislike)
        sub_play.addSeparator()
        __import__('hud_actions').build_sleep_timer_submenu(self, sub_play)

        # View & window submenu
        sub_view = menu.addMenu("Вид и окно")
        sub_view.setStyleSheet(menu.styleSheet())
        act_mode = QAction("◻ Режим кубика" if not self._is_cube else "↗ Обычный режим", self)
        act_mode.triggered.connect(self._toggle_cube_mode)
        self.tray_mode_act = act_mode
        def _sync_mode_act():
            act_mode.setText("↗ Обычный режим" if self._is_cube else "◻ Режим кубика")
            localize_property(act_mode, 'text', act_mode.text, act_mode.setText, self.ui, literal_ampersands=True)
        menu.aboutToShow.connect(_sync_mode_act)
        sub_view.addAction(act_mode)

        sub_th = sub_view.addMenu("🎨 Темы оформления")
        sub_th.setStyleSheet(menu.styleSheet())
        theme_actions = []
        for k, t_info in THEMES.items():
            act_t = QAction(t_info['name'], self)
            act_t.setCheckable(True)
            act_t.setData(k)
            act_t.setChecked(self.current_theme_key == k)
            act_t.triggered.connect(lambda _, key=k: self.apply_theme(key))
            sub_th.addAction(act_t)
            theme_actions.append(act_t)
        sub_th.addSeparator()
        act_c = QAction("🎨 Моя тема (custom_theme.json)", self)
        act_c.setCheckable(True)
        act_c.setData('custom')
        act_c.setChecked(self.current_theme_key == 'custom')
        act_c.triggered.connect(lambda: self.apply_theme('custom'))
        sub_th.addAction(act_c)
        theme_actions.append(act_c)
        sub_th.aboutToShow.connect(lambda: [a.setChecked(a.data() == self.current_theme_key) for a in theme_actions])
        act_e = QAction("⚙ Настроить свою тему...", self)
        act_e.triggered.connect(self._open_custom_theme_dialog)
        sub_th.addAction(act_e)
        sub_th.addAction("📋 Скопировать код темы", lambda: __import__('hud_actions').copy_theme_share_code(self))
        sub_th.addAction("📥 Вставить код темы…", lambda: __import__('hud_actions').import_theme_share_code(self))

        t_sub_sizes = sub_view.addMenu("📐 Пресеты размера")
        t_sub_sizes.setStyleSheet(menu.styleSheet())
        t_act_strip1 = QAction("🪟 Полоса в заголовок окна (260×38)", self)
        t_act_strip1.triggered.connect(lambda: self._set_preset_size(260, 38, mode='strip'))
        t_sub_sizes.addAction(t_act_strip1)
        t_act_strip2 = QAction("🪟 Компактная полоса (200×36)", self)
        t_act_strip2.triggered.connect(lambda: self._set_preset_size(200, 36, mode='strip'))
        t_sub_sizes.addAction(t_act_strip2)
        t_act_strip3 = QAction("🪟 Широкая полоса (320×40)", self)
        t_act_strip3.triggered.connect(lambda: self._set_preset_size(320, 40, mode='strip'))
        t_sub_sizes.addAction(t_act_strip3)
        t_sub_sizes.addSeparator()
        t_act_full = QAction("◻ Полный кубик (86×86)", self)
        t_act_full.triggered.connect(lambda: self._set_preset_size(86, 86, mode='cube'))
        t_sub_sizes.addAction(t_act_full)
        t_act_comp = QAction("▫ Компактный кубик (72×72)", self)
        t_act_comp.triggered.connect(lambda: self._set_preset_size(72, 72, mode='cube'))
        t_sub_sizes.addAction(t_act_comp)
        t_act_mini = QAction("▫ Мини: Трек + Сикбар (64×60)", self)
        t_act_mini.triggered.connect(lambda: self._set_preset_size(64, 60, mode='cube'))
        t_sub_sizes.addAction(t_act_mini)
        t_act_micro = QAction("▫ Микро: Только трек (54×48)", self)
        t_act_micro.triggered.connect(lambda: self._set_preset_size(54, 48, mode='cube'))
        t_sub_sizes.addAction(t_act_micro)
        t_act_pill = QAction("💊 Нано-пилюля: Только кнопки (70×34)", self)
        t_act_pill.triggered.connect(lambda: self._set_preset_size(70, 34, mode='cube'))
        t_sub_sizes.addAction(t_act_pill)
        t_act_pebble = QAction("🔘 Нано-кнопка: Только ▶ (42×40)", self)
        t_act_pebble.triggered.connect(lambda: self._set_preset_size(42, 40, mode='cube'))
        t_sub_sizes.addAction(t_act_pebble)
        t_sub_sizes.addSeparator()
        t_act_wide = QAction("▭ Горизонтальный плеер (340×95)", self)
        t_act_wide.triggered.connect(lambda: self._set_preset_size(340, 95, mode='wide'))
        t_sub_sizes.addAction(t_act_wide)
        t_act_comp_w = QAction("▫ Компактный плеер (260×90)", self)
        t_act_comp_w.triggered.connect(lambda: self._set_preset_size(260, 90, mode='wide'))
        t_sub_sizes.addAction(t_act_comp_w)
        t_act_slim = QAction("▫ Тонкий плеер (280×72)", self)
        t_act_slim.triggered.connect(lambda: self._set_preset_size(280, 72, mode='wide'))
        t_sub_sizes.addAction(t_act_slim)
        t_act_card = QAction("📱 Музыкальная карточка (240×440)", self)
        t_act_card.triggered.connect(lambda: self._set_preset_size(240, 440, mode='card'))
        t_sub_sizes.addAction(t_act_card)

        sub_view.addMenu(self._build_frame_menu(sub_view))
        sub_view.addSeparator()

        act_pin = QAction("📌 Поверх всех окон", self)
        act_pin.setCheckable(True)
        act_pin.setChecked(self.pinned)
        act_pin.triggered.connect(self._toggle_pin)
        self.tray_pin_act = act_pin
        sub_view.addAction(act_pin)
        layer_menu = self._add_window_layer_menu(sub_view)
        self._tray_layer_actions = layer_menu.actions()

        self.tray_lock_pos_act = QAction("⚓ Зафиксировать положение (без переноса)", self)
        self.tray_lock_pos_act.setCheckable(True)
        self.tray_lock_pos_act.setChecked(self.lock_position)
        self.tray_lock_pos_act.triggered.connect(self._toggle_lock_position)
        sub_view.addAction(self.tray_lock_pos_act)

        self.tray_lock_sz_act = QAction("🔒 Зафиксировать размер (без ресайза)", self)
        self.tray_lock_sz_act.setCheckable(True)
        self.tray_lock_sz_act.setChecked(self.lock_size)
        self.tray_lock_sz_act.triggered.connect(self._toggle_lock_size)
        sub_view.addAction(self.tray_lock_sz_act)

        self.tray_snap_act = QAction("🧲 Магнит к краям (без скрытия)", self)
        self.tray_snap_act.setCheckable(True)
        self.tray_snap_act.setChecked(self.snap_to_edges)
        self.tray_snap_act.triggered.connect(self._toggle_snap_to_edges)
        sub_view.addAction(self.tray_snap_act)
        self.tray_dock_act = QAction('Автоскрытие за край (Dock & Peek)', self)
        self.tray_dock_act.setCheckable(True)
        self.tray_dock_act.setChecked(self.cfg.get('edge_dock_enabled',False))
        self.tray_dock_act.triggered.connect(self._toggle_edge_dock)
        sub_view.addAction(self.tray_dock_act)

        self.tray_wheel_act = QAction("🔊 Регулировка звука колёсиком", self)
        self.tray_wheel_act.setCheckable(True)
        self.tray_wheel_act.setChecked(self.wheel_volume)
        self.tray_wheel_act.triggered.connect(self._toggle_wheel_volume)
        sub_view.addAction(self.tray_wheel_act)

        opac_menu = sub_view.addMenu("🎚 Прозрачность")
        opac_menu.setStyleSheet(menu.styleSheet())
        for pct in [100, 95, 80, 65, 50, 35]:
            p_val = pct / 100.0
            act_op = QAction(f"{pct}%", self)
            act_op.setCheckable(True)
            act_op.setChecked(abs(self.opacity - p_val) < 0.024)
            act_op.triggered.connect(lambda _, val=p_val: self._set_opacity(val))
            opac_menu.addAction(act_op)

        # Tools submenu
        sub_tools = menu.addMenu("Инструменты")
        sub_tools.setStyleSheet(menu.styleSheet())
        t_sub_src = sub_tools.addMenu("🎧 Источник звука")
        t_sub_src.setStyleSheet(menu.styleSheet())
        curr_src = getattr(self, 'media_source', 'auto')
        t_act_src_auto = QAction("⚡ Автоопределение (Все плееры / Web / SMTC)", self)
        t_act_src_auto.setCheckable(True)
        t_act_src_auto.setChecked(curr_src == 'auto')
        t_act_src_auto.triggered.connect(lambda: self._set_media_source('auto'))
        t_sub_src.addAction(t_act_src_auto)
        t_act_src_feishin = QAction("🎵 Только Feishin (Navidrome)", self)
        t_act_src_feishin.setCheckable(True)
        t_act_src_feishin.setChecked(curr_src == 'feishin')
        t_act_src_feishin.triggered.connect(lambda: self._set_media_source('feishin'))
        t_sub_src.addAction(t_act_src_feishin)
        t_act_src_smtc = QAction("🌐 Только Windows SMTC (Deezer / Spotify / Браузер)", self)
        t_act_src_smtc.setCheckable(True)
        t_act_src_smtc.setChecked(curr_src == 'smtc')
        t_act_src_smtc.triggered.connect(lambda: self._set_media_source('smtc'))
        t_sub_src.addAction(t_act_src_smtc)
        t_sub_src.addSeparator()
        src_status = f"Сейчас активен: {getattr(self, '_active_app_icon', '🎵')} {getattr(self, '_active_app_name', 'Feishin')}"
        t_act_src_info = QAction(src_status, self)
        t_act_src_info.setEnabled(False)
        t_sub_src.addAction(t_act_src_info)
        t_sub_src.addSeparator()
        act_launch_f = QAction("Запускать Feishin вместе с плеером", self)
        act_launch_f.setCheckable(True)
        act_launch_f.setChecked(self.cfg.get('auto_launch_feishin', False))
        act_launch_f.triggered.connect(self._toggle_auto_launch_feishin)
        t_sub_src.addAction(act_launch_f)

        self._build_network_media_submenu(sub_tools)
        sub_tools.addSeparator()

        act_taskbar = QAction("Только в трее (без панели задач)", self)
        act_taskbar.setCheckable(True)
        act_taskbar.setChecked(self.cfg.get('hide_from_taskbar', True))
        act_taskbar.triggered.connect(self._toggle_taskbar_visibility)
        sub_tools.addAction(act_taskbar)

        act_close_tray = QAction("Кнопка [✕] сворачивает в трей", self)
        act_close_tray.setCheckable(True)
        act_close_tray.setChecked(self.cfg.get('close_to_tray', True))
        act_close_tray.triggered.connect(self._toggle_close_to_tray)
        sub_tools.addAction(act_close_tray)

        act_auto = QAction("🚀 Автозапуск и триггеры программ...", self)
        act_auto.triggered.connect(self._open_smart_launch_dialog)
        sub_tools.addAction(act_auto)
        sub_tools.addSeparator()

        sub_t_lang = sub_tools.addMenu(tr('menu_lang','ru'))
        sub_t_lang.setStyleSheet(menu.styleSheet())
        for l_code, l_name in LANGUAGES:
            act_l = QAction(l_name, self)
            act_l.setCheckable(True)
            act_l.setProperty('nathud_language_option',l_code)
            act_l.setChecked(self.current_lang == l_code)
            act_l.triggered.connect(lambda _, c=l_code: self._set_language(c))
            sub_t_lang.addAction(act_l)

        act_t_about = QAction(tr('menu_about','ru'), self)
        act_t_about.triggered.connect(self._open_about_dialog)
        sub_tools.addAction(act_t_about)
        self._tray_support_action = sub_tools.addAction(tr('about_support','ru'), self._open_support_dialog)

        menu.addSeparator()
        menu.addAction('Все настройки…', self._open_organized_settings)
        act_quit = QAction(tr('menu_exit','ru'), self)
        act_quit.triggered.connect(self._quit_app)
        menu.addAction(act_quit)

        self._localize_menu(menu)
        return menu


    def _build_full_settings_menu(self):
        menu = QMenu(self)
        menu.setStyleSheet(get_menu_stylesheet(self.current_theme))

        # Network Media Submenu
        self._build_network_media_submenu(menu)
        menu.addSeparator()

        # Toggle Cube / Wide (With exact saved dimensions)
        if self._is_cube:
            tw = max(240, self.cfg.get('wide_w', 340))
            th = max(75, self.cfg.get('wide_h', 95))
            mode_text = f"↗ Развернуть в обычный плеер ({tw}×{th})"
        else:
            cw = self.cfg.get('cube_w', self.cfg.get('cube_size', 58))
            ch = self.cfg.get('cube_h', self.cfg.get('cube_size', 58))
            mode_text = f"◻ Свернуть обратно в кубик ({cw}×{ch})"
        act_cube = QAction(mode_text, menu)
        act_cube.triggered.connect(self._toggle_cube_mode)
        menu.addAction(act_cube)

        # Quick preset size submenu
        sub_sizes = menu.addMenu("📐 Пресеты размера")
        for width in (100, 140, 180, 240, 320, 480):
            act=QAction(f"Полоса минимальной высоты ({width}×30)", menu)
            act.triggered.connect(lambda _, w=width: self._set_preset_size(w,30,mode='strip'))
            sub_sizes.addAction(act)
        sub_sizes.addSeparator()

        act_s_strip1 = QAction("🪟 Полоса в заголовок окна (260×38)", menu)
        act_s_strip1.triggered.connect(lambda: self._set_preset_size(260, 38, mode='strip'))
        sub_sizes.addAction(act_s_strip1)
        act_s_strip2 = QAction("🪟 Компактная полоса (200×36)", menu)
        act_s_strip2.triggered.connect(lambda: self._set_preset_size(200, 36, mode='strip'))
        sub_sizes.addAction(act_s_strip2)
        act_s_strip3 = QAction("🪟 Широкая полоса (320×40)", menu)
        act_s_strip3.triggered.connect(lambda: self._set_preset_size(320, 40, mode='strip'))
        sub_sizes.addAction(act_s_strip3)
        sub_sizes.addSeparator()

        act_s_full = QAction("◻ Полный кубик (86×86)", menu)
        act_s_full.triggered.connect(lambda: self._set_preset_size(86, 86, mode='cube'))
        sub_sizes.addAction(act_s_full)

        act_s_comp = QAction("▫ Компактный кубик (72×72)", menu)
        act_s_comp.triggered.connect(lambda: self._set_preset_size(72, 72, mode='cube'))
        sub_sizes.addAction(act_s_comp)

        act_s_mini = QAction("▫ Мини: Трек + Сикбар (64×60)", menu)
        act_s_mini.triggered.connect(lambda: self._set_preset_size(64, 60, mode='cube'))
        sub_sizes.addAction(act_s_mini)

        act_s_micro = QAction("▫ Микро: Только трек (54×48)", menu)
        act_s_micro.triggered.connect(lambda: self._set_preset_size(54, 48, mode='cube'))
        sub_sizes.addAction(act_s_micro)

        act_s_pill = QAction("💊 Нано-пилюля: Только кнопки (70×34)", menu)
        act_s_pill.triggered.connect(lambda: self._set_preset_size(70, 34, mode='cube'))
        sub_sizes.addAction(act_s_pill)

        act_s_pebble = QAction("🔘 Нано-кнопка: Только ▶ (42×40)", menu)
        act_s_pebble.triggered.connect(lambda: self._set_preset_size(42, 40, mode='cube'))
        sub_sizes.addAction(act_s_pebble)

        sub_sizes.addSeparator()
        act_s_wide = QAction("▭ Горизонтальный плеер (340×95)", menu)
        act_s_wide.triggered.connect(lambda: self._set_preset_size(340, 95, mode='wide'))
        sub_sizes.addAction(act_s_wide)
        act_s_comp_w = QAction("▫ Компактный плеер (260×90)", menu)
        act_s_comp_w.triggered.connect(lambda: self._set_preset_size(260, 90, mode='wide'))
        sub_sizes.addAction(act_s_comp_w)
        act_s_slim = QAction("▫ Тонкий плеер (280×72)", menu)
        act_s_slim.triggered.connect(lambda: self._set_preset_size(280, 72, mode='wide'))
        sub_sizes.addAction(act_s_slim)
        act_s_card = QAction("📱 Музыкальная карточка (240×440)", menu)
        act_s_card.triggered.connect(lambda: self._set_preset_size(240, 440, mode='card'))
        sub_sizes.addAction(act_s_card)

        # ── Buttons & Controls Visibility Submenu ─────────────────────────────
        sub_btn = menu.addMenu("🎛 Настройка кнопок")
        sub_btn.setStyleSheet(menu.styleSheet())

        act_btn_dlg = QAction("⚙ Открыть панель настройки кнопок...", menu)
        act_btn_dlg.triggered.connect(self._open_button_config_dialog)
        sub_btn.addAction(act_btn_dlg)
        sub_btn.addSeparator()

        cur_preset = self.cfg.get('ui_preset', 'balanced')
        act_p_must = QAction("⚡ Только мастхэв (Play/Стрелки/Звук)", menu)
        act_p_must.setCheckable(True)
        act_p_must.setChecked(cur_preset == 'must_have')
        act_p_must.triggered.connect(lambda: self._apply_ui_preset('must_have'))
        sub_btn.addAction(act_p_must)

        act_p_bal = QAction("🎯 Адаптивный баланс (По умолчанию)", menu)
        act_p_bal.setCheckable(True)
        act_p_bal.setChecked(cur_preset == 'balanced')
        act_p_bal.triggered.connect(lambda: self._apply_ui_preset('balanced'))
        sub_btn.addAction(act_p_bal)

        act_p_full = QAction("🎛 Все кнопки (Показывать максимум)", menu)
        act_p_full.setCheckable(True)
        act_p_full.setChecked(cur_preset == 'full')
        act_p_full.triggered.connect(lambda: self._apply_ui_preset('full'))
        sub_btn.addAction(act_p_full)

        sub_btn.addSeparator()

        btn_toggles = [
            ("btn_visible_repeat", "🔁 Повтор (Repeat)"),
            ("btn_visible_ab", "🔁 Повтор отрезка A–B"),
            ("btn_visible_star", "⭐ Избранное (Лайк)"),
            ("btn_visible_lyrics", "📜 Текст песни (Lyrics)"),
            ("btn_visible_speed", "⚡ Скорость воспроизведения"),
            ("btn_visible_vol", "🔊 Ползунок звука (Volume)"),
            ("btn_visible_source", "🎵 Бейдж источника (Feishin/Web)"),
            ("btn_visible_cover", "🖼 Обложка трека"),
            ("btn_visible_help", "❓ Подсказка клавиш (?)"),
            # Corner overlays intentionally removed: use context menu to avoid overlaps.
        ]
        if self.cfg.get('audio_mixer_enabled', False):
            btn_toggles.append(("btn_visible_mixer", "🎚 Кнопка микшера громкости"))

        for b_key, b_title in btn_toggles:
            act_b = QAction(b_title, menu)
            act_b.setCheckable(True)
            def_val = False if b_key == 'show_cube_corner_buttons' else True
            act_b.setChecked(self.cfg.get(b_key, def_val))
            act_b.triggered.connect(lambda c, k=b_key: self._toggle_button_visible(k, c))
            sub_btn.addAction(act_b)

        # Media Source Submenu
        if self.cfg.get('audio_mixer_enabled', False):
            menu.addAction("🎚 Микшер громкости", self._toggle_audio_mixer)
            menu.addAction("🔊 Переключить аудиоустройство", self._cycle_audio_device)
        sub_src = menu.addMenu("🎧 Источник звука")
        sub_src.setStyleSheet(menu.styleSheet())
        curr_src = getattr(self, 'media_source', 'auto')

        act_src_auto = QAction("⚡ Автоопределение (Все плееры / Web / SMTC)", menu)
        act_src_auto.setCheckable(True)
        act_src_auto.setChecked(curr_src == 'auto')
        act_src_auto.triggered.connect(lambda: self._set_media_source('auto'))
        sub_src.addAction(act_src_auto)

        act_src_feishin = QAction("🎵 Только Feishin (Navidrome)", menu)
        act_src_feishin.setCheckable(True)
        act_src_feishin.setChecked(curr_src == 'feishin')
        act_src_feishin.triggered.connect(lambda: self._set_media_source('feishin'))
        sub_src.addAction(act_src_feishin)

        act_src_smtc = QAction("🌐 Только Windows SMTC (Deezer / Spotify / Браузер)", menu)
        act_src_smtc.setCheckable(True)
        act_src_smtc.setChecked(curr_src == 'smtc')
        act_src_smtc.triggered.connect(lambda: self._set_media_source('smtc'))
        sub_src.addAction(act_src_smtc)

        sub_src.addSeparator()
        src_status = f"Сейчас активен: {getattr(self, '_active_app_icon', '🎵')} {getattr(self, '_active_app_name', 'Feishin')}"
        act_src_info = QAction(src_status, menu)
        act_src_info.setEnabled(False)
        sub_src.addAction(act_src_info)
        sub_src.addSeparator()
        act_launch_f = QAction("Запускать Feishin вместе с плеером", menu)
        act_launch_f.setCheckable(True)
        act_launch_f.setChecked(self.cfg.get('auto_launch_feishin', False))
        act_launch_f.triggered.connect(self._toggle_auto_launch_feishin)
        sub_src.addAction(act_launch_f)

        menu.addSeparator()

        # Themes Submenu
        sub_th = menu.addMenu("🎨 Темы оформления")
        sub_th.setStyleSheet(menu.styleSheet())
        for k, t_info in THEMES.items():
            act_t = QAction(t_info['name'], menu)
            act_t.setCheckable(True)
            act_t.setChecked(self.current_theme_key == k)
            act_t.triggered.connect(lambda _, key=k: self.apply_theme(key))
            sub_th.addAction(act_t)
        sub_th.addSeparator()
        act_c = QAction("🎨 Моя тема (custom_theme.json)", menu)
        act_c.setCheckable(True)
        act_c.setChecked(self.current_theme_key == 'custom')
        act_c.triggered.connect(lambda: self.apply_theme('custom'))
        sub_th.addAction(act_c)
        act_e = QAction("⚙ Настроить свою тему...", menu)
        act_e.triggered.connect(self._open_custom_theme_dialog)
        sub_th.addAction(act_e)
        sub_th.addAction("📋 Скопировать код темы", lambda: __import__('hud_actions').copy_theme_share_code(self))
        sub_th.addAction("📥 Вставить код темы…", lambda: __import__('hud_actions').import_theme_share_code(self))
        act_f = QAction("📁 Открыть custom_theme.json", menu)
        act_f.triggered.connect(self._open_custom_theme_file)
        sub_th.addAction(act_f)

        menu.addSeparator()
        menu.addMenu(self._build_frame_menu(menu))
        menu.addSeparator()

        # ── Playback Speed Submenu ───────────────────────────────────────────
        sub_speed = menu.addMenu("⏱ Скорость воспроизведения")
        sub_speed.menuAction().setVisible(getattr(self,"_cap_vis",(False,False,False))[2])
        sub_speed.setStyleSheet(menu.styleSheet())

        act_sp_popup = QAction("⚡ Открыть панель скорости...", menu)
        act_sp_popup.triggered.connect(self._open_speed_popup)
        sub_speed.addAction(act_sp_popup)
        sub_speed.addSeparator()

        cur_sp = self.get_playback_speed()
        for sp_val in [0.75, 0.85, 0.9, 1.0, 1.1, 1.15, 1.25, 1.5, 1.75, 2.0]:
            label = f"{sp_val:.2f}".rstrip('0').rstrip('.') + "x"
            if abs(sp_val - 1.0) < 0.01:
                label += " (Обычная)"
            act_sp = QAction(label, menu)
            act_sp.setCheckable(True)
            act_sp.setChecked(abs(cur_sp - sp_val) < 0.02)
            act_sp.triggered.connect(lambda _, s=sp_val: self.set_playback_speed(s))
            sub_speed.addAction(act_sp)

        sub_speed.addSeparator()
        act_sp_plus = QAction("+0.05x Быстрее", menu)
        act_sp_plus.triggered.connect(lambda: self.set_playback_speed(self.get_playback_speed() + 0.05))
        sub_speed.addAction(act_sp_plus)
        act_sp_minus = QAction("-0.05x Медленнее", menu)
        act_sp_minus.triggered.connect(lambda: self.set_playback_speed(self.get_playback_speed() - 0.05))
        sub_speed.addAction(act_sp_minus)

        # ── Mouse Gestures Submenu ───────────────────────────────────────────
        sub_mouse = menu.addMenu("🖱 Управление мышью и жесты")
        sub_mouse.setStyleSheet(menu.styleSheet())

        act_m_nav = QAction("Ctrl + Клик ЛКМ / ПКМ: Пред / След медиа", menu)
        act_m_nav.setCheckable(True)
        act_m_nav.setChecked(self.cfg.get('ctrl_mouse_nav', True))
        act_m_nav.triggered.connect(lambda c: (self.cfg.update({'ctrl_mouse_nav': c}), self._persist_settings(), self._show_toast(f"Ctrl+Клик: {'ВКЛ' if c else 'ВЫКЛ'}")))
        sub_mouse.addAction(act_m_nav)

        act_m_mute = QAction("Ctrl + Клик колесиком: Mute / Unmute", menu)
        act_m_mute.setCheckable(True)
        act_m_mute.setChecked(self.cfg.get('ctrl_middle_mute', True))
        act_m_mute.triggered.connect(lambda c: (self.cfg.update({'ctrl_middle_mute': c}), self._persist_settings(), self._show_toast(f"Ctrl+Колесико (Мут): {'ВКЛ' if c else 'ВЫКЛ'}")))
        sub_mouse.addAction(act_m_mute)

        act_m_drag = QAction("Зажатие колесика: Перетаскивание (с учётом замка)", menu)
        act_m_drag.setCheckable(True)
        act_m_drag.setChecked(self.cfg.get('middle_drag_move', True))
        act_m_drag.triggered.connect(lambda c: (self.cfg.update({'middle_drag_move': c}), self._persist_settings(), self._show_toast(f"Тянуть колесиком: {'ВКЛ' if c else 'ВЫКЛ'}")))
        sub_mouse.addAction(act_m_drag)

        act_m_wheel_src = QAction("Ctrl + Alt + Колесико: Смена источника звука", menu)
        act_m_wheel_src.setCheckable(True)
        act_m_wheel_src.setChecked(self.cfg.get('ctrl_alt_wheel_source', True))
        act_m_wheel_src.triggered.connect(lambda c: (self.cfg.update({'ctrl_alt_wheel_source': c}), self._persist_settings(), self._show_toast(f"Ctrl+Alt+Колесико (Источник): {'ВКЛ' if c else 'ВЫКЛ'}")))
        sub_mouse.addAction(act_m_wheel_src)
        help_wheel = QAction("Колёсико: звук · Ctrl: прозрачность · Shift: перемотка", menu)
        help_wheel.setEnabled(False)
        sub_mouse.addAction(help_wheel)

        menu.addSeparator()

        # Always on top
        act_pin = QAction("📌 Поверх всех окон", menu)
        act_pin.setCheckable(True)
        act_pin.setChecked(self.pinned)
        act_pin.triggered.connect(self._toggle_pin)
        menu.addAction(act_pin)

        act_lock_pos = QAction("⚓ Зафиксировать положение (без переноса)", menu)
        act_lock_pos.setCheckable(True)
        act_lock_pos.setChecked(self.lock_position)
        act_lock_pos.triggered.connect(self._toggle_lock_position)
        menu.addAction(act_lock_pos)

        act_lock_sz = QAction("🔒 Зафиксировать размер (без ресайза)", menu)
        act_lock_sz.setCheckable(True)
        act_lock_sz.setChecked(self.lock_size)
        act_lock_sz.triggered.connect(self._toggle_lock_size)
        menu.addAction(act_lock_sz)

        act_snap = QAction("🧲 Магнит к краям (без скрытия)", menu)
        act_snap.setCheckable(True)
        act_snap.setChecked(self.snap_to_edges)
        act_snap.triggered.connect(self._toggle_snap_to_edges)
        menu.addAction(act_snap)

        act_wheel = QAction("🔊 Регулировка звука колёсиком", menu)
        act_wheel.setCheckable(True)
        act_wheel.setChecked(self.wheel_volume)
        act_wheel.triggered.connect(self._toggle_wheel_volume)
        menu.addAction(act_wheel)

        act_cover = QAction("🖼 Показывать обложку трека", menu)
        act_cover.setCheckable(True)
        act_cover.setChecked(self.cfg.get('show_cover_art', True))
        act_cover.triggered.connect(self._toggle_show_cover)
        menu.addAction(act_cover)

        act_glow = QAction("✨ Неоновое свечение (Ambient Glow)", menu)
        act_glow.setCheckable(True)
        act_glow.setChecked(self.cfg.get('enable_ambient_glow', True))
        act_glow.triggered.connect(self._toggle_ambient_glow)
        menu.addAction(act_glow)

        # Legacy free_desktop_mode is intentionally no longer displayed.
        # The layer selector is in the compact menu and General settings.

        # Star song (accessible in menu even if hidden in header)
        star_txt = "★ Убрать из избранного" if self._starred else "☆ Добавить в избранное"
        act_star = QAction(star_txt, menu)
        act_star.setVisible(getattr(self,'_cap_vis',(False,False,False))[0])
        act_star.triggered.connect(self._toggle_star)
        menu.addAction(act_star)

        dislike_txt = "👎 Снять дизлайк (1★)" if getattr(self, '_disliked', False) else "👎 Дизлайк (1★)"
        act_dislike = QAction(dislike_txt, menu)
        _cv2 = getattr(self, '_cap_vis', (False,))
        act_dislike.setVisible(bool(_cv2[7] if len(_cv2) >= 8 else _cv2[0]))
        act_dislike.triggered.connect(self._toggle_dislike)
        menu.addAction(act_dislike)

        # Repeat mode cycle
        rep_labels = {'off': '🔁 Повтор: Выкл', 'track': '🔂 Повтор: Трек', 'playlist': '🔁 Повтор: Очередь'}
        act_rep = QAction(rep_labels.get(self._repeat_mode, '🔁 Повтор'), menu)
        act_rep.triggered.connect(self._cycle_repeat)
        act_rep.setVisible(getattr(self,"_cap_vis",(False,False,False))[1])
        menu.addAction(act_rep)

        # Autostart & Smart App Triggers
        act_auto = QAction("🚀 Автозапуск и триггеры программ...", menu)
        act_auto.triggered.connect(self._open_smart_launch_dialog)
        menu.addAction(act_auto)

        # Lyrics toggle
        act_lyr = QAction("📜 Текст песни", menu)
        act_lyr.triggered.connect(self._toggle_lyrics)
        menu.addAction(act_lyr)

        # Submenu: 🎤 Караоке и субтитры
        sub_lrc = menu.addMenu("🎤 Караоке-субтитры")
        act_k_on = QAction("✨ Включить живые караоке-строки (LRCLIB)", menu)
        act_k_on.setCheckable(True)
        act_k_on.setChecked(self.cfg.get('enable_karaoke_lyrics', False))
        act_k_on.triggered.connect(self._toggle_karaoke_lyrics)
        sub_lrc.addAction(act_k_on)
        act_k_win = QAction("📜 Открыть полное окно текста", menu)
        act_k_win.triggered.connect(self._toggle_lyrics)
        sub_lrc.addAction(act_k_win)

        # Submenu: ⌨️ Глобальные хоткеи
        sub_hk = menu.addMenu("⌨️ Глобальные хоткеи")
        act_hk_on = QAction("Включить глобальные хоткеи", menu)
        act_hk_on.setCheckable(True)
        act_hk_on.setChecked(self.cfg.get('enable_global_hotkeys', False))
        act_hk_on.triggered.connect(self._toggle_global_hotkeys)
        sub_hk.addAction(act_hk_on)
        sub_hk.addSeparator()
        for slot,shortcut in normalize_bindings(self.cfg.get('global_hotkey_bindings')).items():
            if shortcut:
                act = QAction(f"{shortcut} : {HOTKEY_LABELS[slot]}", menu)
                act.setProperty("nathud_hotkey_slot",slot)
                act.setProperty("nathud_hotkey_shortcut",shortcut)
                act.setEnabled(False);sub_hk.addAction(act)

        # Edge Dock action
        act_dock = QAction("🧲 Автоскрытие за край (Dock & Peek)", menu)
        act_dock.setCheckable(True)
        act_dock.setChecked(self.cfg.get('edge_dock_enabled', False))
        act_dock.triggered.connect(self._toggle_edge_dock)
        menu.addAction(act_dock)

        menu.addSeparator()

        # Opacity submenu (All values by 5% from 100% to 10%)
        opac_menu = menu.addMenu("🎚 Прозрачность")
        opac_menu.setStyleSheet(menu.styleSheet())

        # High opacity group (100% - 60%)
        m_high = opac_menu.addMenu("Высокая (100% – 60%)")
        m_high.setStyleSheet(menu.styleSheet())
        for pct in [100, 95, 90, 85, 80, 75, 70, 65, 60]:
            p_val = pct / 100.0
            act_op = QAction(f"{pct}%", menu)
            act_op.setCheckable(True)
            act_op.setChecked(abs(self.opacity - p_val) < 0.024)
            act_op.triggered.connect(lambda _, val=p_val: self._set_opacity(val))
            m_high.addAction(act_op)

        # Low opacity group (55% - 5%)
        m_low = opac_menu.addMenu("Низкая (55% – 5%)")
        m_low.setStyleSheet(menu.styleSheet())
        for pct in [55, 50, 45, 40, 35, 30, 25, 20, 15, 10, 5]:
            p_val = pct / 100.0
            act_op = QAction(f"{pct}%", menu)
            act_op.setCheckable(True)
            act_op.setChecked(abs(self.opacity - p_val) < 0.024)
            act_op.triggered.connect(lambda _, val=p_val: self._set_opacity(val))
            m_low.addAction(act_op)

        opac_menu.addSeparator()
        # Direct quick presets
        for pct in [100, 95, 80, 65, 45]:
            p_val = pct / 100.0
            act_op = QAction(f"Быстро: {pct}%", menu)
            act_op.setCheckable(True)
            act_op.setChecked(abs(self.opacity - p_val) < 0.024)
            act_op.triggered.connect(lambda _, val=p_val: self._set_opacity(val))
            opac_menu.addAction(act_op)

        # Reset geometry
        act_reset = QAction("🔄 Сбросить размер (340x95)", menu)
        act_reset.triggered.connect(self._reset_geometry)
        menu.addAction(act_reset)

        menu.addSeparator()

        act_taskbar = QAction("Только в трее (без панели задач)", menu)
        act_taskbar.setCheckable(True)
        act_taskbar.setChecked(self.cfg.get('hide_from_taskbar', True))
        act_taskbar.triggered.connect(self._toggle_taskbar_visibility)
        menu.addAction(act_taskbar)

        act_close_tray = QAction("Кнопка [✕] сворачивает в трей", menu)
        act_close_tray.setCheckable(True)
        act_close_tray.setChecked(self.cfg.get('close_to_tray', True))
        act_close_tray.triggered.connect(self._toggle_close_to_tray)
        menu.addAction(act_close_tray)

        menu.addSeparator()

        # Language submenu
        sub_lang = menu.addMenu(tr('menu_lang','ru'))
        sub_lang.setStyleSheet(menu.styleSheet())
        for l_code, l_name in LANGUAGES:
            act_l = QAction(l_name, menu)
            act_l.setCheckable(True)
            act_l.setProperty('nathud_language_option',l_code)
            act_l.setChecked(self.current_lang == l_code)
            act_l.triggered.connect(lambda _, c=l_code: self._set_language(c))
            sub_lang.addAction(act_l)

        # About & Support Dialog
        act_about = QAction(tr('menu_about','ru'), menu)
        act_about.triggered.connect(self._open_about_dialog)
        menu.addAction(act_about)
        menu.addAction(tr('about_support','ru'), self._open_support_dialog)

        menu.addSeparator()

        act_hide = QAction(tr('menu_hide','ru'), menu)
        act_hide.triggered.connect(self._manual_hide)
        menu.addAction(act_hide)

        act_quit = QAction(tr('menu_exit','ru'), menu)
        act_quit.triggered.connect(self._quit_app)
        menu.addAction(act_quit)

        return menu


    def contextMenuEvent(self,event):
        if getattr(self,'_suppress_next_context_menu',False):
            self._suppress_next_context_menu=False; return
        menu=__import__('hud_context_menu').build_hud_context_menu(self, support_cb=self._open_support_dialog)
        menu.exec(event.globalPos()); menu.deleteLater()


    def _open_organized_settings(self, initial_tab=None):
        dlg=QDialog(self); dlg.setWindowTitle('NatHUD — настройки'); dlg.resize(840,560)
        dlg.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint,True)
        dlg.setStyleSheet('''QDialog,QScrollArea,QScrollArea>QWidget>QWidget {background:#151925;color:#dce3f5;} QLabel,QCheckBox{color:#dce3f5;} QTabWidget::pane{border:1px solid #394257;} QTabBar::tab{background:#242938;color:#b8c6e4;padding:7px 9px;} QTabBar::tab:selected{background:#3b5277;color:white;} QPushButton,QToolButton,QComboBox,QLineEdit,QSpinBox,QDoubleSpinBox{background:#252c3c;color:#e1e7fa;border:1px solid #414b63;border-radius:4px;padding:5px;} QPushButton:hover,QToolButton:hover{background:#34405a;} QComboBox QAbstractItemView{background:#252c3c;color:#e1e7fa;selection-background-color:#3c577d;}''')
        from qt_compat.QtWidgets import QLineEdit, QListWidget
        root=QVBoxLayout(dlg)
        search_row=QHBoxLayout(); search_row.setContentsMargins(0,0,0,0); search_row.setSpacing(8)
        search=QLineEdit();search.setPlaceholderText('Поиск по названию настройки…');search_row.addWidget(search,1)
        all_tabs_chk=QCheckBox('Все разделы'); all_tabs_chk.setChecked(bool(self.cfg.get('settings_show_all_tabs',False))); search_row.addWidget(all_tabs_chk)
        root.addLayout(search_row)
        CORE_TABS=frozenset(('Общие','Размеры','Оформление','Микшер','Источники','Мышь'))
        def _tab_has_active_feature(tab_name):
            if tab_name=='Музыка':return bool(str(self.cfg.get('navidrome_url','') or '').strip())
            if tab_name=='Хоткеи':return bool(self.cfg.get('enable_global_hotkeys',False))
            if tab_name=='Устройства':return bool(self.cfg.get('network_media_enabled',False) or self.cfg.get('network_devices'))
            if tab_name=='Telegram':return bool(self.cfg.get('remote_bot_enabled',False) or str(self.cfg.get('remote_bot_url','') or '').strip())
            if tab_name=='Плагины':return bool(self.cfg.get('user_plugins_enabled',False))
            return False
        def _set_row_active(form, widget, active):
            if widget is None:return
            widget.setEnabled(bool(active))
            widget.setProperty('_nathud_row_hidden', not bool(active))
            try:form.setRowVisible(widget, bool(active))
            except Exception:pass
        def _sync_nav_tabs(q=''):
            show_all=bool(all_tabs_chk.isChecked())
            for i,tab_name in enumerate(forms):
                if q:
                    continue
                vis=show_all or tab_name in CORE_TABS or tab_name==forced_tab or _tab_has_active_feature(tab_name)
                nav.item(i).setHidden(not vis)
                tabs.setTabEnabled(i,True)
            if not q and nav.item(tabs.currentIndex()).isHidden():
                tabs.setCurrentIndex(0)
        body=QHBoxLayout(); root.addLayout(body,1)
        nav=QListWidget(); nav.setObjectName('settingsNavigation'); nav.setFixedWidth(145)
        nav.setStyleSheet('QListWidget{background:#151925;color:#dce3f5;border:1px solid #394257;} QListWidget::item{padding:8px 5px;} QListWidget::item:selected{background:#3b5277;color:#fff;}')
        body.addWidget(nav); tabs=QTabWidget();tabs.tabBar().hide();body.addWidget(tabs,1)
        forms={}
        for name in ('Общие','Размеры','Оформление','Кнопки','Источники','Микшер','Музыка','Мышь','Хоткеи','Устройства','Telegram','Плагины','Дополнительно'):
            scroll=QScrollArea(); scroll.setWidgetResizable(True); page=QWidget(); form=QFormLayout(page); form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows); scroll.setWidget(page); tabs.addTab(scroll,name); forms[name]=form;nav.addItem(name)
        forced_tab=initial_tab if isinstance(initial_tab,str) and initial_tab in forms else None
        language_select=QComboBox()
        for code,name in LANGUAGES:language_select.addItem(name,code)
        language_select.setCurrentIndex(language_select.findData(self.current_lang))
        forms['Общие'].addRow('Язык интерфейса',language_select)
        language_select.currentIndexChanged.connect(lambda _:self._set_language(language_select.currentData()))
        btn_wiz=QPushButton('Мастер настройки…'); btn_wiz.clicked.connect(lambda:__import__('hud_onboarding').open_onboarding_wizard(dlg.parentWidget() or self)); forms['Общие'].addRow(btn_wiz)
        btn_recover_gen=QPushButton('Показать и вернуть HUD на экран'); forms['Общие'].addRow(btn_recover_gen)
        nav.currentRowChanged.connect(lambda i:tabs.setCurrentIndex(i) if i>=0 and tabs.isTabEnabled(i) else None)
        tabs.currentChanged.connect(nav.setCurrentRow);nav.setCurrentRow(0)
        def commit(key,value):
            if key in ('feishin_native_volume','feishin_remote_port','browser_mixer_fallback'):self._invalidate_local_commands()
            if key in ('navidrome_url','navidrome_user') and self.cfg.get(key)!=value:
                self.cfg['navidrome_pass']='' # never forward old credentials to a new endpoint/account
                self.cfg.pop('_navidrome_runtime_password',None)
                self._star_identity=None; self._star_checked=False; self._current_cover_key=None
            changed=self.cfg.get(key)!=value
            self.cfg[key]=value; self._persist_settings(); self._refresh_card_style(force=True)
            if changed and key=='taskbar_widget_width' and self._taskbar_widget_active():
                self._widget_policy.reset(); self._widget_epoch+=1; self._widget_next_scan=0.
                if getattr(self,'_widget_last_slot',None) is not None and getattr(self,'_widget_in_slot',False):
                    self._widget_grace_until=time.monotonic()+2.5
                self._queue_taskbar_check()
            if changed and key in ('remote_bot_url','remote_bot_device_id'):self._init_remote_bot()
            if changed and key=='remote_bot_max_volume' and getattr(self,'remote_bot_bridge',None):self.remote_bot_bridge.client.max_volume=float(value)
            if hasattr(self,'stack'):
                idx=self.stack.currentIndex()
                if idx==4 and hasattr(self,'custom_page'):
                    self.custom_page.set_canvas_size(self.width(),self.height())
                elif 0<=idx<4:
                    f=(self._update_responsive_layout,self._update_cube_responsive_layout,self._update_card_responsive_layout,self._update_strip_responsive_layout)[idx]; f(self.width(),self.height())
        def spin(tab,label,key,lo,hi,default,decimal=False):
            x=QDoubleSpinBox() if decimal else QSpinBox(); x.setRange(lo,hi); x.setValue(self.cfg.get(key,default));
            if decimal: x.setSingleStep(.5)
            x.valueChanged.connect(lambda v:commit(key,v)); forms[tab].addRow(label,x); return x
        def combo(tab,label,key,choices,default):
            x=QComboBox()
            for title,val in choices:x.addItem(title,val)
            idx=x.findData(self.cfg.get(key,default)); x.setCurrentIndex(max(0,idx)); x.currentIndexChanged.connect(lambda _:commit(key,x.currentData())); forms[tab].addRow(label,x); return x
        def check(tab,label,key,default=False,callback=None):
            box=QCheckBox(); box.setChecked(bool(self.cfg.get(key,default))); box.toggled.connect(callback or (lambda v:commit(key,v))); forms[tab].addRow(label,box);return box
        def field(tab,label,key,callback=None):
            x=QLineEdit(str(self.cfg.get(key,''))); x.editingFinished.connect(lambda: (callback or (lambda v:commit(key,v)))(x.text().strip())); forms[tab].addRow(label,x); return x
        overlay_chk=follow_tb_chk=fs_cb=None
        side_cb=tb_cb=wm_cb=ab_cb=width_spin=layer_cb=uia_chk=None
        cur_size_lbl=QLabel(''); forms['Размеры'].addRow('Текущий размер',cur_size_lbl)
        sz_row=QHBoxLayout(); sz_row.setContentsMargins(0,0,0,0)
        win_w_spin=QSpinBox(); win_w_spin.setObjectName('directWinWidth'); win_w_spin.setRange(38,2400); win_w_spin.setValue(self.width())
        win_h_spin=QSpinBox(); win_h_spin.setObjectName('directWinHeight'); win_h_spin.setRange(30,1200); win_h_spin.setValue(self.height())
        btn_apply_sz=QPushButton('Применить размер'); btn_apply_sz.setObjectName('applyDirectSize')
        sz_row.addWidget(win_w_spin); sz_row.addWidget(QLabel('×')); sz_row.addWidget(win_h_spin); sz_row.addWidget(btn_apply_sz)
        sz_wrap=QWidget(); sz_wrap.setLayout(sz_row); forms['Размеры'].addRow('Размер окна (Ш × В)',sz_wrap)
        q_row=QGridLayout(); q_row.setContentsMargins(0,0,0,0); q_row.setHorizontalSpacing(6); q_row.setVerticalSpacing(4)
        quick_btns=[]
        for q_idx,(q_label,qw,qh,qm) in enumerate((
            ('Полоса (260×38)',260,38,'strip'),
            ('Плеер (340×95)',340,95,'wide'),
            ('Кубик (86×86)',86,86,'cube'),
            ('Карточка (240×440)',240,440,'card'),
        )):
            qb=QPushButton(q_label); qb.setProperty('_nathud_quick_preset',(qw,qh,qm))
            q_row.addWidget(qb,q_idx//2,q_idx%2); quick_btns.append(qb)
        q_wrap=QWidget(); q_wrap.setLayout(q_row); forms['Размеры'].addRow('Быстрые режимы',q_wrap)
        def refresh_size_ui():
            w,h=self.width(),self.height()
            cur_size_lbl.setText(f'{w} × {h} · {self.ui(layout_mode_name(w,h))}')
            for sp,val in ((win_w_spin,w),(win_h_spin,h)):
                prev=sp.blockSignals(True)
                try:sp.setValue(int(val))
                finally:sp.blockSignals(prev)
            if width_spin is not None:
                prev=width_spin.blockSignals(True)
                try:width_spin.setValue(int(self.cfg.get('taskbar_widget_width',420)))
                finally:width_spin.blockSignals(prev)
        if sys.platform == 'win32':
            overlay_chk=check('Размеры','Разрешить поверх панели задач','taskbar_overlay',False,lambda v: None)
            follow_tb_chk=QCheckBox(); follow_tb_chk.setChecked(self.cfg.get('fullscreen_behavior','keep')=='follow_taskbar'); forms['Размеры'].addRow('Скрывать без панели задач (игры / фуллскрин)',follow_tb_chk)
        if win11_supported():
            from taskbar_backends import DEFAULT_TASKBAR_BACKEND
            side_cb=QComboBox()
            for title,val in (('Выкл (свободно)','off'),('Слева (авто)','left'),('Справа (авто)','right')):
                side_cb.addItem(title,val)
            side_cb.setCurrentIndex(max(0,side_cb.findData(self.cfg.get('taskbar_widget_side','off'))))
            forms['Размеры'].addRow('Виджет панели Windows 11',side_cb)
            tb_cb=QComboBox()
            for title,val in (
                ('Встроить в панель задач (SetParent)','embed'),
                ('Собственное окно панели (Owned)','owned'),
                ('Поверх панели задач (Overlay)','overlay'),
                ('Отдельная полоса экрана (AppBar)','appbar'),
            ):
                tb_cb.addItem(title,val)
            tb_cb.setCurrentIndex(max(0,tb_cb.findData(self.cfg.get('taskbar_widget_backend',DEFAULT_TASKBAR_BACKEND))))
            forms['Размеры'].addRow('Способ размещения на панели',tb_cb)
            uia_chk=check('Размеры','Авто-обход иконок панели (UIA)','taskbar_widget_auto_uia',True,lambda v: None)
            wm_cb=QComboBox()
            for title,val in (('Заполнить свободное место','fill'),('Фиксированная ширина','fixed')):
                wm_cb.addItem(title,val)
            wm_cb.setCurrentIndex(max(0,wm_cb.findData(self.cfg.get('taskbar_widget_width_mode','fill'))))
            forms['Размеры'].addRow('Ширина на панели задач',wm_cb)
            ab_cb=QComboBox()
            for title,val in (('Снизу (над панелью задач)','bottom'),('Сверху экрана','top')):
                ab_cb.addItem(title,val)
            ab_cb.setCurrentIndex(max(0,ab_cb.findData(self.cfg.get('taskbar_appbar_edge','bottom'))))
            forms['Размеры'].addRow('Край полосы AppBar',ab_cb)
            width_spin=spin('Размеры','Ширина виджета панели (логические px)','taskbar_widget_width',64,1600,420)
            note=QLabel('Режим окна → Виджет панели Windows 11: слева или справа. Если безопасного места нет, возвращается обычный размер.');note.setWordWrap(True);forms['Размеры'].addRow(note)
        btn_recover_sz=QPushButton('Сбросить размер и вернуть в центр'); forms['Размеры'].addRow(btn_recover_sz)
        def sync_taskbar_ui():
            if layer_cb is not None:
                prev=layer_cb.blockSignals(True)
                try:layer_cb.setCurrentIndex(max(0,layer_cb.findData(self.window_layer_mode)))
                finally:layer_cb.blockSignals(prev)
            if overlay_chk is not None:
                prev=overlay_chk.blockSignals(True)
                try:overlay_chk.setChecked(bool(self.cfg.get('taskbar_overlay',False)))
                finally:overlay_chk.blockSignals(prev)
            if follow_tb_chk is not None:
                prev=follow_tb_chk.blockSignals(True)
                try:follow_tb_chk.setChecked(self.cfg.get('fullscreen_behavior','keep')=='follow_taskbar')
                finally:follow_tb_chk.blockSignals(prev)
            if fs_cb is not None:
                prev=fs_cb.blockSignals(True)
                try:fs_cb.setCurrentIndex(max(0,fs_cb.findData(self.cfg.get('fullscreen_behavior','keep'))))
                finally:fs_cb.blockSignals(prev)
            if side_cb is not None:
                w_on=self._taskbar_widget_active()
                prev=side_cb.blockSignals(True)
                try:
                    target=self.cfg.get('taskbar_widget_side','off') if w_on else 'off'
                    side_cb.setCurrentIndex(max(0,side_cb.findData(target)))
                finally:side_cb.blockSignals(prev)
                be=self.cfg.get('taskbar_widget_backend',DEFAULT_TASKBAR_BACKEND)
                wm=self.cfg.get('taskbar_widget_width_mode','fill')
                auto_uia=bool(self.cfg.get('taskbar_widget_auto_uia',True))
                if uia_chk is not None:
                    prev_u=uia_chk.blockSignals(True)
                    try:uia_chk.setChecked(auto_uia)
                    finally:uia_chk.blockSignals(prev_u)
                    _set_row_active(forms['Размеры'],uia_chk,w_on and be!='appbar')
                _set_row_active(forms['Размеры'],tb_cb,w_on)
                _set_row_active(forms['Размеры'],wm_cb,w_on and be!='appbar' and auto_uia)
                _set_row_active(forms['Размеры'],ab_cb,w_on and be=='appbar')
                _set_row_active(forms['Размеры'],width_spin,w_on and be!='appbar' and (not auto_uia or wm=='fixed'))
            refresh_size_ui()
        btn_apply_sz.clicked.connect(lambda: (self._set_preset_size(win_w_spin.value(), win_h_spin.value()), sync_taskbar_ui()))
        for qb in quick_btns:
            qw,qh,qm=qb.property('_nathud_quick_preset')
            qb.clicked.connect(lambda _c=False,w=qw,h=qh,m=qm: (self._set_preset_size(w,h,mode=m), sync_taskbar_ui()))
        btn_recover_gen.clicked.connect(lambda: (self._recover_from_tray(), sync_taskbar_ui()))
        btn_recover_sz.clicked.connect(lambda: (self._reset_geometry(), self._recover_from_tray(), sync_taskbar_ui()))
        if overlay_chk is not None:
            overlay_chk.toggled.disconnect()
            overlay_chk.toggled.connect(lambda v: (self._toggle_taskbar_overlay(v), sync_taskbar_ui()))
        if follow_tb_chk is not None:
            follow_tb_chk.toggled.connect(lambda v: (__import__('hud_actions').toggle_follow_taskbar(self, v, lambda c: self._persist_settings()), sync_taskbar_ui()))
        if uia_chk is not None:
            uia_chk.toggled.disconnect()
            uia_chk.toggled.connect(lambda v: (self._toggle_taskbar_widget_auto_uia(v), sync_taskbar_ui()))
        if side_cb is not None:
            side_cb.currentIndexChanged.connect(lambda _: (self._set_taskbar_widget(side_cb.currentData()), sync_taskbar_ui()))
            tb_cb.currentIndexChanged.connect(lambda _: (self._set_taskbar_widget_backend(tb_cb.currentData()), sync_taskbar_ui()))
            wm_cb.currentIndexChanged.connect(lambda _: (self._set_taskbar_widget_width_mode(wm_cb.currentData()), sync_taskbar_ui()))
            ab_cb.currentIndexChanged.connect(lambda _: (self._set_taskbar_appbar_edge(ab_cb.currentData()), sync_taskbar_ui()))
        sync_taskbar_ui()
        snap_chk=check('Размеры','Магнит к краям (без скрытия)','snap_to_edges',True,lambda v: (self._toggle_snap_to_edges(v), _set_row_active(forms['Размеры'],snap_spin,bool(v))))
        snap_spin=spin('Размеры','Сила магнита (px)','snap_distance_px',0,40,16)
        _set_row_active(forms['Размеры'],snap_spin,bool(snap_chk.isChecked()))
        dock_chk=check('Размеры','Автоскрытие за край (Dock & Peek)','edge_dock_enabled',False,lambda v:(self._toggle_edge_dock(v), sync_dock_ui()))
        dock_trig_cb=combo('Размеры','Способ раскрытия дока','edge_dock_trigger',[('При наведении мыши','hover'),('По клику на язычок','click'),('Оба (наведение + закрепление)','both')],'hover')
        dock_peek_chk=check('Размеры','Показывать при смене трека','edge_dock_peek_on_track',True,lambda v:commit('edge_dock_peek_on_track',bool(v)))
        pill_chk=check('Размеры','Режим Dynamic Pill (капсула сверху)','dynamic_pill_enabled',False,lambda v: (commit('dynamic_pill_enabled',bool(v)), __import__('hud_actions').sync_hud_polish(self), sync_dock_ui()))
        def sync_dock_ui():
            d_on=bool(dock_chk.isChecked())
            p_on=bool(pill_chk.isChecked())
            _set_row_active(forms['Размеры'],dock_trig_cb,d_on)
            _set_row_active(forms['Размеры'],dock_peek_chk,d_on or p_on)
        sync_dock_ui()
        idle_cb=combo('Размеры','Автоскрытие при паузе / простое','idle_autohide_sec',[('Выключено',0),('15 сек',15),('30 сек',30),('60 сек',60),('2 мин',120),('5 мин',300)],0)
        idle_cb.currentIndexChanged.connect(lambda _: __import__('hud_actions').sync_hud_polish(self))
        if side_cb is not None:
            from qt_compat.QtWidgets import QApplication as _QA
            tb_mon_cb=QComboBox()
            tb_mon_cb.addItem(self.ui('Авто'),'')
            for _scr in _QA.screens():
                _sn=_scr.name()
                tb_mon_cb.addItem(_sn,_sn)
            _cur_mon=str(self.cfg.get('taskbar_widget_monitor','') or '')
            tb_mon_cb.setCurrentIndex(max(0,tb_mon_cb.findData(_cur_mon)))
            tb_mon_cb.currentIndexChanged.connect(lambda _: self._set_taskbar_widget(self.cfg.get('taskbar_widget_side','left') if self._taskbar_widget_active() else 'left', tb_mon_cb.currentData() or None))
            forms['Размеры'].addRow('Монитор панели задач',tb_mon_cb)
            _set_row_active(forms['Размеры'],tb_mon_cb,self._taskbar_widget_active())
        check('Размеры','Умное скрытие от окон (Smart Dodge)','smart_dodge_enabled',False,lambda v: (commit('smart_dodge_enabled',bool(v)), __import__('hud_actions').sync_hud_polish(self)))
        check('Размеры','Заблокировать размер','lock_size',False,lambda v: self._toggle_lock_size(v))
        check('Размеры','Заблокировать положение','lock_position',False,lambda v: self._toggle_lock_position(v))
        btn_cl=QPushButton('Конструктор макета…'); forms['Размеры'].addRow(btn_cl)
        custom_chk=check('Размеры','Свой макет HUD','custom_layout_enabled',False,self._toggle_custom_layout)
        def _open_cl():
            self._open_custom_layout_wizard()
            wiz=getattr(self,'_custom_layout_wizard',None)
            if wiz is not None:
                wiz.finished.connect(lambda _r: (sync_check(custom_chk,self.cfg.get('custom_layout_enabled',False)), sync_taskbar_ui()))
        btn_cl.clicked.connect(_open_cl)
        fs_cb=combo('Общие','Полноэкранные игры','fullscreen_behavior',[('Оставлять поверх','keep'),('Скрывать','hide'),('Только с панелью задач','follow_taskbar'),('Пропускать клики','click_through')],'keep')
        fs_cb.currentIndexChanged.connect(lambda _: (__import__('fullscreen_mode').apply_fullscreen_tick(self), sync_taskbar_ui()))
        btn_diag=QPushButton('Диагностика подключений…'); btn_diag.clicked.connect(lambda:__import__('hud_diagnostics').open_diagnostics_dialog(dlg.parentWidget() or self)); forms['Источники'].addRow(btn_diag)
        def _connect_vlc_btn():
            ok, msg = __import__('vlc_autoconnect').connect_vlc_one_click(self)
            self._show_toast(msg if ok else f'VLC: {msg}')
        btn_vlc=QPushButton('Подключить VLC автоматически'); btn_vlc.clicked.connect(_connect_vlc_btn); forms['Источники'].addRow(btn_vlc)
        check('Мышь','Обычное колесо — громкость','wheel_volume',True,self._toggle_wheel_volume)
        field('Источники','Путь к Feishin.exe','feishin_executable')
        field('Источники','MPV pipe (точное имя)', 'mpv_pipe',self._change_mpv_pipe_setting)
        smtc_ign_edit=QLineEdit(', '.join(self.cfg.get('smtc_ignored_apps') or []))
        smtc_ign_edit.setPlaceholderText('Discord, Telegram, WhatsApp')
        smtc_ign_edit.editingFinished.connect(lambda: __import__('hud_actions').set_smtc_ignored_apps(self, [x.strip() for x in smtc_ign_edit.text().split(',') if x.strip()]))
        forms['Источники'].addRow('Игнорируемые приложения SMTC', smtc_ign_edit)
        btn_smtc_clr=QPushButton('Очистить чёрный список SMTC')
        btn_smtc_clr.clicked.connect(lambda: (smtc_ign_edit.setText(''), __import__('hud_actions').set_smtc_ignored_apps(self, []), self._show_toast(self.ui('Список очищен'))))
        forms['Источники'].addRow(btn_smtc_clr)
        field('Музыка','Navidrome URL','navidrome_url')
        field('Музыка','Navidrome пользователь','navidrome_user')
        def navidrome_password():
            target=target_for(self._settings_profile_path(),self.cfg.get('navidrome_url',''),self.cfg.get('navidrome_user',''))
            if not target:self._show_toast('Сначала укажите URL и пользователя Navidrome');return
            pw,ok=QInputDialog.getText(dlg,'Navidrome',self.ui('Пароль'),QLineEdit.EchoMode.Password)
            if not ok:return
            try:
                write_password(target,self.cfg['navidrome_user'],pw)
                self.cfg['_navidrome_runtime_password']=read_password(target)
                self.cfg['navidrome_pass']='';self._persist_settings()
                self._cover_retry.clear();self._star_checked=False;self._star_retry_after=0.
                self._show_toast('Пароль сохранён в Windows Credential Manager')
            except Exception as exc:
                safe_failure('Navidrome credential save',exc);self._show_toast('Не удалось сохранить пароль')
        button=QPushButton('Задать пароль Navidrome…');button.clicked.connect(navidrome_password);forms['Музыка'].addRow(button)
        note=QLabel('Пароль хранится в Windows Credential Manager, отдельно для каждого профиля и сервера.');note.setWordWrap(True);forms['Музыка'].addRow(note)
        check('Музыка','Офлайн-кэш текстов','offline_lyrics_cache',True,self._set_lyrics_cache_enabled)
        button=QPushButton('Браузер: настроить и привязать вкладку');button.clicked.connect(lambda _=False:self._start_browser_bridge());forms['Источники'].addRow(button)
        button=QPushButton('Отключить локальный мост браузера');button.clicked.connect(self._stop_browser_bridge);forms['Источники'].addRow(button)
        note=QLabel('Локальный мост браузера не включает сканирование LAN. После однократной настройки расширение переподключается автоматически.');note.setWordWrap(True);forms['Источники'].addRow(note)
        tg_enable_cb=check('Telegram', 'Включить NatHUD Remote Bot', 'remote_bot_enabled', False, lambda v: (self._toggle_remote_bot(v), sync_tg_ui()))
        tg_url_edit=field('Telegram', 'URL брокера / сервера', 'remote_bot_url')
        tg_id_edit=field('Telegram', 'ID устройства HUD', 'remote_bot_device_id')
        tg_vol_sp=spin('Telegram', 'Макс. громкость бота (%)', 'remote_bot_max_volume', 10, 100, 80)
        btn_pair = QPushButton('Запросить код сопряжения (/pair)')
        btn_pair.clicked.connect(self._request_remote_bot_pairing)
        forms['Telegram'].addRow(btn_pair)
        btn_revoke = QPushButton('Сбросить привязку (Revoke)')
        btn_revoke.clicked.connect(self._revoke_remote_bot_pairing)
        forms['Telegram'].addRow(btn_revoke)
        self._remote_bot_status_label=QLabel(getattr(self,'_remote_bot_notice','Не сопряжён'));self._remote_bot_status_label.setWordWrap(True);forms['Telegram'].addRow(self._remote_bot_status_label)
        def sync_tg_ui():
            tg_on=bool(tg_enable_cb.isChecked())
            for w in (tg_url_edit,tg_id_edit,tg_vol_sp,btn_pair,btn_revoke,self._remote_bot_status_label):
                _set_row_active(forms['Telegram'],w,tg_on)
        sync_tg_ui()
        note_tg = QLabel('Секрет хранится через Windows DPAPI, привязан к URL и ID устройства. Если защита недоступна — только в памяти; для восстановления /unpair ID. Сервер: постоянный реестр при включённом NATHUD_REMOTE_REGISTRY_PATH; без него регистрации только в RAM.\nУниверсальный бот управляет любым активным источником (Feishin, SMTC, Web, Cast, DLNA).\nВнешний Telegram-бот (опционально) работает независимо от HUD.')
        note_tg.setWordWrap(True)
        forms['Telegram'].addRow(note_tg)
        layer=QComboBox(); layer_cb=layer
        for title,mode in [('Поверх всех окон','top'),('Обычное окно','normal'),('Виджет рабочего стола (Win+D)','desktop')]: layer.addItem(title,mode)
        layer.setCurrentIndex(layer.findData(self.window_layer_mode)); layer.currentIndexChanged.connect(lambda _: (self._set_window_layer_mode(layer.currentData()), sync_taskbar_ui())); forms['Общие'].addRow('Режим окна',layer)
        info=QLabel('В режиме рабочего стола автопоказ и автоскрытие по приложениям приостановлены.'); info.setWordWrap(True); forms['Общие'].addRow(info)
        dbl_cb=combo('Размеры','Двойной клик','double_click_mode',[('Выключен','off'),('Следующий больший','larger'),('Следующий меньший','smaller'),('Выбранный размер','fixed'),('Между двумя','toggle')],'off')
        dbl_a_cb=combo('Размеры','Размер A','double_click_preset',[(f'{w} × {h}',[w,h]) for w,h in PRESETS],[340,95])
        dbl_b_cb=combo('Размеры','Размер B','double_click_alternate',[(f'{w} × {h}',[w,h]) for w,h in PRESETS],[340,95])
        def sync_dbl_ui():
            dm=dbl_cb.currentData()
            _set_row_active(forms['Размеры'],dbl_a_cb,dm in ('fixed','toggle'))
            _set_row_active(forms['Размеры'],dbl_b_cb,dm=='toggle')
        dbl_cb.currentIndexChanged.connect(lambda _: sync_dbl_ui())
        sync_dbl_ui()
        bcm_cb=combo('Оформление','Рамка / цвет','border_color_mode',[('Адаптивный','adaptive'),('Фиксированный','fixed'),('Без рамки','none')],'adaptive')
        auto_th_cb=check('Оформление','Авто-тема по Windows (светлая / тёмная)','auto_windows_theme',False,lambda v:(commit('auto_windows_theme',bool(v)),self.apply_theme(self.cfg.get('theme','tokyo_night')),sync_auto_theme_ui()))
        dark_opts=[(ti['name'],tk) for tk,ti in THEMES.items() if not ti.get('is_light')]
        light_opts=[(ti['name'],tk) for tk,ti in THEMES.items() if ti.get('is_light')]+[(ti['name'],tk) for tk,ti in THEMES.items() if not ti.get('is_light')]
        auto_dark_cb=combo('Оформление','Тёмная тема (авто)','auto_theme_dark',dark_opts,'tokyo_night')
        auto_light_cb=combo('Оформление','Светлая тема (авто)','auto_theme_light',light_opts,'fluent_light')
        auto_dark_cb.currentIndexChanged.connect(lambda _: self.apply_theme(self.cfg.get('theme','tokyo_night')) if self.cfg.get('auto_windows_theme',False) else None)
        auto_light_cb.currentIndexChanged.connect(lambda _: self.apply_theme(self.cfg.get('theme','tokyo_night')) if self.cfg.get('auto_windows_theme',False) else None)
        def sync_auto_theme_ui():
            a_on=bool(auto_th_cb.isChecked())
            _set_row_active(forms['Оформление'],auto_dark_cb,a_on)
            _set_row_active(forms['Оформление'],auto_light_cb,a_on)
        sync_auto_theme_ui()
        check('Оформление','Плавные анимации интерфейса','enable_animations',True,lambda v:commit('enable_animations',bool(v)))
        check('Оформление','Системное размытие Acrylic (Win11)','enable_acrylic_blur',True,lambda v:(commit('enable_acrylic_blur',bool(v)),__import__('hud_actions').sync_effective_theme_state(self)))
        check('Оформление','Бегущая строка длинного названия','enable_title_marquee',False,lambda v:(commit('enable_title_marquee',bool(v)),self._sync_state()))
        brm_cb=combo('Оформление','Скругление','border_radius_mode',[('По размеру','auto'),('Фиксированное','fixed')],'auto')
        br_spins={suffix:spin('Оформление','Скругление — '+title,'border_radius_'+suffix,0,32,10) for suffix,title in [('fixed','фиксированное'),('large','большое'),('medium','среднее'),('small','малое')]}
        bwm_cb=combo('Оформление','Толщина','border_width_mode',[('По режимам','auto'),('Общая','fixed')],'auto')
        color=QPushButton('Выбрать цвет рамки…');
        def choose():
            c=QColorDialog.getColor(QColor(self.cfg.get('border_color_fixed','#7aa2f7')),dlg)
            if c.isValid():
                commit('border_color_fixed',c.name()); commit('border_color_mode','fixed')
                prev=bcm_cb.blockSignals(True)
                try:bcm_cb.setCurrentIndex(max(0,bcm_cb.findData('fixed')))
                finally:bcm_cb.blockSignals(prev)
                sync_border_ui()
        color.clicked.connect(choose); forms['Оформление'].addRow(color)
        bop_spin=spin('Оформление','Непрозрачность рамки, %','border_opacity',0,100,80)
        bw_spins={key:spin('Оформление','Толщина рамки — '+label+' (px)', 'border_'+key,0,4,default,True) for key,label,default in [('width','общая',1),('width_nano','Nano',.5),('width_cube','Cube',1),('width_strip','Strip',.5),('width_wide','Wide',1),('width_card','Card',1.5)]}
        def sync_border_ui():
            has_border=self.cfg.get('border_color_mode','adaptive')!='none'
            _set_row_active(forms['Оформление'],color,has_border)
            _set_row_active(forms['Оформление'],bop_spin,has_border)
            _set_row_active(forms['Оформление'],bwm_cb,has_border)
            is_rad_fixed=self.cfg.get('border_radius_mode','auto')=='fixed'
            _set_row_active(forms['Оформление'],br_spins['fixed'],is_rad_fixed)
            for k in ('large','medium','small'): _set_row_active(forms['Оформление'],br_spins[k],not is_rad_fixed)
            is_bw_fixed=self.cfg.get('border_width_mode','auto')=='fixed'
            _set_row_active(forms['Оформление'],bw_spins['width'],has_border and is_bw_fixed)
            for k in ('width_nano','width_cube','width_strip','width_wide','width_card'):
                _set_row_active(forms['Оформление'],bw_spins[k],has_border and not is_bw_fixed)
        bcm_cb.currentIndexChanged.connect(lambda _: sync_border_ui())
        brm_cb.currentIndexChanged.connect(lambda _: sync_border_ui())
        bwm_cb.currentIndexChanged.connect(lambda _: sync_border_ui())
        sync_border_ui()
        for label,key,lo,hi,default in [('Громкость, %','wheel_volume_step',1,10,5),('Прозрачность, %','wheel_opacity_step',1,10,5),('Перемотка, сек','wheel_seek_step',1,60,5)]: spin('Мышь',label,key,lo,hi,default)
        for label,key in [('Ctrl + ЛКМ/ПКМ — предыдущий/следующий','ctrl_mouse_nav'),('Боковые кнопки мыши — пред./след. трек','mouse_xbtn_nav'),('Ctrl + колесо — прозрачность','ctrl_wheel_opacity'),('Shift + колесо — перемотка','shift_wheel_seek'),('Ctrl + Alt + колесо — источник','ctrl_alt_wheel_source'),('Среднее нажатие + движение — перенос','middle_drag_move'),('Ctrl + среднее нажатие — mute','ctrl_middle_mute')]:
            cb=QCheckBox(); cb.setChecked(bool(self.cfg.get(key,True))); cb.toggled.connect(lambda checked,k=key:commit(k,checked)); forms['Мышь'].addRow(label,cb)
        inv_seek_cb=QCheckBox(); inv_seek_cb.setChecked(bool(self.cfg.get('invert_wheel_seek',False))); inv_seek_cb.toggled.connect(lambda checked:commit('invert_wheel_seek',checked)); forms['Мышь'].addRow('Инвертировать Shift + колесо (перемотка)',inv_seek_cb)
        combo('Мышь','Левая кнопка по HUD (короткий клик)','left_click_action',[('Стандарт (перенос окна)','off'),('Предыдущий трек','prev'),('Следующий трек','next'),('Пауза / воспроизведение','play_pause')],'off')
        mid_cb=QComboBox()
        for _ml,_mv in [('Следующий источник','source'),('Следующий трек','next'),('Пауза / воспроизведение','play_pause'),('Отключить / включить звук','mute'),('Выключено','off')]: mid_cb.addItem(_ml,_mv)
        _cur_mid=__import__('hud_actions').resolve_middle_click_action(self.cfg)
        mid_cb.setCurrentIndex(max(0,mid_cb.findData(_cur_mid)))
        mid_cb.currentIndexChanged.connect(lambda _: (commit('middle_click_action',mid_cb.currentData()), commit('middle_click_source',mid_cb.currentData()!='off')))
        forms['Мышь'].addRow('Средняя кнопка (короткий клик)',mid_cb)
        combo('Мышь','Правая кнопка по HUD','right_click_action',[('Меню настроек (стандарт)','menu'),('Следующий трек (меню: Shift+ПКМ / трей)','next')],'menu')
        combo('Мышь','Двойной клик по HUD','double_click_action',[('Пауза / воспроизведение','play_pause'),('Отключить / включить звук','mute'),('Следующий трек','next'),('Предыдущий трек','prev'),('Сменить источник','source'),('Выключено','off')],'play_pause')
        combo('Мышь','Клик по обложке','cover_click_action',[('Открыть плеер','focus'),('Крупное превью','preview'),('Скрыть / показать обложку','toggle_cover'),('Выключено','off')],'focus')
        combo('Источники','Громкость Feishin','feishin_native_volume',[('MPV (совместимость)',False),('Авто: Feishin API → MPV',True)],True)
        spin('Источники','Порт Feishin Remote (localhost)','feishin_remote_port',1,65535,4333)
        def _cred_status_text():
            u, p, src = load_remote_credentials()
            if src == 'env': return f'Статус авторизации: из переменных среды ({u or "без логина"})'
            if src == 'wincred': return f'Статус авторизации: сохранено в Windows Credential Manager ({u or "без логина"})'
            return 'Статус авторизации: не задана (анонимный вход, если в Feishin пустой пароль)'
        feishin_cred_lbl = QLabel(_cred_status_text())
        feishin_cred_lbl.setWordWrap(True)
        def _edit_feishin_creds():
            from qt_compat.QtWidgets import QDialogButtonBox
            cdlg = QDialog(dlg); cdlg.setWindowTitle(self.ui('Авторизация Feishin Remote'))
            cdlg.setStyleSheet(dlg.styleSheet())
            cdlg.resize(460, 260)
            cf = QFormLayout(cdlg)
            port_now = int(self.cfg.get('feishin_remote_port', 4333) or 4333)
            tip = QLabel(self.ui('1) В Feishin включите Настройки → Удалённый (порт 4333). 2) Если пароль пустой — оставьте поле пустым или нажмите «Сбросить». 3) Нажмите «Проверить подключение».'))
            tip.setWordWrap(True)
            tip.setStyleSheet('color:#9fb0d4;font-size:8.5pt;')
            cf.addRow(tip)
            cu, cp, _ = load_remote_credentials()
            eu = QLineEdit(cu or 'feishin'); ep = QLineEdit(cp); ep.setEchoMode(QLineEdit.EchoMode.Password)
            ep.setPlaceholderText(self.ui('Введите пароль (пусто — без пароля)'))
            cf.addRow(self.ui('Логин Feishin Remote:'), eu); cf.addRow(self.ui('Пароль:'), ep)
            err = QLabel(''); err.setWordWrap(True); cf.addRow(err)
            btn_probe = QPushButton(self.ui('Проверить подключение'))
            def _do_probe():
                st, detail = probe_feishin_remote_sync(port_now, eu.text().strip(), ep.text())
                if st == 'ok':
                    err.setStyleSheet('color:#9ece6a;')
                    err.setText(self.ui('Подключено к Feishin Remote'))
                elif st == 'port_closed':
                    err.setStyleSheet('color:#f7768e;')
                    err.setText(self.ui('Порт закрыт — включите Настройки → Удалённый в Feishin'))
                elif st == 'auth_failed':
                    err.setStyleSheet('color:#e0af68;')
                    err.setText(self.ui('Ошибка авторизации — проверьте логин и пароль'))
                else:
                    err.setStyleSheet('color:#f7768e;')
                    err.setText(self.ui('Ошибка: ') + detail)
            btn_probe.clicked.connect(_do_probe)
            cf.addRow(btn_probe)
            btns = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Reset | QDialogButtonBox.StandardButton.Cancel)
            for role,label in ((QDialogButtonBox.StandardButton.Save,'Сохранить'),(QDialogButtonBox.StandardButton.Reset,'Сбросить'),(QDialogButtonBox.StandardButton.Cancel,'Отмена')):
                btns.button(role).setText(self.ui(label))
            btns.accepted.connect(lambda: None)
            def _save_c():
                try:
                    save_remote_credentials(eu.text().strip(), ep.text())
                    self._invalidate_local_commands()
                    feishin_cred_lbl.setText(_cred_status_text());localize_property(feishin_cred_lbl,'text',feishin_cred_lbl.text,feishin_cred_lbl.setText,self.ui)
                    cdlg.accept()
                except Exception as exc:
                    err.setStyleSheet('color:#f7768e;')
                    err.setText(self.ui('Ошибка: ')+str(exc))
            def _reset_c():
                clear_remote_credentials()
                self._invalidate_local_commands()
                feishin_cred_lbl.setText(_cred_status_text());localize_property(feishin_cred_lbl,'text',feishin_cred_lbl.text,feishin_cred_lbl.setText,self.ui)
                cdlg.accept()
            btns.accepted.connect(_save_c)
            btns.button(QDialogButtonBox.StandardButton.Reset).clicked.connect(_reset_c)
            btns.rejected.connect(cdlg.reject)
            cf.addRow(btns)
            cdlg.exec()
        btn_feishin_cred = QPushButton('Задать логин / пароль Feishin Remote…')
        btn_feishin_cred.clicked.connect(_edit_feishin_creds)
        btn_player_guide = QPushButton('Инструкция по плеерам…')
        def _open_player_guide():
            from hud_dialogs import PlayerSetupGuideDialog
            PlayerSetupGuideDialog(dlg, port=int(self.cfg.get('feishin_remote_port', 4333) or 4333), initial_tab='feishin').exec()
        btn_player_guide.clicked.connect(_open_player_guide)
        forms['Источники'].addRow(btn_feishin_cred)
        forms['Источники'].addRow(btn_player_guide)
        forms['Источники'].addRow(feishin_cred_lbl)
        combo('Источники','Громкость браузера без расширения','browser_mixer_fallback',[('Не трогать микшер',False),('Микшер всего браузера (не плеер)',True)],False)
        hint=QLabel('Нативный API: включите Remote Control в Feishin (порт 4333), затем задайте логин/пароль кнопкой выше (хранится в Windows Credential Manager, не в конфиге).');hint.setWordWrap(True);forms['Источники'].addRow(hint)
        # Modular WASAPI App Mixer tab (4 clear modes; default 'hud' = 0% idle overhead)
        mixer_mode_cb=QComboBox()
        for _ml, _mv in (
            ('Выключен (0% нагрузки)','off'),
            ('Только в NatHUD (по кнопке)','hud'),
            ('В NatHUD + иконка в трее (клик / колесо / мут)','tray'),
            ('Замена стандартного HUD Windows (Win10/11)','replace'),
        ):
            mixer_mode_cb.addItem(_ml,_mv)
        mixer_mode_cb.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        mixer_mode_cb.setMinimumContentsLength(18)
        _cur_mm=__import__('hud_actions').get_audio_mixer_mode(self.cfg)
        mixer_mode_cb.setCurrentIndex(max(0,mixer_mode_cb.findData(_cur_mm)))
        mixer_mode_cb.currentIndexChanged.connect(lambda _: (__import__('hud_actions').set_audio_mixer_mode(self,mixer_mode_cb.currentData()),sync_mixer_ui()))
        forms['Микшер'].addRow('Режим работы микшера',mixer_mode_cb)
        mixer_preset_cb=combo('Микшер','Вид микшера','mixer_preset',[
            ('Классический список (EarTrumpet)','flyout'),
            ('Студийный пульт (Фейдеры)','console'),
            ('Игровая панель (Game Bar)','gamebar'),
            ('Горизонтальная полоса (Док)','strip'),
            ('Нано-пилюли (Минимализм)','compact'),
        ],'flyout')
        mixer_preset_cb.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        mixer_preset_cb.setMinimumContentsLength(18)
        mixer_preset_cb.currentIndexChanged.connect(lambda _: (getattr(self,'_audio_mixer_win',None).set_preset(mixer_preset_cb.currentData()) if getattr(self,'_audio_mixer_win',None) is not None else None))
        mixer_opacity_sp=QSpinBox();mixer_opacity_sp.setRange(30,100);mixer_opacity_sp.setSingleStep(5);mixer_opacity_sp.setSuffix('%')
        mixer_opacity_sp.setValue(int(round(max(0.30,min(1.0,float(self.cfg.get('mixer_opacity',0.96))))*100)))
        def _on_mixer_opacity(val):
            op=max(0.30,min(1.0,float(val)/100.0))
            commit('mixer_opacity',op)
            mw=getattr(self,'_audio_mixer_win',None)
            if mw is not None and hasattr(mw,'apply_opacity'):mw.apply_opacity(op)
        mixer_opacity_sp.valueChanged.connect(_on_mixer_opacity)
        forms['Микшер'].addRow('Прозрачность микшера (%)',mixer_opacity_sp)
        def _sync_open_mixer(key, v):
            commit(key, v)
            mw=getattr(self,'_audio_mixer_win',None)
            if mw is not None:
                prev=mw.btn_inactive.blockSignals(True)
                mw.btn_inactive.setChecked(bool(self.cfg.get('mixer_show_inactive',False)))
                mw.btn_inactive.blockSignals(prev)
                if key=='mixer_show_meters' and hasattr(mw,'_sync_meter_timer'):
                    mw._sync_meter_timer()
                mw._rendered_sig=None
                if mw.isVisible():mw.refresh_from_backend()
        mixer_inactive_cb=check('Микшер','Показывать неактивные приложения','mixer_show_inactive',False,lambda v:_sync_open_mixer('mixer_show_inactive',v))
        mixer_meters_cb=check('Микшер','Показывать индикаторы уровня (VU)','mixer_show_meters',True,lambda v:_sync_open_mixer('mixer_show_meters',v))
        btn_open_mixer=QPushButton('Открыть микшер сейчас');btn_open_mixer.clicked.connect(self._toggle_audio_mixer);forms['Микшер'].addRow(btn_open_mixer)
        def _reset_mixer_sizes():
            self.cfg['mixer_sizes']={};self._persist_settings()
            mw=getattr(self,'_audio_mixer_win',None)
            if mw is not None:
                mw._rendered_sig=None
                if mw.isVisible():mw.refresh_from_backend()
            self._show_toast(self.ui('Размеры микшера сброшены'))
        btn_reset_mixer_sizes=QPushButton('Сбросить размеры микшера');btn_reset_mixer_sizes.clicked.connect(_reset_mixer_sizes);forms['Микшер'].addRow(btn_reset_mixer_sizes)
        def _reset_mixer_hidden():
            self.cfg['mixer_hidden_apps']=[];self.cfg['mixer_hidden_devices']=[];self._persist_settings()
            mw=getattr(self,'_audio_mixer_win',None)
            if mw is not None:mw._rendered_sig=None;mw.refresh_from_backend()
            self._show_toast(self.ui('Скрытые элементы сброшены'))
        btn_reset_mixer=QPushButton('Сбросить скрытые приложения и устройства');btn_reset_mixer.clicked.connect(_reset_mixer_hidden);forms['Микшер'].addRow(btn_reset_mixer)
        osd_mode_cb=combo('Микшер','Поведение клавиш громкости','volume_osd_mode',[('Компактный Volume OSD','osd'),('Открывать микшер','mixer')],'osd')
        osd_step_sp=spin('Микшер','Шаг громкости клавиш (%)','volume_osd_step',1,10,2)
        osd_ext_cb=check('Микшер','OSD при внешней громкости (Bluetooth / ЦАП)','osd_external_volume',True,lambda v:(commit('osd_external_volume',bool(v)),__import__('hud_actions').sync_volume_osd(self)))
        def _restore_win_osd():
            __import__('hud_actions').set_audio_mixer_mode(self,'hud')
            p=mixer_mode_cb.blockSignals(True); mixer_mode_cb.setCurrentIndex(max(0,mixer_mode_cb.findData('hud'))); mixer_mode_cb.blockSignals(p)
            sync_mixer_ui()
            self._show_toast(self.ui('Восстановлен стандартный HUD громкости Windows'))
        btn_restore_osd=QPushButton('Вернуть стандартный HUD Windows');btn_restore_osd.clicked.connect(_restore_win_osd);forms['Микшер'].addRow(btn_restore_osd)
        duck_cb=check('Микшер','Приглушать музыку при голосе (Discord / Zoom)','auto_ducking_enabled',False,lambda v:(commit('auto_ducking_enabled',bool(v)),__import__('hud_actions').sync_auto_ducking(self),_set_row_active(forms['Микшер'],duck_pct_sp,bool(v))))
        duck_pct_sp=spin('Микшер','Сила приглушения (%)','auto_ducking_percent',10,85,50)
        _set_row_active(forms['Микшер'],duck_pct_sp,bool(duck_cb.isChecked()))
        mixer_hint=QLabel('В режиме трея: ЛКМ — микшер, ПКМ — меню, колёсико — громкость, нажатие колеса — мут. Если иконка скрыта в «^», перетащите её на панель задач.');mixer_hint.setWordWrap(True);forms['Микшер'].addRow(mixer_hint)
        # User Plugins tab (strictly disabled by default; zero folder scan when off)
        plugins_enable_cb=check('Плагины','Включить пользовательские плагины','user_plugins_enabled',False,lambda v:(commit('user_plugins_enabled',v),__import__('hud_actions').sync_user_plugins(self),refresh_plugins_ui()))
        pl_btn_row=QHBoxLayout(); pl_btn_row.setContentsMargins(0,0,0,0)
        btn_pl_open=QPushButton('Открыть папку плагинов')
        def _open_pl_dir():
            import os as _os
            from pathlib import Path as _P
            from qt_compat.QtGui import QDesktopServices
            from qt_compat.QtCore import QUrl
            cfg_p=self._settings_profile_path()
            pd=_P(cfg_p).resolve().parent/'user_plugins'
            pd.mkdir(parents=True,exist_ok=True)
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(pd)))
        btn_pl_open.clicked.connect(_open_pl_dir); pl_btn_row.addWidget(btn_pl_open)
        btn_pl_refresh=QPushButton('Обновить список плагинов')
        pl_list_host=QWidget(); pl_list_lay=QVBoxLayout(pl_list_host); pl_list_lay.setContentsMargins(0,0,0,0); pl_list_lay.setSpacing(6)
        forms['Плагины'].addRow(pl_btn_row)
        forms['Плагины'].addRow(btn_pl_refresh)
        forms['Плагины'].addRow(pl_list_host)
        pl_hint=QLabel('Плагины выключены по умолчанию (0% нагрузки и без сканирования папки). Подключайте только плагины, которым доверяете.');pl_hint.setWordWrap(True);forms['Плагины'].addRow(pl_hint)
        def _open_plugin_cfg(info):
            pm=getattr(self,'_user_plugin_mgr',None)
            if pm is None:return
            sdlg=QDialog(dlg); sdlg.setWindowTitle(f"{info.icon} {info.name}")
            slay=QFormLayout(sdlg); widgets={}
            cur_cfg=dict((self.cfg.get('user_plugins_config') or {}).get(info.id) or {})
            for fd in info.settings_schema:
                k=fd['key']; ft=fd['type']; sec=bool(fd.get('secret',False))
                if ft=='bool':
                    w=QCheckBox(); w.setChecked(bool(cur_cfg.get(k,fd.get('default',False))))
                elif ft=='int':
                    w=QSpinBox(); w.setRange(-999999,999999)
                    try:w.setValue(int(cur_cfg.get(k,fd.get('default',0) or 0)))
                    except Exception:w.setValue(0)
                else:
                    init=pm.secrets.get(info.id,k) if sec else str(cur_cfg.get(k,fd.get('default','')) or '')
                    w=QLineEdit(init)
                    if fd.get('placeholder'):w.setPlaceholderText(fd['placeholder'])
                    if sec:w.setEchoMode(QLineEdit.EchoMode.Password)
                widgets[k]=(w,ft,sec); slay.addRow(fd['label'],w)
            sbtn=QPushButton(self.ui('Сохранить'))
            def _save_pl():
                pcfg=dict(self.cfg.get('user_plugins_config') or {})
                entry=dict(pcfg.get(info.id) or {})
                for k,(w,ft,sec) in widgets.items():
                    if ft=='bool':entry[k]=bool(w.isChecked())
                    elif ft=='int':entry[k]=int(w.value())
                    elif sec:pm.secrets.set(info.id,k,w.text().strip())
                    else:entry[k]=w.text().strip()
                pcfg[info.id]=entry; commit('user_plugins_config',pcfg)
                __import__('hud_actions').sync_user_plugins(self)
                sdlg.accept(); refresh_plugins_ui()
            sbtn.clicked.connect(_save_pl); slay.addRow(sbtn); sdlg.exec(); sdlg.deleteLater()
        def refresh_plugins_ui():
            while pl_list_lay.count():
                it=pl_list_lay.takeAt(0)
                if it.widget():it.widget().deleteLater()
            on=bool(plugins_enable_cb.isChecked())
            _set_row_active(forms['Плагины'],btn_pl_refresh,on)
            _set_row_active(forms['Плагины'],pl_list_host,on)
            if not on:return
            pm=__import__('hud_actions').sync_user_plugins(self)
            items=pm.list_plugins() if pm is not None else []
            if not items:
                pl_list_lay.addWidget(QLabel(self.ui('Плагины не найдены'))); return
            active_ids=set(self.cfg.get('user_plugins_active') or [])
            for info in items:
                row_w=QFrame(); row_w.setStyleSheet('QFrame{border:1px solid #394257;border-radius:6px;padding:4px;}')
                rl=QVBoxLayout(row_w); rl.setContentsMargins(6,4,6,4); rl.setSpacing(3)
                top=QHBoxLayout()
                cb=QCheckBox(f"{info.icon} {info.name} v{info.version}")
                cb.setChecked(info.id in active_ids)
                def _toggle_pl(checked, pid=info.id):
                    cur=list(self.cfg.get('user_plugins_active') or [])
                    if checked and pid not in cur:cur.append(pid)
                    elif not checked and pid in cur:cur.remove(pid)
                    commit('user_plugins_active',cur)
                    __import__('hud_actions').sync_user_plugins(self)
                    refresh_plugins_ui()
                cb.toggled.connect(_toggle_pl); top.addWidget(cb,1)
                st_lbl=QLabel(info.status); top.addWidget(st_lbl); rl.addLayout(top)
                if info.last_error:
                    el=QLabel(info.last_error); el.setWordWrap(True); el.setStyleSheet('color:#f7768e;font-size:9px;'); rl.addWidget(el)
                br=QHBoxLayout()
                if info.settings_schema:
                    sb=QPushButton(self.ui('Настроить…')); sb.clicked.connect(lambda _c=False, i=info: _open_plugin_cfg(i)); br.addWidget(sb)
                if info.provides_source and info.status=='active':
                    ub=QPushButton(self.ui('Выбрать источником')); ub.clicked.connect(lambda _c=False, pid=info.id: __import__('hud_actions').select_plugin_source(self,pid)); br.addWidget(ub)
                rl.addLayout(br); pl_list_lay.addWidget(row_w)
        btn_pl_refresh.clicked.connect(refresh_plugins_ui)
        refresh_plugins_ui()
        # Direct settings for frequently accessed controls. Basic transport controls remain mandatory.
        button_checks={}
        for label,key in [('Повтор','btn_visible_repeat'),('Повтор A–B','btn_visible_ab'),('Избранное','btn_visible_star'),('Дизлайк (1★)','btn_visible_dislike'),('Текст песни','btn_visible_lyrics'),('Скорость','btn_visible_speed'),('Громкость','btn_visible_vol'),('Микшер громкости','btn_visible_mixer'),('Источник','btn_visible_source'),('Обложка','btn_visible_cover'),('Подсказка клавиш (?)','btn_visible_help')]:
            button_checks[key]=check('Кнопки',label,key,key!='btn_visible_dislike',lambda v,k=key:self._toggle_button_visible(k,v))
        check('Кнопки','Авто-скип на след. трек при дизлайке','dislike_auto_skip',False)
        def sync_mixer_ui():
            mode=__import__('hud_actions').get_audio_mixer_mode(self.cfg)
            on=mode!='off'
            rep=mode=='replace'
            for w in (mixer_preset_cb,mixer_opacity_sp,mixer_inactive_cb,mixer_meters_cb,btn_open_mixer,btn_reset_mixer_sizes,btn_reset_mixer):_set_row_active(forms['Микшер'],w,on)
            for w in (osd_mode_cb,osd_step_sp,osd_ext_cb,btn_restore_osd):_set_row_active(forms['Микшер'],w,rep)
            _set_row_active(forms['Микшер'],duck_cb,on)
            _set_row_active(forms['Микшер'],duck_pct_sp,on and bool(duck_cb.isChecked()))
            if 'btn_visible_mixer' in button_checks:button_checks['btn_visible_mixer'].setEnabled(on)
        sync_mixer_ui()
        def sync_check(widget,value):
            prev=widget.blockSignals(True)
            try:widget.setChecked(bool(value))
            finally:widget.blockSignals(prev)
        def advanced_buttons():
            self._open_button_config_dialog()
            for k,box in button_checks.items():sync_check(box,self.cfg.get(k,k!='btn_visible_dislike'))
        button=QPushButton('Расширенный редактор кнопок…');button.clicked.connect(advanced_buttons);forms['Кнопки'].addRow(button)
        menu_preset_cb=combo('Кнопки','Меню ПКМ','context_menu_preset',[('Компактное (по умолч.)','compact'),('Минимализм','minimal'),('Классическое (развёрнутое)','classic'),('Свой набор','custom')],'compact')
        def _open_menu_builder():
            __import__('hud_context_menu').open_context_menu_builder_dialog(self, dlg)
            prev=menu_preset_cb.blockSignals(True)
            try:menu_preset_cb.setCurrentIndex(max(0,menu_preset_cb.findData(self.cfg.get('context_menu_preset','compact'))))
            finally:menu_preset_cb.blockSignals(prev)
        btn_menu_builder=QPushButton('Настроить меню ПКМ…');btn_menu_builder.clicked.connect(_open_menu_builder);forms['Кнопки'].addRow(btn_menu_builder)
        shortcuts_opacity_sp=QSpinBox();shortcuts_opacity_sp.setRange(30,100);shortcuts_opacity_sp.setSingleStep(5);shortcuts_opacity_sp.setSuffix('%')
        shortcuts_opacity_sp.setValue(int(round(max(0.30,min(1.0,float(self.cfg.get('shortcuts_opacity',0.96))))*100)))
        def _on_shortcuts_opacity(val):
            op=max(0.30,min(1.0,float(val)/100.0))
            commit('shortcuts_opacity',op)
            hp=getattr(self,'_shortcuts_popup',None)
            if hp is not None and hasattr(hp,'apply_opacity'):hp.apply_opacity(op)
        shortcuts_opacity_sp.valueChanged.connect(_on_shortcuts_opacity)
        forms['Кнопки'].addRow('Прозрачность шпаргалки (%)',shortcuts_opacity_sp)
        shortcuts_scale_sp=QSpinBox();shortcuts_scale_sp.setRange(80,150);shortcuts_scale_sp.setSingleStep(5);shortcuts_scale_sp.setSuffix('%')
        shortcuts_scale_sp.setValue(max(80,min(150,int(round(float(self.cfg.get('shortcuts_scale',100)))))))
        def _on_shortcuts_scale(val):
            sc=max(80,min(150,int(val)))
            commit('shortcuts_scale',sc)
            hp=getattr(self,'_shortcuts_popup',None)
            if hp is not None and hasattr(hp,'apply_scale'):hp.apply_scale(sc)
        shortcuts_scale_sp.valueChanged.connect(_on_shortcuts_scale)
        forms['Кнопки'].addRow('Масштаб шпаргалки (%)',shortcuts_scale_sp)
        def _reset_shortcuts_window():
            self.cfg['shortcuts_pos']=None;self.cfg['shortcuts_size']=None;self.cfg['shortcuts_opacity']=0.96;self.cfg['shortcuts_scale']=100;self.cfg['shortcuts_pinned']=False
            self._persist_settings()
            for sp,val in ((shortcuts_opacity_sp,96),(shortcuts_scale_sp,100)):
                prev=sp.blockSignals(True)
                try:sp.setValue(val)
                finally:sp.blockSignals(prev)
            hp=getattr(self,'_shortcuts_popup',None)
            if hp is not None and hasattr(hp,'reset_window'):hp.reset_window()
            self._show_toast(self.ui('Окно шпаргалки сброшено'))
        btn_reset_shortcuts=QPushButton('Сбросить окно шпаргалки');btn_reset_shortcuts.clicked.connect(_reset_shortcuts_window);forms['Кнопки'].addRow(btn_reset_shortcuts)
        note=QLabel('Основные Prev / Play / Next и перемотка сохраняются в компактных режимах, где хватает места.');note.setWordWrap(True);forms['Кнопки'].addRow(note)
        def _sync_open_shortcuts_popup():
            hp=getattr(self,'_shortcuts_popup',None)
            if hp is not None and hp.isVisible():
                hp.refresh()
        hotkey_form=forms['Хоткеи']; hotkey_edits={}
        keys=normalize_bindings(self.cfg.get('global_hotkey_bindings'))
        hk_enable_cb=check('Хоткеи','Включить глобальные хоткеи','enable_global_hotkeys',False,lambda v:(self._toggle_global_hotkeys() if bool(v)!=bool(self.cfg.get('enable_global_hotkeys',False)) else None, sync_hk_ui(), _sync_open_shortcuts_popup()))
        hk_preset_lbl=QLabel('');hk_preset_lbl.setObjectName('hotkeyPresetBadge');hk_preset_lbl.setWordWrap(True);hk_preset_lbl.setStyleSheet('color:#7aa2f7;font-weight:bold;');hotkey_form.addRow(hk_preset_lbl)
        hk_off_note=QLabel('При включении сразу активируются стандартные сочетания (Ctrl+Shift+Space / стрелки / M / X). Системные медиа-клавиши клавиатуры работают независимо от этой опции.');hk_off_note.setObjectName('hotkeyOffNote');hk_off_note.setWordWrap(True);hk_off_note.setStyleSheet('color:#9fb0d4;');hotkey_form.addRow(hk_off_note)
        hk_help=QLabel('Введите сочетание, например Ctrl+Shift+F8. Пустое поле отключает действие. Поддерживаются Ctrl / Alt / Shift / Win, A–Z, 0–9, F1–F24 (кроме F12), стрелки, Space, Home, End, PageUp, PageDown, Grave.');hk_help.setWordWrap(True);hotkey_form.addRow(hk_help)
        for slot,label in HOTKEY_LABELS.items():
            edit=QLineEdit(keys[slot]);edit.setObjectName('hotkey_'+slot);edit.setMaxLength(100)
            edit.setPlaceholderText('Отключено');hotkey_edits[slot]=edit;hotkey_form.addRow(label,edit)
        hk_error=QLabel('');hk_error.setWordWrap(True);hotkey_form.addRow(hk_error)
        hk_status=QLabel('');hk_status.setWordWrap(True);hotkey_form.addRow(hk_status)
        reset_btn=None
        def refresh_hotkey_preset_badge():
            is_default=(keys==DEFAULT_BINDINGS)
            txt='Набор: по умолчанию (стандартные сочетания)' if is_default else 'Набор: свои сочетания (отличаются от стандартных)'
            hk_preset_lbl.setText(self.ui(txt))
            if reset_btn is not None:
                dirty=any(e.text().strip()!=DEFAULT_BINDINGS[s] for s,e in hotkey_edits.items())
                reset_btn.setEnabled(bool(hk_enable_cb.isChecked()) and (not is_default or dirty))
        def _on_hk_edited(_text):
            hk_error.setText(self.ui('Есть несохранённые изменения — нажмите «Применить».'))
            refresh_hotkey_preset_badge()
        for _hk_edit in hotkey_edits.values():
            _hk_edit.textEdited.connect(_on_hk_edited)
        def refresh_hotkey_status():
            enabled,status=self.hotkey_listener.status()
            if not enabled:hk_status.setText('Глобальные хоткеи выключены.');localize_property(hk_status,'text',hk_status.text,hk_status.setText,self.ui);return
            if not status:hk_status.setText('Регистрация сочетаний…');localize_property(hk_status,'text',hk_status.text,hk_status.setText,self.ui);return
            failed=[f'{self.ui(HOTKEY_LABELS[k])}: {keys[k]} ({v.removeprefix("error:")})' for k,v in status.items() if v.startswith('error:')]
            count=sum(v=='ok' for v in status.values())
            status_text=self.ui(f'Активно: {count}. ')
            if failed:
                status_text+=self.ui('Не зарегистрированы: '+ '; '.join(failed))+'. '
                status_text+=self.ui('Возможно, заняты другой программой (1409). Проверьте сочетания и повторите.')
            else:
                status_text+=self.ui('Конфликтов регистрации нет.')
            hk_status.setText(status_text)
        def apply_hotkeys():
            try:values=validate_bindings({k:e.text() for k,e in hotkey_edits.items()})
            except BindingError as exc:hk_error.setText(str(exc));return
            keys.update(values)
            for slot,edit in hotkey_edits.items():edit.setText(values[slot])
            self.cfg['global_hotkey_bindings']=dict(values);self._persist_settings()
            self.hotkey_listener.configure(values);hk_error.setText('Назначения сохранены.');localize_property(hk_error,'text',hk_error.text,hk_error.setText,self.ui);refresh_hotkey_preset_badge();refresh_hotkey_status();_sync_open_shortcuts_popup()
        def reset_hotkeys():
            defaults=dict(DEFAULT_BINDINGS)
            keys.clear();keys.update(defaults)
            for slot,edit in hotkey_edits.items():edit.setText(defaults[slot])
            self.cfg['global_hotkey_bindings']=dict(defaults);self._persist_settings()
            self.hotkey_listener.configure(defaults)
            hk_error.setText('Стандартные сочетания восстановлены и применены.');localize_property(hk_error,'text',hk_error.text,hk_error.setText,self.ui)
            refresh_hotkey_preset_badge();refresh_hotkey_status();_sync_open_shortcuts_popup()
        apply_btn=QPushButton('Применить / повторить регистрацию');apply_btn.setObjectName('applyGlobalHotkeys');apply_btn.clicked.connect(apply_hotkeys);hotkey_form.addRow(apply_btn)
        reset_btn=QPushButton('Вернуть стандартные (1 клик)');reset_btn.setObjectName('resetGlobalHotkeys');reset_btn.clicked.connect(reset_hotkeys);hotkey_form.addRow(reset_btn)
        def sync_hk_ui():
            hk_on=bool(hk_enable_cb.isChecked())
            _set_row_active(hotkey_form,hk_off_note,not hk_on)
            for w in (hk_help,*hotkey_edits.values(),hk_error,apply_btn,reset_btn):
                _set_row_active(hotkey_form,w,hk_on)
            refresh_hotkey_preset_badge()
        sync_hk_ui()
        hk_timer=QTimer(dlg);hk_timer.setInterval(250);hk_timer.timeout.connect(refresh_hotkey_status);hk_timer.start();refresh_hotkey_status()
        def lan_toggle(enabled):
            self.cfg['network_media_enabled']=bool(enabled)
            if enabled:self.remote_mgr.enable();self.remote_mgr.scan()
            else:self.remote_mgr.disable()
            self._on_network_cfg_changed()
        lan_check=check('Устройства','Поиск Cast / DLNA в LAN','network_media_enabled',False,lan_toggle)
        def manage_devices():
            self._show_network_device_dialog();sync_check(lan_check,self.cfg.get('network_media_enabled',False))
        button=QPushButton('Управление сетевыми устройствами…');button.clicked.connect(manage_devices);forms['Устройства'].addRow(button)
        t_hdr=QLabel('Тайминги и всплывающие подсказки'); t_hdr.setStyleSheet('font-weight:bold;margin-top:6px;'); forms['Дополнительно'].addRow(t_hdr)
        t_specs=(
            ('Сообщения и тосты (мс)','feedback_ms',400,8000,2500,100),
            ('Плашка громкости у HUD (мс)','vol_badge_ms',400,5000,1500,100),
            ('Системный Volume OSD (мс)','volume_osd_ms',400,5000,1800,100),
            ('Задержка подсказок (мс)','tooltip_delay_ms',0,1500,180,50),
            ('Сворачивание Dynamic Pill (мс)','pill_collapse_ms',300,5000,1200,100),
        )
        t_spins={}
        def _apply_tt(val):
            __import__('hud_theme').set_tooltip_delay(__import__('qt_compat.QtWidgets',fromlist=['QApplication']).QApplication.instance(), val)
        for _lbl,_k,_lo,_hi,_def,_st in t_specs:
            _sp=QSpinBox(); _sp.setRange(_lo,_hi); _sp.setSingleStep(_st); _sp.setValue(int(self.cfg.get(_k,_def)))
            if _k=='tooltip_delay_ms':
                _sp.valueChanged.connect(lambda v,k=_k:(commit(k,v),_apply_tt(v)))
            else:
                _sp.valueChanged.connect(lambda v,k=_k:commit(k,v))
            forms['Дополнительно'].addRow(_lbl,_sp); t_spins[_k]=(_sp,_def)
        def _reset_timings():
            for _k,(_sp,_def) in t_spins.items():
                prev=_sp.blockSignals(True)
                try:_sp.setValue(_def)
                finally:_sp.blockSignals(prev)
                commit(_k,_def)
            _apply_tt(180)
            self._show_toast(self.ui('Тайминги сброшены'))
        btn_rst_t=QPushButton('Сбросить тайминги по умолчанию'); btn_rst_t.clicked.connect(_reset_timings); forms['Дополнительно'].addRow(btn_rst_t)
        # Keep legacy actions accessible, but KEEP THE POPUP FLAG when reparenting.
        # QWidget.setParent(parent) resets window flags and can expose a menu at (0,0).
        legacy=self._build_full_settings_menu(); legacy.setParent(dlg,Qt.WindowType.Popup);legacy.hide()
        for a in legacy.actions():
            if a.isSeparator():continue
            t=a.text().lower()
            if any(k in t for k in ('глобальные хоткеи','сетевые устройства','настройка кнопок','язык','рамка и скругление','управление мышью')):continue
            if any(k in t for k in ('поверх всех окон','примагничивание','прилипание к краям','магнит к краям','автодокинг','автоскрытие за край','зафиксировать размер','зафиксировать положение','блокировка размера','блокировка положения','двойной клик','колёсико — громкость','колесико — громкость','регулировка звука колёсиком','регулировка звука колесиком')) and not a.menu(): continue
            group='Общие'
            for tab,words in [('Размеры',('размер','кубик','развернуть','краям','докинг','положение','автоскрытие за край')),('Оформление',('тем','рамк','свечен','прозрачност','облож')),('Кнопки',('кнопок','мастхэв')),('Мышь',('мыш','колёс')),('Хоткеи',('хотке',)),('Источники',('источник',)),('Устройства',('сетев','cast','dlna')),('Музыка',('избран','повтор','текст','караоке','скорость')),('Дополнительно',('о программ','about','выход','сброс'))]:
                if any(k in t for k in words):group=tab;break
            b=QToolButton(); b.setText(a.text()); b.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Fixed)
            if a.menu(): b.setMenu(a.menu()); b.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
            else:b.setDefaultAction(a)
            forms[group].addRow(b)
        def filter_rows(text):
            q=text.casefold().strip()
            for index,form in enumerate(forms.values()):
                matches=0
                for i in range(form.rowCount()):
                    ws=[]
                    for role in (QFormLayout.ItemRole.LabelRole,QFormLayout.ItemRole.FieldRole,QFormLayout.ItemRole.SpanningRole):
                        item=form.itemAt(i,role)
                        if item and item.widget() and item.widget() not in ws:ws.append(item.widget())
                    corpus=' '.join(w.text() for w in ws if hasattr(w,'text')).casefold()
                    row_hidden=any(bool(w.property('_nathud_row_hidden')) for w in ws)
                    visible=(q in corpus or q in tabs.tabText(index).casefold()) if q else (not row_hidden)
                    matches += int(visible)
                    for w in ws:w.setVisible(visible)
                if q:
                    enabled=bool(matches);tabs.setTabEnabled(index,enabled);nav.item(index).setHidden(not enabled)
            _sync_nav_tabs(q)
            if q and not tabs.isTabEnabled(tabs.currentIndex()):
                for index in range(tabs.count()):
                    if tabs.isTabEnabled(index):tabs.setCurrentIndex(index);break
        all_tabs_chk.toggled.connect(lambda v:(commit('settings_show_all_tabs',bool(v)), filter_rows(search.text())))
        search.textChanged.connect(filter_rows)
        close=QPushButton('Готово'); close.clicked.connect(dlg.accept); root.addWidget(close)
        def translate_settings():
            # Internal form keys, action data, input values and selected
            # items are unchanged. Only visible chrome is localized.
            dlg.setWindowTitle(self.ui('NatHUD — настройки'))
            search.setPlaceholderText(self.ui('Поиск по названию настройки…'))
            for i,name in enumerate(forms):
                nav.item(i).setText(self.ui(name));tabs.setTabText(i,self.ui(name))
            self._localize_menu(legacy)
            for widget in dlg.findChildren(QWidget):
                if isinstance(widget,(QLabel,QPushButton,QCheckBox,QToolButton)):
                    if isinstance(widget,QToolButton) and widget.defaultAction() is not None:continue
                    localize_property(widget,'text',widget.text,widget.setText,self.ui,
                                      literal_ampersands=isinstance(widget,(QLabel,QPushButton,QCheckBox,QToolButton)))
                elif isinstance(widget,QLineEdit):
                    localize_property(widget,'placeholder',widget.placeholderText,widget.setPlaceholderText,self.ui)
                elif isinstance(widget,QComboBox):
                    widget.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
                    widget.setMinimumContentsLength(18)
                    if widget is not language_select:
                        original=widget.property('_nathud_locale_items')
                        if not isinstance(original,list) or len(original)!=widget.count():
                            original=[widget.itemText(i) for i in range(widget.count())]
                            widget.setProperty('_nathud_locale_items',original)
                        blocked=widget.blockSignals(True)
                        try:
                            for i,label in enumerate(original):widget.setItemText(i,self.ui(label))
                        finally:widget.blockSignals(blocked)
            blocked=language_select.blockSignals(True)
            try:language_select.setCurrentIndex(language_select.findData(self.current_lang))
            finally:language_select.blockSignals(blocked)
            search.setAccessibleName(self.ui('Поиск по названию настройки…'))
            nav.setAccessibleName(self.ui('Все настройки…'))
            for form in forms.values():
                for row in range(form.rowCount()):
                    field=form.itemAt(row,QFormLayout.ItemRole.FieldRole)
                    widget=field.widget() if field is not None else None
                    if widget is None:continue
                    label=form.labelForField(widget)
                    if label is not None and hasattr(label,'text'):
                        widget.setAccessibleName(label.text())
                        if isinstance(label,QLabel):
                            label.setBuddy(widget)
                            label.setWordWrap(True)
            refresh_hotkey_preset_badge()
            refresh_hotkey_status()
            refresh_size_ui()
            filter_rows(search.text())
        self._language_settings_refresh=translate_settings
        translate_settings()
        if forced_tab is not None:
            _ft_idx=list(forms).index(forced_tab)
            nav.item(_ft_idx).setHidden(False)
            tabs.setCurrentIndex(_ft_idx)
            nav.setCurrentRow(_ft_idx)
        try:dlg.exec()
        finally:
            self._language_settings_refresh=None
            self._remote_bot_status_label=None
            dlg.deleteLater()
