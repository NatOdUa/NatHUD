"""Artwork regression contracts; no player, Windows credentials, or network needed."""
import ast
import asyncio
from collections import OrderedDict
from dataclasses import dataclass, replace
from pathlib import Path
from types import SimpleNamespace
import time
import unittest
from unittest.mock import Mock

from artwork_support import (browser_artwork_key, fetch_youtube_thumbnail,
                             matches_local_track, read_matching_local_art,
                             MAX_YOUTUBE_BYTES)
@dataclass(frozen=True)
class Snapshot:
    target_id: str
    connection_state: str = 'ready'
    session_id: str = ''
    title: str = ''
    is_stale: bool = False


VID = 'dQw4w9WgXcQ'
OTHER = 'jNQXAC9IVRw'
DEV = SimpleNamespace(protocol='browser', stable_id='browser:paired-tab')
SNAP = Snapshot(DEV.stable_id, connection_state="ready",
                     session_id='doc|' + VID, title='Current video')
STATE = dict(protocol=2, session='doc', track=VID, title=SNAP.title)
LOCAL = dict(has_session=True, app_id='org.jeffvli.feishin', title='Song', artist='Artist',
             album='Album', duration=180)
JPEG = b'\xff\xd8\xfffake-jpeg\xff\xd9'


class BrowserArtwork(unittest.TestCase):
    def test_exact_pair(self):
        self.assertEqual(browser_artwork_key(SNAP, DEV, STATE), ('youtube', 'doc', VID))

    def test_reject_stale_ad_and_wrong_tab(self):
        for snap, dev, state in [
            (replace(SNAP, is_stale=True), DEV, STATE),
            (replace(SNAP, connection_state="offline"), DEV, STATE),
            (replace(SNAP, target_id='other'), DEV, STATE),
            (SNAP, SimpleNamespace(protocol='cast',stable_id=DEV.stable_id), STATE),
            (SNAP, DEV, None),
            (SNAP, DEV, dict(STATE, protocol=1)),
            (SNAP, DEV, dict(STATE, session='other')),
            (SNAP, DEV, dict(STATE, track=OTHER)),
            (SNAP, DEV, dict(STATE, title='Old video')),
            (replace(SNAP, session_id='doc|https://bad.test'), DEV, dict(STATE, track='https://bad.test')),
        ]:
            with self.subTest(snap=snap, state=state):
                self.assertIsNone(browser_artwork_key(snap, dev, state))

    def _http(self, chunks=(JPEG,), status=200, mime='image/jpeg', length=None):
        response = Mock(status_code=status, headers={'Content-Type': mime})
        if length is not None:
            response.headers['Content-Length'] = str(length)
        response.iter_content.return_value = iter(chunks)
        http = Mock()
        http.get.return_value.__enter__ = Mock(return_value=response)
        http.get.return_value.__exit__ = Mock(return_value=False)
        factory = Mock()
        factory.return_value.__enter__ = Mock(return_value=http)
        factory.return_value.__exit__ = Mock(return_value=False)
        return factory, http

    def test_fixed_origin_and_no_redirect(self):
        factory, http = self._http()
        self.assertEqual(fetch_youtube_thumbnail(VID, factory), JPEG)
        self.assertFalse(http.trust_env)
        args, kwargs = http.get.call_args
        self.assertEqual(args[0], 'https://i.ytimg.com/vi/' + VID + '/hqdefault.jpg')
        self.assertFalse(kwargs['allow_redirects'])
        self.assertTrue(kwargs['stream'])
        self.assertNotIn('auth', kwargs)
        self.assertNotIn('cookies', kwargs)

    def test_bad_id_never_requests_any_url(self):
        factory, http = self._http()
        for value in ('../a', 'http://127.0.0.1/', 'a'*12, None):
            self.assertIsNone(fetch_youtube_thumbnail(value, factory))
        factory.assert_not_called()

    def test_reject_redirect_oversize_nonimage(self):
        for kwargs in (dict(status=302), dict(mime='text/html'),
                       dict(length=MAX_YOUTUBE_BYTES+1), dict(chunks=(b'x'*(MAX_YOUTUBE_BYTES+1),)),
                       dict(chunks=(b'<html>',)), dict(chunks=(b'\xff\xd8\xfftruncated',))):
            with self.subTest(kwargs=list(kwargs)):
                factory, _ = self._http(**kwargs)
                self.assertIsNone(fetch_youtube_thumbnail(VID, factory))


