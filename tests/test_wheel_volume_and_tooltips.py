"""Regression tests for smooth wheel volume preview/ack and uniform QToolTip styling."""
import ast
import pathlib
import threading
import time
import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock

from hud_state_view import HudStateView
from hud_theme import THEMES, build_tooltip_stylesheet
from local_transport import SerialTransport
from recovery_state import PendingValue

ROOT = pathlib.Path(__file__).resolve().parent.parent


def _wait_for(check, timeout=1.5):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if check():
            return True
        time.sleep(0.005)
    return bool(check())


class _FakeSlider:
    def __init__(self, value=50, enabled=True, down=False):
        self._val = value
        self._min = 0
        self._max = 100
        self._enabled = enabled
        self._down = down

    def isEnabled(self):
        return self._enabled

    def isSliderDown(self):
        return self._down

    def minimum(self):
        return self._min

    def maximum(self):
        return self._max

    def setRange(self, lo, hi):
        self._min = lo
        self._max = hi

    def value(self):
        return self._val

    def setValue(self, v):
        self._val = int(v)


class _FakeLabel:
    def __init__(self, text='50%'):
        self._text = text

    def text(self):
        return self._text

    def setText(self, text):
        self._text = str(text)


class _FakeView(HudStateView):
    def __init__(self, scope, vol=50, mixer_snap=None, mpv_vol=None):
        self._scope = scope
        self._vol_hold = None
        self._mixer_snapshot = mixer_snap or (None, None, None, None)
        self._mpv_poller = NS(current=lambda: ({'volume': mpv_vol} if mpv_vol is not None else {}), updated_at=None)
        self.vol_slider = _FakeSlider(vol)
        self.card_vol_slider = _FakeSlider(vol)
        self.strip_vol_slider = _FakeSlider(vol)
        self.vol_lbl = _FakeLabel(f'{vol}%')
        self.card_vol_lbl = _FakeLabel(f'{vol}%')
        self._local_transport = None

    def _seek_drag_scope(self):
        return self._scope


class TestSerialTransportCallback(unittest.TestCase):
    def test_on_result_fires_promptly_under_150ms(self):
        fired = threading.Event()
        q = SerialTransport(on_result=fired.set)
        self.addCleanup(q.close)
        q.select('target')
        started = time.monotonic()
        self.assertTrue(q.submit('target', 'volume_delta', lambda valid, d: ('acknowledged', 55), 5))
        self.assertTrue(fired.wait(0.35))
        elapsed = time.monotonic() - started
        self.assertLess(elapsed, 0.15)
        results = q.take()
        self.assertEqual(len(results), 1)
        self.assertEqual((results[0].status, results[0].value), ('acknowledged', 55))

    def test_burst_of_20_volume_deltas_coalesces_cleanly(self):
        q = SerialTransport()
        self.addCleanup(q.close)
        q.select('target')
        calls = []
        done = threading.Event()

        def volume(valid, delta):
            calls.append(delta)
            if sum(calls) >= 100:
                done.set()
            return 'acknowledged', sum(calls)

        for _ in range(20):
            self.assertTrue(q.submit('target', 'volume_delta', volume, 5))
        self.assertTrue(done.wait(1.0))
        self.assertEqual(sum(calls), 100)
        self.assertLess(len(calls), 5)

    def test_has_pending_tracks_queued_and_drained_kinds(self):
        q = SerialTransport()
        self.addCleanup(q.close)
        q.select('target')
        release = threading.Event()
        self.addCleanup(release.set)
        running = threading.Event()

        def blocker(valid):
            running.set()
            release.wait(1.0)
            return 'acknowledged', None

        self.assertFalse(q.has_pending('volume', 'volume_delta'))
        self.assertTrue(q.submit('target', 'hold', blocker))
        self.assertTrue(running.wait(1.0))
        self.assertFalse(q.has_pending('volume', 'volume_delta'))
        self.assertTrue(q.submit('target', 'volume_delta', lambda valid, d: ('acknowledged', d), 5))
        self.assertTrue(q.has_pending('volume', 'volume_delta'))
        release.set()
        self.assertTrue(_wait_for(lambda: len(q.results) == 2))
        self.assertTrue(q.has_pending('volume', 'volume_delta'))
        q.take()
        self.assertFalse(q.has_pending('volume', 'volume_delta'))

    def test_has_pending_tracks_inflight_job_and_unread_result(self):
        q = SerialTransport(relative_coalesce=0.0)
        self.addCleanup(q.close)
        q.select('target')
        running = threading.Event()
        release = threading.Event()
        self.addCleanup(release.set)

        def slow_vol(valid, delta):
            running.set()
            release.wait(1.0)
            return 'acknowledged', 60

        self.assertTrue(q.submit('target', 'volume_delta', slow_vol, 5))
        self.assertTrue(running.wait(1.0))
        self.assertEqual(len(q.jobs), 0)
        self.assertTrue(q.has_pending('volume', 'volume_delta'))
        release.set()
        self.assertTrue(_wait_for(lambda: len(q.results) == 1))
        self.assertTrue(q.has_pending('volume', 'volume_delta'))
        q.take()
        self.assertFalse(q.has_pending('volume', 'volume_delta'))


