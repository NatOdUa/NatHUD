"""Theme palettes and shared QSS; no Qt dependency or profile I/O."""

DEFAULT_CUSTOM_THEME = {
    'name': 'Custom (Пользовательская)',
    'bg': '#14141e',
    'surface': '#1b1c2b',
    'border': '#2c2e47',
    'accent': '#64b5f6',
    'accent_sec': '#ba68c8',
    'accent_alt': '#e57373',
    'text': '#e1e2ec',
    'text_muted': '#6b728d',
    'btn_bg': '#222438',
    'btn_border': '#2d304a',
    'btn_hover': '#2d314d',
    'play_text': '#0a0b12'
}

THEMES = {
    'tokyo_night': {
        'name': 'Tokyo Night',
        'bg': '#10111a', 'surface': '#171826', 'border': '#26283b',
        'accent': '#7aa2f7', 'accent_sec': '#bb9af7', 'accent_alt': '#f7768e',
        'text': '#c0caf5', 'text_muted': '#565f89',
        'btn_bg': '#24263c', 'btn_border': '#282a3e', 'btn_hover': '#2d304d',
        'play_text': '#0c0d14'
    },
    'catppuccin': {
        'name': 'Catppuccin Mocha',
        'bg': '#1e1e2e', 'surface': '#25253a', 'border': '#313244',
        'accent': '#89b4fa', 'accent_sec': '#cba6f7', 'accent_alt': '#f38ba8',
        'text': '#cdd6f4', 'text_muted': '#6c7086',
        'btn_bg': '#2d2d42', 'btn_border': '#36374f', 'btn_hover': '#3a3a54',
        'play_text': '#11111b'
    },
    'nord': {
        'name': 'Nord Arctic',
        'bg': '#242933', 'surface': '#2e3440', 'border': '#3b4252',
        'accent': '#88c0d0', 'accent_sec': '#81a1c1', 'accent_alt': '#bf616a',
        'text': '#eceff4', 'text_muted': '#7b88a1',
        'btn_bg': '#384052', 'btn_border': '#434c5e', 'btn_hover': '#4c566a',
        'play_text': '#1d212a'
    },
    'dracula': {
        'name': 'Dracula',
        'bg': '#21222c', 'surface': '#282a36', 'border': '#44475a',
        'accent': '#bd93f9', 'accent_sec': '#ff79c6', 'accent_alt': '#ff5555',
        'text': '#f8f8f2', 'text_muted': '#6272a4',
        'btn_bg': '#343746', 'btn_border': '#44475a', 'btn_hover': '#4e5269',
        'play_text': '#191a21'
    },
    'cyberpunk': {
        'name': 'Cyberpunk 2077',
        'bg': '#0d0f18', 'surface': '#181b29', 'border': '#2d334d',
        'accent': '#fcee0a', 'accent_sec': '#00f0ff', 'accent_alt': '#ff003c',
        'text': '#00f0ff', 'text_muted': '#717993',
        'btn_bg': '#1e2338', 'btn_border': '#2e3654', 'btn_hover': '#2b334f',
        'play_text': '#000000'
    },
    'gruvbox': {
        'name': 'Gruvbox Retro',
        'bg': '#1d2021', 'surface': '#282828', 'border': '#3c3836',
        'accent': '#fabd2f', 'accent_sec': '#fe8019', 'accent_alt': '#fb4934',
        'text': '#ebdbb2', 'text_muted': '#928374',
        'btn_bg': '#32302f', 'btn_border': '#504945', 'btn_hover': '#3c3836',
        'play_text': '#1d2021'
    },
    'monokai': {
        'name': 'Monokai Pro',
        'bg': '#222222', 'surface': '#2d2a2e', 'border': '#403e41',
        'accent': '#a9dc76', 'accent_sec': '#ffd866', 'accent_alt': '#ff6188',
        'text': '#fcfcfa', 'text_muted': '#727072',
        'btn_bg': '#373439', 'btn_border': '#49464b', 'btn_hover': '#464348',
        'play_text': '#19181a'
    },
    'one_dark': {
        'name': 'One Dark Pro',
        'bg': '#1e2227', 'surface': '#282c34', 'border': '#353b45',
        'accent': '#61afef', 'accent_sec': '#c678dd', 'accent_alt': '#e06c75',
        'text': '#abb2bf', 'text_muted': '#5c6370',
        'btn_bg': '#2f343e', 'btn_border': '#3e4451', 'btn_hover': '#393e4a',
        'play_text': '#1e2227'
    },
    'rose_pine': {
        'name': 'Rose Pine',
        'bg': '#191724', 'surface': '#1f1d2e', 'border': '#26233a',
        'accent': '#ebbcba', 'accent_sec': '#c4a7e7', 'accent_alt': '#eb6f92',
        'text': '#e0def4', 'text_muted': '#6e6a86',
        'btn_bg': '#2a273f', 'btn_border': '#393552', 'btn_hover': '#35314f',
        'play_text': '#191724'
    },
    'matrix': {
        'name': 'Emerald Matrix',
        'bg': '#0a120e', 'surface': '#121e17', 'border': '#1e3327',
        'accent': '#2ecc71', 'accent_sec': '#58d68d', 'accent_alt': '#e74c3c',
        'text': '#e8f8f0', 'text_muted': '#4a6b57',
        'btn_bg': '#17291f', 'btn_border': '#244031', 'btn_hover': '#20392c',
        'play_text': '#050a07'
    },
    'liquid_glass': {
        'name': 'Liquid Glass (Adaptive)',
        'bg': 'rgba(18, 22, 34, 0.72)', 'surface': 'rgba(26, 32, 50, 0.76)',
        'border': 'rgba(255, 255, 255, 0.22)',
        'accent': '#8ab4ff', 'accent_sec': '#c4b5fd', 'accent_alt': '#fb7185',
        'text': '#f4f7ff', 'text_muted': '#b8c6e8',
        'btn_bg': 'rgba(255, 255, 255, 0.10)', 'btn_border': 'rgba(255, 255, 255, 0.18)',
        'btn_hover': 'rgba(255, 255, 255, 0.20)',
        'play_text': '#0a0d16',
        'is_glass': True,
    },
    'fluent_light': {
        'name': 'Fluent Light',
        'bg': '#f3f5f9', 'surface': '#ffffff', 'border': '#d2d8e4',
        'accent': '#2563eb', 'accent_sec': '#7c3aed', 'accent_alt': '#dc2626',
        'text': '#182033', 'text_muted': '#5b657d',
        'btn_bg': '#e6eaf2', 'btn_border': '#cdd4e2', 'btn_hover': '#d8dfec',
        'play_text': '#ffffff',
        'is_light': True,
    },
    'catppuccin_latte': {
        'name': 'Catppuccin Latte',
        'bg': '#eff1f5', 'surface': '#e6e9ef', 'border': '#ccd0da',
        'accent': '#1e66f5', 'accent_sec': '#8839ef', 'accent_alt': '#d20f39',
        'text': '#4c4f69', 'text_muted': '#6c6f85',
        'btn_bg': '#dce0e8', 'btn_border': '#bcc0cc', 'btn_hover': '#ccd0da',
        'play_text': '#eff1f5',
        'is_light': True,
    },
}


