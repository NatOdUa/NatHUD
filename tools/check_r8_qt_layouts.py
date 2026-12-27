"""Real Qt widgets, isolated synthetic media state; no Windows shell acceptance.

Run with QT_SCALE_FACTOR=1, 1.25, 1.5, 2; NATHUD_QT_BINDING=pyside6 optional.
--screenshots PATH saves synthetic fixture screenshots only.
"""
import argparse
import importlib.machinery
import importlib.util
from itertools import combinations
import json
import os
import re
from pathlib import Path
import sys
import tempfile
import threading
import types

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ['NATHUD_DEV_PROFILE'] = '9'
os.environ['NATHUD_NONINTERACTIVE'] = '1'
if sys.platform != 'win32':
    sys.modules['winreg'] = types.ModuleType('winreg')

def assert_geometry(player, widgets):
    from qt_compat.QtCore import QPoint, QRect
    rects = []
    for name, widget in widgets:
        assert widget.isVisible(), (name, 'hidden')
        r = QRect(widget.mapTo(player, QPoint(0, 0)), widget.size())
        assert r.width() > 0 and r.height() > 0 and player.rect().contains(r), (name, r, player.rect())
        rects.append((name, r))
    for (an, a), (bn, b) in combinations(rects, 2):
        assert not a.intersects(b), (an, bn, a, b)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--screenshots', type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='nathud-r8-qt-') as profile:
        # Explicit config path has priority over inherited CLI/env defaults.
        os.environ['NATHUD_CONFIG_DIR'] = profile
        config = Path(profile)/'config.json'
        config.write_text(json.dumps(dict(auto_launch_feishin=False,
            browser_bridge_enabled=False, close_to_tray=False, network_media_enabled=False,
            enable_global_hotkeys=False, remote_bot_enabled=False, enable_smart_watchdog=False,
            offline_lyrics_cache=False)), encoding='utf-8')
        sys.argv = [sys.argv[0], '--profile-config', str(config)]
        loader = importlib.machinery.SourceFileLoader('nathud_layout_fixture', str(ROOT/'nathud.pyw'))
        spec = importlib.util.spec_from_loader(loader.name, loader)
        mod = importlib.util.module_from_spec(spec)
        sys.modules[loader.name] = mod
        loader.exec_module(mod)
        sys.excepthook = sys.__excepthook__
        mod.MpvClient = lambda *_: types.SimpleNamespace(read_snapshot=lambda: {})
        mod.is_autostart_enabled = lambda: False
        mod.SmtcController.start = lambda self: None
        from qt_compat.QtWidgets import QApplication
        from network_remote_manager import NetworkRemoteManager
        from network_media.models import DeviceInfo, MediaSnapshot, ConnectionState, PlaybackState, Capability
        app = QApplication([])
        app.setQuitOnLastWindowClosed(False)
        app.setStyle('Fusion')
        player = mod.NatHUDWindow()
        player.timer.stop()
        player.show()
        try:
            for w, h, page in [(180,240,2),(210,350,2),(240,400,2),(280,44,3),
                               (420,48,3),(838,48,3),(64,30,3),(340,95,0)]:
                player.resize(w,h)
                player._apply_window_geometry()
                app.processEvents()
                assert (player.width(),player.height()) == (w,h)
                assert player.stack.currentIndex() == page
                if page == 2:
                    buttons = [(n,getattr(player,'card_'+n+'_btn')) for n in
                               ('prev','play','next','repeat','star','lyrics','cls')]
                    assert_geometry(player, buttons)
                    assert not hasattr(player,'card_eq_bars')
                elif page == 3:
                    names = ['prev','play','next']
                    if w >= 280:
                        names.extend(('pin','cls'))
                    buttons = [(n,getattr(player,'strip_'+n+'_btn')) for n in names]
                    buttons.append(('seek',player.strip_seek_slider))
                    if w >= 420:
                        buttons.append(('vol',player.strip_vol_slider))
                        for en, eb in player._strip_extras.items():
                            if en == 'mixer' and not player.cfg.get('audio_mixer_enabled', False):
                                assert not eb.isVisible(), (en, 'expected hidden when mixer disabled')
                            elif en == 'dislike' and not player.cfg.get('btn_visible_dislike', False):
                                assert not eb.isVisible(), (en, 'expected hidden when dislike disabled')
                            elif w >= 838:
                                buttons.append((en, eb))
                            elif eb.isVisible():
                                buttons.append((en, eb))
                    assert_geometry(player, buttons)
                if args.screenshots:
                    args.screenshots.mkdir(parents=True,exist_ok=True)
                    assert player.grab().save(str(args.screenshots/f'{w}x{h}.png'))
                print(f'LAYOUT {w}x{h}: PASS')
            # A live view (synthetic source) switches language without replacing
            # track metadata. Adaptive strip controls obey actual capabilities.
            player.remote_mgr._enabled=True
            dev=DeviceInfo('fixture','Fixture','mock','127.0.0.1',0)
            gen=player.remote_mgr.router.select_remote(dev)
            title='Тест <track> — 音楽'
            player.remote_mgr.router.update_snapshot(MediaSnapshot('fixture',gen,
                connection_state=ConnectionState.READY,playback_state=PlaybackState.PAUSED,
                title=title,duration_s=180,position_s=45,volume_pct=35,is_muted=False,
                capabilities=frozenset({Capability.PLAY,Capability.SEEK,Capability.VOLUME_ABSOLUTE,Capability.MUTE})))
            names=set()
            menu = player._build_full_settings_menu()
            # Track untranslated strings in the live fixture, not arbitrary
            # titles/device names from a user's system.
            from ui_strings import I18N
            from qt_compat.QtWidgets import QComboBox, QDialog, QLabel, QPushButton, QCheckBox, QToolButton, QTabWidget
            from qt_compat.QtCore import QTimer
            from qt_compat.QtWidgets import QMenu
            from qt_compat.QtGui import QKeySequence
            literal_menu = QMenu(player)
            literal_action = literal_menu.addAction("AC/DC & Friends && Live")
            def menu_texts(m):
                for a in m.actions():
                    if not a.property('nathud_language_option') and not a.isSeparator():
                        yield a.text()
                    if a.menu() is not None:
                        yield from menu_texts(a.menu())
            residual=set()
            for code,_ in mod.LANGUAGES:
                player._set_language(code)
                app.processEvents()
                assert player.current_lang==code and player.cfg['language']==code
                assert player.card_title_lbl.text()==title and player.strip_title_lbl.text()==title
                assert player.strip_vol_slider.isEnabled() and player.strip_vol_slider.value()==35
                assert player._strip_extras['mute'].isEnabled()
                assert not player.strip_next_btn.isEnabled()
                names.add(player.strip_play_btn.accessibleName())
                # Build actual settings QAction trees, not just a dictionary.
                # The same menu is relocalized back and forth by the application.
                player._localize_menu(menu)
                player._localize_menu(literal_menu)
                assert literal_action.text() == 'AC/DC && Friends &&&& Live'
                assert QKeySequence.mnemonic(literal_action.text()).isEmpty()
                assert literal_action.property('_nathud_l10n_source_text') == 'AC/DC & Friends && Live'
                texts = [a.text() for a in menu.actions()]
                assert I18N[code]['menu_about'] in texts, (code, texts)
                assert I18N[code]['about_support'] in texts, (code, texts)
                assert not any('& Support' in t for t in texts), (code, texts)
                if args.screenshots and code in ('ru','uk','en','de','ja'):
                    menu.ensurePolished()
                    menu.adjustSize()
                    assert menu.grab().save(str(args.screenshots/f'menu_{code}.png'))
                if code not in ('ru','uk'):
                    residual.update((code,t) for t in menu_texts(menu) if re.search(r'[А-Яа-яЁё]',t))
            menu.deleteLater()
            literal_menu.deleteLater()
            # Exercise the real already-open settings dialog and its refresh
            # path, not a mock. Avoid activating any action/network connection.
            settings_errors=[]
            def inspect_settings():
                dialog=app.activeModalWidget()
                try:
                    assert isinstance(dialog,QDialog)
                    select=next(c for c in dialog.findChildren(QComboBox)
                                if all(c.findData(code)>=0 for code,_ in mod.LANGUAGES))
                    for code,_ in mod.LANGUAGES:
                        select.setCurrentIndex(select.findData(code))
                        app.processEvents()  # settle Qt layout before grabbing pixels
                        assert player.current_lang==code,(code,player.current_lang)
                        assert dialog.windowTitle()==player.ui('NatHUD — настройки')
                        if code not in ('ru','uk'):
                            texts=[w.text() for w in dialog.findChildren(QWidget)
                                   if isinstance(w,(QLabel,QPushButton,QCheckBox,QToolButton))]
                            texts.extend(w.itemText(i) for w in dialog.findChildren(QComboBox)
                                         if w is not select for i in range(w.count()))
                            texts.extend(w.tabText(i) for w in dialog.findChildren(QTabWidget)
                                         for i in range(w.count()))
                            residual.update((code,t) for t in texts if re.search(r'[А-Яа-яЁё]',t))
                        if args.screenshots and code in ('ru','uk','en','de','ja'):
                            assert dialog.grab().save(str(args.screenshots/f'settings_{code}.png'))
                except BaseException as exc:
                    settings_errors.append(exc)
                finally:
                    if dialog is not None:dialog.reject()
            from qt_compat.QtWidgets import QWidget
            QTimer.singleShot(0,inspect_settings)
            player._open_organized_settings()
            assert not settings_errors,settings_errors
            print('LIVE_SETTINGS_SWITCH_12: PASS')
            assert not residual, ('Untranslated Cyrillic in fixture chrome', sorted(residual))
            assert len(names)>=8, names
            assert json.loads(config.read_text(encoding='utf-8'))['language']==mod.LANGUAGES[-1][0]
            assert not getattr(player,'_last_render_error_at',0)
            # R9.3: actual Qt buttons invoke the selected browser snapshot,
            # not an unrelated SMTC/MPV source; stale/unsupported media blocked.
            from dataclasses import replace
            from music_support import lyrics_key
            browser=DeviceInfo('browser:paired-tab','Browser','browser','127.0.0.1',51839)
            gen=player.remote_mgr.router.select_remote(browser)
            caps=frozenset({Capability.PLAY,Capability.PAUSE,Capability.NEXT,Capability.PREV,
                            Capability.SEEK,Capability.VOLUME_ABSOLUTE,Capability.MUTE,
                            Capability.REPEAT,Capability.SPEED,Capability.LIKE})
            snap=MediaSnapshot(browser.stable_id,gen,connection_state=ConnectionState.READY,
                playback_state=PlaybackState.PAUSED,session_id='epoch:doc|video',title='Fixture song',
                artist='Fixture artist',duration_s=120,position_s=20,volume_pct=50,is_muted=False,
                repeat_mode='off',playback_rate=1.0,liked=False,capabilities=caps)
            assert player.remote_mgr.router.update_snapshot(snap)
            player.resize(838,48);player._apply_window_geometry()
            player._sync_state();app.processEvents()
            commands=[]
            dispatch=player.remote_mgr.dispatch
            player.remote_mgr.dispatch=commands.append
            try:
                for name in ('star','repeat','speed','lyrics','mute'):
                    assert player._strip_extras[name].isVisible() and player._strip_extras[name].isEnabled(),name
                player.strip_play_btn.click()
                player.strip_next_btn.click()
                player.strip_prev_btn.click()
                player._strip_extras['star'].click()
                player._strip_extras['repeat'].click()
                player.set_playback_speed(1.5)
                player._strip_extras['mute'].click()
                player._set_volume_universal(65)
                assert [c.action for c in commands]==['play','next','prev','set_like','set_repeat','set_speed','set_mute','set_volume'],[c.action for c in commands]
                assert all(c.target_id==snap.target_id and c.generation==gen and c.session_id==snap.session_id for c in commands)
                assert commands[3].args=={'liked':True} and commands[4].args=={'enabled':True} and commands[5].args=={'speed':1.5}
                assert player._strip_extras['star'].text()=='☆' and player._strip_extras['speed'].text()=='1x'
                # Fresh observed state, not optimistic success.
                assert player.remote_mgr.router.update_snapshot(replace(snap,liked=True,repeat_mode='track',playback_rate=1.5))
                player._sync_state()
                assert player._strip_extras['star'].text()=='★'
                assert player._strip_extras['repeat'].text()=='🔂'
                assert player._strip_extras['speed'].text()=='1.5x'
                player._lyrics_cache[lyrics_key(snap.title,snap.artist,120)]=([], 'Fixture lyrics')
                player._strip_extras['lyrics'].click();app.processEvents()
                assert player.lyrics_win.isVisible()
                player._sync_state();app.processEvents()
                assert player.lyrics_win.isVisible()
                player.lyrics_win.hide()
                assert player.remote_mgr.router.update_snapshot(replace(snap,is_stale=True))
                player._sync_state()
                before=len(commands);player._toggle_star();player._cycle_repeat();player.set_playback_speed(2);player._on_next_clicked()
                assert len(commands)==before
                assert not player._strip_extras['star'].isVisible() and not player.strip_next_btn.isEnabled()
            finally:
                player.remote_mgr.dispatch=dispatch
            assert not getattr(player,'_last_render_error_at',0)
            print('R93_BROWSER_WIDGET_COMMANDS_AND_LYRICS: PASS (synthetic source, real Qt)')
            player.remote_mgr.select_local()
            player.remote_mgr._enabled=False
            print('LANGUAGE_SWITCH_12_AND_CAPABILITIES_AND_MENUS: PASS (fixture)')
            # Actual modal wizard button dispatch; all writes/Explorer are mocked.
            from unittest.mock import Mock, patch
            from qt_compat.QtCore import QTimer
            from qt_compat.QtWidgets import QMessageBox
            reg=Mock();reg.status.return_value='unconfigured'
            clicked=[]
            def choose_setup():
                dialog=app.activeModalWidget()
                assert isinstance(dialog,QMessageBox)
                label=player.ui('Настроить подключение без кода')
                button=next(b for b in dialog.buttons() if b.text()==label)
                clicked.append(label);button.click()
            with patch.object(mod,'registration_for',return_value=reg), \
                 patch.object(mod.browser_bridge,'refresh_native_pairing') as refreshed, \
                 patch('qt_compat.QtGui.QDesktopServices') as desktop:
                QTimer.singleShot(0,choose_setup)
                player._browser_pairing_dialog()
                assert clicked
                reg.enable.assert_called_once_with()
                refreshed.assert_called_once_with()
                desktop.openUrl.assert_called_once()
            print('R94_QT_PAIRING_WIZARD: PASS (real Qt, isolated registration mock)')
            # Worker -> QObject thread-bound delivery, with stale worker epoch rejection.
            mgr = NetworkRemoteManager()
            mgr._enabled = True
            mgr._worker_epoch = 7
            gen = mgr.router.select_remote(DeviceInfo('b','Browser','browser','127.0.0.1',0))
            errors = []
            delivered = []
            owner = threading.get_ident()
            mgr.snapshot_changed.connect(lambda snap: delivered.append((threading.get_ident(),snap.title)))
            def producer():
                try:
                    mgr._worker_event.emit((6,'snapshot',MediaSnapshot('b',gen,title='old')))
                    mgr._worker_event.emit((7,'snapshot',MediaSnapshot('b',gen,title='new')))
                except Exception as exc:
                    errors.append(exc)
            thread = threading.Thread(target=producer)
            thread.start();thread.join()
            assert not errors and not delivered
            app.processEvents()
            assert delivered == [(owner,'new')], delivered
            mgr._enabled = False
            print('QUEUED_GUI_DELIVERY: PASS')
        finally:
            player._on_app_about_to_quit()
            player.hide()
    print('R8_QT_LAYOUTS_OK', os.environ.get('NATHUD_QT_BINDING','pyqt6'),
          'scale='+os.environ.get('QT_SCALE_FACTOR','1'))

if __name__ == '__main__':
    main()