class LocalArtwork(unittest.TestCase):
    def test_match_exact_feishin_track(self):
        self.assertTrue(matches_local_track(LOCAL, ' Song ', 'ARTIST', '', 181))
        self.assertTrue(matches_local_track(LOCAL, 'Song', '', 'Album', 180))

    def test_reject_cross_source_and_ambiguous_metadata(self):
        for state in (dict(LOCAL, app_id='chrome.exe'), dict(LOCAL, title='Song 2'),
                      dict(LOCAL, artist='Other'), dict(LOCAL, album='Other'),
                      dict(LOCAL, duration=190), dict(LOCAL, has_session=False)):
            self.assertFalse(matches_local_track(state, 'Song', 'Artist', 'Album', 180))
        self.assertFalse(matches_local_track(LOCAL, 'Song', '', '', 180))

    def _session(self, aid='feishin.exe'):
        props = SimpleNamespace(title='Song', artist='Artist', album_title='Album', thumbnail=object())
        async def get_props():
            return props
        return SimpleNamespace(source_app_user_model_id=aid, try_get_media_properties_async=get_props,
                               get_timeline_properties=lambda:SimpleNamespace(end_time=SimpleNamespace(total_seconds=lambda:180))), props

    def test_nonselected_smtc_and_ambiguity(self):
        local, _ = self._session()
        browser, _ = self._session('chrome.exe')
        async def read(_): return JPEG
        manager = SimpleNamespace(get_sessions=lambda:[browser, local])
        fetch = lambda: asyncio.run(read_matching_local_art(manager, read, 'Song', 'Artist', 'Album', 180))
        self.assertEqual(fetch(), JPEG)
        other, _ = self._session('mpv.exe')
        manager.get_sessions = lambda:[local, other]
        self.assertIsNone(fetch())

    def test_track_changes_during_thumbnail_read(self):
        session, props = self._session()
        async def read(_):
            props.title = 'Next Song'
            return JPEG
        manager = SimpleNamespace(get_sessions=lambda:[session])
        self.assertIsNone(asyncio.run(read_matching_local_art(manager, read, 'Song', 'Artist', 'Album', 180)))