def resolve_effective_theme_key(cfg: dict, win_theme: dict | None = None) -> str:
    """Resolve theme key respecting optional Windows light/dark auto-switching."""
    if not isinstance(cfg, dict):
        return 'tokyo_night'
    if cfg.get('auto_windows_theme', False):
        if win_theme is None:
            from win_backdrop import read_windows_theme
            win_theme = read_windows_theme()
        is_light = bool(win_theme.get('app_light') or win_theme.get('system_light'))
        if is_light:
            cand = str(cfg.get('auto_theme_light', 'fluent_light') or 'fluent_light')
            return cand if (cand in THEMES or cand == 'custom') else 'fluent_light'
        cand = str(cfg.get('auto_theme_dark', 'tokyo_night') or 'tokyo_night')
        return cand if (cand in THEMES or cand == 'custom') else 'tokyo_night'
    return str(cfg.get('theme', 'tokyo_night') or 'tokyo_night')


def adapt_glass_palette(theme: dict, ambient_rgb=None) -> dict:
    """Return a non-mutating Liquid Glass palette subtly tinted by album art RGB."""
    out = dict(theme)
    if not out.get('is_glass'):
        return out
    if isinstance(ambient_rgb, (tuple, list)) and len(ambient_rgb) == 3:
        r, g, b = (max(0, min(255, int(v))) for v in ambient_rgb)
        tr = min(255, int(round(r * 0.18 + 14)))
        tg = min(255, int(round(g * 0.18 + 18)))
        tb = min(255, int(round(b * 0.18 + 28)))
        # Ensure luminous, high-contrast accent on dark glass
        mx = max(r, g, b, 1)
        scale = 235.0 / mx if mx < 185 else 1.0
        ar = max(110, min(255, int(round(r * scale * 0.78 + 56))))
        ag = max(110, min(255, int(round(g * scale * 0.78 + 56))))
        ab = max(110, min(255, int(round(b * scale * 0.78 + 56))))
        out['accent'] = f'#{ar:02x}{ag:02x}{ab:02x}'
        out['bg'] = f'rgba({tr}, {tg}, {tb}, 0.74)'
        out['surface'] = f'rgba({min(255, tr + 10)}, {min(255, tg + 12)}, {min(255, tb + 16)}, 0.78)'
        out['_glass_top'] = f'rgba({min(255, tr + 24)}, {min(255, tg + 28)}, {min(255, tb + 36)}, 0.80)'
        out['_glass_mid'] = f'rgba({tr}, {tg}, {tb}, 0.68)'
        out['_glass_bot'] = f'rgba({max(0, tr - 4)}, {max(0, tg - 4)}, {max(0, tb - 4)}, 0.76)'
        out['border'] = 'rgba(255, 255, 255, 0.28)'
    else:
        out['_glass_top'] = 'rgba(38, 46, 68, 0.78)'
        out['_glass_mid'] = 'rgba(18, 22, 34, 0.68)'
        out['_glass_bot'] = 'rgba(14, 18, 28, 0.76)'
    return out

