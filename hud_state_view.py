"""Snapshot-to-view rendering for the four HUD layouts.
The controller owns selection, persistence, jobs and transport lifetimes.
No reverse imports from nathud.pyw; background callbacks are injected.
"""
import hashlib
import html
import os
import re
import time
from qt_compat.QtWidgets import QApplication, QWidget
from hud_widgets import VolumeHudBadge
from hud_theme import THEMES
from hud_render import create_default_cover_pixmap
from hud_geometry import status_ms
from recovery_state import slider_update, write_if_changed
from local_transport import finite
from ui_locale import localize_property
from mpv_support import sanitize_mpv_title
from music_support import NavidromeClient, artwork_identity, lyrics_key, trusted_song_id
from feishin_navigation import matches_app
from artwork_support import browser_artwork_key, fetch_youtube_thumbnail, generic_browser_artwork, matches_local_track, fetch_local_smtc_art, fetch_feishin_remote_art
from feishin_navigation import choose_source
from smtc_controller import HAS_WINSDK
from audio_routing import is_browser
from network_media.models import Capability, ConnectionState, PlaybackState
import browser_bridge

def get_cover_art_api(cfg, song_id):
    return NavidromeClient(cfg).cover(song_id)

def get_cover_art_by_metadata(cfg,title,artist,album,duration):
    if not album or not finite(duration) or duration<=0:return None
    client=NavidromeClient(cfg)
    song_id=client.unique_song(title,artist,album,duration)
    return client.cover(song_id) if song_id else None

def fmt_time(seconds):
    if not finite(seconds) or seconds < 0:
        return '0:00'
    s = int(seconds)
    h = s // 3600
    m = (s % 3600) // 60
    sec = s % 60
    if h > 0:
        return f"{h}:{m:02d}:{sec:02d}"
    return f"{m}:{sec:02d}"

def format_artists(raw_artist: str) -> str:
    """Format multiple artists cleanly with commas instead of semicolons/slashes."""
    if not raw_artist:
        return ""
    parts = re.split(r'\s*[;/\\\\]\s*', raw_artist)
    seen = set()
    cleaned = []
    for p in parts:
        p_clean = p.strip()
        if p_clean and p_clean.lower() not in seen:
            seen.add(p_clean.lower())
            cleaned.append(p_clean)
    return ", ".join(cleaned)


