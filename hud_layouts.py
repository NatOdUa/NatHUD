"""Four HUD layouts and their responsive sizing.
A mixin owns purely presentation-oriented construction; the QWidget controller
owns transport, event handling, timers and persistence. No reverse import.
"""
import math
import re
from qt_compat.QtWidgets import (QWidget, QFrame, QVBoxLayout, QHBoxLayout, QPushButton, QLabel,
    QSizePolicy, QLayout, QStackedLayout, QGraphicsDropShadowEffect)
from qt_compat.QtGui import QFont, QFontMetrics, QColor
from qt_compat.QtCore import Qt, QSize
from hud_widgets import ClickSlider, StripTitleLabel
from hud_theme import THEMES, TEXT_MAIN, TEXT_MUTED
from hud_render import create_default_cover_pixmap, make_rounded_pixmap
from hud_geometry import cube_budget, resize_margin, layout_mode
from hud_ux import strip_budget, strip_cover_size, strip_time_width, strip_extras, card_controls_budget

class HudLayouts:
    def _build_card_page(self):
        self.card_page = QWidget()
        self.card_page.minimumSizeHint = lambda: QSize(38, 30)
        self.card_layout = QVBoxLayout(self.card_page)
        self.card_layout.setSizeConstraint(QLayout.SizeConstraint.SetNoConstraint)
        self.card_layout.setContentsMargins(10, 8, 10, 8)
        self.card_layout.setSpacing(4)

        # Top Bar: Source Badge + Utility Buttons
        top_bar = QHBoxLayout()
        top_bar.setContentsMargins(0, 0, 0, 0)
        top_bar.setSpacing(4)

        self.card_src_badge = QPushButton("🎵 NatHUD")
        self.card_src_badge.setCursor(Qt.CursorShape.PointingHandCursor)
        self.card_src_badge.setStyleSheet("""
            QPushButton {
                background: rgba(122, 162, 247, 0.15);
                border: none;
                border-radius: 7px; color: #7aa2f7; font-size: 7.5pt; font-weight: bold; padding: 2px 6px;
            }
            QPushButton:hover { background: rgba(122, 162, 247, 0.28); color: #ffffff; }
            QPushButton:pressed { background: rgba(122, 162, 247, 0.42); }
        """)
        self.card_src_badge.clicked.connect(lambda _=False:self._cycle_active_source(1))
        self._set_ui_tooltip(self.card_src_badge,"Клик: переключить активный плеер (Feishin / Chrome / Deezer / Spotify)\nПКМ: меню всех активных аудио-сессий")
        top_bar.addWidget(self.card_src_badge)

        self.card_cast_btn = QPushButton("📡")
        self.card_cast_btn.setObjectName("CardCastBadgeBtn")
        self.card_cast_btn.setFixedSize(22, 18)
        self.card_cast_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.card_cast_btn.setStyleSheet("""
            QPushButton#CardCastBadgeBtn {
                background: rgba(122, 162, 247, 0.15);
                border: none;
                border-radius: 7px;
                font-size: 8pt;
                color: #7aa2f7;
            }
            QPushButton#CardCastBadgeBtn:hover {
                background: rgba(122, 162, 247, 0.35);
                color: #ffffff;
            }
        """)
        self.card_cast_btn.clicked.connect(lambda: self._show_target_menu())
        self._set_ui_tooltip(self.card_cast_btn,"Управление сетевыми устройствами…")
        self.card_cast_btn.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.card_cast_btn.customContextMenuRequested.connect(lambda p: self._show_target_menu(self.card_cast_btn.mapToGlobal(p)))
        self.card_cast_btn.setVisible(self.cfg.get('network_media_enabled', False))
        top_bar.addWidget(self.card_cast_btn)
        top_bar.addStretch()

        init_sp_str = f"{self.cfg.get('playback_speed', 1.0):.2f}".rstrip('0').rstrip('.') + 'x'
        self.card_speed_btn = QPushButton(init_sp_str)
        self.card_speed_btn.setFixedSize(26, 18)
        self._set_ui_tooltip(self.card_speed_btn,"Скорость воспроизведения (клик - настроить)")
        self.card_speed_btn.setStyleSheet("""
            QPushButton {
                background: rgba(122, 162, 247, 0.15);
                border: 1px solid rgba(122, 162, 247, 0.3);
                border-radius: 4px; color: #7aa2f7; font-size: 7.5pt; font-weight: bold;
            }
            QPushButton:hover { background: rgba(122, 162, 247, 0.3); color: #ffffff; }
        """)
        self.card_speed_btn.clicked.connect(self._open_speed_popup)
        top_bar.addWidget(self.card_speed_btn)

        self.card_ab_btn = QPushButton("A·B")
        self.card_ab_btn.setFixedSize(26, 18)
        self._set_ui_tooltip(self.card_ab_btn, "Повтор A–B: Выкл")
        self.card_ab_btn.setStyleSheet("""
            QPushButton {
                background: rgba(122, 162, 247, 0.12);
                border: 1px solid rgba(122, 162, 247, 0.28);
                border-radius: 4px; color: #7aa2f7; font-size: 7pt; font-weight: bold;
            }
            QPushButton:hover { background: rgba(122, 162, 247, 0.28); color: #ffffff; }
        """)
        self.card_ab_btn.clicked.connect(self._cycle_ab_loop)
        self.card_ab_btn.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.card_ab_btn.customContextMenuRequested.connect(lambda _p: self._clear_ab_loop())
        top_bar.addWidget(self.card_ab_btn)

        self.card_mixer_btn = QPushButton("🎚")
        self.card_mixer_btn.setFixedSize(22, 18)
        self._set_ui_tooltip(self.card_mixer_btn, "Микшер громкости")
        self.card_mixer_btn.setStyleSheet("""
            QPushButton {
                background: rgba(122, 162, 247, 0.14);
                color: #c0caf5; border: 1px solid rgba(122, 162, 247, 0.30);
                border-radius: 5px; font-size: 9px; padding: 0;
            }
            QPushButton:hover {
                background: rgba(122, 162, 247, 0.28);
                border-color: #7aa2f7;
            }
        """)
        self.card_mixer_btn.clicked.connect(self._toggle_audio_mixer)
        self.card_mixer_btn.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.card_mixer_btn.customContextMenuRequested.connect(lambda p: __import__('hud_actions').show_mixer_button_menu(self, self.card_mixer_btn.mapToGlobal(p)))
        top_bar.addWidget(self.card_mixer_btn)

        self.card_help_btn = QPushButton("?")
        self.card_help_btn.setFixedSize(18, 18)
        self._set_ui_tooltip(self.card_help_btn, "Шпаргалка клавиш и мыши (ПКМ: скрыть)")
        self.card_help_btn.setStyleSheet("""
            QPushButton {
                background: rgba(255, 255, 255, 0.06);
                border: 1px solid rgba(255, 255, 255, 0.12);
                border-radius: 4px; color: #a9b1d6; font-size: 10px; font-weight: bold;
            }
            QPushButton:hover { background: rgba(255, 255, 255, 0.18); color: #ffffff; }
        """)
        self.card_help_btn.clicked.connect(lambda: __import__('hud_actions').toggle_shortcuts_popup(self, self.card_help_btn))
        self.card_help_btn.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.card_help_btn.customContextMenuRequested.connect(lambda p: __import__('hud_actions').show_help_button_menu(self, self.card_help_btn.mapToGlobal(p)))
        self.card_help_btn.setVisible(bool(self.cfg.get('btn_visible_help', True)))
        top_bar.addWidget(self.card_help_btn)

        self.card_menu_btn = QPushButton("⚙")
        self.card_menu_btn.setFixedSize(18, 18)
        self._set_ui_tooltip(self.card_menu_btn, "Меню и настройки (Shift+ПКМ)")
        self.card_menu_btn.setStyleSheet("""
            QPushButton {
                background: rgba(255, 255, 255, 0.06);
                border: 1px solid rgba(255, 255, 255, 0.12);
                border-radius: 4px; color: #a9b1d6; font-size: 10px;
            }
            QPushButton:hover { background: rgba(255, 255, 255, 0.18); color: #ffffff; }
        """)
        self.card_menu_btn.clicked.connect(lambda: __import__('hud_actions').open_hud_menu_from_button(self, self.card_menu_btn))
        self.card_menu_btn.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.card_menu_btn.customContextMenuRequested.connect(lambda _p: __import__('hud_actions').open_hud_menu_from_button(self, self.card_menu_btn))
        self.card_menu_btn.setVisible(False)
        top_bar.addWidget(self.card_menu_btn)

        self.card_pin_btn = QPushButton("📌" if self.pinned else "📍")
        self.card_pin_btn.setFixedSize(18, 18)
        self.card_pin_btn.clicked.connect(self._toggle_pin)
        top_bar.addWidget(self.card_pin_btn)

        self.card_cube_btn = QPushButton("◻")
        self.card_cube_btn.setFixedSize(18, 18)
        self._set_ui_tooltip(self.card_cube_btn,"Свернуть в кубик (100x100)")
        self.card_cube_btn.setStyleSheet("""
            QPushButton {
                background: rgba(255, 255, 255, 0.06);
                border: 1px solid rgba(255, 255, 255, 0.12);
                border-radius: 4px; color: #a9b1d6; font-size: 10px;
            }
            QPushButton:hover { background: rgba(255, 255, 255, 0.18); color: #ffffff; }
        """)
        self.card_cube_btn.clicked.connect(self._toggle_cube_mode)
        top_bar.addWidget(self.card_cube_btn)

        self.card_cls_btn = QPushButton("✕")
        self.card_cls_btn.setFixedSize(18, 18)
        self._set_ui_tooltip(self.card_cls_btn,"Закрыть (в трей)")
        self.card_cls_btn.setStyleSheet("""
            QPushButton {
                background: rgba(247, 118, 142, 0.12);
                border: 1px solid rgba(247, 118, 142, 0.25);
                border-radius: 4px; color: #f7768e; font-size: 10px; font-weight: bold;
            }
            QPushButton:hover { background: rgba(247, 118, 142, 0.35); color: #ffffff; }
        """)
        self.card_cls_btn.clicked.connect(self._on_close_clicked)
        top_bar.addWidget(self.card_cls_btn)

        self.card_layout.addLayout(top_bar)

        # Big Album Cover Artwork
        self.card_cover_lbl = QLabel()
        self.card_cover_lbl.setMinimumSize(0, 0)
        self.card_cover_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.card_cover_lbl.setPixmap(create_default_cover_pixmap(180,10))
        self.card_cover_lbl.setCursor(Qt.CursorShape.PointingHandCursor)
        self._set_ui_tooltip(self.card_cover_lbl, "Обложка альбома (клик: открыть плеер)")
        self.card_cover_lbl.mousePressEvent = lambda e: __import__('hud_actions').handle_cover_click(self) if e.button() == Qt.MouseButton.LeftButton else None

        cover_container = QHBoxLayout()
        cover_container.setAlignment(Qt.AlignmentFlag.AlignCenter)
        cover_container.addWidget(self.card_cover_lbl)
        self.card_layout.addLayout(cover_container)

        # Prominent Song Title & Artist
        self.card_title_lbl = StripTitleLabel(self.ui("Ожидание музыки..."))
        self.card_title_lbl.setTextFormat(Qt.TextFormat.PlainText)
        self.card_title_lbl.setFont(QFont("Segoe UI", 12, QFont.Weight.Bold))
        self.card_title_lbl.setStyleSheet("QLabel { color: #ffffff; padding: 0 4px; }")
        self.card_title_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.card_title_lbl.setWordWrap(False)
        for ev_name in ('mousePressEvent', 'mouseMoveEvent', 'mouseReleaseEvent', 'mouseDoubleClickEvent'):
            setattr(self.card_title_lbl, ev_name, getattr(self, ev_name))
        self.card_layout.addWidget(self.card_title_lbl)

        self.card_artist_lbl = StripTitleLabel("")
        self.card_artist_lbl.setTextFormat(Qt.TextFormat.PlainText)
        self.card_artist_lbl.setFont(QFont("Segoe UI", 9, QFont.Weight.Medium))
        self.card_artist_lbl.setStyleSheet("QLabel { color: #7aa2f7; padding: 0 4px; }")
        self.card_artist_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        for ev_name in ('mousePressEvent', 'mouseMoveEvent', 'mouseReleaseEvent', 'mouseDoubleClickEvent'):
            setattr(self.card_artist_lbl, ev_name, getattr(self, ev_name))
        self.card_layout.addWidget(self.card_artist_lbl)

        # No simulated/static equalizer: without actual peak data it would
        # misrepresent playback. Allocate that space to metadata and controls.
        # Live Synced Karaoke Lyric Quote Preview
        self.card_lyric_preview = QLabel("")
        self.card_lyric_preview.setFont(QFont("Segoe UI", 8, QFont.Weight.Medium))
        self.card_lyric_preview.setStyleSheet("QLabel { color: #7dcfff; font-style: italic; padding: 0 8px; }")
        self.card_lyric_preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.card_lyric_preview.setWordWrap(True)
        for ev_name in ('mousePressEvent', 'mouseMoveEvent', 'mouseReleaseEvent', 'mouseDoubleClickEvent'):
            setattr(self.card_lyric_preview, ev_name, getattr(self, ev_name))
        self.card_layout.addWidget(self.card_lyric_preview)

        self.card_layout.addStretch()

        # Seekbar
        seek_row = QHBoxLayout()
        seek_row.setContentsMargins(0, 0, 0, 0)
        seek_row.setSpacing(6)

        self.card_cur_time_lbl = QLabel("0:00")
        self.card_cur_time_lbl.setProperty("class", "MutedLbl")
        self.card_cur_time_lbl.setFont(QFont("Segoe UI", 8))
        self.card_cur_time_lbl.setStyleSheet("QLabel { min-width: 24px; }")
        seek_row.addWidget(self.card_cur_time_lbl)

        self.card_seek_slider = ClickSlider(Qt.Orientation.Horizontal)
        self.card_seek_slider.setRange(0, 100)
        self.card_seek_slider.set_hover_formatter(self._format_seek_hover_time)
        self.card_seek_slider.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.card_seek_slider.setFixedHeight(14)
        self.card_seek_slider.sliderPressed.connect(self._begin_seek_drag)
        self.card_seek_slider.sliderMoved.connect(self._on_seek_slider_moved)
        self.card_seek_slider.sliderReleased.connect(self._on_card_seek_released)
        seek_row.addWidget(self.card_seek_slider, stretch=1)

        self.card_total_time_lbl = QLabel("0:00")
        self.card_total_time_lbl.setProperty("class", "MutedLbl")
        self.card_total_time_lbl.setFont(QFont("Segoe UI", 8))
        self.card_total_time_lbl.setStyleSheet("QLabel { min-width: 24px; }")
        seek_row.addWidget(self.card_total_time_lbl)

        self.card_layout.addLayout(seek_row)

        # Playback Controls Row (Large, centered)
        self.ctrls_c = QHBoxLayout()
        ctrls_c = self.ctrls_c
        ctrls_c.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ctrls_c.setSpacing(8)

        self.card_repeat_btn = QPushButton("🔁")
        self.card_repeat_btn.setFixedSize(26, 26)
        self.card_repeat_btn.setStyleSheet("QPushButton { background: transparent; color: #565f89; font-size: 11px; }")
        self._set_ui_tooltip(self.card_repeat_btn, "Повтор")
        self.card_repeat_btn.clicked.connect(self._cycle_repeat)
        ctrls_c.addWidget(self.card_repeat_btn)

        self.card_prev_btn = QPushButton()
        self.card_prev_btn.setIcon(self.icon_prev)
        self.card_prev_btn.setIconSize(QSize(15, 15))
        self.card_prev_btn.setFixedSize(32, 28)
        self.card_prev_btn.setStyleSheet("QPushButton { background: rgba(255, 255, 255, 0.08); border-radius: 6px; }")
        self._set_ui_tooltip(self.card_prev_btn, "Предыдущее медиа (если поддерживается)")
        self.card_prev_btn.clicked.connect(self._on_prev_clicked)
        ctrls_c.addWidget(self.card_prev_btn)

        self.card_play_btn = QPushButton()
        self.card_play_btn.setIcon(self.icon_play)
        self.card_play_btn.setIconSize(QSize(18, 18))
        self.card_play_btn.setFixedSize(44, 32)
        self.card_play_btn.setStyleSheet("QPushButton { background: #7aa2f7; border-radius: 8px; }")
        self._set_ui_tooltip(self.card_play_btn, "Воспроизведение / Пауза")
        self.card_play_btn.clicked.connect(self._toggle_play_pause)
        ctrls_c.addWidget(self.card_play_btn)

        self.card_next_btn = QPushButton()
        self.card_next_btn.setIcon(self.icon_next)
        self.card_next_btn.setIconSize(QSize(15, 15))
        self.card_next_btn.setFixedSize(32, 28)
        self.card_next_btn.setStyleSheet("QPushButton { background: rgba(255, 255, 255, 0.08); border-radius: 6px; }")
        self._set_ui_tooltip(self.card_next_btn, "Следующий трек")
        self.card_next_btn.clicked.connect(self._on_next_clicked)
        ctrls_c.addWidget(self.card_next_btn)

        self.card_star_btn = QPushButton("☆")
        self.card_star_btn.setFixedSize(26, 26)
        self.card_star_btn.setStyleSheet("QPushButton { background: transparent; color: #e0af68; font-size: 14px; }")
        self._set_ui_tooltip(self.card_star_btn, "Избранное")
        self.card_star_btn.clicked.connect(self._toggle_star)
        ctrls_c.addWidget(self.card_star_btn)

        self.card_dislike_btn = QPushButton("👎")
        self.card_dislike_btn.setFixedSize(26, 26)
        self.card_dislike_btn.setStyleSheet("QPushButton { background: transparent; color: #565f89; font-size: 12px; border-radius: 6px; }")
        self._set_ui_tooltip(self.card_dislike_btn, "Оценка 1★ / Дизлайк")
        self.card_dislike_btn.clicked.connect(self._toggle_dislike)
        ctrls_c.addWidget(self.card_dislike_btn)

        self.card_lyrics_btn = QPushButton("📜")
        self.card_lyrics_btn.setFixedSize(26, 26)
        self.card_lyrics_btn.setStyleSheet("QPushButton { background: transparent; color: #565f89; font-size: 12px; }")
        self._set_ui_tooltip(self.card_lyrics_btn, "Текст песни")
        self.card_lyrics_btn.clicked.connect(self._toggle_lyrics)
        ctrls_c.addWidget(self.card_lyrics_btn)

        self.card_layout.addLayout(ctrls_c)

        # Dedicated Volume Slider Row
        vol_c = QHBoxLayout()
        vol_c.setContentsMargins(4, 0, 4, 0)
        vol_c.setSpacing(6)

        self.card_mute_btn = QPushButton("🔈")
        self.card_mute_btn.setFixedSize(22, 22)
        self.card_mute_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.card_mute_btn.setStyleSheet(
            "QPushButton { background: transparent; color: #c0caf5; border: none; border-radius: 4px; font-size: 12px; }"
            "QPushButton:hover { background: rgba(255, 255, 255, 0.10); }"
        )
        self.card_mute_btn.clicked.connect(self._toggle_mute)
        self._set_ui_tooltip(self.card_mute_btn,"Отключить / включить звук")
        vol_c.addWidget(self.card_mute_btn)

        self.card_vol_slider = ClickSlider(Qt.Orientation.Horizontal)
        self.card_vol_slider.setObjectName("CardVolSlider")
        self.card_vol_slider.setRange(0, 100)
        self.card_vol_slider.setFixedHeight(14)
        self.card_vol_slider.sliderPressed.connect(self._begin_volume_drag)
        self.card_vol_slider.sliderReleased.connect(self._on_vol_released)
        self.card_vol_slider.sliderMoved.connect(lambda v: (self.card_vol_lbl.setText(f"{v}%"), self.vol_lbl.setText(f"{v}%")))
        vol_c.addWidget(self.card_vol_slider)

        self.card_vol_lbl = QLabel("75%")
        self.card_vol_lbl.setProperty("class", "MutedLbl")
        self.card_vol_lbl.setFont(QFont("Segoe UI", 8))
        self.card_vol_lbl.setStyleSheet("QLabel { min-width: 26px; }")
        vol_c.addWidget(self.card_vol_lbl)
        self.card_layout.addLayout(vol_c)

        self.stack.addWidget(self.card_page)

    def _build_strip_page(self):
        """Page 3: Ultra-sleek TitleBar Strip Mode (h=32..50, w>=105).
        Dual-row horizontal strip:
          Row 1 (14px): [🎵] Title — Artist (left) + 1:39 / 2:18 + [📌] [✕] (right)
          Row 2 (18px): [⏮] [⏯] [⏭] (left) + Seekbar (right)
        Geometry is budgeted; native Qt acceptance is required.
        """
        self.strip_page = QWidget()
        self.strip_page.minimumSizeHint = lambda: QSize(0, 0)
        self._strip_outer = QHBoxLayout(self.strip_page)
        self._strip_outer.setSizeConstraint(QLayout.SizeConstraint.SetNoConstraint)
        self._strip_outer.setContentsMargins(6, 0, 6, 0)
        self._strip_outer.setSpacing(5)

        self.strip_cover_lbl = QLabel()
        self.strip_cover_lbl.setObjectName("StripCoverLabel")
        self.strip_cover_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.strip_cover_lbl.setScaledContents(False)
        self.strip_cover_lbl.setStyleSheet("QLabel { border: none; background: transparent; }")
        self._set_ui_tooltip(self.strip_cover_lbl, "Источник — ПКМ: выбрать плеер; короткий клик колесиком: следующий источник")
        self.strip_cover_lbl.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.strip_cover_lbl.customContextMenuRequested.connect(lambda p: self._show_sessions_menu(self.strip_cover_lbl.mapToGlobal(p)))
        self.strip_cover_lbl.setCursor(Qt.CursorShape.PointingHandCursor)
        self._set_ui_tooltip(self.strip_cover_lbl, "Обложка альбома (клик: открыть плеер)")
        self.strip_cover_lbl.mousePressEvent = lambda e: __import__('hud_actions').handle_cover_click(self) if e.button() == Qt.MouseButton.LeftButton else self.mousePressEvent(e)
        self.strip_cover_lbl.mouseMoveEvent = self.mouseMoveEvent
        self.strip_cover_lbl.mouseReleaseEvent = self.mouseReleaseEvent
        self.strip_cover_lbl.mouseDoubleClickEvent = self.mouseDoubleClickEvent
        self.strip_cover_lbl.hide()
        self._strip_outer.addWidget(self.strip_cover_lbl, 0, Qt.AlignmentFlag.AlignVCenter)

        self.strip_layout = QVBoxLayout()
        self.strip_layout.setSizeConstraint(QLayout.SizeConstraint.SetNoConstraint)
        self.strip_layout.setContentsMargins(0, 0, 0, 0)
        self.strip_layout.setSpacing(1)
        self._strip_outer.addLayout(self.strip_layout, stretch=1)

        # Row 1: Track Info + Timecode + Pin/Close
        r1 = QHBoxLayout()
        r1.setContentsMargins(0, 0, 0, 0)
        r1.setSpacing(3)
        self._strip_top_row = r1

        self.strip_icon_lbl = QLabel("🎵")
        self.strip_icon_lbl.setStyleSheet("QLabel { font-size: 10px; border: none; background: transparent; }")
        self._set_ui_tooltip(self.strip_icon_lbl,"Источник — ПКМ: выбрать плеер; короткий клик колесиком: следующий источник")
        self.strip_icon_lbl.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.strip_icon_lbl.customContextMenuRequested.connect(lambda p: self._show_sessions_menu(self.strip_icon_lbl.mapToGlobal(p)))
        r1.addWidget(self.strip_icon_lbl)

        self.strip_title_lbl = StripTitleLabel("NatHUD")
        self.strip_title_lbl.setTextFormat(Qt.TextFormat.PlainText)
        self.strip_title_lbl.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold))
        self.strip_title_lbl.setStyleSheet("QLabel { color: #ffffff; border: none; background: transparent; }")
        self.strip_title_lbl.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.strip_title_lbl.setMinimumWidth(0)
        self.strip_title_lbl.mousePressEvent = self.mousePressEvent
        self.strip_title_lbl.mouseMoveEvent = self.mouseMoveEvent
        self.strip_title_lbl.mouseReleaseEvent = self.mouseReleaseEvent
        self.strip_title_lbl.mouseDoubleClickEvent = self.mouseDoubleClickEvent
        self.strip_icon_lbl.mousePressEvent = self.mousePressEvent
        self.strip_icon_lbl.mouseMoveEvent = self.mouseMoveEvent
        self.strip_icon_lbl.mouseReleaseEvent = self.mouseReleaseEvent
        self.strip_page.mousePressEvent = self.mousePressEvent
        self.strip_page.mouseMoveEvent = self.mouseMoveEvent
        self.strip_page.mouseReleaseEvent = self.mouseReleaseEvent
        self.strip_page.mouseDoubleClickEvent = self.mouseDoubleClickEvent
        r1.addWidget(self.strip_title_lbl, stretch=1)

        self.strip_time_lbl = QLabel("0:00 / 0:00")
        self.strip_time_lbl.setFont(QFont("Segoe UI", 7))
        muted = self.current_theme.get('accent', '#7aa2f7') if hasattr(self, 'current_theme') else '#7aa2f7'
        self.strip_time_lbl.setStyleSheet(f"QLabel {{ color: {muted}; border: none; background: transparent; }}")
        self.strip_time_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self._strip_full_time = "0:00 / 0:00"
        self.strip_time_lbl.setTextFormat(Qt.TextFormat.PlainText)
        self.strip_time_lbl.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        self.strip_time_lbl.mousePressEvent = self.mousePressEvent
        self.strip_time_lbl.mouseMoveEvent = self.mouseMoveEvent
        self.strip_time_lbl.mouseReleaseEvent = self.mouseReleaseEvent
        r1.addWidget(self.strip_time_lbl)

        self.strip_help_btn = QPushButton("?")
        self.strip_help_btn.setProperty("class", "TitleBtn")
        self.strip_help_btn.setFixedSize(14, 14)
        self._set_ui_tooltip(self.strip_help_btn, "Шпаргалка клавиш и мыши (ПКМ: скрыть)")
        self.strip_help_btn.clicked.connect(lambda: __import__('hud_actions').toggle_shortcuts_popup(self, self.strip_help_btn))
        self.strip_help_btn.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.strip_help_btn.customContextMenuRequested.connect(lambda p: __import__('hud_actions').show_help_button_menu(self, self.strip_help_btn.mapToGlobal(p)))
        self.strip_help_btn.setVisible(bool(self.cfg.get('btn_visible_help', True)))
        r1.addWidget(self.strip_help_btn)

        self.strip_menu_btn = QPushButton("⚙")
        self.strip_menu_btn.setProperty("class", "TitleBtn")
        self.strip_menu_btn.setFixedSize(14, 14)
        self._set_ui_tooltip(self.strip_menu_btn, "Меню и настройки (Shift+ПКМ)")
        self.strip_menu_btn.clicked.connect(lambda: __import__('hud_actions').open_hud_menu_from_button(self, self.strip_menu_btn))
        self.strip_menu_btn.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.strip_menu_btn.customContextMenuRequested.connect(lambda _p: __import__('hud_actions').open_hud_menu_from_button(self, self.strip_menu_btn))
        self.strip_menu_btn.setVisible(False)
        r1.addWidget(self.strip_menu_btn)

        self.strip_pin_btn = QPushButton("📌" if self.pinned else "📍")
        self.strip_pin_btn.setProperty("class", "TitleBtn")
        self.strip_pin_btn.setFixedSize(14, 14)
        self._set_ui_tooltip(self.strip_pin_btn,"Закрепить поверх всех окон")
        self.strip_pin_btn.clicked.connect(self._toggle_pin)
        r1.addWidget(self.strip_pin_btn)

        self.strip_cls_btn = QPushButton("✕")
        self.strip_cls_btn.setProperty("class", "TitleBtn")
        self.strip_cls_btn.setFixedSize(14, 14)
        self._set_ui_tooltip(self.strip_cls_btn,"Закрыть (в трей)")
        self.strip_cls_btn.clicked.connect(self._on_close_clicked)
        r1.addWidget(self.strip_cls_btn)

        self.strip_layout.addLayout(r1)

        # Row 2: Playback Controls + Seekbar
        r2 = QHBoxLayout()
        r2.setContentsMargins(0, 0, 0, 0)
        r2.setSpacing(2)
        self._strip_bottom_row = r2

        self.strip_ctrl_box = QHBoxLayout()
        self.strip_ctrl_box.setContentsMargins(0, 0, 0, 0)
        self.strip_ctrl_box.setSpacing(2)

        self.strip_prev_btn = QPushButton()
        self.strip_prev_btn.setProperty("class", "StripBtn")
        self.strip_prev_btn.setIcon(self.icon_prev)
        self.strip_prev_btn.setIconSize(QSize(9, 9))
        self.strip_prev_btn.setFixedSize(16, 16)
        self._set_ui_tooltip(self.strip_prev_btn,"Предыдущее медиа (если поддерживается)")
        self.strip_prev_btn.clicked.connect(self._on_prev_clicked)
        self.strip_ctrl_box.addWidget(self.strip_prev_btn)

        self.strip_play_btn = QPushButton()
        self.strip_play_btn.setObjectName("StripPlayBtn")
        self.strip_play_btn.setIcon(self.icon_play)
        self.strip_play_btn.setIconSize(QSize(10, 10))
        self.strip_play_btn.setFixedSize(20, 16)
        self._set_ui_tooltip(self.strip_play_btn,"Воспроизведение / Пауза")
        self.strip_play_btn.clicked.connect(self._toggle_play_pause)
        self.strip_ctrl_box.addWidget(self.strip_play_btn)

        self.strip_next_btn = QPushButton()
        self.strip_next_btn.setProperty("class", "StripBtn")
        self.strip_next_btn.setIcon(self.icon_next)
        self.strip_next_btn.setIconSize(QSize(9, 9))
        self.strip_next_btn.setFixedSize(16, 16)
        self._set_ui_tooltip(self.strip_next_btn,"Следующий трек")
        self.strip_next_btn.clicked.connect(self._on_next_clicked)
        self.strip_ctrl_box.addWidget(self.strip_next_btn)

        r2.addLayout(self.strip_ctrl_box)

        self.strip_seek_slider = ClickSlider(Qt.Orientation.Horizontal)
        self.strip_seek_slider.setObjectName("StripSeekSlider")
        self.strip_seek_slider.setRange(0, 100)
        self.strip_seek_slider.set_hover_formatter(self._format_seek_hover_time)
        self.strip_seek_slider.setFixedHeight(12)
        self.strip_seek_slider.setMinimumWidth(0)
        self.strip_seek_slider.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.strip_seek_slider.sliderPressed.connect(self._begin_seek_drag)
        self.strip_seek_slider.sliderMoved.connect(self._on_seek_slider_moved)
        self.strip_seek_slider.sliderReleased.connect(self._on_strip_seek_released)
        r2.addWidget(self.strip_seek_slider, stretch=1)
        self.strip_vol_slider=ClickSlider(Qt.Orientation.Horizontal)
        self.strip_vol_slider.setRange(0,100)
        self.strip_vol_slider.sliderPressed.connect(self._begin_volume_drag)
        self.strip_vol_slider.sliderReleased.connect(self._on_vol_released)
        self.strip_vol_slider.sliderMoved.connect(lambda v:self.strip_vol_slider.setToolTip(f'{v}%'))
        r2.addWidget(self.strip_vol_slider)
        self._strip_extras={}
        for name,text,handler,tip in (
            ('star','☆',self._toggle_star,'Избранное'),
            ('dislike','👎',self._toggle_dislike,'Дизлайк (1★)'),
            ('repeat','🔁',self._cycle_repeat,'Повтор'),
            ('ab','A·B',self._cycle_ab_loop,'Повтор A–B: Выкл'),
            ('lyrics','≡',self._toggle_lyrics,'Текст песни'),
            ('speed','1x',self._open_speed_popup,'Скорость'),
            ('mixer','🎚',self._toggle_audio_mixer,'Микшер громкости'),
            ('mute','🔈',self._toggle_mute,'Отключить / включить звук')):
            button=QPushButton(text);button.setProperty('class','StripBtn')
            self._set_ui_tooltip(button,tip);button.setAccessibleName(self.ui(tip))
            button.clicked.connect(handler)
            if name=='ab':
                button.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
                button.customContextMenuRequested.connect(lambda _p: self._clear_ab_loop())
            elif name=='mixer':
                button.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
                button.customContextMenuRequested.connect(lambda p, b=button: __import__('hud_actions').show_mixer_button_menu(self, b.mapToGlobal(p)))
            r2.addWidget(button);self._strip_extras[name]=button
        self.strip_layout.addLayout(r2)
        self.stack.addWidget(self.strip_page) # index 3

    def _sync_strip_cover_pixmap(self):
        cover_lbl = getattr(self, 'strip_cover_lbl', None)
        if cover_lbl is None or not cover_lbl.isVisible():
            self._strip_cover_stamp = None
            return
        size = max(1, min(cover_lbl.width(), cover_lbl.height()))
        dpr = self.devicePixelRatioF()
        pix = getattr(self, '_current_full_pixmap', None)
        key = getattr(self, '_current_cover_key', None)
        if (pix is not None and not pix.isNull() and key is not None
                and self.cfg.get('show_cover_art', True) and self.cfg.get('btn_visible_cover', True)):
            stamp = ('art', key, size, dpr)
            if stamp != getattr(self, '_strip_cover_stamp', None):
                cover_lbl.setPixmap(make_rounded_pixmap(pix, size, 5, dpr))
                self._strip_cover_stamp = stamp
        else:
            stamp = ('default', size, dpr)
            if stamp != getattr(self, '_strip_cover_stamp', None):
                cover_lbl.setPixmap(create_default_cover_pixmap(size, 5, dpr))
                self._strip_cover_stamp = stamp

    def _set_strip_time(self, text, w=None, h=None):
        """Reserve actual glyph width; rect non-overlap alone cannot detect clipped text."""
        self._strip_full_time = str(text)
        w = self.width() if w is None else w
        h = self.height() if h is None else h
        b = strip_budget(w, h)
        cover_sz = strip_cover_size(w, h, self.cfg)
        reserved_w = (cover_sz + 5) if cover_sz > 0 else 0
        font = QFont("Segoe UI")
        font.setPixelSize(b.font_px)
        fm = QFontMetrics(font)
        source = (cover_sz == 0) and b.show_source and self.cfg.get('btn_visible_source', True)
        in_tb_widget = bool(getattr(self, '_taskbar_widget_active', lambda: False)())
        show_help = bool(self.cfg.get('btn_visible_help', True)) and w >= 210
        show_menu = (self.cfg.get('right_click_action', 'menu') == 'next') and w >= 110
        extra_btns = int(show_help) + int(show_menu) - (2 if (in_tb_widget and b.show_utilities) else 0)
        metric_sample = re.sub(r'\d', '8', self._strip_full_time)
        width = strip_time_width(w, h, fm.horizontalAdvance(metric_sample), source, reserved_w=reserved_w, extra_btns=extra_btns)
        # Only the numeric label may shrink in pathological durations; preserve full tooltip.
        for px in range(b.font_px, 6, -1):
            font.setPixelSize(px)
            fm = QFontMetrics(font)
            if fm.horizontalAdvance(metric_sample) + 2 <= width:
                break
        if self.strip_time_lbl.font() != font:
            self.strip_time_lbl.setFont(font)
        if self.strip_time_lbl.width() != width:
            self.strip_time_lbl.setFixedWidth(width)
        if self.strip_time_lbl.toolTip() != self._strip_full_time:
            self.strip_time_lbl.setToolTip(self._strip_full_time)
        visible = fm.elidedText(self._strip_full_time, Qt.TextElideMode.ElideRight, max(1,width-2))
        if self.strip_time_lbl.text() != visible:
            self.strip_time_lbl.setText(visible)

    def _layout_cfg(self):
        lcfg = dict(self.cfg)
        cap = getattr(self, '_cap_vis', (True, True, True, True, True, True, True, True))
        if len(cap) >= 8:
            star_ok, repeat_ok, speed_ok, vol_ok, mute_ok, lyrics_ok, ab_ok, dislike_ok = cap[:8]
        elif len(cap) == 7:
            star_ok, repeat_ok, speed_ok, vol_ok, mute_ok, lyrics_ok, ab_ok = cap
            dislike_ok = star_ok
        elif len(cap) == 6:
            star_ok, repeat_ok, speed_ok, vol_ok, mute_ok, lyrics_ok = cap
            ab_ok = True; dislike_ok = star_ok
        else:
            star_ok, repeat_ok, speed_ok = cap
            vol_ok = mute_ok = lyrics_ok = ab_ok = True; dislike_ok = star_ok
        lcfg['btn_visible_star'] = bool(lcfg.get('btn_visible_star', True) and star_ok)
        lcfg['btn_visible_dislike'] = bool(lcfg.get('btn_visible_dislike', False) and dislike_ok)
        lcfg['btn_visible_repeat'] = bool(lcfg.get('btn_visible_repeat', True) and repeat_ok)
        lcfg['btn_visible_speed'] = bool(lcfg.get('btn_visible_speed', True) and speed_ok)
        lcfg['btn_visible_vol'] = bool(lcfg.get('btn_visible_vol', True) and vol_ok)
        lcfg['btn_visible_mute'] = bool(lcfg.get('btn_visible_vol', True) and lcfg.get('btn_visible_mute', True) and mute_ok)
        lcfg['btn_visible_lyrics'] = bool(lcfg.get('btn_visible_lyrics', True) and lyrics_ok)
        lcfg['btn_visible_ab'] = bool(lcfg.get('btn_visible_ab', True) and ab_ok)
        lcfg['btn_visible_mixer'] = bool(lcfg.get('audio_mixer_enabled', False) and lcfg.get('btn_visible_mixer', True))
        lcfg['btn_visible_help'] = bool(lcfg.get('btn_visible_help', True))
        return lcfg

    def _update_strip_responsive_layout(self, w, h):
        """Keep 3 transport buttons + title + seek for every supported strip width."""
        budget = strip_budget(w, h)
        rm=resize_margin(w,h)
        self.main_layout.setContentsMargins(rm, rm, rm, rm)
        if hasattr(self, 'glow_effect') and not getattr(self, '_live_resize', False):
            if self.glow_effect.blurRadius() != 8:
                self.glow_effect.setBlurRadius(8)
        in_tb_widget = bool(getattr(self, '_taskbar_widget_active', lambda: False)())
        has_grip = in_tb_widget and self.cfg.get('taskbar_widget_backend', 'owned') != 'appbar' and not getattr(self, 'lock_size', False) and w >= 64
        tb_side = self.cfg.get('taskbar_widget_side', 'left')
        has_off = int(self.cfg.get('taskbar_widget_offset_x', 0) or 0) > 0
        pad_l = budget.margin + (6 if has_grip and (tb_side == 'right' or has_off) and w >= 100 else 0)
        pad_r = budget.margin + (6 if has_grip and (tb_side == 'left' or has_off) and w >= 100 else 0)
        cover_sz = strip_cover_size(w, h, self.cfg)
        cover_gap = 5 if cover_sz > 0 else 0
        reserved_w = cover_sz + cover_gap
        self._strip_outer.setContentsMargins(pad_l, 0, pad_r, 0)
        self._strip_outer.setSpacing(cover_gap)
        self.strip_layout.setContentsMargins(0, 0, 0, 0)
        self.strip_layout.setSpacing(1)
        self._strip_top_row.setSpacing(budget.gap)
        self._strip_bottom_row.setSpacing(budget.gap)
        self.strip_ctrl_box.setSpacing(budget.gap)
        self.strip_cover_lbl.setVisible(cover_sz > 0)
        if cover_sz > 0:
            self.strip_cover_lbl.setFixedSize(cover_sz, cover_sz)
            if not getattr(self, '_live_resize', False):
                self._sync_strip_cover_pixmap()
        else:
            self._strip_cover_stamp = None
        title_font = QFont("Segoe UI")
        title_font.setPixelSize(budget.font_px)
        title_font.setBold(True)
        self.strip_title_lbl.setFont(title_font)
        self.strip_title_lbl.setFixedHeight(budget.top_h)
        self.strip_time_lbl.setFixedHeight(budget.top_h)
        self._set_strip_time(self._strip_full_time, w, h)
        self.strip_icon_lbl.setFixedSize(budget.top_h, budget.top_h)
        self.strip_icon_lbl.setVisible(cover_sz == 0 and budget.show_source and self.cfg.get('btn_visible_source', True))
        self.strip_time_lbl.setVisible(budget.show_time)
        show_help_btn = bool(self.cfg.get('btn_visible_help', True)) and w >= 210
        self.strip_help_btn.setVisible(show_help_btn)
        self.strip_help_btn.setFixedSize(budget.top_h, budget.top_h)
        show_rmb_menu_btn = (self.cfg.get('right_click_action', 'menu') == 'next') and w >= 110
        self.strip_menu_btn.setVisible(show_rmb_menu_btn)
        self.strip_menu_btn.setFixedSize(budget.top_h, budget.top_h)
        self.strip_pin_btn.setVisible(budget.show_utilities and not in_tb_widget)
        self.strip_cls_btn.setVisible(budget.show_utilities and not in_tb_widget)
        self.strip_pin_btn.setFixedSize(budget.top_h, budget.top_h)
        self.strip_cls_btn.setFixedSize(budget.top_h, budget.top_h)
        for button, width in ((self.strip_prev_btn, budget.side_w),
                              (self.strip_play_btn, budget.play_w),
                              (self.strip_next_btn, budget.side_w)):
            button.setVisible(True)
            button.setFixedSize(width, budget.bottom_h)
            icon_size = min(width - 4, budget.bottom_h - 4, 14)
            button.setIconSize(QSize(icon_size, icon_size))
        self.strip_seek_slider.setVisible(True)
        self.strip_seek_slider.setFixedHeight(budget.bottom_h)
        extras=strip_extras(w,h,self._layout_cfg(),reserved_w=reserved_w)
        self.strip_vol_slider.setVisible('vol' in extras)
        self.strip_vol_slider.setFixedSize(64,budget.bottom_h)
        for name,button in self._strip_extras.items():
            button.setVisible(name in extras);button.setFixedSize(24 if name=='ab' else 36 if name=='speed' else budget.side_w,budget.bottom_h)

    def _update_card_responsive_layout(self, w, h):
        if hasattr(self, 'main_layout'):
            self.main_layout.setContentsMargins(5, 5, 5, 5)
        if not hasattr(self, 'card_cover_lbl') or not hasattr(self, 'card_play_btn'):
            return

        # 1. Responsive Cover Art sizing with full-res pixmap
        cover_max_h = max(1, h - 210 - (30 if h>=320 else 0) - (26 if h>=360 else 0))
        cover_max_w = max(1, w - 10 - 2*math.ceil(self.get_effective_border_width(w,h)) - 20)
        cover_sz = min(220, min(cover_max_w, cover_max_h))
        self.card_cover_lbl.setFixedSize(cover_sz, cover_sz)

        # Scale high-res pixmap smoothly to exact cover_sz
        full_pix = getattr(self, '_current_full_pixmap', None)
        if not getattr(self,'_live_resize',False):
            if full_pix and not full_pix.isNull():
                self.card_cover_lbl.setPixmap(make_rounded_pixmap(full_pix, cover_sz, 10,self.devicePixelRatioF()))
            elif hasattr(self, '_default_cover_pixmap') and not self._default_cover_pixmap.isNull():
                self.card_cover_lbl.setPixmap(create_default_cover_pixmap(cover_sz,10,self.devicePixelRatioF()))

        self.card_cover_lbl.setVisible(bool(self.cfg.get('show_cover_art',True) and self.cfg.get('btn_visible_cover',True)))
        self.card_title_lbl.setFixedHeight(24)
        self.card_artist_lbl.setFixedHeight(18)
        self.card_title_lbl.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Preferred)
        self.card_artist_lbl.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Preferred)
        self.card_lyric_preview.setFixedHeight(22)
        badge_w = min(84 if w >= 235 else 72, max(54, QFontMetrics(self.card_src_badge.font()).horizontalAdvance(self.card_src_badge.text()) + 14))
        self.card_src_badge.setFixedSize(badge_w, 18)
        show_card_help = bool(self.cfg.get('btn_visible_help', True)) and w >= 180
        show_card_menu = self.cfg.get('right_click_action', 'menu') == 'next' and w >= 220
        show_card_pin = w >= 220
        show_card_cube = w >= 235
        self.card_help_btn.setVisible(show_card_help)
        self.card_menu_btn.setVisible(show_card_menu)
        self.card_pin_btn.setVisible(show_card_pin)
        self.card_cube_btn.setVisible(show_card_cube)
        # 2. Lyrics visibility
        if hasattr(self, 'card_lyric_preview'):
            self.card_lyric_preview.setVisible(h >= 360 and w >= 210)

        # 3. Responsive Button Cluster — Budgeted; verify actual widget rectangles.
        lcfg = self._layout_cfg()
        allow_speed = lcfg.get('btn_visible_speed', True)
        allow_vol = lcfg.get('btn_visible_vol', True)
        allow_mute = lcfg.get('btn_visible_mute', True)
        allow_source = lcfg.get('btn_visible_source', True)

        if hasattr(self, 'card_speed_btn'):
            self.card_speed_btn.setVisible(allow_speed)
        if hasattr(self, 'card_ab_btn'):
            self.card_ab_btn.setVisible(bool(lcfg.get('btn_visible_ab', True)))
        if hasattr(self, 'card_mixer_btn'):
            self.card_mixer_btn.setVisible(bool(lcfg.get('btn_visible_mixer', False)))
        if hasattr(self, 'card_src_badge'):
            self.card_src_badge.setVisible(allow_source)
        if hasattr(self, 'card_cast_btn'):
            self.card_cast_btn.setVisible(lcfg.get('network_media_enabled', False))
        if hasattr(self, 'card_vol_slider'):
            self.card_vol_slider.setVisible(allow_vol)
        if hasattr(self, 'card_vol_lbl'):
            self.card_vol_lbl.setVisible(allow_vol)
        if hasattr(self, 'card_mute_btn'):
            self.card_mute_btn.setVisible(allow_mute)

        # Card padding: main inset, root border and card layout margins.
        available=w-10-2*math.ceil(self.get_effective_border_width(w,h))-20
        budget=card_controls_budget(available,lcfg)
        self.ctrls_c.setSpacing(budget.gap)
        for button in (self.card_prev_btn,self.card_next_btn):
            button.setFixedSize(budget.side,26)
            icon=min(15,budget.side-6)
            button.setIconSize(QSize(icon,icon))
        self.card_play_btn.setFixedSize(budget.play,30)
        self.card_play_btn.setIconSize(QSize(16,16))
        for name in ('repeat','star','dislike','lyrics'):
            button=getattr(self,'card_'+name+'_btn')
            button.setFixedSize(budget.side,26)
            button.setVisible(name in budget.extras)
        # Header must keep Close; progressively omit less important controls.
        header_remaining=available-self.card_cls_btn.width()-4
        for btn in (self.card_src_badge,self.card_cast_btn,self.card_mixer_btn,self.card_speed_btn,self.card_ab_btn,self.card_pin_btn,self.card_cube_btn):
            if not btn.isHidden():
                cost=btn.width()+4
                if cost<=header_remaining:header_remaining-=cost
                else:btn.hide()

    def _update_cube_responsive_layout(self,w,h):
        if not hasattr(self,'cube_layout') or not hasattr(self,'cube_time_lbl'): return
        b=cube_budget(w,h,self.get_effective_border_width(w,h))
        self.main_layout.setContentsMargins(b.inset,b.inset,b.inset,b.inset)
        if hasattr(self,'glow_effect'): self.glow_effect.setBlurRadius(6 if min(w,h)<75 else 10)
        self.cube_exp_btn.hide(); self.cube_cls_btn.hide()
        self.cube_layout.setContentsMargins(4 if w >= 96 else 0, 3 if w >= 96 else 0, 4 if w >= 96 else 0, 3 if w >= 96 else 0)
        self.cube_layout.setSpacing(b.gap); self.cube_ctrl_layout.setSpacing(b.gap)
        self.cube_ctrl_layout.setContentsMargins(0,0,0,0)
        self.cube_meta_lbl.setVisible(bool(b.title_h))
        self.cube_meta_lbl.setFixedHeight(max(1,b.title_h))
        self.cube_meta_lbl.setMinimumWidth(0)
        if self.cube_meta_lbl.styleSheet()!="QLabel { border:none;padding:0px; }":self.cube_meta_lbl.setStyleSheet("QLabel { border:none;padding:0px; }")
        self.cube_meta_lbl.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Fixed)
        f=QFont('Segoe UI'); f.setPixelSize(9 if h<75 else 11); f.setBold(True); self.cube_meta_lbl.setFont(f)
        self.cube_seek_slider.setMinimumWidth(0)
        self.cube_seek_slider.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Fixed)
        self.cube_seek_slider.setVisible(bool(b.seek_h)); self.cube_seek_slider.setFixedHeight(max(1,b.seek_h))
        self.cube_time_lbl.setVisible(bool(b.time_h)); self.cube_time_lbl.setFixedHeight(max(1,b.time_h))
        self.cube_time_lbl.setMinimumWidth(0)
        for btn,bw in ((self.cube_prev_btn,b.side),(self.cube_play_btn,b.play),(self.cube_next_btn,b.side)):
            btn.setVisible(bool(bw)); btn.setFixedSize(max(1,bw),b.button_h)
            size=max(1,min(bw-2,b.button_h-2,16)); btn.setIconSize(QSize(size,size))

    def _update_responsive_layout(self, w, h):
        """Cleanly adapt Wide Mode across all widths and heights with zero overlap."""
        if hasattr(self, 'main_layout'):
            self.main_layout.setContentsMargins(5, 5, 5, 5)
            if hasattr(self, 'glow_effect') and not getattr(self, '_live_resize', False):
                if self.glow_effect.blurRadius() != 14:
                    self.glow_effect.setBlurRadius(14)

        inner_h = h-10-2*math.ceil(self.get_effective_border_width(w,h))-4
        is_compact_h = inner_h < 74

        # Sub-row (Artist • Album) only visible when there's comfortable vertical space
        if hasattr(self, 'sub_meta_lbl'):
            self.sub_meta_lbl.setVisible(not is_compact_h)

        if hasattr(self, 'cover_lbl'):
            allow_cover = self.cfg.get('btn_visible_cover', True)
            show_cover = allow_cover and self.cfg.get('show_cover_art', True) and (w >= 220) and not self._is_cube
            cover_height=max(1,min(44,inner_h-(20 if is_compact_h else 22)-2))
            show_cover=show_cover and cover_height>=28
            self.cover_lbl.setVisible(show_cover)
            if is_compact_h:
                self.cover_lbl.setFixedSize(min(36,cover_height),min(36,cover_height))
            else:
                self.cover_lbl.setFixedSize(cover_height,cover_height)
            original=getattr(self,'_current_full_pixmap',None)
            if not getattr(self,'_live_resize',False):
                if original and not original.isNull():
                    self.cover_lbl.setPixmap(make_rounded_pixmap(original,self.cover_lbl.width(),6,self.devicePixelRatioF()))
                else:
                    self.cover_lbl.setPixmap(create_default_cover_pixmap(self.cover_lbl.width(),6,self.devicePixelRatioF()))

        lcfg = self._layout_cfg()
        allow_vol = lcfg.get('btn_visible_vol', True)
        allow_mute = lcfg.get('btn_visible_mute', True)
        show_vol = allow_vol and (w >= 290) and not is_compact_h
        if hasattr(self, 'vol_slider'):
            self.vol_slider.setVisible(show_vol)
        if hasattr(self, 'vol_lbl'):
            self.vol_lbl.setVisible(show_vol)
        if hasattr(self, 'mute_btn'):
            self.mute_btn.setVisible(allow_mute and w >= 200)

        # Secondary action buttons with strict user preference + priority collapse:
        # Priority order when squeezed: Speed -> Lyrics -> Repeat -> Star
        allow_repeat = lcfg.get('btn_visible_repeat', True)
        allow_star = lcfg.get('btn_visible_star', True)
        allow_dislike = lcfg.get('btn_visible_dislike', False)
        allow_lyrics = lcfg.get('btn_visible_lyrics', True)
        allow_speed = lcfg.get('btn_visible_speed', True)
        allow_ab = lcfg.get('btn_visible_ab', True)
        allow_mixer = lcfg.get('btn_visible_mixer', False)

        if hasattr(self, 'mixer_btn'):
            self.mixer_btn.setVisible(allow_mixer and w >= 290 and not is_compact_h)
        if hasattr(self, 'speed_btn'):
            self.speed_btn.setVisible(allow_speed and w >= 320 and not is_compact_h)
        if hasattr(self, 'ab_btn'):
            self.ab_btn.setVisible(allow_ab and w >= 295 and not is_compact_h)
        if hasattr(self, 'lyrics_btn'):
            self.lyrics_btn.setVisible(allow_lyrics and w >= 275 and not is_compact_h)
        if hasattr(self, 'repeat_btn'):
            self.repeat_btn.setVisible(allow_repeat and w >= 250 and not is_compact_h)
        if hasattr(self, 'dislike_btn'):
            self.dislike_btn.setVisible(allow_dislike and w >= 245 and not is_compact_h)
        if hasattr(self, 'star_btn'):
            self.star_btn.setVisible(allow_star and w >= 240 and not is_compact_h)

        # Prev / Next / Play button sizing and visibility
        if hasattr(self, 'prev_btn'):
            self.prev_btn.setVisible(True)
        if hasattr(self, 'next_btn'):
            self.next_btn.setVisible(True)
        if hasattr(self, 'play_btn'):
            self.play_btn.setVisible(True)

        if is_compact_h:
            if hasattr(self, 'prev_btn'): self.prev_btn.setFixedSize(20, 18)
            if hasattr(self, 'play_btn'): self.play_btn.setFixedSize(26, 20)
            if hasattr(self, 'next_btn'): self.next_btn.setFixedSize(20, 18)
        else:
            if hasattr(self, 'prev_btn'): self.prev_btn.setFixedSize(24, 22)
            if hasattr(self, 'play_btn'): self.play_btn.setFixedSize(30, 22)
            if hasattr(self, 'next_btn'): self.next_btn.setFixedSize(24, 22)

        # The entire header and control row reserve space for the essentials.
        self.wide_help_btn.setVisible(bool(self.cfg.get('btn_visible_help', True)) and w >= 200)
        self.wide_menu_btn.setVisible(self.cfg.get('right_click_action', 'menu') == 'next' and w >= 160)
        for name in ('pin_btn','cube_btn','wide_cls_btn'):
            getattr(self,name).setVisible(w>=160)
        seek_available=w-10-2*math.ceil(self.get_effective_border_width(w,h))-4-(self.cover_lbl.width()+8 if not self.cover_lbl.isHidden() else 0)
        for label in (self.cur_time_lbl,self.total_time_lbl):label.setVisible(seek_available>=118)
        for label in (self.cur_time_lbl,self.total_time_lbl):
            label.setFixedWidth(38 if w<240 else 48)
        self.seek_slider.setMinimumWidth(0)
        self.seek_slider.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Fixed)
        # Source badge: smooth modern pill tag
        if hasattr(self, 'cast_btn'):
            net_on = self.cfg.get('network_media_enabled', False)
            self.cast_btn.setVisible(net_on and (w >= 260) and not is_compact_h)

        allow_source = self.cfg.get('btn_visible_source', True)
        if hasattr(self, 'src_badge_btn'):
            if not allow_source or is_compact_h or (w < 255):
                self.src_badge_btn.setVisible(False)
            elif w < 270:
                self.src_badge_btn.setVisible(True)
                self.src_badge_btn.setText(getattr(self, '_active_app_icon', '🎵'))
                self.src_badge_btn.setFixedSize(22, 16)
            else:
                self.src_badge_btn.setVisible(True)
                app_name = getattr(self, '_active_app_name', 'Feishin')
                app_ic = getattr(self, '_active_app_icon', '🎵')
                badge_text = f"{app_ic} {app_name}"
                self.src_badge_btn.setText(badge_text)
                bw = min(112, max(64, QFontMetrics(self.src_badge_btn.font()).horizontalAdvance(badge_text) + 14))
                self.src_badge_btn.setFixedSize(bw, 16)

        row_width=w-10-2*math.ceil(self.get_effective_border_width(w,h))-4
        essentials=(self.prev_btn,self.play_btn,self.next_btn)
        remaining=row_width-sum(v.width() for v in essentials)-6
        # Volume slider and label are a pair. Drop optional buttons before shrinking transport.
        drop_groups = ((self.mute_btn,), (self.vol_slider,self.vol_lbl), (self.star_btn,), (self.repeat_btn,), (self.ab_btn,), (self.lyrics_btn,), (self.speed_btn,))
        if hasattr(self, 'mixer_btn'): drop_groups = drop_groups + ((self.mixer_btn,),)
        for group in drop_groups:
            visible=[v for v in group if not v.isHidden()]
            cost=sum(v.width() if v is not self.vol_lbl else 36 for v in visible)+3*len(visible)
            if cost>remaining:
                for v in visible:v.hide()
            else:remaining-=cost

    def _build_ui(self):
        self.main_layout = QVBoxLayout(self)
        self.main_layout.setSizeConstraint(QLayout.SizeConstraint.SetNoConstraint)
        main_layout = self.main_layout
        main_layout.setContentsMargins(8, 8, 8, 8)
        main_layout.setSpacing(0)

        self.card = QFrame(self)
        self.card.setObjectName("RootCard")
        self._refresh_card_style(force=True)

        self.card.mousePressEvent = self.mousePressEvent
        self.card.mouseMoveEvent = self.mouseMoveEvent
        self.card.mouseReleaseEvent = self.mouseReleaseEvent
        self.card.mouseDoubleClickEvent = self.mouseDoubleClickEvent

        # Dynamic Ambient Glow Effect
        self.glow_effect = QGraphicsDropShadowEffect(self.card)
        self.glow_effect.setBlurRadius(20)
        self.glow_effect.setOffset(0, 0)
        theme = self.current_theme if hasattr(self, 'current_theme') else THEMES['tokyo_night']
        c_acc = QColor(theme.get('accent', '#7aa2f7'))
        self.glow_effect.setColor(QColor(c_acc.red(), c_acc.green(), c_acc.blue(), 110))
        if not self.cfg.get('enable_ambient_glow', True):
            self.glow_effect.setEnabled(False)
        self.card.setGraphicsEffect(self.glow_effect)

        self.stack = QStackedLayout(self.card)
        self.stack.setSizeConstraint(QLayout.SizeConstraint.SetNoConstraint)
        self.stack.setContentsMargins(0, 0, 0, 0)

        # ── Page 0: Wide Standard Mode ────────────────────────────────────────
        self.wide_page = QWidget()
        wide_layout = QVBoxLayout(self.wide_page)
        wide_layout.setContentsMargins(2, 2, 2, 2)
        wide_layout.setSpacing(2)

        # Content row: Cover Art on the Left + Info Column on the Right
        content_row = QHBoxLayout()
        content_row.setContentsMargins(0, 0, 0, 0)
        content_row.setSpacing(8)

        self.cover_lbl = QLabel()
        self.cover_lbl.setFixedSize(44, 44)
        self.cover_lbl.setStyleSheet("QLabel { border-radius: 6px; background: rgba(255, 255, 255, 0.04); }")
        self.cover_lbl.setScaledContents(False)
        self.cover_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.cover_lbl.setCursor(Qt.CursorShape.PointingHandCursor)
        self.cover_lbl.setPixmap(self._default_cover_pixmap)
        self._set_ui_tooltip(self.cover_lbl,"Обложка альбома (клик: открыть плеер)")
        self.cover_lbl.mousePressEvent = lambda e: __import__('hud_actions').handle_cover_click(self) if e.button() == Qt.MouseButton.LeftButton else None
        if not self.cfg.get('show_cover_art', True):
            self.cover_lbl.hide()
        content_row.addWidget(self.cover_lbl)

        # Info Column (Row 1: Header/Title, Row 2: Sub-row/Artist, Row 3: Seekbar)
        info_col = QVBoxLayout()
        info_col.setContentsMargins(0, 0, 0, 0)
        info_col.setSpacing(3)

        # Header (Clean, spacious, giving maximum room to song title)
        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        header.setSpacing(3)

        self.meta_lbl = StripTitleLabel(self.ui("Ожидание музыки..."))
        self.meta_lbl.setTextFormat(Qt.TextFormat.PlainText)
        self.meta_lbl.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
        self.meta_lbl.setMinimumWidth(0)
        self.meta_lbl.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.meta_lbl.mousePressEvent = self.mousePressEvent
        self.meta_lbl.mouseMoveEvent = self.mouseMoveEvent
        self.meta_lbl.mouseReleaseEvent = self.mouseReleaseEvent
        self.meta_lbl.mouseDoubleClickEvent = self.mouseDoubleClickEvent
        header.addWidget(self.meta_lbl)

        self.wide_help_btn = QPushButton("?")
        self.wide_help_btn.setProperty("class", "TitleBtn")
        self.wide_help_btn.setFixedSize(16, 16)
        self._set_ui_tooltip(self.wide_help_btn, "Шпаргалка клавиш и мыши (ПКМ: скрыть)")
        self.wide_help_btn.clicked.connect(lambda: __import__('hud_actions').toggle_shortcuts_popup(self, self.wide_help_btn))
        self.wide_help_btn.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.wide_help_btn.customContextMenuRequested.connect(lambda p: __import__('hud_actions').show_help_button_menu(self, self.wide_help_btn.mapToGlobal(p)))
        self.wide_help_btn.setVisible(bool(self.cfg.get('btn_visible_help', True)))
        header.addWidget(self.wide_help_btn)

        self.wide_menu_btn = QPushButton("⚙")
        self.wide_menu_btn.setProperty("class", "TitleBtn")
        self.wide_menu_btn.setFixedSize(16, 16)
        self._set_ui_tooltip(self.wide_menu_btn, "Меню и настройки (Shift+ПКМ)")
        self.wide_menu_btn.clicked.connect(lambda: __import__('hud_actions').open_hud_menu_from_button(self, self.wide_menu_btn))
        self.wide_menu_btn.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.wide_menu_btn.customContextMenuRequested.connect(lambda _p: __import__('hud_actions').open_hud_menu_from_button(self, self.wide_menu_btn))
        self.wide_menu_btn.setVisible(False)
        header.addWidget(self.wide_menu_btn)

        # Pin Button (Tactile visual toggle)
        self.pin_btn = QPushButton("📌" if self.pinned else "📍")
        self.pin_btn.setProperty("class", "TitleBtn")
        self.pin_btn.setFixedSize(16, 16)
        self._update_pin_style()
        self.pin_btn.clicked.connect(self._toggle_pin)
        header.addWidget(self.pin_btn)

        # Toggle to Cube Mode Button
        cw = self.cfg.get('cube_w', self.cfg.get('cube_size', 58))
        ch = self.cfg.get('cube_h', self.cfg.get('cube_size', 58))
        self.cube_btn = QPushButton("◻")
        self.cube_btn.setProperty("class", "TitleBtn")
        self.cube_btn.setFixedSize(16, 16)
        self._set_ui_tooltip(self.cube_btn,"Свернуть в кубик (100x100)")
        self.cube_btn.setStyleSheet("""
            QPushButton {
                background: rgba(255, 255, 255, 0.08);
                border: 1px solid rgba(255, 255, 255, 0.15);
                border-radius: 3px; color: #c0caf5; font-size: 10px;
            }
            QPushButton:hover {
                background: rgba(122, 162, 247, 0.3);
                border-color: #7aa2f7; color: #ffffff;
            }
        """)
        self.cube_btn.clicked.connect(self._toggle_cube_mode)
        header.addWidget(self.cube_btn)

        # Close Button
        cls_btn = QPushButton("✕")
        self.wide_cls_btn=cls_btn
        cls_btn.setProperty("class", "TitleBtn")
        cls_btn.setFixedSize(16, 16)
        self._set_ui_tooltip(cls_btn,"Закрыть (в трей)")
        cls_btn.clicked.connect(self._on_close_clicked)
        header.addWidget(cls_btn)

        # Hidden or context-accessible utility buttons
        self.min_btn = QPushButton("—")
        self.min_btn.hide()
        self.opac_box = QWidget()
        self.opac_box.hide()

        info_col.addLayout(header)

        # Row 2: Sub-header + Source Switcher Badge
        sub_row = QHBoxLayout()
        sub_row.setContentsMargins(0, 0, 0, 0)
        sub_row.setSpacing(4)

        self.sub_meta_lbl = QLabel("")
        self.sub_meta_lbl.setFont(QFont("Segoe UI", 8))
        self.sub_meta_lbl.setStyleSheet("QLabel { border: none; padding: 0px 1px; }")
        self.sub_meta_lbl.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.sub_meta_lbl.mousePressEvent = self.mousePressEvent
        self.sub_meta_lbl.mouseMoveEvent = self.mouseMoveEvent
        self.sub_meta_lbl.mouseReleaseEvent = self.mouseReleaseEvent
        self.sub_meta_lbl.mouseDoubleClickEvent = self.mouseDoubleClickEvent
        sub_row.addWidget(self.sub_meta_lbl)

        self.src_badge_btn = QPushButton("🎵 NatHUD")
        self.src_badge_btn.setObjectName("SourceBadgeBtn")
        self.src_badge_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._set_ui_tooltip(self.src_badge_btn,"Клик: переключить активный плеер (Feishin / Chrome / Deezer / Spotify)\nПКМ: меню всех активных аудио-сессий")
        self.src_badge_btn.setStyleSheet("""
            QPushButton#SourceBadgeBtn {
                background: rgba(122, 162, 247, 0.15);
                border: none;
                border-radius: 7px;
                padding: 1px 6px;
                font-family: 'Segoe UI', sans-serif;
                font-size: 7.5pt;
                font-weight: 600;
                color: #7aa2f7;
            }
            QPushButton#SourceBadgeBtn:hover {
                background: rgba(122, 162, 247, 0.28);
                color: #ffffff;
            }
            QPushButton#SourceBadgeBtn:pressed {
                background: rgba(122, 162, 247, 0.42);
            }
        """)
        self.src_badge_btn.clicked.connect(lambda _=False:self._cycle_active_source(1))
        self.src_badge_btn.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.src_badge_btn.customContextMenuRequested.connect(lambda p: self._show_sessions_menu(self.src_badge_btn.mapToGlobal(p)))
        sub_row.addWidget(self.src_badge_btn)

        # Network Cast Badge Button
        self.cast_btn = QPushButton("📡")
        self.cast_btn.setObjectName("CastBadgeBtn")
        self.cast_btn.setFixedSize(20, 16)
        self.cast_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.cast_btn.setStyleSheet("""
            QPushButton#CastBadgeBtn {
                background: rgba(122, 162, 247, 0.15);
                border: none;
                border-radius: 7px;
                font-size: 8pt;
                color: #7aa2f7;
            }
            QPushButton#CastBadgeBtn:hover {
                background: rgba(122, 162, 247, 0.35);
                color: #ffffff;
            }
        """)
        self.cast_btn.clicked.connect(lambda: self._show_target_menu())
        self._set_ui_tooltip(self.cast_btn,"Управление сетевыми устройствами…")
        self.cast_btn.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.cast_btn.customContextMenuRequested.connect(lambda p: self._show_target_menu(self.cast_btn.mapToGlobal(p)))
        self.cast_btn.setVisible(self.cfg.get('network_media_enabled', False))
        sub_row.addWidget(self.cast_btn)

        info_col.addLayout(sub_row)

        # Row 3: Seekbar nestled cleanly within info column
        seek_box = QHBoxLayout()
        seek_box.setContentsMargins(0, 0, 0, 0)
        seek_box.setSpacing(4)

        self.cur_time_lbl = QLabel("0:00")
        self.cur_time_lbl.setProperty("class", "MutedLbl")
        self.cur_time_lbl.setFont(QFont("Segoe UI", 7))
        self.cur_time_lbl.setStyleSheet("QLabel { min-width: 22px; }")
        seek_box.addWidget(self.cur_time_lbl)

        self.seek_slider = ClickSlider(Qt.Orientation.Horizontal)
        self.seek_slider.setRange(0, 100)
        self.seek_slider.set_hover_formatter(self._format_seek_hover_time)
        self.seek_slider.setFixedHeight(12)
        self.seek_slider.sliderPressed.connect(self._begin_seek_drag)
        self.seek_slider.sliderMoved.connect(self._on_seek_slider_moved)
        self.seek_slider.sliderReleased.connect(self._on_seek_released)
        seek_box.addWidget(self.seek_slider)

        self.total_time_lbl = QLabel("0:00")
        self.total_time_lbl.setProperty("class", "MutedLbl")
        self.total_time_lbl.setFont(QFont("Segoe UI", 7))
        self.total_time_lbl.setStyleSheet("QLabel { min-width: 22px; }")
        seek_box.addWidget(self.total_time_lbl)

        info_col.addLayout(seek_box)

        content_row.addLayout(info_col)
        wide_layout.addLayout(content_row)

        # Controls & Volume Row
        ctrl_box = QHBoxLayout()
        ctrl_box.setContentsMargins(0, 0, 0, 0)
        ctrl_box.setSpacing(3)

        self.prev_btn = QPushButton()
        self.prev_btn.setProperty("class", "CtrlBtn")
        self.prev_btn.setIcon(self.icon_prev)
        self.prev_btn.setIconSize(QSize(13, 13))
        self.prev_btn.setFixedSize(24, 22)
        self._set_ui_tooltip(self.prev_btn,"Предыдущее медиа (если поддерживается)")
        self.prev_btn.clicked.connect(self._on_prev_clicked)
        ctrl_box.addWidget(self.prev_btn)

        self.play_btn = QPushButton()
        self.play_btn.setObjectName("PlayPauseBtn")
        self.play_btn.setIcon(self.icon_play)
        self.play_btn.setIconSize(QSize(14, 14))
        self.play_btn.setFixedSize(30, 22)
        self._set_ui_tooltip(self.play_btn,"Воспроизведение / Пауза")
        self.play_btn.clicked.connect(self._toggle_play_pause)
        ctrl_box.addWidget(self.play_btn)

        self.next_btn = QPushButton()
        self.next_btn.setProperty("class", "CtrlBtn")
        self.next_btn.setIcon(self.icon_next)
        self.next_btn.setIconSize(QSize(13, 13))
        self.next_btn.setFixedSize(24, 22)
        self._set_ui_tooltip(self.next_btn,"Следующий трек")
        self.next_btn.clicked.connect(self._on_next_clicked)
        ctrl_box.addWidget(self.next_btn)

        self.repeat_btn = QPushButton("🔁")
        self.repeat_btn.setProperty("class", "CtrlBtn")
        self.repeat_btn.setFixedSize(22, 20)
        self._set_ui_tooltip(self.repeat_btn,"Повтор: Выкл")
        self.repeat_btn.clicked.connect(self._cycle_repeat)
        ctrl_box.addWidget(self.repeat_btn)

        self.ab_btn = QPushButton("A·B")
        self.ab_btn.setProperty("class", "CtrlBtn")
        self.ab_btn.setFixedSize(26, 20)
        self._set_ui_tooltip(self.ab_btn, "Повтор A–B: Выкл")
        self.ab_btn.clicked.connect(self._cycle_ab_loop)
        self.ab_btn.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.ab_btn.customContextMenuRequested.connect(lambda _p: self._clear_ab_loop())
        ctrl_box.addWidget(self.ab_btn)

        # Star Button
        self.star_btn = QPushButton("☆")
        self.star_btn.setProperty("class", "CtrlBtn")
        self.star_btn.setFixedSize(22, 20)
        self._set_ui_tooltip(self.star_btn,"Лайк в Navidrome")
        self.star_btn.clicked.connect(self._toggle_star)
        ctrl_box.addWidget(self.star_btn)

        # Dislike / 1-star Rating Button (opt-in)
        self.dislike_btn = QPushButton("👎")
        self.dislike_btn.setProperty("class", "CtrlBtn")
        self.dislike_btn.setFixedSize(22, 20)
        self._set_ui_tooltip(self.dislike_btn,"Оценка 1★ / Дизлайк")
        self.dislike_btn.clicked.connect(self._toggle_dislike)
        ctrl_box.addWidget(self.dislike_btn)

        self.lyrics_btn = QPushButton("📜")
        self.lyrics_btn.setProperty("class", "CtrlBtn")
        self.lyrics_btn.setFixedSize(22, 20)
        self._set_ui_tooltip(self.lyrics_btn,"Текст песни")
        self.lyrics_btn.clicked.connect(self._toggle_lyrics)
        ctrl_box.addWidget(self.lyrics_btn)

        init_sp_str = f"{self.cfg.get('playback_speed', 1.0):.2f}".rstrip('0').rstrip('.') + 'x'
        self.speed_btn = QPushButton(init_sp_str)
        self.speed_btn.setProperty("class", "CtrlBtn")
        self.speed_btn.setFixedSize(26, 20)
        self._set_ui_tooltip(self.speed_btn,"Скорость воспроизведения (клик - настроить)")
        self.speed_btn.clicked.connect(self._open_speed_popup)
        ctrl_box.addWidget(self.speed_btn)

        self.mixer_btn = QPushButton("🎚")
        self.mixer_btn.setProperty("class", "CtrlBtn")
        self.mixer_btn.setFixedSize(22, 20)
        self._set_ui_tooltip(self.mixer_btn, "Микшер громкости")
        self.mixer_btn.clicked.connect(self._toggle_audio_mixer)
        self.mixer_btn.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.mixer_btn.customContextMenuRequested.connect(lambda p: __import__('hud_actions').show_mixer_button_menu(self, self.mixer_btn.mapToGlobal(p)))
        ctrl_box.addWidget(self.mixer_btn)

        ctrl_box.addStretch()

        self.mute_btn = QPushButton("🔈")
        self.mute_btn.setProperty("class", "TitleBtn")
        self.mute_btn.setFixedSize(18, 18)
        self._set_ui_tooltip(self.mute_btn,"Отключить / включить звук")
        self.mute_btn.clicked.connect(self._toggle_mute)
        ctrl_box.addWidget(self.mute_btn)

        self.vol_slider = ClickSlider(Qt.Orientation.Horizontal)
        self.vol_slider.setObjectName("VolSlider")
        self.vol_slider.setRange(0, 100)
        self.vol_slider.setFixedWidth(46)
        self.vol_slider.setFixedHeight(12)
        self._set_ui_tooltip(self.vol_slider,"Громкость (0-100%)")
        self.vol_slider.sliderPressed.connect(self._begin_volume_drag)
        self.vol_slider.sliderReleased.connect(self._on_vol_released)
        self.vol_slider.sliderMoved.connect(lambda v: self.vol_lbl.setText(f"{v}%"))
        ctrl_box.addWidget(self.vol_slider)

        self.vol_lbl = QLabel("75%")
        self.vol_lbl.setProperty("class", "MutedLbl")
        self.vol_lbl.setFixedWidth(36)
        self.vol_lbl.setFont(QFont("Segoe UI", 7))
        self.vol_lbl.setStyleSheet("QLabel { min-width: 22px; }")
        ctrl_box.addWidget(self.vol_lbl)

        wide_layout.addLayout(ctrl_box)
        self.stack.addWidget(self.wide_page)

        # ── Page 1: Adaptive Cube Mode (Clean layout, fits 70x70 to 120x120) ────
        self.cube_page = QWidget()
        self.cube_layout = QVBoxLayout(self.cube_page)
        self.cube_layout.setSizeConstraint(QLayout.SizeConstraint.SetNoConstraint)
        self.cube_page.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Ignored)
        self.cube_layout.setContentsMargins(4, 2, 4, 3)
        self.cube_layout.setSpacing(1)

        # Subtle corner overlay buttons for Cube Mode (appear on hover)
        self.cube_exp_btn = QPushButton("↗", self.cube_page)
        self.cube_exp_btn.setProperty("class", "CornerBtn")
        self.cube_exp_btn.setFixedSize(13, 13)
        self._set_ui_tooltip(self.cube_exp_btn,"Развернуть в обычный плеер")
        self.cube_exp_btn.clicked.connect(self._toggle_cube_mode)
        self.cube_exp_btn.hide()

        self.cube_cls_btn = QPushButton("✕", self.cube_page)
        self.cube_cls_btn.setProperty("class", "CornerBtn")
        self.cube_cls_btn.setFixedSize(13, 13)
        self._set_ui_tooltip(self.cube_cls_btn,"Закрыть (в трей)")
        self.cube_cls_btn.clicked.connect(self._on_close_clicked)
        self.cube_cls_btn.hide()

        self.cube_page.resizeEvent = self._on_cube_page_resize

        # Cube Row 1: Track Title & Artist (FULL WIDTH, NO inline buttons!)
        self.cube_meta_lbl = StripTitleLabel("NatHUD")
        self.cube_meta_lbl.setTextFormat(Qt.TextFormat.PlainText)
        self.cube_meta_lbl.setFont(QFont("Segoe UI", 7, QFont.Weight.Bold))
        self.cube_meta_lbl.setStyleSheet(f"QLabel {{ color: {TEXT_MAIN}; border: none; padding: 0px 2px; }}")
        self.cube_meta_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.cube_meta_lbl.setMinimumWidth(10)
        self.cube_meta_lbl.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.cube_meta_lbl.mousePressEvent = self.mousePressEvent
        self.cube_meta_lbl.mouseMoveEvent = self.mouseMoveEvent
        self.cube_meta_lbl.mouseReleaseEvent = self.mouseReleaseEvent
        self.cube_meta_lbl.mouseDoubleClickEvent = self.mouseDoubleClickEvent
        self.cube_layout.addWidget(self.cube_meta_lbl)

        # Cube Row 2: Slim Seekbar (Clickable! Placed BETWEEN Title and Buttons for easy access)
        self.cube_seek_slider = ClickSlider(Qt.Orientation.Horizontal)
        self.cube_seek_slider.setObjectName("CubeSeekSlider")
        self.cube_seek_slider.setFixedHeight(5)
        self.cube_seek_slider.setMinimumWidth(20)
        self.cube_seek_slider.setRange(0, 100)
        self.cube_seek_slider.set_hover_formatter(self._format_seek_hover_time)
        self.cube_seek_slider.sliderPressed.connect(self._begin_seek_drag)
        self.cube_seek_slider.sliderMoved.connect(self._on_seek_slider_moved)
        self.cube_seek_slider.sliderReleased.connect(self._on_cube_seek_released)
        self.cube_layout.addWidget(self.cube_seek_slider)

        # Cube Row 3: Playback Cluster (Prev, Play, Next only - centered and compact)
        self.cube_ctrl_layout = QHBoxLayout()
        self.cube_ctrl_layout.setSpacing(2)
        self.cube_ctrl_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.cube_prev_btn = QPushButton()
        self.cube_prev_btn.setProperty("class", "CubeCtrlBtn")
        self.cube_prev_btn.setIcon(self.icon_prev)
        self.cube_prev_btn.setIconSize(QSize(12, 12))
        self.cube_prev_btn.setFixedSize(18, 18)
        self._set_ui_tooltip(self.cube_prev_btn,"Предыдущее медиа (если поддерживается)")
        self.cube_prev_btn.clicked.connect(self._on_prev_clicked)
        self.cube_ctrl_layout.addWidget(self.cube_prev_btn)

        self.cube_play_btn = QPushButton()
        self.cube_play_btn.setObjectName("CubePlayPauseBtn")
        self.cube_play_btn.setIcon(self.icon_play)
        self.cube_play_btn.setIconSize(QSize(13, 13))
        self.cube_play_btn.setFixedSize(22, 20)
        self._set_ui_tooltip(self.cube_play_btn,"Воспроизведение / Пауза")
        self.cube_play_btn.clicked.connect(self._toggle_play_pause)
        self.cube_ctrl_layout.addWidget(self.cube_play_btn)

        self.cube_next_btn = QPushButton()
        self.cube_next_btn.setProperty("class", "CubeCtrlBtn")
        self.cube_next_btn.setIcon(self.icon_next)
        self.cube_next_btn.setIconSize(QSize(12, 12))
        self.cube_next_btn.setFixedSize(18, 18)
        self._set_ui_tooltip(self.cube_next_btn,"Следующий трек")
        self.cube_next_btn.clicked.connect(self._on_next_clicked)
        self.cube_ctrl_layout.addWidget(self.cube_next_btn)

        self.cube_layout.addLayout(self.cube_ctrl_layout)

        # Cube Row 4: Clean Single Time Indicator (0:19 / 2:46)
        self.cube_time_lbl = QLabel("0:00 / 0:00")
        self.cube_time_lbl.setProperty("class", "MutedLbl")
        self.cube_time_lbl.setFont(QFont("Segoe UI", 6))
        self.cube_time_lbl.setStyleSheet("QLabel { border: none; }")
        self.cube_time_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.cube_time_lbl.setMinimumWidth(10)
        self.cube_time_lbl.setVisible(False)
        self.cube_layout.addWidget(self.cube_time_lbl)

        self.stack.addWidget(self.cube_page)
        self._build_card_page()
        self._build_strip_page()
        self._update_pin_style()
        from hud_custom_layout import CustomHudPage
        self.custom_page = CustomHudPage(self)
        self.stack.addWidget(self.custom_page) # index 4

        # Set initial page
        init_idx = layout_mode(self.width(),self.height())
        if self.cfg.get('custom_layout_enabled', False) and self.cfg.get('custom_layouts', {}):
            active_name = self.cfg.get('custom_layout_active', 'default')
            if active_name in self.cfg['custom_layouts']:
                self.custom_page.set_layout_data(self.cfg['custom_layouts'][active_name])
                init_idx = 4
        self._is_cube = init_idx == 1
        self.stack.setCurrentIndex(init_idx)

        for page in (self.wide_page,self.cube_page,self.card_page,self.strip_page,self.custom_page):
            page.setMinimumSize(0,0)
            page.minimumSizeHint=lambda: QSize(0,0)
            page.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Ignored)
            if page.layout(): page.layout().setSizeConstraint(QLayout.SizeConstraint.SetNoConstraint)
        self.card.setMinimumSize(0,0)
        self.card.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Ignored)
        main_layout.addWidget(self.card)

        # Do not mutate an already-playing Feishin just because a test HUD starts.
        # Persisted speed is a preference, applied only by an explicit user action.

        # Initial responsive layout update based on exact restored geometry
        cw, ch = self.width(), self.height()
        if init_idx == 4:
            self.custom_page.set_canvas_size(cw, ch)
        elif init_idx == 1:
            self._update_cube_responsive_layout(cw, ch)
        elif init_idx == 2:
            self._update_card_responsive_layout(cw, ch)
        elif init_idx == 3:
            self._update_strip_responsive_layout(cw, ch)
        else:
            self._update_responsive_layout(cw, ch)
        self._refresh_card_style(cw, ch, force=True)
        self._install_gesture_filters(self.card)
        self.installEventFilter(self)