BG_COLOR      = THEMES['tokyo_night']['bg']

SURFACE_COLOR = THEMES['tokyo_night']['surface']

BORDER_COLOR  = THEMES['tokyo_night']['border']

ACCENT_BLUE   = THEMES['tokyo_night']['accent']

ACCENT_PURPLE = THEMES['tokyo_night']['accent_sec']

ACCENT_GOLD   = '#e0af68'

ACCENT_RED    = THEMES['tokyo_night']['accent_alt']

TEXT_MAIN     = THEMES['tokyo_night']['text']

TEXT_MUTED    = THEMES['tokyo_night']['text_muted']

def build_app_stylesheet(t, ambient_rgb=None, border_radius=10, border_width=1.0):
    if t.get('is_glass'):
        t = adapt_glass_palette(t, ambient_rgb)
    border_col = t.get('border', '#26283b')
    if ambient_rgb and not t.get('is_glass'):
        r, g, b = ambient_rgb
        border_col = f"rgba({r}, {g}, {b}, 0.55)"

    border_col = t.get("_frame_color_override", border_col)
    if t.get('is_glass') and t.get('_frame_color_override') is None:
        border_col = t.get('border', 'rgba(255, 255, 255, 0.28)')
    bw_val = float(border_width) if border_width is not None else 1.0
    bw_str = f"{int(bw_val) if bw_val == int(bw_val) else bw_val}px"
    border_prop = f"border: {bw_str} solid {border_col};" if bw_val > 0 else "border: none;"
    if t.get('is_glass'):
        bg_prop = (
            f"background: qlineargradient(x1:0, y1:0, x2:0, y2:1, "
            f"stop:0 {t['_glass_top']}, stop:0.35 {t['_glass_mid']}, stop:1 {t['_glass_bot']});"
        )
    else:
        bg_prop = f"background-color: {t['bg']};"

    return f"""
QWidget#RootCard {{
    {bg_prop}
    {border_prop}
    border-radius: {border_radius}px;
}}

QLabel {{
    color: {t['text']};
    font-family: 'Segoe UI', -apple-system, sans-serif;
    border: none;
    background: transparent;
}}

QPushButton.TitleBtn {{
    background: transparent;
    color: {t['text_muted']};
    border: none;
    border-radius: 4px;
    font-size: 11px;
    padding: 2px 3px;
}}
QPushButton.TitleBtn:hover {{
    background: {t['btn_bg']};
    color: {t['text']};
}}

QPushButton.OpacBtn {{
    background: transparent;
    color: {t['text_muted']};
    border: none;
    border-radius: 3px;
    font-size: 11px;
    font-weight: bold;
    padding: 0px;
}}
QPushButton.OpacBtn:hover {{
    background: {t['btn_bg']};
    color: {t['text']};
}}

QPushButton.CtrlBtn {{
    background: {t['surface']};
    color: {t['text']};
    border: 1px solid {t['border']};
    border-radius: 5px;
    font-size: 12px;
    padding: 2px 5px;
}}
QPushButton.CtrlBtn:hover {{
    background: {t['btn_hover']};
    border-color: {t['accent']};
    color: white;
}}
QPushButton.CtrlBtn:pressed {{
    background: {t['bg']};
}}

QPushButton#PlayPauseBtn {{
    background: {t['accent']};
    color: {t.get('play_text', '#0c0d14')};
    border: none;
    border-radius: 5px;
    font-size: 13px;
    font-weight: bold;
}}
QPushButton#PlayPauseBtn:hover {{
    background: {t['accent_sec']};
}}

QPushButton.CubeCtrlBtn {{
    background: {t['btn_bg']};
    border: 1px solid {t['btn_border']};
    border-radius: 4px;
    padding: 0px;
}}
QPushButton.CubeCtrlBtn:hover {{
    background: {t['btn_hover']};
    border-color: {t['accent']};
}}
QPushButton.CubeCtrlBtn:pressed {{
    background: {t['bg']};
}}

QPushButton#CubePlayPauseBtn {{
    background: {t['accent']};
    border: none;
    border-radius: 4px;
    padding: 0px;
}}
QPushButton#CubePlayPauseBtn:hover {{
    background: {t['accent_sec']};
}}
QPushButton#CubePlayPauseBtn:pressed {{
    background: {t['accent_alt']};
}}

QPushButton.CornerBtn {{
    background: transparent;
    color: {t['text_muted']};
    border: none;
    font-size: 8px;
    font-weight: bold;
    padding: 0px;
}}
QPushButton.CornerBtn:hover {{
    color: {t['accent']};
    background: {t['btn_bg']};
    border-radius: 2px;
}}

QLabel.MutedLbl {{
    color: {t['text_muted']};
}}

QPushButton.StripBtn {{
    background: {t['btn_bg']};
    color: {t['text']};
    border: 1px solid {t['btn_border']};
    border-radius: 4px;
    padding: 0px;
}}
QPushButton.StripBtn:hover {{
    background: {t['btn_hover']};
    border-color: {t['accent']};
    color: white;
}}
QPushButton.StripBtn:pressed {{
    background: {t['bg']};
}}

QPushButton#StripPlayBtn {{
    background: {t['accent']};
    border: none;
    border-radius: 4px;
    padding: 0px;
}}
QPushButton#StripPlayBtn:hover {{
    background: {t['accent_sec']};
}}
QPushButton#StripPlayBtn:pressed {{
    background: {t['accent_alt']};
}}

QSlider#StripSeekSlider::groove:horizontal {{
    height: 3px;
    background: {t['btn_border']};
    border-radius: 1.5px;
}}
QSlider#StripSeekSlider::sub-page:horizontal {{
    background: {t['accent']};
    height: 3px;
    border-radius: 1.5px;
}}
QSlider#StripSeekSlider::handle:horizontal {{
    background: #ffffff;
    width: 6px;
    height: 6px;
    margin: -1.5px 0;
    border-radius: 3px;
}}

QSlider::groove:horizontal {{
    height: 3px;
    background: {t['btn_border']};
    border-radius: 1px;
}}
QSlider::sub-page:horizontal {{
    background: {t['accent_sec']};
    border-radius: 1px;
}}
QSlider#VolSlider::sub-page:horizontal {{
    background: {t['accent']};
}}
QSlider::handle:horizontal {{
    background: {t['text']};
    width: 10px;
    height: 10px;
    margin: -4px 0;
    border-radius: 5px;
}}
QSlider::handle:horizontal:hover {{
    background: white;
}}

QSlider#CubeSeekSlider::groove:horizontal {{
    height: 2px;
    background: {t['btn_border']};
    border-radius: 1px;
}}
QSlider#CubeSeekSlider::sub-page:horizontal {{
    background: {t['accent_sec']};
    border-radius: 1px;
}}
QSlider#CubeSeekSlider::handle:horizontal {{
    background: {t['text']};
    width: 5px;
    height: 5px;
    margin: -1.5px 0;
    border-radius: 2px;
}}
QPushButton:focus, QToolButton:focus {{
    border-color: {t['accent']};
    background-color: {t['btn_bg']};
}}
QSlider {{
    border: none;
    background: transparent;
}}
QSlider::handle:horizontal:focus {{
    border: 1px solid {t['accent']};
}}
QToolTip {{
    background-color: {t['surface']};
    color: {t['text']};
    border: 1px solid {t['border']};
    padding: 1px 4px;
    font-size: 11px;
}}

"""