# Execute the real GUI controller method with fake image/label primitives, not a
# rewritten algorithm. Live Qt/WinSDK rendering remains a separate Windows gate.
class RenderArtwork(unittest.TestCase):
    def setUp(self):
        root = Path(__file__).resolve().parents[1]
        module = ast.parse((root/'nathud.pyw').read_text(encoding='utf-8'))
        method = next(n for n in ast.walk(module) if isinstance(n, ast.FunctionDef) and n.name=='_sync_cover_art')
        decoder = Mock(side_effect=lambda data:SimpleNamespace(isNull=lambda:data==b'bad', toImage=lambda:data))
        env = dict(time=time, decode_bounded_cover=decoder, extract_dominant_color=lambda data:data,
                   make_rounded_pixmap=lambda pix,size,radius,dpr:pix.toImage(),
                   create_default_cover_pixmap=lambda *args:'default')
        strip = next(n for n in ast.walk(module) if isinstance(n, ast.FunctionDef) and n.name=='_sync_strip_artwork')
        exec(compile(ast.Module(body=[method, strip], type_ignores=[]), '<actual HUD>', 'exec'), env)
        self.sync = env['_sync_cover_art']
        self.strip = env['_sync_strip_artwork']
        self.decoder = decoder
        self.hud = SimpleNamespace(_cover_cache=OrderedDict(), _cover_retry=OrderedDict(),
            _cover_job=Mock(), _current_cover_key=None, _current_full_pixmap=None,
            cover_lbl=Mock(), card_cover_lbl=Mock(), devicePixelRatioF=lambda:1.0, _update_ambient_glow=Mock())
        self.hud.cover_lbl.width.return_value=44
        self.hud.card_cover_lbl.width.return_value=160
        self.hud._cover_job.take.return_value=None

    def apply(self, *candidates):
        self.sync(self.hud, candidates)

    def test_late_result_not_rendered_after_source_change(self):
        self.apply(('a', b'old', None, ()))
        self.hud._cover_job.take.return_value=('a', b'late')
        self.decoder.reset_mock()
        self.apply(('b', None, Mock(), ()))
        self.decoder.assert_not_called()
        self.assertIsNone(self.hud._current_cover_key)
        self.assertIsNone(self.hud._current_full_pixmap)
        self.hud.cover_lbl.setPixmap.assert_called_with('default')
        self.hud._update_ambient_glow.assert_called_with(None)

    def test_preferred_native_result_replaces_fallback(self):
        native, fallback = ('nav', None, Mock(), ()), ('local', b'fallback', None, ())
        self.apply(native, fallback)
        self.assertEqual(self.hud._current_cover_key, 'local')
        self.hud._cover_job.take.return_value=('nav', b'native')
        self.apply(native, fallback)
        self.assertEqual(self.hud._current_cover_key, 'nav')
        self.hud.cover_lbl.setPixmap.assert_called_with(b'native')

    def test_invalid_thumbnail_clears_stale_and_throttles_retry(self):
        self.apply(('old', b'old', None, ()))
        self.apply(('bad', b'bad', None, ()))
        self.assertIsNone(self.hud._current_cover_key)
        self.decoder.reset_mock()
        self.apply(('bad', b'bad', None, ()))
        self.decoder.assert_not_called()

    def test_cached_decode_not_repeated_and_recovery_on_return(self):
        self.apply(('a', b'first', None, ()))
        self.apply()
        self.decoder.reset_mock()
        self.apply(('a', b'first', None, ()))
        self.decoder.assert_not_called()
        self.hud.cover_lbl.setPixmap.assert_called_with(b'first')

    def test_strip_reuses_existing_slot_and_preserves_icon_fallback(self):
        self.hud.cfg = {}
        self.hud.stack = SimpleNamespace(currentIndex=lambda:3)
        label = self.hud.strip_icon_lbl = Mock()
        label.isVisible.return_value=True
        label.width.return_value=18
        label.height.return_value=18
        label.text.return_value=''
        self.apply(('a', b'cover', None, ()))
        self.strip(self.hud, 'source')
        label.setPixmap.assert_called_once_with(b'cover')
        label.setFixedSize.assert_not_called()
        self.strip(self.hud, 'source')
        label.setPixmap.assert_called_once()
        self.hud.cfg['show_cover_art'] = False
        self.strip(self.hud, 'source')
        label.setText.assert_called_once_with('source')

    def test_cache_bounded(self):
        for index in range(30):
            self.apply((index, b'image', None, ()))
        self.assertEqual(len(self.hud._cover_cache),24)
        for index in range(140):
            self.apply(('bad'+str(index), b'bad', None, ()))
        self.assertEqual(len(self.hud._cover_retry),128)

    def test_progressive_cover_retry_backoff(self):
        fake_now = [100.0]
        root = Path(__file__).resolve().parents[1]
        module = ast.parse((root/'nathud.pyw').read_text(encoding='utf-8'))
        method = next(n for n in ast.walk(module) if isinstance(n, ast.FunctionDef) and n.name=='_sync_cover_art')
        decoder = Mock(side_effect=lambda data:SimpleNamespace(isNull=lambda:data==b'bad', toImage=lambda:data))
        env = dict(time=SimpleNamespace(monotonic=lambda: fake_now[0]), decode_bounded_cover=decoder,
                   extract_dominant_color=lambda data:data, make_rounded_pixmap=lambda pix,size,radius,dpr:pix.toImage(),
                   create_default_cover_pixmap=lambda *args:'default')
        exec(compile(ast.Module(body=[method], type_ignores=[]), '<actual HUD>', 'exec'), env)
        sync = env['_sync_cover_art']
        hud = SimpleNamespace(_cover_cache=OrderedDict(), _cover_retry=OrderedDict(),
            _cover_job=Mock(), _current_cover_key=None, _current_full_pixmap=None,
            cover_lbl=Mock(), card_cover_lbl=Mock(), devicePixelRatioF=lambda:1.0, _update_ambient_glow=Mock())
        hud.cover_lbl.width.return_value = 44
        hud.card_cover_lbl.width.return_value = 160
        hud._cover_job.take.return_value = None

        # Escalates 1.0 -> 2.5 -> 6.0 -> 20.0s instead of locking out for 30s on first miss
        for expected_delay, attempt in ((1.0, 1), (2.5, 2), (6.0, 3), (20.0, 4)):
            sync(hud, [('k', b'bad', None, ())])
            retry_at, cnt = hud._cover_retry['k']
            self.assertEqual(cnt, attempt)
            self.assertAlmostEqual(retry_at - fake_now[0], expected_delay, places=2)
            # Immediate retry stays throttled
            decoder.reset_mock()
            sync(hud, [('k', b'bad', None, ())])
            decoder.assert_not_called()
            # Advancing past delay allows retry
            fake_now[0] += expected_delay + 0.01