class HudStateView:
    def _apply_capability_visibility(self, star_ok, repeat_ok, speed_ok,
                                     vol_ok=True, mute_ok=True, lyrics_ok=True, ab_ok=True, dislike_ok=None):
        eff_dislike = bool(star_ok) if dislike_ok is None else bool(dislike_ok)
        new_vis = (bool(star_ok), bool(repeat_ok), bool(speed_ok),
                   bool(vol_ok), bool(mute_ok), bool(lyrics_ok), bool(ab_ok), eff_dislike)
        if getattr(self, '_cap_vis', (True, True, True, True, True, True, True, True)) == new_vis:
            return
        self._cap_vis = new_vis
        w, h = self.width(), self.height()
        idx = self.stack.currentIndex() if hasattr(self, 'stack') else 0
        if idx == 2 and hasattr(self, '_update_card_responsive_layout'):
            self._update_card_responsive_layout(w, h)
        elif idx == 3 and hasattr(self, '_update_strip_responsive_layout'):
            self._update_strip_responsive_layout(w, h)
        elif idx == 0 and hasattr(self, '_update_responsive_layout'):
            self._update_responsive_layout(w, h)

    def _ab_loop_action(self, clear=False):
        ab = getattr(self, '_ab_loop', None)
        if ab is None:
            return
        dur = getattr(self, '_timeline_duration', 0.0)
        ab_ok = bool(getattr(self, '_ab_capable', False))
        if clear:
            if ab.clear():
                self._show_toast('Повтор A–B: Выкл')
            self._render_ab_loop(dur, ab_ok)
            return
        if not ab_ok:
            self._show_toast('Повтор A–B недоступен для этого источника')
            return
        status, a, b = ab.step(getattr(self, '_timeline_pos', 0.0), dur, getattr(self, '_ab_track_key', None))
        if status == 'a_set':
            self._show_toast(f"{self.ui('A–B: точка A')} — {fmt_time(a)}")
        elif status == 'too_short':
            self._show_toast('A–B: интервал слишком короткий')
        elif status == 'active':
            self._show_toast(f"A–B: {fmt_time(a)} – {fmt_time(b)}")
        elif status == 'cleared':
            self._show_toast('Повтор A–B: Выкл')
        else:
            self._show_toast('Повтор A–B недоступен для этого источника')
        self._render_ab_loop(dur, True)

    def _render_ab_loop(self, dur, ab_ok):
        ab = getattr(self, '_ab_loop', None)
        theme = self.current_theme
        state = ab.state if (ab is not None and ab_ok) else 'off'
        label = {'off': 'A·B', 'a_set': 'A…', 'active': 'A-B'}.get(state, 'A·B')
        accent = theme.get('accent_sec', '#bb9af7') if state == 'active' else theme.get('accent', '#7aa2f7') if state == 'a_set' else theme.get('text_muted', '#565f89')
        bg = theme.get('btn_bg', '#24263c') if state != 'off' else theme.get('surface', '#171826')
        border = accent if state != 'off' else theme.get('border', '#26283b')
        css = f"QPushButton {{ background: {bg}; color: {accent}; border: 1px solid {border}; border-radius: 4px; font-size: 7pt; font-weight: bold; }}"
        strip_btn = getattr(self, '_strip_extras', {}).get('ab')
        for b in (getattr(self, 'ab_btn', None), getattr(self, 'card_ab_btn', None), strip_btn):
            if b is None:
                continue
            write_if_changed(b, 'isEnabled', 'setEnabled', bool(ab_ok))
            write_if_changed(b, 'text', 'setText', label)
            write_if_changed(b, 'styleSheet', 'setStyleSheet', css)
            if state == 'off':
                self._set_ui_tooltip(b, 'Повтор A–B: Выкл')
            elif state == 'a_set' and ab is not None and ab.point_a is not None:
                tip = f"{self.ui('Повтор A–B')}: {fmt_time(ab.point_a)} – …"
                write_if_changed(b, 'toolTip', 'setToolTip', tip)
            elif state == 'active' and ab is not None and ab.point_a is not None and ab.point_b is not None:
                tip = f"{self.ui('Повтор A–B')}: {fmt_time(ab.point_a)} – {fmt_time(ab.point_b)}"
                write_if_changed(b, 'toolTip', 'setToolTip', tip)
        markers = ab.markers_for(dur) if (ab is not None and ab_ok) else (None, None)
        marker_col = theme.get('accent_sec', '#bb9af7') if state == 'active' else theme.get('accent', '#7aa2f7')
        for sname in ('seek_slider', 'card_seek_slider', 'strip_seek_slider', 'cube_seek_slider'):
            s = getattr(self, sname, None)
            if s is not None and hasattr(s, 'set_ab_markers'):
                s.set_ab_markers(markers[0], markers[1], marker_col)

    def _render_repeat_rate(self, repeat_ok, mode, speed_ok, rate):
        theme=self.current_theme
        mode=mode if repeat_ok and mode in ('off','track','playlist') else 'off'
        self._repeat_mode=mode
        color=theme.get('accent_sec','#bb9af7') if mode=='track' else theme.get('accent','#7aa2f7') if mode=='playlist' else theme.get('text_muted','#565f89')
        bg=theme.get('btn_bg','#24263c') if mode!='off' else theme.get('surface','#171826')
        border=color if mode!='off' else theme.get('border','#26283b')
        css=f"QPushButton {{ background: {bg}; color: {color}; border: 1px solid {border}; border-radius: 5px; }}"
        tip={'off':'Повтор: Выкл','track':'Повтор: Текущий трек','playlist':'Повтор: Вся очередь'}[mode]
        for b in (self.repeat_btn,self.card_repeat_btn):
            write_if_changed(b,'isEnabled','setEnabled',repeat_ok)
            write_if_changed(b,'text','setText','🔂' if mode=='track' else '🔁')
            write_if_changed(b,'styleSheet','setStyleSheet',css)
            self._set_ui_tooltip(b,tip)
        label=f"{float(rate):.2f}".rstrip('0').rstrip('.')+'x' if finite(rate) and rate>0 else '—'
        for b in (self.speed_btn,self.card_speed_btn):
            write_if_changed(b,'isEnabled','setEnabled',speed_ok)
            write_if_changed(b,'text','setText',label)

    def _apply_volume_widgets(self, vol_pct):
        if not finite(vol_pct):
            return
        v = max(0, min(100, int(round(vol_pct))))
        for sname in ('vol_slider', 'card_vol_slider', 'strip_vol_slider'):
            sl = getattr(self, sname, None)
            if sl is not None and sl.isEnabled():
                slider_update(sl, 100, v)
        for lname in ('vol_lbl', 'card_vol_lbl'):
            lbl = getattr(self, lname, None)
            if lbl is not None:
                write_if_changed(lbl, 'text', 'setText', f"{v}%")
        if hasattr(self, 'custom_page') and hasattr(self, 'stack') and self.stack.currentIndex() == 4:
            widgets = getattr(self.custom_page, 'blocks_widgets', None)
            if isinstance(widgets, dict):
                for w in widgets.values():
                    if getattr(w, 'objectName', lambda: '')() == 'vol_slider' or w is getattr(self.custom_page, 'vol_slider', None):
                        if w.isEnabled():
                            slider_update(w, 100, v)

    def _current_volume_badge_label(self):
        name = getattr(self, '_active_app_name', '')
        return str(name)[:18] if name else ''

    def _show_volume_badge(self, vol_pct, subtitle=''):
        if not finite(vol_pct):
            return
        v = max(0, min(100, int(round(vol_pct))))
        sub = str(subtitle or '')
        self._last_volume_badge = (v, sub)
        if isinstance(self, QWidget) and QApplication.instance() is not None:
            badge = getattr(self, '_vol_badge', None)
            if badge is None:
                badge = VolumeHudBadge(None)
                self._vol_badge = badge
            try:
                dur = max(400, min(5000, int(self.cfg.get('vol_badge_ms', 1500) or 1500)))
            except (ValueError, TypeError, OverflowError):
                dur = 1500
            badge.show_volume(self, v, subtitle=sub, theme=getattr(self, 'current_theme', None), duration_ms=dur)

    def _confirmed_volume_override(self, scope, actual, observed_at, now):
        last = getattr(self, '_last_confirmed_vol', None)
        if (scope is not None and last is not None and last[0] == scope
                and now - last[2] <= 2.5 and (observed_at is None or observed_at < last[2])):
            return last[1], last[2]
        return actual, observed_at

    def _has_pending_browser_volume(self):
        return bool(getattr(self, '_browser_volume_ids', None))

    def _preview_volume_delta(self, delta, current_override=None):
        scope = self._seek_drag_scope()
        if scope is None or not finite(delta):
            return
        now = time.monotonic()
        base = None
        hold = getattr(self, '_vol_hold', None)
        if hold is not None and hold.scope == scope and now < hold.deadline and finite(hold.goal):
            base = hold.goal
        elif current_override is not None and finite(current_override):
            last = getattr(self, '_last_confirmed_vol', None)
            snap_ts = getattr(getattr(getattr(self, 'remote_mgr', None), 'last_snapshot', None), 'timestamp', None)
            if (last is not None and last[0] == scope and now - last[2] <= 2.0
                    and (snap_ts is None or last[2] > snap_ts)):
                base = last[1]
            else:
                base = current_override
        elif isinstance(scope, tuple) and scope:
            last = getattr(self, '_last_confirmed_vol', None)
            if scope[0] == 'mpv':
                upd = self._mpv_poller.updated_at
                if last is not None and last[0] == scope and now - last[2] <= 1.5 and (upd is None or last[2] > upd):
                    base = last[1]
                else:
                    base = self._mpv_poller.current().get('volume')
            elif scope[0] == 'mixer':
                snap = getattr(self, '_mixer_snapshot', (None, None, None, None))
                if snap[0] == scope and snap[3] is not None and now - snap[3] <= 2.0:
                    base = snap[1]
                elif last is not None and last[0] == scope and now - last[2] <= 2.0:
                    base = last[1]
        if not finite(base):
            return
        from recovery_state import PendingValue
        preview_v = max(0, min(100, int(round(base + delta))))
        self._vol_hold = PendingValue.create(scope, preview_v, now)
        self._apply_volume_widgets(preview_v)
        self._show_volume_badge(preview_v, self._current_volume_badge_label())

    def _on_local_result_ready(self):
        if not getattr(self,'_shutdown_started',False) and not getattr(self,'_live_resize',False): self._consume_local_results(self._local_target_key())

    def _has_pending_volume(self):
        transport = getattr(self, '_local_transport', None)
        return bool(transport is not None and hasattr(transport, 'has_pending') and transport.has_pending('volume', 'volume_delta'))

    def _handle_rejected_volume_ui(self, has_more=False):
        if has_more or self._has_pending_volume():
            return False
        self._last_local_volume_route = (None, None)
        self._vol_hold = None
        self._last_confirmed_vol = None
        vb = getattr(self, '_vol_badge', None)
        if vb is not None:
            vb.hide()
        return True

    def _apply_acknowledged_volume_ui(self, target, actual, label='', has_more=False):
        if not finite(actual):
            return True
        val = max(0, min(100, int(round(actual))))
        now = time.monotonic()
        self._last_confirmed_vol = (target, val, now)
        if isinstance(target, tuple) and target and target[0] == 'mixer':
            cur_snap = getattr(self, '_mixer_snapshot', (None, None, None, None))
            prev_muted = cur_snap[2] if cur_snap[0] == target else None
            self._mixer_snapshot = (target, val, prev_muted, now)
        if has_more or self._has_pending_volume():
            return False
        self._vol_hold = None
        self._apply_volume_widgets(val)
        self._show_volume_badge(val, self._current_volume_badge_label() or str(label or ''))
        return True

    def _format_seek_hover_time(self, value, minimum, maximum):
        dur = getattr(self, '_timeline_duration', 0.0)
        if not finite(dur) or dur <= 0 or maximum <= minimum:
            return None
        return fmt_time(max(0.0, min(dur, float(value))))

    def _active_seek_slider(self):
        idx = self.stack.currentIndex() if hasattr(self, 'stack') else 0
        attr = {0: 'seek_slider', 1: 'cube_seek_slider', 2: 'card_seek_slider', 3: 'strip_seek_slider'}.get(idx)
        return getattr(self, attr, None) if attr else None

    def _has_pending_seek(self):
        transport = getattr(self, '_local_transport', None)
        return bool(transport is not None and hasattr(transport, 'has_pending') and transport.has_pending('seek', 'seek_delta'))

    def _confirmed_seek_override(self, scope, actual, observed_at, now):
        last = getattr(self, '_last_confirmed_seek', None)
        if (scope is not None and last is not None and last[0] == scope
                and now - last[2] <= 2.5 and (observed_at is None or observed_at < last[2])):
            return last[1], last[2]
        return actual, observed_at

    def _apply_seek_widgets(self, sec, dur=None):
        if not finite(sec):
            return
        d = dur if (finite(dur) and dur > 0) else getattr(self, '_timeline_duration', 0.0)
        d = max(0.0, float(d)) if finite(d) else 0.0
        pos = max(0.0, min(d if d > 0 else 864000.0, float(sec)))
        self._timeline_pos = pos
        if not getattr(self, '_seeking', False) and d > 0:
            d_int, p_int = int(d), int(pos)
            for sname in ('seek_slider', 'cube_seek_slider', 'card_seek_slider', 'strip_seek_slider'):
                sl = getattr(self, sname, None)
                if sl is not None:
                    slider_update(sl, d_int, p_int)
        t_cur = fmt_time(pos)
        t_dur = fmt_time(d) if d > 0 else '--:--'
        for lname in ('cur_time_lbl', 'card_cur_time_lbl'):
            lbl = getattr(self, lname, None)
            if lbl is not None:
                write_if_changed(lbl, 'text', 'setText', t_cur)
        if not getattr(self, '_temp_status', None) and hasattr(self, 'cube_time_lbl'):
            write_if_changed(self.cube_time_lbl, 'text', 'setText', f"{t_cur} / {t_dur}")
        if hasattr(self, 'strip_time_lbl') and hasattr(self, '_set_strip_time'):
            self._set_strip_time(f"{t_cur} / {t_dur}")

    def _on_seek_slider_moved(self, val):
        if not getattr(self, '_seeking', False) or not finite(val):
            return
        self._apply_seek_widgets(float(val))

    def _preview_seek_delta(self, delta, current_override=None, dur_override=None):
        scope = self._seek_drag_scope()
        if scope is None or not finite(delta):
            return
        dur = dur_override if (finite(dur_override) and dur_override > 0) else getattr(self, '_timeline_duration', 0.0)
        if not finite(dur) or dur <= 0:
            return
        now = time.monotonic()
        base = None
        hold = getattr(self, '_seek_hold', None)
        if hold is not None and hold.scope == scope and now < hold.deadline and finite(hold.goal):
            base = hold.goal
        else:
            last = getattr(self, '_last_confirmed_seek', None)
            obs_at = None
            if isinstance(scope, tuple) and scope:
                if scope[0] == 'mpv':
                    obs_at = getattr(getattr(self, '_mpv_poller', None), 'updated_at', None)
                elif scope[0] == 'remote':
                    obs_at = getattr(getattr(getattr(self, 'remote_mgr', None), 'last_snapshot', None), 'timestamp', None)
            if last is not None and last[0] == scope and now - last[2] <= 2.5 and (obs_at is None or last[2] > obs_at):
                base = last[1]
            elif current_override is not None and finite(current_override):
                base = current_override
            else:
                base = getattr(self, '_timeline_pos', None)
        if not finite(base):
            return
        from recovery_state import PendingValue
        preview = max(0.0, min(float(dur), float(base) + float(delta)))
        self._seek_hold = PendingValue.create(scope, preview, now)
        self._apply_seek_widgets(preview, dur)

    def _handle_seek_feedback(self, kind, sec, has_more=False):
        if finite(sec):
            self._last_confirmed_seek = (self._seek_drag_scope(), float(sec), time.monotonic())
        if has_more or self._has_pending_seek():
            return False
        self._seek_hold = None
        if finite(sec) and not getattr(self, '_seeking', False):
            self._apply_seek_widgets(float(sec))
        msg = f'Перемотка: {fmt_time(sec)}'
        idx = self.stack.currentIndex() if hasattr(self, 'stack') else 0
        if idx == 1 and hasattr(self, 'cube_meta_lbl') and self.cube_meta_lbl.isVisible():
            self._show_temp_cube_status(msg)
            return True
        sl = self._active_seek_slider()
        if kind == 'seek' and sl is not None and (sl.underMouse() or sl.isSliderDown() or getattr(sl, '_hover_tip_active', False)):
            return False
        if sl is not None and sl.width() > 0 and sl.maximum() > sl.minimum() and hasattr(sl, 'show_value_tooltip'):
            ui_fn = self.ui if hasattr(self, 'ui') else (lambda s: s)
            sl.show_value_tooltip(sec, text=ui_fn(msg), duration_ms=status_ms(getattr(self, 'cfg', {})))
            return True
        self._show_temp_cube_status(msg)
        return True

    def _sync_remote_state(self):
        """Renders remote device snapshot from RAM without any network sockets or MPV calls."""
        watcher = getattr(self, '_feishin_remote_watcher', None)
        if watcher is not None:
            watcher.sync_target(None)
        self._feishin_remote_live = None
        self._feishin_remote_rating_live = None
        snap = self.remote_mgr.last_snapshot
        dev = self.remote_mgr.active_device
        proto = dev.protocol.upper() if dev else 'NET'
        app_name = dev.display_name if dev else 'Remote Device'
        icon_map = {'BROWSER': '🌐', 'CAST': '📺', 'DLNA': '📻', 'MPV': '🎵', 'MPV_IPC': '🎥', 'VLC': '🟠', 'MPC': '🎬', 'FOOBAR': '🎧', 'SMTC': '📻'}
        app_icon = icon_map.get(proto, '📡')
        mailbox = browser_bridge.get_mailbox() if dev and dev.protocol == 'browser' else None
        heartbeat = mailbox.snapshot() if mailbox is not None else None
        if dev and dev.protocol == 'browser':
            site = (heartbeat or {}).get('site')
            site_badges = {
                'ytm': ('🎵', 'YouTube Music'),
                'youtube': ('▶', 'YouTube'),
                'spotify': ('🟢', 'Spotify'),
                'deezer': ('🟣', 'Deezer'),
                'soundcloud': ('🟠', 'SoundCloud'),
                'yandex': ('🟡', 'Яндекс Музыка'),
                'apple': ('🍎', 'Apple Music'),
                'twitch': ('🟣', 'Twitch'),
                'tidal': ('⬛', 'Tidal'),
                'vk': ('🔵', 'VK'),
            }
            app_icon, app_name = site_badges.get(site, ('🌐', 'Browser'))

        ready=bool(snap and snap.connection_state==ConnectionState.READY and not snap.is_stale)
        if ready:
            raw_title = snap.title or self.ui('Медиаплеер')
            raw_artist = snap.artist or app_name
            raw_album = snap.album or ''
            paused = snap.playback_state != PlaybackState.PLAYING
            pos = snap.extrapolated_position() or 0.0
            dur = snap.duration_s or 0.0
            vol_pct = snap.volume_pct
            is_muted = snap.is_muted
        elif snap and snap.connection_state == ConnectionState.CONNECTING:
            raw_title = self.ui('Подключение...')
            raw_artist = app_name
            raw_album = ''
            paused = True
            pos = 0.0
            dur = 0.0
            vol_pct = None
            is_muted = None
        else:
            err = (snap.error_message if snap and snap.error_message else self.ui('Офлайн'))
            raw_title = f'[{proto}] {err}'
            raw_artist = app_name
            raw_album = ''
            paused = True
            pos = 0.0
            dur = 0.0
            vol_pct = None
            is_muted = None

        # RAM-only selection; thumbnail download is performed by SingleFlight off the GUI thread.
        cover_key=browser_artwork_key(snap,dev,heartbeat)
        generic=generic_browser_artwork(snap,dev,heartbeat)
        candidates=[(cover_key,None,fetch_youtube_thumbnail,(cover_key[-1],))] if cover_key else []
        if generic:
            candidates.append((generic[0],generic[1],None,()))
        self._sync_cover_art(candidates)

        # Untrusted remote values sanitization & clamping
        try:
            pos = float(pos)
            if not (0.0 <= pos <= 864000.0):
                pos = 0.0
        except Exception:
            pos = 0.0

        try:
            dur = float(dur)
            if not (0.0 <= dur <= 864000.0):
                dur = 0.0
        except Exception:
            dur = 0.0

        if vol_pct is not None:
            try:
                vol_pct = max(0, min(100, int(round(float(vol_pct)))))
            except Exception:
                vol_pct = None

        # A cached/extrapolated position is display-only, not a fresh observation.
        if snap and snap.connection_state==ConnectionState.READY and not snap.is_stale:
            if getattr(self,'_seeking',False):
                _asl = self._active_seek_slider()
                if _asl is not None and _asl.maximum() > 0:
                    pos = float(_asl.value())
            else:
                _s_pos, _s_obs = self._confirmed_seek_override(self._seek_drag_scope(), snap.position_s, snap.timestamp, time.monotonic())
                if getattr(self,'_seek_hold',None) is not None:
                    preview=self._preview_value('seek',_s_pos,_s_obs)
                    if finite(preview):pos=preview
                else:
                    pos=_s_pos
            if vol_pct is not None:
                vol_pct, vol_obs = self._confirmed_volume_override(self._seek_drag_scope(), vol_pct, snap.timestamp, time.monotonic())
                vol_pct = self._preview_value('volume', vol_pct, None if self._has_pending_browser_volume() else vol_obs)
        else:
            self._seek_hold=self._vol_hold=None

        # Update play / pause icons across all 4 modes
        target_icon = self.icon_play if paused else self.icon_pause
        for button in (self.play_btn,self.card_play_btn,self.cube_play_btn,self.strip_play_btn):
            if button.icon().cacheKey()!=target_icon.cacheKey():button.setIcon(target_icon)
        self._last_rendered_paused=paused

        # Safe HTML Escaping
        c_text = self.current_theme.get('text', '#c0caf5')
        c_blue = self.current_theme.get('accent', '#7aa2f7')
        c_muted = self.current_theme.get('muted', '#565f89')
        esc_title = html.escape(raw_title)
        esc_artist = html.escape(raw_artist)
        esc_album = html.escape(raw_album)

        # Wide labels
        if hasattr(self, 'meta_lbl'):
            write_if_changed(self.meta_lbl, 'text', 'setText', raw_title)
            write_if_changed(self.meta_lbl, 'toolTip', 'setToolTip', f"[{proto}] {raw_title}\n👤 {raw_artist}")
        if hasattr(self, 'sub_meta_lbl'):
            sub_txt = f"{esc_artist} • {esc_album}" if esc_album else esc_artist
            write_if_changed(self.sub_meta_lbl, 'text', 'setText', f"<span style='color:{c_blue}; font-size:8pt;'>{sub_txt}</span>")

        # Cube label
        if hasattr(self, 'cube_meta_lbl'):
            write_if_changed(self.cube_meta_lbl, 'text', 'setText', raw_title)
            write_if_changed(self.cube_meta_lbl, 'toolTip', 'setToolTip', f"[{proto}] {raw_title}")

        # Card labels
        if hasattr(self, 'card_title_lbl'): write_if_changed(self.card_title_lbl, 'text', 'setText', raw_title)
        if hasattr(self, 'card_artist_lbl'): write_if_changed(self.card_artist_lbl, 'text', 'setText', raw_artist)

        # Strip labels
        if hasattr(self, 'strip_icon_lbl'):
            self._sync_strip_artwork(app_icon)
            write_if_changed(self.strip_icon_lbl, 'toolTip', 'setToolTip', f"Источник: {proto} ({app_name})\nПКМ: меню сессий")
        if hasattr(self, 'strip_cover_lbl'):
            write_if_changed(self.strip_cover_lbl, 'toolTip', 'setToolTip', f"Источник: {proto} ({app_name})\nПКМ: меню сессий")
        if hasattr(self, 'strip_title_lbl'):
            write_if_changed(self.strip_title_lbl, 'text', 'setText', raw_title)
            write_if_changed(self.strip_title_lbl, 'toolTip', 'setToolTip', f"[{proto}] {raw_title}\n👤 {raw_artist}" if raw_artist else f"[{proto}] {raw_title}")

        # Same capabilities in every layout; keep buttons visible when unsupported.
        has_next = bool(ready and Capability.NEXT in snap.capabilities)
        has_prev = bool(ready and Capability.PREV in snap.capabilities)
        has_seek = bool(ready and Capability.SEEK in snap.capabilities)
        has_vol = bool(ready and Capability.VOLUME_ABSOLUTE in snap.capabilities)
        has_play = bool(ready and (Capability.PLAY_PAUSE in snap.capabilities or
                                  (Capability.PLAY if paused else Capability.PAUSE) in snap.capabilities))
        for prefix in ('', 'card_', 'cube_', 'strip_'):
            for name, enabled in (('next_btn', has_next), ('prev_btn', has_prev), ('play_btn', has_play)):
                button = getattr(self, prefix + name, None)
                if button is not None:
                    button.setEnabled(enabled)
        has_like=bool(ready and Capability.LIKE in snap.capabilities and type(snap.liked) is bool)
        self._star_identity=None
        self._star_checked=False
        self._starred=bool(has_like and snap.liked)
        self._update_star_btn()
        for b in (self.star_btn,self.card_star_btn):
            write_if_changed(b,'isEnabled','setEnabled',has_like)
            self._set_ui_tooltip(b,'Избранное')
        if hasattr(self,'tray_star_act'):self.tray_star_act.setVisible(has_like)
        has_dislike=bool(ready and Capability.DISLIKE in snap.capabilities and type(getattr(snap,'disliked',None)) is bool)
        self._dislike_identity=None
        self._dislike_checked=False
        self._disliked=bool(has_dislike and snap.disliked)
        self._dislike_rating=1 if self._disliked else 0
        self._update_dislike_btn()
        for b in (getattr(self,'dislike_btn',None),getattr(self,'card_dislike_btn',None)):
            if b is not None:
                write_if_changed(b,'isEnabled','setEnabled',has_dislike)
                self._set_ui_tooltip(b,'Дизлайк')
        if hasattr(self,'tray_dislike_act'):self.tray_dislike_act.setVisible(has_dislike)
        has_repeat = bool(ready and Capability.REPEAT in snap.capabilities and snap.repeat_mode is not None)
        has_lyrics = bool(ready and dev and dev.protocol == 'browser' and snap.title)
        if hasattr(self, 'repeat_btn'):
            self.repeat_btn.setEnabled(has_repeat)
        if hasattr(self, 'card_repeat_btn'):
            self.card_repeat_btn.setEnabled(has_repeat)
        if hasattr(self, 'lyrics_btn'):
            self.lyrics_btn.setEnabled(has_lyrics)
        if hasattr(self, 'card_lyrics_btn'):
            self.card_lyrics_btn.setEnabled(has_lyrics)
        if has_lyrics:
            self._last_valid_title = raw_title
            self._last_valid_artist = raw_artist
            self._current_duration = dur
            self._collect_lyrics()
            key=lyrics_key(raw_title,format_artists(raw_artist),dur)
            text=self._lyrics_cache.get(key,(None,None))[1]
            lw = self.__dict__.get('_lyrics_win')
            if lw is not None and lw.isVisible() and not text:self._async_fetch_lrclib(raw_title,format_artists(raw_artist),dur)
            changed=bool(getattr(self,'_lyrics_result_changed',False))
            self._lyrics_result_changed=False
            if key!=self._current_lyrics_identity or text!=self._current_lyrics or changed:
                self._current_lyrics_identity=key;self._current_lyrics=text
                if lw is not None and (text or getattr(self,'_lyrics_loading_key',None)!=key):
                    lw.update_lyrics(raw_title,format_artists(raw_artist),text)
        elif self.__dict__.get('_lyrics_win') is not None and self._lyrics_win.isVisible():
            self._lyrics_win.hide()
        if hasattr(self,'strip_vol_slider'):
            self.strip_vol_slider.setEnabled(has_vol and vol_pct is not None)
            if vol_pct is not None:slider_update(self.strip_vol_slider,100,vol_pct)
        has_mute=bool(ready and Capability.MUTE in snap.capabilities and isinstance(is_muted,bool))
        has_speed = bool(ready and Capability.SPEED in snap.capabilities and finite(snap.playback_rate))
        ab_ok = bool(has_seek and finite(dur) and dur >= 2.0)
        ab_key = ('remote', snap.target_id, snap.generation, snap.session_id, raw_title) if (ready and ab_ok) else None
        self._timeline_pos = float(pos) if finite(pos) else 0.0
        self._timeline_duration = float(dur) if (finite(dur) and dur > 0) else 0.0
        self._ab_capable = ab_ok
        self._ab_track_key = ab_key
        ab_ctrl = getattr(self, '_ab_loop', None)
        if ab_ctrl is not None:
            if ab_ok:
                ab_ctrl.sync_track(ab_key)
                if not self._seeking:
                    jump_a = ab_ctrl.should_jump(pos, not paused, time.monotonic())
                    if jump_a is not None:
                        self._apply_seek(jump_a)
            else:
                ab_ctrl.clear()
        self._render_ab_loop(dur, ab_ok)
        if hasattr(self, 'custom_page') and self.stack.currentIndex() == 4:
            self.custom_page.apply_state({
                'title': raw_title or '—',
                'artist': format_artists(raw_artist),
                'pos': pos,
                'dur': dur,
                'playing': not paused,
                'vol': vol_pct,
                'muted': bool(getattr(snap, 'is_muted', False)),
                'liked': bool(has_like and snap.liked),
                'disliked': bool(has_dislike and snap.disliked),
                'repeat_mode': snap.repeat_mode if has_repeat else 'off',
                'speed': getattr(snap, 'playback_rate', None),
                'ab_state': ab_ctrl.state if (ab_ctrl is not None and ab_ok) else 'off',
                'ab_markers': ab_ctrl.markers_for(dur) if (ab_ctrl is not None and ab_ok) else (None, None),
                'source_label': app_name,
                'source_icon': app_icon,
                'cover_pixmap': getattr(self, '_current_full_pixmap', None) or (self.cover_lbl.pixmap() if hasattr(self, 'cover_lbl') else None),
                'caps': {
                    'play': has_play, 'prev': has_prev, 'next': has_next, 'seek': has_seek,
                    'vol': has_vol and vol_pct is not None, 'mute': has_mute,
                    'like': has_like, 'dislike': has_dislike, 'repeat': has_repeat,
                    'speed': has_speed,
                    'lyrics': has_lyrics,
                    'ab_loop': ab_ok,
                },
            })

        # Seekbars and time labels (time is rendered whenever duration > 0, slider interactivity requires has_seek)
        if not self._seeking:
            p_int = int(pos)
            d_int = int(dur)
            if d_int > 0:
                cur_s = fmt_time(p_int)
                tot_s = fmt_time(d_int)
                if hasattr(self, 'cur_time_lbl'): write_if_changed(self.cur_time_lbl, 'text', 'setText', cur_s)
                if hasattr(self, 'total_time_lbl'): write_if_changed(self.total_time_lbl, 'text', 'setText', tot_s)
                if hasattr(self, 'strip_time_lbl'): self._set_strip_time(f"{cur_s} / {tot_s}")
                if hasattr(self, 'cube_time_lbl'): write_if_changed(self.cube_time_lbl, 'text', 'setText', f"{cur_s} / {tot_s}")
                if hasattr(self, 'card_cur_time_lbl'): write_if_changed(self.card_cur_time_lbl, 'text', 'setText', cur_s)
                if hasattr(self, 'card_total_time_lbl'): write_if_changed(self.card_total_time_lbl, 'text', 'setText', tot_s)

                if hasattr(self, 'seek_slider'):
                    self.seek_slider.setEnabled(has_seek)
                    slider_update(self.seek_slider,d_int,p_int)
                if hasattr(self, 'card_seek_slider'):
                    self.card_seek_slider.setEnabled(has_seek)
                    slider_update(self.card_seek_slider,d_int,p_int)
                if hasattr(self, 'cube_seek_slider'):
                    self.cube_seek_slider.setEnabled(has_seek)
                    slider_update(self.cube_seek_slider,d_int,p_int)
                if hasattr(self, 'strip_seek_slider'):
                    self.strip_seek_slider.setEnabled(has_seek)
                    slider_update(self.strip_seek_slider,d_int,p_int)
            else:
                # Live / unknown duration: clear stale position in every layout.
                for name in ('seek_slider','card_seek_slider','cube_seek_slider','strip_seek_slider'):
                    slider=getattr(self,name,None)
                    if slider is not None:slider_update(slider,100,0)
                write_if_changed(self.cube_time_lbl, 'text', 'setText', '--:-- / --:--')
                if hasattr(self, 'seek_slider'): self.seek_slider.setEnabled(False)
                if hasattr(self, 'card_seek_slider'): self.card_seek_slider.setEnabled(False)
                if hasattr(self, 'cube_seek_slider'): self.cube_seek_slider.setEnabled(False)
                if hasattr(self, 'strip_seek_slider'): self.strip_seek_slider.setEnabled(False)
                if hasattr(self, 'cur_time_lbl'): write_if_changed(self.cur_time_lbl, 'text', 'setText', "--:--")
                if hasattr(self, 'total_time_lbl'): write_if_changed(self.total_time_lbl, 'text', 'setText', "--:--")
                if hasattr(self, 'strip_time_lbl'): self._set_strip_time("--:-- / --:--")
                if hasattr(self, 'card_cur_time_lbl'): write_if_changed(self.card_cur_time_lbl, 'text', 'setText', "--:--")
                if hasattr(self, 'card_total_time_lbl'): write_if_changed(self.card_total_time_lbl, 'text', 'setText', "--:--")

        # Volume
        vol_tip = ('Громкость конкретного медиаплеера вкладки' if snap and '|html:' in (snap.session_id or '') else 'Громкость конкретного видео (YouTube)') if (dev and dev.protocol == 'browser') else 'Громкость удалённого плеера'
        for wname in ('vol_lbl', 'card_vol_lbl', 'vol_slider', 'card_vol_slider', 'strip_vol_slider'):
            w = getattr(self, wname, None)
            if w is not None: self._set_ui_tooltip(w,vol_tip)
        if vol_pct is not None and has_vol:
            if hasattr(self, 'vol_slider'):
                self.vol_slider.setEnabled(True)
                slider_update(self.vol_slider,100,vol_pct)
            if hasattr(self, 'vol_lbl'): write_if_changed(self.vol_lbl, 'text', 'setText', f"{vol_pct}%")
            if hasattr(self, 'card_vol_slider'):
                self.card_vol_slider.setEnabled(True)
                slider_update(self.card_vol_slider,100,vol_pct)
            if hasattr(self, 'card_vol_lbl'): write_if_changed(self.card_vol_lbl, 'text', 'setText', f"{vol_pct}%")
        else:
            if hasattr(self, 'vol_slider'): self.vol_slider.setEnabled(False)
            if hasattr(self, 'card_vol_slider'): self.card_vol_slider.setEnabled(False)
            write_if_changed(self.vol_lbl, 'text', 'setText', '--%'); write_if_changed(self.card_vol_lbl, 'text', 'setText', '--%')
        for button in (self.mute_btn,self.card_mute_btn):
            button.setEnabled(has_mute);write_if_changed(button, 'text', 'setText', '🔇' if is_muted else '🔈' if has_mute else '—')
        self._render_repeat_rate(has_repeat, snap.repeat_mode if snap else None,
                                 has_speed, snap.playback_rate if snap else None)
        star_s=self._strip_extras.get('star')
        if star_s is not None:
            write_if_changed(star_s,'isEnabled','setEnabled',has_like)
            write_if_changed(star_s,'text','setText',self.star_btn.text())
            write_if_changed(star_s,'styleSheet','setStyleSheet',self.star_btn.styleSheet())
        dislike_s=self._strip_extras.get('dislike')
        if dislike_s is not None and hasattr(self,'dislike_btn'):
            write_if_changed(dislike_s,'isEnabled','setEnabled',has_dislike)
            write_if_changed(dislike_s,'styleSheet','setStyleSheet',self.dislike_btn.styleSheet())
        lyr_s=self._strip_extras.get('lyrics')
        if lyr_s is not None:
            write_if_changed(lyr_s,'isEnabled','setEnabled',has_lyrics)
        speed=self._strip_extras.get('speed')
        if speed is not None:
            write_if_changed(speed,'isEnabled','setEnabled',has_speed)
            write_if_changed(speed,'text','setText',self.card_speed_btn.text())
        rep_s=self._strip_extras.get('repeat')
        if rep_s is not None:
            write_if_changed(rep_s,'isEnabled','setEnabled',has_repeat)
            write_if_changed(rep_s,'text','setText',self.repeat_btn.text())
            write_if_changed(rep_s,'styleSheet','setStyleSheet',self.repeat_btn.styleSheet())
            if self.repeat_btn.toolTip():write_if_changed(rep_s,'toolTip','setToolTip',self.repeat_btn.toolTip())
        mute_button=self._strip_extras.get('mute')
        if mute_button is not None:
            write_if_changed(mute_button,'isEnabled','setEnabled',has_mute)
            write_if_changed(mute_button,'text','setText',self.mute_btn.text())
        # Badges (update text before capability-driven relayout so width fits)
        self._active_app_name=app_name;self._active_app_icon=app_icon
        badge_txt = f"{app_icon} {app_name}"
        if hasattr(self, 'src_badge_btn'): write_if_changed(self.src_badge_btn, 'text', 'setText', badge_txt)
        if hasattr(self, 'card_src_badge'): write_if_changed(self.card_src_badge, 'text', 'setText', badge_txt)

        vol_ok = bool(ready and has_vol and vol_pct is not None)
        self._apply_capability_visibility(has_like, has_repeat, has_speed, vol_ok, has_mute, has_lyrics, ab_ok=ab_ok, dislike_ok=has_dislike)

        # Cast icon state styling
        c_conn = '#9ece6a' if (snap and snap.connection_state == ConnectionState.READY) else '#f7768e'
        cast_style = f"QPushButton {{ background: rgba(122, 162, 247, 0.15); border: none; border-radius: 7px; color: {c_conn}; font-size: 8pt; }}"
        if hasattr(self, 'cast_btn'):
            write_if_changed(self.cast_btn, 'styleSheet', 'setStyleSheet', cast_style)
            write_if_changed(self.cast_btn, 'toolTip', 'setToolTip', f"Управление: {app_name} ({proto})\nСтатус: {raw_title}")
        if hasattr(self, 'card_cast_btn'):
            write_if_changed(self.card_cast_btn, 'styleSheet', 'setStyleSheet', cast_style)
            write_if_changed(self.card_cast_btn, 'toolTip', 'setToolTip', f"Управление: {app_name} ({proto})\nСтатус: {raw_title}")

    def _sync_plugin_state(self, plugin_id):
        """Render active user plugin source state without touching MPV or SMTC."""
        import hud_actions
        pm = getattr(self, '_user_plugin_mgr', None)
        info = pm.get_plugin(plugin_id) if pm is not None else None
        if info is None:
            return
        st = hud_actions.get_plugin_source_state(self, plugin_id)
        connected = bool(st.get('connected', False))
        raw_title = str(st.get('title') or (info.name if connected else self.ui('Не подключено')))
        raw_artist = str(st.get('artist') or (info.name if connected else ''))
        raw_album = str(st.get('album') or '')
        paused = not bool(st.get('is_playing', False))
        pos = float(st.get('position') or 0.0)
        dur = float(st.get('duration') or 0.0)
        vol = st.get('volume')
        is_muted = bool(st.get('is_muted', False))
        caps = set(st.get('capabilities') or ())
        self._active_app_name = info.name
        self._active_app_icon = info.icon
        self._current_duration = dur
        self._timeline_duration = dur
        self._timeline_pos = pos
        badge_txt = f"{info.icon} {info.name}"
        if hasattr(self, 'src_badge_btn'):
            write_if_changed(self.src_badge_btn, 'text', 'setText', badge_txt)
        if hasattr(self, 'card_src_badge'):
            write_if_changed(self.card_src_badge, 'text', 'setText', badge_txt)
        if hasattr(self, 'meta_lbl'):
            write_if_changed(self.meta_lbl, 'text', 'setText', raw_title)
        if hasattr(self, 'sub_meta_lbl'):
            write_if_changed(self.sub_meta_lbl, 'text', 'setText', raw_artist)
        if hasattr(self, 'strip_title_lbl'):
            s_txt = f"{raw_title} — {raw_artist}" if raw_artist and raw_artist != raw_title else raw_title
            write_if_changed(self.strip_title_lbl, 'text', 'setText', s_txt)
        __import__('hud_actions').notify_playback_view_state(self, raw_title if connected else '', bool(connected and not paused))
        if hasattr(self, 'card_title_lbl'):
            write_if_changed(self.card_title_lbl, 'text', 'setText', raw_title)
        if hasattr(self, 'card_artist_lbl'):
            write_if_changed(self.card_artist_lbl, 'text', 'setText', raw_artist)
        if hasattr(self, 'cube_meta_lbl') and not (self._temp_status and self.stack.currentIndex() == 1):
            write_if_changed(self.cube_meta_lbl, 'text', 'setText', raw_title)
        time_str = f"{fmt_time(pos)} / {fmt_time(dur)}" if dur > 0 else "0:00 / 0:00"
        if hasattr(self, '_set_strip_time'):
            self._set_strip_time(time_str)
        if hasattr(self, 'cur_time_lbl'):
            write_if_changed(self.cur_time_lbl, 'text', 'setText', fmt_time(pos))
        if hasattr(self, 'total_time_lbl'):
            write_if_changed(self.total_time_lbl, 'text', 'setText', fmt_time(dur))
        if hasattr(self, 'card_cur_time_lbl'):
            write_if_changed(self.card_cur_time_lbl, 'text', 'setText', fmt_time(pos))
        if hasattr(self, 'card_total_time_lbl'):
            write_if_changed(self.card_total_time_lbl, 'text', 'setText', fmt_time(dur))
        icon_pp = self.icon_play if paused else self.icon_pause
        for prefix in ('', 'card_', 'cube_', 'strip_'):
            play_b = getattr(self, prefix + 'play_btn', None)
            if play_b is not None:
                play_b.setEnabled(connected and 'play_pause' in caps)
                play_b.setIcon(icon_pp)
            nxt_b = getattr(self, prefix + 'next_btn', None)
            if nxt_b is not None:
                nxt_b.setEnabled(connected and 'next' in caps)
            prv_b = getattr(self, prefix + 'prev_btn', None)
            if prv_b is not None:
                prv_b.setEnabled(connected and 'prev' in caps)
            sk = getattr(self, prefix + 'seek_slider', None)
            if sk is not None:
                sk.setEnabled(connected and dur > 0 and 'seek' in caps)
                if not self._seeking and dur > 0:
                    slider_update(sk, int(round(dur)), int(round(pos)))
        has_vol = connected and 'volume' in caps and vol is not None
        has_mute = connected and 'mute' in caps
        if has_vol:
            for sl_n, lb_n in (('vol_slider', 'vol_lbl'), ('card_vol_slider', 'card_vol_lbl')):
                sl = getattr(self, sl_n, None)
                if sl is not None:
                    sl.setEnabled(True)
                    slider_update(sl, 100, min(100, int(vol)))
                lb = getattr(self, lb_n, None)
                if lb is not None:
                    write_if_changed(lb, 'text', 'setText', f"{int(vol)}%")
        for btn in (getattr(self, 'mute_btn', None), getattr(self, 'card_mute_btn', None)):
            if btn is not None:
                btn.setEnabled(has_mute)
                write_if_changed(btn, 'text', 'setText', '🔇' if is_muted else '🔈')
        self._apply_capability_visibility(False, False, False, has_vol, has_mute, False, ab_ok=False)

    def _render_state_tick(self):
        # Process any pending global hotkey actions
        actions = self.hotkey_listener.drain()
        if QApplication.activeModalWidget() is None:
            for act in actions:
                self._execute_hotkey_action(act)

        if getattr(self,'_live_resize',False):
            # Avoid cover decode, style repolish and UI churn inside the native resize loop.
            self._sync_remote_bot_tick()
            return
        self._cube_scroll_tick = (self._cube_scroll_tick + 1) % 1000000

        # User Plugin Source Branch (zero imports when user_plugins_enabled is False)
        if self.cfg.get('user_plugins_enabled', False) and self.cfg.get('active_plugin_source'):
            pid = __import__('hud_actions').active_plugin_source_id(self)
            if pid:
                self._sync_plugin_state(pid)
                self._render_feedback()
                return

        # Network Remote Branch (Strict isolation: pure RAM snapshot, ZERO MPV/SMTC calls)
        if hasattr(self, 'remote_mgr') and self.remote_mgr.is_remote_active:
            if not getattr(self, '_was_remote_active', False):
                self._invalidate_local_commands()
                self._mpv_poller.reset()
                self._current_cover_key=None; self._current_full_pixmap=None
                for label in (self.cover_lbl,self.card_cover_lbl):
                    label.setPixmap(create_default_cover_pixmap(max(1,label.width()),6,self.devicePixelRatioF()))
                self._update_ambient_glow(None)
            self._was_remote_active = True
            kr = self.__dict__.get('_karaoke_ribbon')
            if kr is not None:
                kr.hide()
            self._sync_remote_state()
            self._render_feedback()
            self._sync_remote_bot_tick()
            return

        if getattr(self, '_was_remote_active', False):
            self._was_remote_active = False
            self._restore_all_local_controls()

        # Feishin (mpv IPC) status
        mpv_state = self._mpv_poller.tick()
        f_meta = mpv_state.get('metadata') or {}
        if not isinstance(f_meta,dict): f_meta={}
        f_title = sanitize_mpv_title(f_meta, mpv_state.get('media-title'), mpv_state.get('path'))

        f_artist = (f_meta.get('artist') or
                    f_meta.get('Artist') or
                    f_meta.get('album_artist') or
                    f_meta.get('albumArtist') or '')

        f_album = (f_meta.get('album') or
                   f_meta.get('Album') or '')

        f_paused = mpv_state.get('pause')
        f_pos = mpv_state.get('time-pos')
        f_dur = mpv_state.get('duration')
        f_playing = (f_paused is False) and (f_pos is not None)

        # SMTC (Windows System Media Transport Controls: Deezer, Spotify, Chrome, etc.)
        smtc_st = self.smtc.get_state() if hasattr(self, 'smtc') and self.smtc else {}
        s_app=smtc_st.get('app_id') or ''
        smtc_has = smtc_st.get('has_session', False) and bool(smtc_st.get('title'))
        smtc_playing = smtc_has and smtc_st.get('is_playing', False)
        # Suppress the duplicate only if its actual owner is the IPC player.
        # A standalone MPV remains a selectable SMTC source.
        mode = getattr(self, 'media_source', 'auto')
        if mode=='auto' and mpv_state.get('path') and matches_app(smtc_st.get('app_id'),mpv_state.get('_feishin_smtc_binding')):
            smtc_playing=False
            smtc_has=False
        previous=getattr(self,'_active_source','feishin')
        now=time.monotonic()
        if f_playing:
            self._last_mpv_play=now
        last_play=getattr(self,'_last_mpv_play',None)
        hold=getattr(self,'_auto_hold_app',None)
        pinned_smtc=getattr(self.smtc,'selected_app_id',None) if hasattr(self,'smtc') and self.smtc else None
        if mode=='auto' and (hold or pinned_smtc):
            target_hold=hold or pinned_smtc
            avail=self.smtc.get_available_sessions() if hasattr(self,'smtc') and self.smtc else []
            held_present=any(x.get('app_id')==target_hold for x in avail)
            other_playing=any(
                x.get('app_id') and x.get('app_id')!=target_hold and x.get('is_playing') and x.get('title')
                and not (mpv_state.get('path') and matches_app(x.get('app_id'),mpv_state.get('_feishin_smtc_binding')))
                for x in avail
            )
            if f_playing or other_playing or (avail and not held_present) or (not smtc_has and not held_present):
                self._auto_hold_app=None
                hold=None
                if pinned_smtc and hasattr(self.smtc,'clear_selected_session'):
                    self.smtc.clear_selected_session()
                    smtc_st=self.smtc.get_state()
                    s_app=smtc_st.get('app_id') or ''
                    smtc_has=smtc_st.get('has_session',False) and bool(smtc_st.get('title'))
                    smtc_playing=smtc_has and smtc_st.get('is_playing',False)
                    if mpv_state.get('path') and matches_app(smtc_st.get('app_id'),mpv_state.get('_feishin_smtc_binding')):
                        smtc_playing=False;smtc_has=False
        hold_matches=bool(hold and smtc_has and smtc_st.get('app_id')==hold)
        mpv_live=bool(mpv_state.get('_pipe_path') and mpv_state.get('path'))
        src=choose_source(mode,previous,mpv_live,f_playing,smtc_has,smtc_playing,
                          hold_matches,last_play,now)
        source_scope=(src, smtc_st.get('app_id')) if src=='smtc' else (src,mpv_state.get('_pipe_path'),mpv_state.get('_pipe_server_stamp'))
        if src!=previous or source_scope!=getattr(self,'_last_local_source_scope',source_scope):
            self._invalidate_local_commands()
        self._last_local_source_scope=source_scope
        self._active_source=src

        # A newly paired browser must not steal an active / transitioning
        # local player. Manual and SMTC-pinned modes never auto-pair.
        browser_live=self._live_browser_source()
        if browser_live and not getattr(self,'_was_browser_live',False):
            protected=bool(src=='feishin' and (f_playing or (last_play is not None and now-last_play<2.5)))
            if mode=='auto' and not hold_matches and not protected and self._mpv_poller.updated_at is not None:
                self._was_browser_live=True
                self._select_remote_target(browser_bridge.TARGET)
                return
        elif not browser_live:
            self._was_browser_live=False

        self._consume_local_results(self._local_target_key())
        self._consume_navigation_result()

        if src == 'smtc':
            app_display_name = smtc_st.get('app_name') or 'SMTC'
            app_icon = smtc_st.get('app_icon', '🎧')
            raw_title = smtc_st.get('title', '')
            raw_artist = smtc_st.get('artist', '')
            raw_album = smtc_st.get('album', '')
            paused = not smtc_st.get('is_playing', False)
            pos = smtc_st.get('position', 0.0)
            dur = smtc_st.get('duration', 0.0)
            song_id = None
            lyrics_text = ''
        else:
            app_display_name = ('Feishin' if mpv_state.get('_feishin_smtc_binding') or mode=='feishin' else ('MPV' if mpv_live else 'NatHUD'))
            app_icon = '🎵'
            raw_title = f_title
            raw_artist = f_artist
            raw_album = f_album
            paused = f_paused
            pos = f_pos
            dur = f_dur
            path = mpv_state.get('path') or ''
            song_id = trusted_song_id(path, self.cfg.get('navidrome_url', ''))

            lyrics_text = mpv_state.get('lyrics') or ''
            if not isinstance(lyrics_text,str):lyrics_text=''

        raw_title, raw_artist, raw_album = (str(v or '')[:4096] for v in (raw_title,raw_artist,raw_album))
        dur = max(0.,min(864000.,float(dur))) if finite(dur) else 0.
        pos = max(0.,min(dur if dur else 864000.,float(pos))) if finite(pos) else 0.
        if getattr(self, '_seeking', False):
            _asl = self._active_seek_slider()
            if _asl is not None and _asl.maximum() > 0:
                pos = float(_asl.value())
        else:
            _obs_at = self._mpv_poller.updated_at if src == 'feishin' else smtc_st.get('_position_observed_at')
            pos, _obs_at = self._confirmed_seek_override(self._seek_drag_scope(), pos, _obs_at, now)
            pos = self._preview_value('seek', pos, None if self._has_pending_seek() else _obs_at)
        self._active_app_name = app_display_name
        self._active_app_icon = app_icon
        local_ready=self._local_target_key() is not None
        for prefix in ('', 'card_', 'cube_', 'strip_'):
            for name, cap in (('next_btn', 'can_next'), ('prev_btn', 'can_prev')):
                button = getattr(self, prefix + name, None)
                if button is not None:
                    button.setEnabled((bool(f_title) and local_ready if src=='feishin' else bool(smtc_st.get('has_session') and smtc_st.get(cap) is not False)))
            play=getattr(self,prefix+'play_btn',None)
            if play is not None: play.setEnabled(bool(f_title) and local_ready if src=='feishin' else bool(smtc_has and smtc_st.get('can_pause' if smtc_playing else 'can_play') is not False))
            slider = getattr(self, prefix + 'seek_slider', None)
            if slider is not None:
                slider.setEnabled(bool(dur and dur > 0) and (local_ready if src=='feishin' else smtc_st.get('can_seek') is not False))
        if src == 'smtc':
            for method, status in self.smtc.take_command_feedback():
                self._show_temp_cube_status('Источник не поддерживает команду' if status == 'unsupported' else 'Ошибка команды плеера')

        if raw_title and not raw_artist:
            if ' - ' in raw_title:
                parts = raw_title.split(' - ', 1)
                raw_artist, raw_title = parts[0].strip(), parts[1].strip()
            elif ' • ' in raw_title:
                parts = raw_title.split(' • ', 1)
                raw_title, raw_artist = parts[0].strip(), parts[1].strip()

        # Metadata fallback belongs to the same source/session only.
        local_identity = (src, s_app if src == 'smtc' else mpv_state.get('_pipe_path'), song_id or (mpv_state.get('path') if src=='feishin' else None))
        if local_identity != getattr(self, '_last_local_identity', None):
            self._last_local_identity = local_identity
            self._last_valid_title = self._last_valid_artist = self._last_valid_album = ''
        # Prevent title disappearance during active playback
        if not raw_title and (not paused or (pos is not None and pos > 0)) and (src != 'smtc' or smtc_st.get('has_session')):
            raw_title = getattr(self, '_last_valid_title', '')
            raw_artist = getattr(self, '_last_valid_artist', '')
            raw_album = getattr(self, '_last_valid_album', '')
        elif raw_title:
            self._last_valid_title = raw_title
            self._last_valid_artist = raw_artist
            self._last_valid_album = raw_album

        cleaned_artist = format_artists(raw_artist)
        self._current_duration = dur or 0.0
        self._collect_lyrics()

        # Passive live Feishin Remote watcher (only active when verified Feishin source is selected).
        watcher = getattr(self, '_feishin_remote_watcher', None)
        watch_port = (int(self.cfg.get('feishin_remote_port', 4333) or 4333)
                      if (src == 'feishin' and local_ready and mpv_state.get('_feishin_smtc_binding')
                          and self.cfg.get('feishin_native_volume', False)) else None)
        if watcher is not None:
            watcher.sync_target(watch_port)
            live = watcher.snapshot(watch_port, mpv_state.get('metadata'), mpv_state.get('media-title')) if watch_port else None
            rating_live = watcher.rating_snapshot(watch_port, mpv_state.get('metadata'), mpv_state.get('media-title')) if watch_port else None
        else:
            live = None
            rating_live = None
        self._feishin_remote_live = live
        self._feishin_remote_rating_live = rating_live

        # Album artwork: exact current source, preferred native cover, safe local fallback.
        covers = []
        if src == 'smtc' and smtc_has and HAS_WINSDK and self.smtc:
            data = smtc_st.get('thumb_bytes')
            if data:
                key = ('smtc', *artwork_identity(s_app, smtc_st.get('title'), smtc_st.get('artist'), smtc_st.get('album')),
                       smtc_st.get('thumb_digest'))
                covers.append((key, data, None, ()))
        elif src == 'feishin' and f_title:
            if song_id and NavidromeClient(self.cfg).configured:
                key = ('navidrome', self.cfg.get('navidrome_url'), self.cfg.get('navidrome_user'), song_id)
                covers.append((key, None, get_cover_art_api, (dict(self.cfg), song_id)))
            elif mpv_state.get('_feishin_smtc_binding') and f_title and f_artist and f_album and finite(f_dur) and f_dur>0 and NavidromeClient(self.cfg).configured:
                key=('navidrome-meta',self.cfg.get('navidrome_url'),self.cfg.get('navidrome_user'),*artwork_identity('',f_title,f_artist,f_album),round(f_dur))
                covers.append((key,None,get_cover_art_by_metadata,(dict(self.cfg),f_title,f_artist,f_album,f_dur)))
            if live and live[2] and mpv_state.get('path'):
                art_hash = hashlib.sha256(live[2].encode('utf-8')).hexdigest()[:16]
                covers.append((('feishin-remote-art', live[0], art_hash), None, fetch_feishin_remote_art, (live[2], mpv_state['path'])))
            # Match raw player metadata, never the title rewritten for display.
            binding=mpv_state.get('_feishin_smtc_binding')
            if HAS_WINSDK and binding and mpv_state.get('_pipe_path') and mpv_state.get('path'):
                key = ('local-smtc', mpv_state['_pipe_path'], mpv_state.get('_pipe_server_stamp'), mpv_state['path'],
                       *artwork_identity('', f_title, f_artist, f_album), round(f_dur) if finite(f_dur) else 0)
                if (matches_app(smtc_st.get('app_id'),binding) and
                        sum(matches_app(x.get('app_id'),binding) for x in self.smtc.get_available_sessions())==1 and
                        matches_local_track(smtc_st, f_title, f_artist, f_album, f_dur) and smtc_st.get('thumb_bytes')):
                    covers.append((key + (smtc_st.get('thumb_digest'),), smtc_st['thumb_bytes'], None, ()))
                else:
                    covers.append((key, None, fetch_local_smtc_art, (f_title, f_artist, f_album, f_dur, binding)))
        self._sync_cover_art(covers)

        # Track-scoped asynchronous Navidrome state (ignore late results).
        self._current_song_id = song_id if src == 'feishin' else None
        identity = (src, s_app if src == 'smtc' else '', song_id, raw_title, raw_artist,
                    self.cfg.get('navidrome_url'), self.cfg.get('navidrome_user'), raw_album, lyrics_key('', '', dur)[2]) if raw_title else None
        self._feishin_remote_star_binding = bool(src == 'feishin' and local_ready and mpv_state.get('_feishin_smtc_binding'))
        self._feishin_remote_star_meta = (mpv_state.get('metadata'), mpv_state.get('media-title')) if src == 'feishin' else (None, '')
        self._sync_star_state(identity)

        theme = self.current_theme if hasattr(self, 'current_theme') else THEMES['tokyo_night']
        c_blue = theme.get('accent', '#7aa2f7')
        c_purple = theme.get('accent_sec', '#bb9af7')
        c_red = theme.get('accent_alt', '#f7768e')
        c_muted = theme.get('text_muted', '#565f89')
        c_btn_bg = theme.get('btn_bg', '#24263c')
        c_surface = theme.get('surface', '#171826')
        c_border = theme.get('border', '#26283b')

        # Formatting Wide & Cube Mode
        if raw_title:
            wide_title_html = raw_title
            sub_items = []
            if cleaned_artist:
                sub_items.append(f"<span style='color:{c_blue}; font-weight:600;'>{html.escape(cleaned_artist)}</span>")
            if raw_album:
                sub_items.append(f"<span style='color:{c_purple};'>💿 {html.escape(raw_album)}</span>")
            wide_sub_html = f" <span style='color:{c_muted};'>•</span> ".join(sub_items) if sub_items else ""

            # A compact title is a single elided plain-text line; full metadata is in the tooltip.
            cube_html = raw_title

            full_tooltip = f"[{app_icon} {app_display_name}] {raw_title}\n👤 {cleaned_artist}\n💿 {raw_album}" if raw_album else (f"[{app_icon} {app_display_name}] {raw_title}\n👤 {cleaned_artist}" if cleaned_artist else f"[{app_icon} {app_display_name}] {raw_title}")
            tray_text = f"{raw_title} — {cleaned_artist}" if cleaned_artist else raw_title
            if raw_album:
                tray_text += f" ({raw_album})"
        else:
            idle_src = "Feishin" if mode == 'feishin' else ("SMTC" if mode == 'smtc' else "Авто")
            loading_track = (src == 'feishin' and mpv_live)
            wide_title_html = self.ui("Загрузка трека…") if loading_track else self.ui("Ожидание ({source})...").format(source=idle_src)
            wide_sub_html = ""
            cube_html = self.ui("Загрузка трека…") if loading_track else f"{app_icon} {app_display_name}"
            full_tooltip = self.ui("Загрузка трека…") if loading_track else self.ui("Ожидание воспроизведения ({source})...").format(source=idle_src)
            tray_text = self.ui("Загрузка трека…") if loading_track else self.ui("Ожидание ({source})").format(source=idle_src)

        if self.meta_lbl.text() != wide_title_html:
            write_if_changed(self.meta_lbl, 'text', 'setText', wide_title_html)
            write_if_changed(self.meta_lbl, 'toolTip', 'setToolTip', full_tooltip)
        if hasattr(self, 'sub_meta_lbl') and self.sub_meta_lbl.text() != wide_sub_html:
            write_if_changed(self.sub_meta_lbl, 'text', 'setText', wide_sub_html)
            write_if_changed(self.sub_meta_lbl, 'toolTip', 'setToolTip', full_tooltip)
        if not (self._temp_status and self.stack.currentIndex()==1) and self.cube_meta_lbl.text() != cube_html:
            write_if_changed(self.cube_meta_lbl, 'text', 'setText', cube_html)
            write_if_changed(self.cube_meta_lbl, 'toolTip', 'setToolTip', full_tooltip)
        if hasattr(self, 'card_title_lbl'):
            card_idle = "Feishin" if mode == 'feishin' else ("SMTC" if mode == 'smtc' else "Авто")
            card_title = raw_title if raw_title else (self.ui("Загрузка трека…") if (src == 'feishin' and mpv_live) else self.ui("Ожидание ({source})...").format(source=card_idle))
            if self.card_title_lbl.text() != card_title:
                write_if_changed(self.card_title_lbl, 'text', 'setText', card_title)
        if hasattr(self, 'card_artist_lbl'):
            card_art = f"{cleaned_artist} • {raw_album}" if (raw_album and cleaned_artist) else (cleaned_artist or "")
            if self.card_artist_lbl.text() != card_art:
                write_if_changed(self.card_artist_lbl, 'text', 'setText', card_art)
        badge_text = f"{app_icon} {app_display_name}"
        if hasattr(self, 'src_badge_btn') and self.src_badge_btn.text() != badge_text:
            write_if_changed(self.src_badge_btn, 'text', 'setText', badge_text)
            write_if_changed(self.src_badge_btn, 'toolTip', 'setToolTip', self.ui('Активный источник: {source}\nКлик: переключить источник (Feishin / SMTC)\nПКМ: меню сессий (YouTube Music, Deezer, Spotify...)').format(source=app_display_name))
        if hasattr(self, 'card_src_badge') and self.card_src_badge.text() != badge_text:
            write_if_changed(self.card_src_badge, 'text', 'setText', badge_text)
            write_if_changed(self.card_src_badge, 'toolTip', 'setToolTip', self.ui('Активный источник: {source}\nКлик: переключить источник (Feishin / SMTC)\nПКМ: меню сессий (YouTube Music, Deezer, Spotify...)').format(source=app_display_name))
        if hasattr(self, 'card'):
            write_if_changed(self.card, 'toolTip', 'setToolTip', full_tooltip)
        if hasattr(self, 'cube_play_btn'):
            write_if_changed(self.cube_play_btn, 'toolTip', 'setToolTip', full_tooltip)
        if hasattr(self, 'strip_title_lbl'):
            if raw_title:
                s_title = f"{raw_title} — {cleaned_artist}" if cleaned_artist else raw_title
                if self.strip_title_lbl.text()!=s_title:write_if_changed(self.strip_title_lbl, 'text', 'setText', s_title)
                write_if_changed(self.strip_title_lbl, 'toolTip', 'setToolTip', s_title)
                self._sync_strip_artwork(app_icon)
                t_c = fmt_time(pos)
                t_d = fmt_time(dur) if dur else "--:--"
                self._set_strip_time(f"{t_c} / {t_d}")
            else:
                write_if_changed(self.strip_title_lbl, 'text', 'setText', self.ui("Загрузка трека…") if (src == 'feishin' and mpv_live) else self.ui("Ожидание ({source})...").format(source=app_display_name))
                write_if_changed(self.strip_title_lbl, 'toolTip', 'setToolTip', self.strip_title_lbl.text())
                self._sync_strip_artwork(app_icon)
                self._set_strip_time("0:00 / 0:00")
        __import__('hud_actions').notify_playback_view_state(self, raw_title if raw_title else '', bool(raw_title and not paused))

        # Update Tray dynamic status
        if hasattr(self, 'tray_icon') and self.tray_icon:
            write_if_changed(self.tray_icon, 'toolTip', 'setToolTip', f"{app_display_name}: {tray_text}"[:127])
            if hasattr(self, 'tray_title_act'):
                write_if_changed(self.tray_title_act, 'text', 'setText', f"{app_icon} {tray_text[:38]}")
            if hasattr(self, 'tray_star_act'):
                source = "★ Убрать из избранного" if self._starred else "☆ Добавить в избранное"
                if self.tray_star_act.property('_nathud_l10n_source_text') != source:
                    self.tray_star_act.setText(source)
                    localize_property(self.tray_star_act,'text',self.tray_star_act.text,self.tray_star_act.setText,self.ui)
            if hasattr(self, 'tray_pin_act'):
                self.tray_pin_act.setChecked(self.pinned)
            if hasattr(self, 'tray_mode_act'):
                write_if_changed(self.tray_mode_act, 'text', 'setText', "↗ Обычный режим (340x95)" if self._is_cube else "◻ Режим кубика (100x100)")

        # Update lyrics (Embedded tags or LRCLIB fallback)
        if hasattr(self, '_collect_lyrics'):
            self._collect_lyrics()
        effective_lyrics = lyrics_text
        l_key = lyrics_key(raw_title, cleaned_artist, dur)
        if not effective_lyrics and hasattr(self, '_lyrics_cache'):
            if l_key in self._lyrics_cache:
                _, plain_lrc = self._lyrics_cache[l_key]
                if plain_lrc:
                    effective_lyrics = plain_lrc

        lw = self.__dict__.get('_lyrics_win')
        if not effective_lyrics and raw_title and lw is not None and lw.isVisible():
            self._async_fetch_lrclib(raw_title, cleaned_artist, dur)
        lyrics_changed = bool(getattr(self, '_lyrics_result_changed', False))
        self._lyrics_result_changed = False
        if effective_lyrics != self._current_lyrics or l_key != self._current_lyrics_identity or lyrics_changed:
            self._current_lyrics_identity = l_key
            self._current_lyrics = effective_lyrics
            if lw is not None and (effective_lyrics or getattr(self, '_lyrics_loading_key', None) != l_key):
                lw.update_lyrics(raw_title, cleaned_artist, effective_lyrics)

        # Live Karaoke Ribbon (LRCLIB Synced Lyrics)
        if self.cfg.get('enable_karaoke_lyrics', False) and raw_title:
            lrc_line = self._get_current_karaoke_line(raw_title, cleaned_artist, dur, pos)
            if lrc_line:
                kr = self.karaoke_ribbon
                rx = self.x() + (self.width() - kr.width()) // 2
                ry = max(8, self.y() - kr.height() - 4)
                kr.move(rx, ry)
                kr.set_line(lrc_line, getattr(self, '_current_dominant_color', None))
            elif self.__dict__.get('_karaoke_ribbon') is not None:
                self._karaoke_ribbon.hide()
        else:
            kr = self.__dict__.get('_karaoke_ribbon')
            if kr is not None and kr.isVisible():
                kr.hide()

        self._render_feedback()
        # 2. Play / Pause status
        paused_flag = (paused is True or paused is None)
        if getattr(self, '_last_rendered_paused', object()) != paused_flag:
            self._last_rendered_paused = paused_flag
            cur_icon = self.icon_play if paused_flag else self.icon_pause
            self.play_btn.setIcon(cur_icon)
            self.cube_play_btn.setIcon(cur_icon)
            if hasattr(self, 'card_play_btn'):
                self.card_play_btn.setIcon(cur_icon)
            if hasattr(self, 'strip_play_btn'):
                self.strip_play_btn.setIcon(cur_icon)

        # 3. Position & Duration
        self._timeline_pos = float(pos) if finite(pos) else 0.0
        self._timeline_duration = float(dur) if (finite(dur) and dur > 0) else 0.0
        seek_ok = bool(dur and dur > 0) and (local_ready if src == 'feishin' else smtc_st.get('can_seek') is not False)
        ab_ok = bool(seek_ok and finite(dur) and dur >= 2.0)
        ab_key = (src, s_app if src == 'smtc' else mpv_state.get('_pipe_path'), raw_title, int(dur)) if ab_ok else None
        self._ab_capable = ab_ok
        self._ab_track_key = ab_key
        ab_ctrl = getattr(self, '_ab_loop', None)
        if ab_ctrl is not None:
            if ab_ok:
                ab_ctrl.sync_track(ab_key)
                if not self._seeking:
                    jump_a = ab_ctrl.should_jump(pos, not paused_flag, time.monotonic())
                    if jump_a is not None:
                        self._apply_seek(jump_a)
            else:
                ab_ctrl.clear()
        self._render_ab_loop(dur, ab_ok)
        if not self._seeking:
            if dur and dur > 0:
                d_int = int(dur)
                p_int = int(pos or 0)
                slider_update(self.seek_slider,d_int,p_int)
                slider_update(self.cube_seek_slider,d_int,p_int)
                if hasattr(self, 'card_seek_slider'):
                    slider_update(self.card_seek_slider,d_int,p_int)
                if hasattr(self, 'strip_seek_slider'):
                    slider_update(self.strip_seek_slider,d_int,p_int)

                t_cur = fmt_time(pos)
                t_dur = fmt_time(dur)
                write_if_changed(self.cur_time_lbl, 'text', 'setText', t_cur)
                write_if_changed(self.total_time_lbl, 'text', 'setText', t_dur)
                if hasattr(self, 'card_cur_time_lbl'):
                    write_if_changed(self.card_cur_time_lbl, 'text', 'setText', t_cur)
                    write_if_changed(self.card_total_time_lbl, 'text', 'setText', t_dur)
                if not self._temp_status:
                    write_if_changed(self.cube_time_lbl, 'text', 'setText', f"{t_cur} / {t_dur}")
            else:
                slider_update(self.seek_slider,100,0)
                slider_update(self.cube_seek_slider,100,0)
                if hasattr(self,'card_seek_slider'): slider_update(self.card_seek_slider,100,0)
                if hasattr(self, 'strip_seek_slider'):
                    slider_update(self.strip_seek_slider,100,0)
                t_cur = fmt_time(pos)
                write_if_changed(self.cur_time_lbl, 'text', 'setText', t_cur)
                write_if_changed(self.total_time_lbl, 'text', 'setText', '--:--')
                if not self._temp_status:
                    write_if_changed(self.cube_time_lbl, 'text', 'setText', f"{t_cur} / --:--")

        # Repeat / rate capabilities and readback belong to the current source.
        if src=='feishin':
            repeat_ok=bool(local_ready and 'loop-file' in mpv_state and 'loop-playlist' in mpv_state)
            speed_ok=bool(local_ready and finite(mpv_state.get('speed')))
            mode_repeat=('track' if mpv_state.get('loop-file') in ('inf','yes',True,1)
                         else 'playlist' if mpv_state.get('loop-playlist') in ('inf','yes',True,1) else 'off')
            rate=mpv_state.get('speed')
        else:
            repeat_ok=bool(smtc_has and smtc_st.get('can_repeat') is True)
            speed_ok=bool(smtc_has and smtc_st.get('can_rate') is True)
            mode_repeat=smtc_st.get('repeat_mode')
            rate=smtc_st.get('playback_rate')
        nav_star_ok=bool(src=='feishin' and local_ready and song_id and NavidromeClient(self.cfg).configured)
        remote_star_ok=bool(src=='feishin' and local_ready and self.cfg.get('feishin_native_volume',False) and getattr(self,'_remote_star_song_id',None) and self._star_identity==identity)
        star_ok=bool(remote_star_ok or nav_star_ok)
        remote_dislike_ok=bool(src=='feishin' and local_ready and self.cfg.get('feishin_native_volume',False) and getattr(self,'_remote_dislike_song_id',None) and getattr(self,'_dislike_identity',None)==identity)
        dislike_ok=bool(remote_dislike_ok or nav_star_ok)
        self._sync_dislike_state(identity)
        self._render_repeat_rate(repeat_ok, mode_repeat, speed_ok, rate)
        for b in (self.star_btn,self.card_star_btn):write_if_changed(b,'isEnabled','setEnabled',star_ok)
        if hasattr(self,'tray_star_act'):self.tray_star_act.setVisible(star_ok)
        for b in (getattr(self,'dislike_btn',None),getattr(self,'card_dislike_btn',None)):
            if b is not None:
                write_if_changed(b,'isEnabled','setEnabled',dislike_ok)
                self._set_ui_tooltip(b,'Оценка 1★ в Navidrome' if nav_star_ok and not remote_dislike_ok else 'Оценка 1★ / Дизлайк')
        if hasattr(self,'tray_dislike_act'):self.tray_dislike_act.setVisible(dislike_ok)
        lyrics_ok = bool(raw_title and local_ready)
        for b in (self.lyrics_btn,self.card_lyrics_btn):write_if_changed(b,'isEnabled','setEnabled',lyrics_ok)
        for b in (self.star_btn,self.card_star_btn):self._set_ui_tooltip(b,'Лайк в Navidrome' if nav_star_ok and not remote_star_ok else 'Избранное')

        # 5. Volume Synchronization
        vol_ok = False
        mute_ok = False
        if src == 'feishin':
            vol = mpv_state.get('volume') if local_ready else None
            mute = mpv_state.get('mute') if local_ready else None
            mute_ok = isinstance(mute, bool)
            vol_ok = bool(local_ready and finite(vol))
            for button in (self.mute_btn,self.card_mute_btn):button.setEnabled(mute_ok)
            last_target,last_route=getattr(self,'_last_local_volume_route',(None,None))
            route=last_route if last_target==self._local_target_key() and last_route else ('Feishin API / MPV (авто)' if self.cfg.get('feishin_native_volume') else 'MPV')
            tip=route+' — для нативной громкости Feishin настройте Remote в Источниках'
            for slider in (self.vol_slider,self.card_vol_slider):
                slider.setEnabled(finite(vol))
                write_if_changed(slider, 'toolTip', 'setToolTip', tip)
            for lbl in (self.vol_lbl,self.card_vol_lbl):
                write_if_changed(lbl, 'toolTip', 'setToolTip', tip)
                if not finite(vol):write_if_changed(lbl, 'text', 'setText', '—')
            if finite(vol):
                v = max(0,min(100,round(vol)))
                v, vol_obs = self._confirmed_volume_override(self._seek_drag_scope(), v, self._mpv_poller.updated_at, now)
                v = self._preview_value('volume', v, None if self._has_pending_volume() else vol_obs)
                slider_update(self.vol_slider,100,v)
                if hasattr(self, 'vol_lbl'):
                    write_if_changed(self.vol_lbl, 'text', 'setText', f"{v}%")
                slider_update(self.card_vol_slider,100,v)
                if hasattr(self, 'card_vol_lbl'):
                    write_if_changed(self.card_vol_lbl, 'text', 'setText', f"{v}%")

            if mute:
                if hasattr(self, 'mute_btn'): write_if_changed(self.mute_btn, 'text', 'setText', "🔇"); write_if_changed(self.mute_btn, 'styleSheet', 'setStyleSheet', f"QPushButton {{ color: {c_red}; }}")
                if hasattr(self, 'card_mute_btn'): write_if_changed(self.card_mute_btn, 'text', 'setText', "🔇")
            else:
                if hasattr(self, 'mute_btn'): write_if_changed(self.mute_btn, 'text', 'setText', "🔈"); write_if_changed(self.mute_btn, 'styleSheet', 'setStyleSheet', f"QPushButton {{ color: {c_muted}; }}")
                if hasattr(self, 'card_mute_btn'): write_if_changed(self.card_mute_btn, 'text', 'setText', "🔈")
        else:
            if self._has_pycaw:
                target=self._local_target_key()
                if target and target[0]!='mixer':target=None
                result=self._mixer_job.take()
                if result is not None and result[0]==target and result[1] is not None:
                    cur_snap=self._mixer_snapshot
                    if cur_snap[0]!=target or cur_snap[3] is None or result[1][2]>=cur_snap[3]:
                        self._mixer_snapshot=(target,*result[1])
                if target and not self._has_pending_volume() and sum(x.get('app_id')==target[1] for x in self.smtc.get_available_sessions())==1:
                    self._mixer_job.submit(target,self._mixer_read_fn,target[1])
                _,v,is_muted,observed_at=self._mixer_snapshot if self._mixer_snapshot[0]==target else (None,None,None,None)
                if observed_at is None or now-observed_at>2.:v,is_muted=None,None
                is_browser_target = bool(target and is_browser(target[1]))
                if not target or sum(x.get('app_id')==target[1] for x in self.smtc.get_available_sessions())!=1:v,is_muted=None,None
                if is_browser_target and not self.cfg.get('browser_mixer_fallback',False):v,is_muted=None,None
                mixer_tip = 'Громкость всего браузера (микшер Windows). Для громкости одного видео привяжите вкладку' if is_browser_target else 'Громкость приложения (микшер Windows)'
                for w in (self.vol_lbl,self.card_vol_lbl,self.vol_slider,self.card_vol_slider):self._set_ui_tooltip(w,mixer_tip)
                vol_ok = v is not None
                mute_ok = isinstance(is_muted, bool)
                for slider in (self.vol_slider,self.card_vol_slider):write_if_changed(slider,'isEnabled','setEnabled',vol_ok)
                for button in (self.mute_btn,self.card_mute_btn):write_if_changed(button,'isEnabled','setEnabled',mute_ok)
                if v is None:
                    write_if_changed(self.vol_lbl, 'text', 'setText', '—');write_if_changed(self.card_vol_lbl, 'text', 'setText', '—')
                if v is not None:
                    v, vol_obs = self._confirmed_volume_override(self._seek_drag_scope(), v, observed_at, now)
                    v = self._preview_value('volume', v, None if self._has_pending_volume() else vol_obs)
                    slider_update(self.vol_slider,100,v)
                    if hasattr(self, 'vol_lbl'):
                        write_if_changed(self.vol_lbl, 'text', 'setText', f"{v}%")
                    slider_update(self.card_vol_slider,100,v)
                    if hasattr(self, 'card_vol_lbl'):
                        write_if_changed(self.card_vol_lbl, 'text', 'setText', f"{v}%")
                if is_muted:
                    if hasattr(self, 'mute_btn'): write_if_changed(self.mute_btn, 'text', 'setText', "🔇"); write_if_changed(self.mute_btn, 'styleSheet', 'setStyleSheet', f"QPushButton {{ color: {c_red}; }}")
                    if hasattr(self, 'card_mute_btn'): write_if_changed(self.card_mute_btn, 'text', 'setText', "🔇")
                else:
                    if hasattr(self, 'mute_btn'): write_if_changed(self.mute_btn, 'text', 'setText', "🔈"); write_if_changed(self.mute_btn, 'styleSheet', 'setStyleSheet', f"QPushButton {{ color: {c_muted}; }}")
                    if hasattr(self, 'card_mute_btn'): write_if_changed(self.card_mute_btn, 'text', 'setText', "🔈")

            else:
                for w in (self.vol_slider,self.card_vol_slider,self.mute_btn,self.card_mute_btn):write_if_changed(w,'isEnabled','setEnabled',False)
                for w in (self.vol_lbl,self.card_vol_lbl):write_if_changed(w,'text','setText','—')

        self._apply_capability_visibility(star_ok, repeat_ok, speed_ok, vol_ok, mute_ok, lyrics_ok, ab_ok=ab_ok, dislike_ok=dislike_ok)

        if hasattr(self,'strip_vol_slider'):
            slider=self.card_vol_slider
            write_if_changed(self.strip_vol_slider, 'isEnabled', 'setEnabled', slider.isEnabled())
            if not self.strip_vol_slider.isSliderDown():slider_update(self.strip_vol_slider,100,slider.value())
            write_if_changed(self.strip_vol_slider, 'toolTip', 'setToolTip', slider.toolTip())
            for name,source in (('star',self.star_btn),('dislike',getattr(self,'dislike_btn',None)),('repeat',self.repeat_btn),('lyrics',self.lyrics_btn),('speed',self.speed_btn),('mute',self.mute_btn)):
                if source is None or name not in self._strip_extras:continue
                b=self._strip_extras[name]
                write_if_changed(b, 'isEnabled', 'setEnabled', source.isEnabled())
                write_if_changed(b, 'text', 'setText', source.text() if name!='lyrics' else '≡')
                if source.toolTip():
                    write_if_changed(b, 'toolTip', 'setToolTip', source.toolTip())
                write_if_changed(b, 'styleSheet', 'setStyleSheet', source.styleSheet() if name != 'lyrics' else '')
        if hasattr(self, 'custom_page') and self.stack.currentIndex() == 4:
            self.custom_page.apply_state({
                'title': raw_title or '—',
                'artist': format_artists(raw_artist) if raw_artist else '',
                'pos': pos,
                'dur': dur,
                'playing': not paused_flag,
                'vol': v if 'v' in locals() else None,
                'muted': bool(mute if src == 'feishin' else (is_muted if 'is_muted' in locals() else False)),
                'liked': bool(getattr(self, '_starred', False)),
                'disliked': bool(getattr(self, '_disliked', False)),
                'repeat_mode': mode_repeat if repeat_ok else 'off',
                'speed': rate if speed_ok else None,
                'ab_state': ab_ctrl.state if (ab_ctrl is not None and ab_ok) else 'off',
                'ab_markers': ab_ctrl.markers_for(dur) if (ab_ctrl is not None and ab_ok) else (None, None),
                'source_label': self.src_badge_btn.text().split(' ', 1)[-1] if hasattr(self, 'src_badge_btn') else src,
                'source_icon': self.src_badge_btn.text().split(' ', 1)[0] if hasattr(self, 'src_badge_btn') else '🎵',
                'cover_pixmap': getattr(self, '_current_full_pixmap', None) or (self.cover_lbl.pixmap() if hasattr(self, 'cover_lbl') else None),
                'caps': {
                    'play': bool(getattr(self, 'play_btn', None) and self.play_btn.isEnabled()),
                    'prev': bool(getattr(self, 'prev_btn', None) and self.prev_btn.isEnabled()),
                    'next': bool(getattr(self, 'next_btn', None) and self.next_btn.isEnabled()),
                    'seek': bool(getattr(self, 'seek_slider', None) and self.seek_slider.isEnabled()),
                    'vol': bool(vol_ok),
                    'mute': bool(mute_ok),
                    'like': bool(star_ok),
                    'dislike': bool(dislike_ok),
                    'repeat': bool(repeat_ok),
                    'speed': bool(speed_ok),
                    'lyrics': bool(lyrics_ok),
                    'ab_loop': ab_ok,
                },
            })
        self._sync_remote_bot_tick()