APP_STYLESHEET = build_app_stylesheet(THEMES['tokyo_night'])

def build_tooltip_stylesheet(t):
    return (
        f"QToolTip {{ background-color: {t.get('surface', '#171826')}; "
        f"color: {t.get('text', '#c0caf5')}; "
        f"border: 1px solid {t.get('border', '#26283b')}; "
        f"padding: 2px 6px; font-size: 11px; }}"
    )

def get_menu_stylesheet(t):
    surf = t.get('surface', '#171826')
    if isinstance(surf, str) and surf.strip().lower().startswith('rgba'):
        surf = '#161b2c'
    btn_bg = t.get('btn_bg', '#24263c')
    if isinstance(btn_bg, str) and btn_bg.strip().lower().startswith('rgba'):
        btn_bg = '#27304d'
    sel_text = t.get('text', '#182033') if t.get('is_light') else 'white'
    return f"""
    QMenu {{
        background-color: {surf};
        color: {t.get('text', '#c0caf5')};
        border: 1px solid {t.get('border', '#26283b')};
        border-radius: 6px;
        padding: 4px;
    }}
    QMenu::item {{
        padding: 6px 20px 6px 24px;
        border-radius: 4px;
    }}
    QMenu::item:selected {{
        background-color: {btn_bg};
        color: {sel_text};
    }}
    QMenu::separator {{
        height: 1px;
        background: {t.get('border', '#26283b')};
        margin: 4px 6px;
    }}
    """