class TestOptimisticVolumeAndAck(unittest.TestCase):
    def test_consecutive_wheel_ticks_update_sliders_and_labels_immediately(self):
        scope = ('mixer', 'chrome.exe', 'Chrome', 'Video', 'Channel')
        view = _FakeView(scope, vol=50, mixer_snap=(scope, 50, False, time.monotonic()))

        view._preview_volume_delta(5)
        self.assertEqual(view.vol_slider.value(), 55)
        self.assertEqual(view.card_vol_slider.value(), 55)
        self.assertEqual(view.strip_vol_slider.value(), 55)
        self.assertEqual(view.vol_lbl.text(), '55%')
        self.assertEqual(view._vol_hold.goal, 55)

        view._preview_volume_delta(5)
        self.assertEqual(view._last_volume_badge[0], 60)
        view._preview_volume_delta(5)
        self.assertEqual(view.vol_slider.value(), 65)
        self.assertEqual(view.card_vol_slider.value(), 65)
        self.assertEqual(view.strip_vol_slider.value(), 65)
        self.assertEqual(view.vol_lbl.text(), '65%')
        self.assertEqual(view.card_vol_lbl.text(), '65%')
        self.assertEqual(view._vol_hold.goal, 65)
        self.assertEqual(view._last_volume_badge[0], 65)

        # Clamps cleanly to [0, 100]
        view._preview_volume_delta(80)
        self.assertEqual(view.vol_slider.value(), 100)
        view._preview_volume_delta(-150)
        self.assertEqual(view.vol_slider.value(), 0)

    def test_ack_updates_mixer_snapshot_and_respects_pending_queue(self):
        scope = ('mixer', 'chrome.exe', 'Chrome', 'Video', 'Channel')
        view = _FakeView(scope, vol=50, mixer_snap=(scope, 50, True, time.monotonic() - 1.0))
        view._preview_volume_delta(5)
        view._preview_volume_delta(5)  # goal = 60

        # Still more volume commands in flight -> keep _vol_hold so slider does not snap back
        view._local_transport = NS(has_pending=lambda *kinds: True)
        self.assertFalse(view._apply_acknowledged_volume_ui(scope, 55))
        self.assertEqual(view._mixer_snapshot[0], scope)
        self.assertEqual(view._mixer_snapshot[1], 55)
        self.assertIs(view._mixer_snapshot[2], True)
        self.assertIsNotNone(view._vol_hold)
        self.assertEqual(view._vol_hold.goal, 60)
        self.assertEqual(view.vol_slider.value(), 60)

        # Queue drained -> clear _vol_hold and apply confirmed value immediately
        view._local_transport = NS(has_pending=lambda *kinds: False)
        self.assertTrue(view._apply_acknowledged_volume_ui(scope, 61))
        self.assertIsNone(view._vol_hold)
        self.assertEqual(view._mixer_snapshot[1], 61)
        self.assertEqual(view.vol_slider.value(), 61)
        self.assertEqual(view.card_vol_slider.value(), 61)
        self.assertEqual(view.strip_vol_slider.value(), 61)
        self.assertEqual(view.vol_lbl.text(), '61%')

    def test_fast_scroll_stale_ack_never_snaps_slider_back_and_final_ack_always_shows(self):
        scope = ('mixer', 'chrome.exe', 'Chrome', 'Video', 'Channel')
        view = _FakeView(scope, vol=50, mixer_snap=(scope, 50, False, time.monotonic()))
        for _ in range(6):
            view._preview_volume_delta(5)
        self.assertEqual(view.vol_slider.value(), 80)
        self.assertEqual(view._last_volume_badge[0], 80)

        # Intermediate ACK arrives while more commands are pending -> suppressed
        view._local_transport = NS(has_pending=lambda *kinds: True)
        self.assertFalse(view._apply_acknowledged_volume_ui(scope, 60, 'Chrome'))
        self.assertEqual(view._vol_hold.goal, 80)
        self.assertEqual(view.vol_slider.value(), 80)
        self.assertEqual(view._last_volume_badge[0], 80)

        # Transport is completely idle -> final settled value ALWAYS updates slider and badge
        # even if backend clamped/reported a value different from optimistic preview (e.g. 75 vs 80)
        view._local_transport = NS(has_pending=lambda *kinds: False)
        self.assertTrue(view._apply_acknowledged_volume_ui(scope, 75, 'Chrome'))
        self.assertIsNone(view._vol_hold)
        self.assertEqual(view.vol_slider.value(), 75)
        self.assertEqual(view._last_volume_badge[0], 75)

    def test_volume_hud_badge_qt_headless(self):
        from qt_compat.QtCore import Qt
        from qt_compat.QtWidgets import QApplication, QWidget
        from hud_widgets import VolumeHudBadge
        app = QApplication.instance() or QApplication([])
        anchor = QWidget()
        anchor.resize(280, 44)
        anchor.move(100, 100)
        badge = VolumeHudBadge(None)
        try:
            self.assertTrue(bool(badge.windowFlags() & Qt.WindowType.WindowTransparentForInput))
            self.assertTrue(badge.testAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating))
            self.assertEqual((badge.width(), badge.height()), (168, 36))
            for v in (50, 55, 60, 75, 90):
                badge.show_volume(anchor, v, subtitle='Chrome', theme=THEMES['tokyo_night'], duration_ms=1500)
                self.assertEqual(badge._vol, v)
                self.assertEqual((badge.width(), badge.height()), (168, 36))
            self.assertTrue(badge.isVisible())
            badge.hide()
            self.assertFalse(badge.isVisible())
        finally:
            for obj in (badge, anchor):
                try:
                    obj.close()
                except RuntimeError:
                    pass
        _ = app

    def test_rejected_volume_suppressed_while_newer_command_pending(self):
        scope = ('mixer', 'chrome.exe', 'Chrome', 'Video', 'Channel')
        view = _FakeView(scope, vol=50, mixer_snap=(scope, 50, False, time.monotonic()))
        view._last_local_volume_route = (scope, 'Микшер браузера (Windows)')
        view._preview_volume_delta(10)
        view._local_transport = NS(has_pending=lambda *kinds: True)
        self.assertFalse(view._handle_rejected_volume_ui())
        self.assertIsNotNone(view._vol_hold)
        self.assertEqual(view._last_local_volume_route, (scope, 'Микшер браузера (Windows)'))

        view._local_transport = NS(has_pending=lambda *kinds: False)
        self.assertTrue(view._handle_rejected_volume_ui())
        self.assertIsNone(view._vol_hold)
        self.assertEqual(view._last_local_volume_route, (None, None))

    def test_stale_mixer_poll_never_overwrites_newer_ack_snapshot(self):
        scope = ('mixer', 'chrome.exe', 'Chrome', 'Video', 'Channel')
        view = _FakeView(scope, vol=50, mixer_snap=(scope, 50, False, time.monotonic() - 1.0))
        view._local_transport = NS(has_pending=lambda *kinds: False)
        self.assertTrue(view._apply_acknowledged_volume_ui(scope, 75, 'Chrome'))
        ack_time = view._mixer_snapshot[3]
        self.assertEqual(view._mixer_snapshot[1], 75)
        self.assertEqual(view._last_confirmed_vol[:2], (scope, 75))

        # Simulate stale background poll read started 0.3s before ACK
        stale_read = (50, False, ack_time - 0.3)
        cur_snap = view._mixer_snapshot
        if cur_snap[0] != scope or cur_snap[3] is None or stale_read[2] >= cur_snap[3]:
            view._mixer_snapshot = (scope, *stale_read)
        self.assertEqual(view._mixer_snapshot[1], 75)

        # Next wheel tick advances cleanly from 75 -> 80 (never drops to 55)
        view._preview_volume_delta(5)
        self.assertEqual(view.vol_slider.value(), 80)
        self.assertEqual(view._last_volume_badge[0], 80)

        # Verify the real guard exists in hud_state_view.py
        sv_src = (ROOT / 'hud_state_view.py').read_text(encoding='utf-8')
        self.assertIn('result[1][2]>=cur_snap[3]', sv_src)
        self.assertIn('not self._has_pending_volume()', sv_src)

    def test_same_batch_intermediate_volume_result_is_suppressed(self):
        scope = ('mixer', 'chrome.exe', 'Chrome', 'Video', 'Channel')
        view = _FakeView(scope, vol=50, mixer_snap=(scope, 50, False, time.monotonic()))
        view._local_transport = NS(has_pending=lambda *kinds: False)
        for _ in range(6):
            view._preview_volume_delta(5)
        self.assertEqual(view.vol_slider.value(), 80)
        self.assertEqual(view._last_volume_badge[0], 80)

        # Even if queue looks drained, another volume result in the same take() batch suppresses snap-back
        self.assertFalse(view._apply_acknowledged_volume_ui(scope, 60, 'Chrome', has_more=True))
        self.assertEqual(view.vol_slider.value(), 80)
        self.assertEqual(view._last_volume_badge[0], 80)
        self.assertFalse(view._handle_rejected_volume_ui(has_more=True))
        self.assertIsNotNone(view._vol_hold)
        self.assertEqual(view.vol_slider.value(), 80)

    def test_rejected_local_volume_clears_vol_hold_and_requests_sync(self):
        src = (ROOT / 'nathud.pyw').read_text(encoding='utf-8')
        tree = ast.parse(src)
        fn = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == '_consume_local_results')
        scheduled = []
        fake_timer = NS(singleShot=lambda ms, cb: scheduled.append((ms, cb)))
        ns = {
            'logger': Mock(),
            'is_browser': lambda app_id: False,
            'fmt_time': lambda s: '0:00',
            'QTimer': fake_timer,
        }
        exec(compile(ast.Module(body=[fn], type_ignores=[]), 'nathud.pyw', 'exec'), ns)
        target = ('mixer', 'chrome.exe', 'Chrome', 'T', 'A')
        bad_result = NS(token=1, target=target, kind='volume_delta', status='unconfirmed', value=None)
        gui = NS(
            _local_transport=NS(select=Mock(), take=lambda: [bad_result]),
            _relative_intent=Mock(),
            _last_local_volume_route=(target, 'Микшер браузера (Windows)'),
            _vol_hold=PendingValue.create(target, 70, time.monotonic()),
            _show_temp_cube_status=Mock(),
            _sync_state=Mock(),
        )
        ns['_consume_local_results'](gui, target)
        self.assertIsNone(gui._vol_hold)
        self.assertEqual(gui._last_local_volume_route, (None, None))
        gui._relative_intent.clear.assert_called_once()
        self.assertEqual(len(scheduled), 1)
        self.assertEqual(scheduled[0][0], 0)
        self.assertIs(scheduled[0][1], gui._sync_state)

    def test_mpv_stale_poller_never_snaps_slider_back_after_ack(self):
        from qt_compat.QtWidgets import QApplication
        app = QApplication.instance() or QApplication([])
        scope = ('mpv', r'\\.\pipe\mpvserver-1', 'song.flac', ('p', 1))
        view = _FakeView(scope, vol=50, mpv_vol=50)
        view._local_transport = NS(has_pending=lambda *kinds: False)
        now = time.monotonic()
        view._preview_volume_delta(30)  # 50 -> 80
        self.assertEqual(view.vol_slider.value(), 80)
        # ACK clears _vol_hold and records _last_confirmed_vol
        self.assertTrue(view._apply_acknowledged_volume_ui(scope, 80, 'MPV'))
        ack_ts = view._last_confirmed_vol[2]
        self.assertIsNone(view._vol_hold)
        # Stale poll with updated_at BEFORE ack_ts must NOT snap back to 50
        stale_v, stale_obs = view._confirmed_volume_override(scope, 50, ack_ts - 0.2, ack_ts + 0.05)
        self.assertEqual(stale_v, 80)
        self.assertEqual(stale_obs, ack_ts)
        # Fresh poll AFTER ack_ts takes over cleanly
        fresh_v, fresh_obs = view._confirmed_volume_override(scope, 79, ack_ts + 0.2, ack_ts + 0.25)
        self.assertEqual(fresh_v, 79)
        self.assertEqual(fresh_obs, ack_ts + 0.2)
        # Different scope never inherits override
        other_v, _ = view._confirmed_volume_override(('mpv', 'other', 'x', 2), 40, ack_ts - 0.2, ack_ts + 0.05)
        self.assertEqual(other_v, 40)

    def test_browser_inflight_volume_holds_preview_until_settled(self):
        scope = ('remote', 'browser', 1, 's1|html:1')
        view = _FakeView(scope, vol=50)
        view._browser_volume_ids = {'cmd-1', 'cmd-2'}
        view.remote_mgr = NS(last_snapshot=NS(timestamp=time.monotonic() - 0.1))
        view._preview_volume_delta(10, current_override=50)
        self.assertTrue(view._has_pending_browser_volume())
        self.assertEqual(view._vol_hold.goal, 60)
        # Intermediate heartbeat with lagging volume and observed_at=None must NOT clear _vol_hold
        disp, hold = view._vol_hold.display(scope, 55, time.monotonic(), None if view._has_pending_browser_volume() else time.monotonic(), tolerance=1.)
        self.assertEqual(disp, 60)
        self.assertIsNotNone(hold)
        # Once settled, newer _last_confirmed_vol protects against stale snapshot
        view._browser_volume_ids.clear()
        self.assertFalse(view._has_pending_browser_volume())
        ack_ts = time.monotonic()
        view._last_confirmed_vol = (scope, 60, ack_ts)
        view._vol_hold = None
        view.remote_mgr = NS(last_snapshot=NS(timestamp=ack_ts - 0.3))
        # Next wheel tick starts from 60, not stale 50
        view._preview_volume_delta(5, current_override=50)
        self.assertEqual(view._vol_hold.goal, 65)

    def test_mixer_popover_wheel_write_hold_prevents_poll_snapback(self):
        from hud_mixer_popover import AudioMixerWidget
        fake = NS(_vol_write_hold={})
        fake._vol_write_hold['_master'] = (75, time.monotonic() + 0.65)
        # Lagging backend poll (50) is held at 75
        self.assertEqual(AudioMixerWidget._effective_polled_volume(fake, '_master', 50), 75)
        self.assertIn('_master', fake._vol_write_hold)
        # Matching backend poll (74 within ±1) releases hold cleanly
        self.assertEqual(AudioMixerWidget._effective_polled_volume(fake, '_master', 74), 74)
        self.assertNotIn('_master', fake._vol_write_hold)
        # Expired hold always returns reported value
        fake._vol_write_hold['_master'] = (80, time.monotonic() - 0.1)
        self.assertEqual(AudioMixerWidget._effective_polled_volume(fake, '_master', 42), 42)
        self.assertNotIn('_master', fake._vol_write_hold)

    def test_seek_click_on_hovered_slider_suppresses_center_toast_and_delta_anchors_on_slider(self):
        from qt_compat.QtWidgets import QApplication
        app = QApplication.instance() or QApplication([])
        scope = ('mpv', r'\\.\pipe\mpvserver-1', 'song.flac', ('p', 1))
        view = _FakeView(scope, vol=50, mpv_vol=50)
        view._local_transport = NS(has_pending=lambda *kinds: False)
        view.stack = NS(currentIndex=lambda: 3)
        view.cfg = {'feedback_ms': 2500}
        view.ui = lambda s: s
        view._show_temp_cube_status = Mock()
        sl = NS(
            underMouse=lambda: True,
            isSliderDown=lambda: False,
            _hover_tip_active=True,
            width=lambda: 200,
            maximum=lambda: 180,
            minimum=lambda: 0,
            show_value_tooltip=Mock(return_value=True),
        )
        view.strip_seek_slider = sl
        # Click/drag on hovered slider: suppress center toast AND do not overwrite hover tooltip
        self.assertFalse(view._handle_seek_feedback('seek', 42.0, has_more=False))
        view._show_temp_cube_status.assert_not_called()
        sl.show_value_tooltip.assert_not_called()
        # seek_delta (Shift+Wheel / hotkey): anchor tooltip on the seek bar, never center toast
        self.assertTrue(view._handle_seek_feedback('seek_delta', 47.0, has_more=False))
        view._show_temp_cube_status.assert_not_called()
        sl.show_value_tooltip.assert_called_once()
        # Intermediate result in same batch: suppressed
        sl.show_value_tooltip.reset_mock()
        self.assertFalse(view._handle_seek_feedback('seek_delta', 52.0, has_more=True))
        sl.show_value_tooltip.assert_not_called()

    def test_optimistic_seek_preview_stale_poll_shield_and_stable_strip_width(self):
        from qt_compat.QtCore import QEvent, QPoint, QPointF, Qt
        from qt_compat.QtGui import QHelpEvent, QMouseEvent
        from qt_compat.QtWidgets import QApplication, QLabel
        from hud_widgets import ClickSlider
        import hud_layouts

        from qt_compat.QtWidgets import QApplication
        app = QApplication.instance() or QApplication([])
        scope = ('mpv', r'\\.\pipe\mpvserver-1', 'song.flac', ('p', 1))
        view = _FakeView(scope, vol=50, mpv_vol=50)
        view._local_transport = NS(has_pending=lambda *kinds: False)
        view._timeline_pos = 30.0
        view._timeline_duration = 180.0
        view._seeking = False
        view._temp_status = None
        view.stack = NS(currentIndex=lambda: 3)
        view.cfg = {'feedback_ms': 2500}
        view.ui = lambda s: s
        view._show_temp_cube_status = Mock()
        view.cur_time_lbl = QLabel('0:30')
        view.strip_time_lbl = QLabel('0:30 / 3:00')
        recorded_strip = []
        view._set_strip_time = lambda s: recorded_strip.append(s)

        # Rapid Shift+Wheel ticks advance optimistically without snapping back
        view._preview_seek_delta(5.0)
        view._preview_seek_delta(5.0)
        self.assertEqual(view._seek_hold.goal, 40.0)
        self.assertEqual(view.cur_time_lbl.text(), '0:40')
        self.assertEqual(recorded_strip[-1], '0:40 / 3:00')

        # ACK holds while more seek commands pending, then settles cleanly
        self.assertFalse(view._handle_seek_feedback('seek_delta', 35.0, has_more=True))
        self.assertIsNotNone(view._seek_hold)
        self.assertTrue(view._handle_seek_feedback('seek_delta', 40.0, has_more=False))
        self.assertIsNone(view._seek_hold)
        ack_ts = view._last_confirmed_seek[2]

        # Stale poll timestamp BEFORE ACK must NOT snap timecode backward
        sp, so = view._confirmed_seek_override(scope, 30.0, ack_ts - 0.25, ack_ts + 0.05)
        self.assertEqual(sp, 40.0)
        self.assertEqual(so, ack_ts)
        # Fresh poll AFTER ACK takes over cleanly
        fp, fo = view._confirmed_seek_override(scope, 41.0, ack_ts + 0.3, ack_ts + 0.35)
        self.assertEqual(fp, 41.0)
        self.assertEqual(fo, ack_ts + 0.3)

        # Strip time label width is identical across proportional digits (1:11 vs 1:28)
        fake_strip = NS(
            cfg={'btn_visible_help': True, 'right_click_action': 'menu', 'show_cover_art': False, 'btn_visible_cover': True, 'btn_visible_source': True},
            width=lambda: 340,
            height=lambda: 48,
            _taskbar_widget_active=lambda: False,
            strip_time_lbl=QLabel(),
        )
        hud_layouts.HudLayouts._set_strip_time(fake_strip, '1:11 / 3:11', 340, 48)
        w1 = fake_strip.strip_time_lbl.width()
        hud_layouts.HudLayouts._set_strip_time(fake_strip, '1:28 / 3:48', 340, 48)
        w2 = fake_strip.strip_time_lbl.width()
        self.assertEqual(w1, w2)

        # Delayed QEvent.Type.ToolTip must not overwrite active show_value_tooltip; mouseMove clears guard
        sl = ClickSlider(Qt.Orientation.Horizontal)
        sl.setRange(0, 180)
        sl.resize(200, 14)
        sl.set_hover_formatter(lambda v, _lo, _hi: f'{int(v)}s')
        self.assertTrue(sl.show_value_tooltip(45, text='Перемотка: 0:45', duration_ms=1500))
        self.assertEqual(sl._last_hover_tip[1], 'Перемотка: 0:45')
        ev_tt = QHelpEvent(QEvent.Type.ToolTip, QPoint(10, 5), QPoint(100, 100))
        self.assertTrue(sl.event(ev_tt))
        self.assertEqual(sl._last_hover_tip[1], 'Перемотка: 0:45')
        ev_mv = QMouseEvent(QEvent.Type.MouseMove, QPointF(100, 5), QPointF(200, 100), Qt.MouseButton.NoButton, Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier)
        sl.mouseMoveEvent(ev_mv)
        self.assertEqual(sl._value_tip_until, 0.0)
        sl.deleteLater()
        app.processEvents()