class ArtworkOverhaulV23112(unittest.TestCase):
    def test_make_rounded_pixmap_keeps_chrome_150x83_cover_and_rejects_tiny(self):
        from qt_compat.QtGui import QColor, QPixmap
        from qt_compat.QtWidgets import QApplication
        import hud_render

        QApplication.instance() or QApplication([])
        src = QPixmap(150, 83)
        src.fill(QColor(220, 40, 60))
        for sz, dpr in ((180, 1.0), (180, 1.5), (68, 1.0)):
            out = hud_render.make_rounded_pixmap(src, sz, 6, dpr)
            self.assertFalse(out.isNull())
            img = out.toImage()
            c = img.pixelColor(img.width() // 2, img.height() // 2)
            self.assertGreater(c.red(), 180, f'Expected real red artwork at {sz}@{dpr}, got {c.name()}')
            self.assertLess(c.blue(), 100)

        tiny = QPixmap(16, 16)
        tiny.fill(QColor(220, 40, 60))
        fallback = hud_render.make_rounded_pixmap(tiny, 68, 6, 1.0)
        fc = fallback.toImage().pixelColor(4, fallback.toImage().height() // 2)
        self.assertLess(fc.red() - fc.blue(), 40)

    def test_local_track_matching_normalizes_artists_and_optional_smtc_duration(self):
        from feishin_remote import native_song_matches
        self.assertTrue(matches_local_track(
            dict(LOCAL, artist='Artist A, Artist B', duration=0),
            'Song', 'Artist A; Artist B', 'Album', 180,
        ))
        self.assertTrue(matches_local_track(
            dict(LOCAL, artist='', album='Album', duration=0),
            'Song', '', 'Album', 180,
        ))
        self.assertFalse(matches_local_track(
            dict(LOCAL, artist='', album='Other', duration=0),
            'Song', '', 'Album', 180,
        ))
        self.assertFalse(matches_local_track(
            dict(LOCAL, artist='Artist A, Artist B', duration=190),
            'Song', 'Artist A; Artist B', 'Album', 180,
        ))
        self.assertFalse(matches_local_track(
            dict(LOCAL, artist='', album='', duration=0),
            'Song', '', '', 180,
        ))
        self.assertTrue(native_song_matches(
            {'song': {'name': 'Song', 'artistName': 'Artist A, Artist B'}},
            {'title': 'Song', 'artist': 'Artist A; Artist B'},
            'Song',
        ))
        self.assertFalse(native_song_matches(
            {'song': {'name': 'Song', 'artistName': 'Other Artist'}},
            {'title': 'Song', 'artist': 'Artist A; Artist B'},
            'Song',
        ))

    def test_fetch_feishin_remote_art_relative_same_origin_and_guard(self):
        from artwork_support import fetch_feishin_remote_art
        png = b'\x89PNG\r\n\x1a\n' + b'\x00' * 16
        resp = Mock(status_code=200, headers={'Content-Type': 'image/png', 'Content-Length': str(len(png))})
        resp.iter_content.return_value = iter((png,))
        http = Mock()
        http.get.return_value.__enter__ = Mock(return_value=resp)
        http.get.return_value.__exit__ = Mock(return_value=False)
        factory = Mock()
        factory.return_value.__enter__ = Mock(return_value=http)
        factory.return_value.__exit__ = Mock(return_value=False)

        got = fetch_feishin_remote_art(
            '/rest/getCoverArt.view?id=42',
            'https://music.example.com:8443/rest/stream.view?id=42',
            session_factory=factory,
        )
        self.assertEqual(got, png)
        self.assertEqual(http.get.call_args[0][0], 'https://music.example.com:8443/rest/getCoverArt.view?id=42')

        http.get.reset_mock()
        self.assertIsNone(fetch_feishin_remote_art(
            '//evil.example.com/rest/getCoverArt.view?id=42',
            'https://music.example.com:8443/rest/stream.view?id=42',
            session_factory=factory,
        ))
        http.get.assert_not_called()

    def test_smtc_controller_settle_rechecks_delayed_chrome_thumbnail(self):
        import hashlib
        import smtc_controller
        from unittest.mock import patch

        old_img = b'\x89PNG\r\n\x1a\nOLD_ART'
        new_img = b'\x89PNG\r\n\x1a\nNEW_ART'
        script = [
            ('Track A', old_img),
            ('Track B', old_img),  # Chrome updated title before thumbnail
            ('Track B', new_img),  # Chrome finished updating thumbnail
            ('Track B', new_img),  # Stable afterwards
        ]
        state_holder = {'idx': 0, 'reads': []}

        class _FakeStream:
            def __init__(self, payload):
                self._payload = payload
                self.size = len(payload)
            def close(self): pass

        class _FakeReader:
            def __init__(self, stream): self._s = stream
            async def load_async(self, size): return size
            def read_bytes(self, buf): buf[:] = self._s._payload
            def close(self): pass

        class _FakeThumb:
            def __init__(self, payload): self._p = payload
            async def open_read_async(self):
                state_holder['reads'].append(self._p)
                return _FakeStream(self._p)

        class _FakeSession:
            source_app_user_model_id = 'Chrome'
            def get_playback_info(self):
                return SimpleNamespace(playback_status=1, controls=None, auto_repeat_mode=None, playback_rate=1.0)
            def get_timeline_properties(self):
                return SimpleNamespace(position=SimpleNamespace(total_seconds=lambda: 1.0),
                                       end_time=SimpleNamespace(total_seconds=lambda: 120.0),
                                       start_time=SimpleNamespace(total_seconds=lambda: 0.0),
                                       last_updated_time=None)
            async def try_get_media_properties_async(self):
                t, img = script[min(state_holder['idx'], len(script) - 1)]
                return SimpleNamespace(title=t, artist='Artist', album_title='', thumbnail=_FakeThumb(img))

        ctrl = smtc_controller.SmtcController()
        ctrl._running = True
        sess = _FakeSession()
        fake_mgr = SimpleNamespace(get_sessions=lambda: [sess], get_current_session=lambda: sess)
        async def _fake_request():
            return fake_mgr

        fake_wmc = SimpleNamespace(
            GlobalSystemMediaTransportControlsSessionManager=SimpleNamespace(
                request_async=_fake_request
            ),
            GlobalSystemMediaTransportControlsSessionPlaybackStatus=SimpleNamespace(PLAYING=1, PAUSED=2),
        )
        fake_streams = SimpleNamespace(DataReader=_FakeReader)
        fake_now = [100.0]
        seen_digests = []

        async def _fake_sleep(_dt):
            seen_digests.append((script[min(state_holder['idx'], len(script) - 1)][0], ctrl.get_state().get('thumb_digest')))
            state_holder['idx'] += 1
            fake_now[0] += 1.0
            if state_holder['idx'] >= len(script):
                ctrl._running = False

        with patch.object(smtc_controller, 'HAS_WINSDK', True), \
             patch.object(smtc_controller, 'wmc', fake_wmc), \
             patch.object(smtc_controller, 'streams', fake_streams), \
             patch.object(smtc_controller.asyncio, 'sleep', _fake_sleep), \
             patch.object(smtc_controller.time, 'monotonic', lambda: fake_now[0]):
            asyncio.run(ctrl._worker())

        old_dig = hashlib.sha256(old_img).hexdigest()
        new_dig = hashlib.sha256(new_img).hexdigest()
        self.assertEqual(seen_digests[0][1], old_dig)
        self.assertEqual(seen_digests[1][1], old_dig)
        self.assertEqual(seen_digests[2][1], new_dig)
        self.assertEqual(seen_digests[3][1], new_dig)
        # Exactly 3 reads: Track A (old), Track B first poll (old -> recheck armed), Track B settle poll (new -> stop)
        self.assertEqual(len(state_holder['reads']), 3)


if __name__ == '__main__':
    unittest.main()