def install_fast_tooltips(app, wake_ms: int = 180, sleep_ms: int = 450):
    """Apply Fusion style with snappier tooltip wakeup/sleep delays (Qt imported lazily)."""
    from qt_compat.QtWidgets import QProxyStyle, QStyle

    class _FastTooltipStyle(QProxyStyle):
        def styleHint(self, hint, option=None, widget=None, returnData=None):
            if hint == QStyle.StyleHint.SH_ToolTip_WakeUpDelay:
                return int(self._wake_ms)
            if hint == QStyle.StyleHint.SH_ToolTip_FallAsleepDelay:
                return int(self._sleep_ms)
            return super().styleHint(hint, option, widget, returnData)

    style = _FastTooltipStyle('Fusion')
    style._wake_ms = max(0, min(1500, int(wake_ms)))
    style._sleep_ms = max(0, min(2000, int(sleep_ms)))
    app.setStyle(style)
    try:
        app._nathud_fast_tooltip_style = style
    except Exception:
        pass
    return style


def set_tooltip_delay(app, wake_ms: int) -> None:
    """Update tooltip wakeup delay live without restarting the app."""
    if app is None:
        return
    try:
        style = getattr(app, '_nathud_fast_tooltip_style', None)
        if style is not None:
            style._wake_ms = max(0, min(1500, int(wake_ms)))
    except Exception:
        pass