class TestTooltipStylesheetScoping(unittest.TestCase):
    def test_build_tooltip_stylesheet_uses_theme_text_color(self):
        css = build_tooltip_stylesheet(THEMES['tokyo_night'])
        self.assertIn('QToolTip', css)
        self.assertIn(f"color: {THEMES['tokyo_night']['text']};", css)
        self.assertIn(f"background-color: {THEMES['tokyo_night']['surface']};", css)

    @staticmethod
    def _unscoped_color_strings(path, func_names=None):
        tree = ast.parse(path.read_text(encoding='utf-8'), filename=str(path))
        scopes = []
        if func_names:
            for node in ast.walk(tree):
                if isinstance(node, ast.FunctionDef) and node.name in func_names:
                    scopes.append(node)
        else:
            scopes.append(tree)
        bad = []
        for scope in scopes:
            for node in ast.walk(scope):
                if not isinstance(node, ast.Call):
                    continue
                is_direct_css = (
                    isinstance(node.func, ast.Attribute) and node.func.attr == 'setStyleSheet' and node.args
                )
                is_write_css = (
                    isinstance(node.func, ast.Name) and node.func.id == 'write_if_changed'
                    and len(node.args) >= 4
                    and isinstance(node.args[2], ast.Constant)
                    and node.args[2].value == 'setStyleSheet'
                )
                if not (is_direct_css or is_write_css):
                    continue
                arg = node.args[0] if is_direct_css else node.args[3]
                if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                    text = arg.value
                elif isinstance(arg, ast.JoinedStr):
                    text = ''.join(p.value for p in arg.values if isinstance(p, ast.Constant) and isinstance(p.value, str))
                else:
                    continue
                if 'color:' not in text:
                    continue
                if '{' not in text:
                    bad.append((path.name, node.lineno, text.strip()))
        return bad

    def test_no_unscoped_inline_color_stylesheets_leak_to_qtooltip(self):
        bad = []
        bad.extend(self._unscoped_color_strings(ROOT / 'hud_layouts.py'))
        bad.extend(self._unscoped_color_strings(ROOT / 'hud_state_view.py'))
        bad.extend(self._unscoped_color_strings(ROOT / 'hud_widgets.py'))
        bad.extend(self._unscoped_color_strings(ROOT / 'nathud.pyw', func_names={'_update_star_btn'}))
        self.assertEqual(bad, [])

        # Dynamic css variables inside _render_ab_loop / _render_repeat_rate / _update_star_btn
        sv_src = (ROOT / 'hud_state_view.py').read_text(encoding='utf-8')
        self.assertIn('css = f"QPushButton {{ background: {bg}; color: {accent};', sv_src)
        self.assertIn('css=f"QPushButton {{ background: {bg}; color: {color};', sv_src)
        nw_src = (ROOT / 'nathud.pyw').read_text(encoding='utf-8')
        self.assertIn("style=f'QPushButton {{ color: {col}; font-size: 13px; }}'", nw_src)
        self.assertIn("style=f'QPushButton {{ background: transparent; color: {col}; font-size: 14px; }}'", nw_src)


if __name__ == '__main__':
    unittest.main()
