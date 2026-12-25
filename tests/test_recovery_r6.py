"""Regression tests for the R6 ownership, lifecycle and observability changes.
Win32 kernel calls are deterministic fixtures; no claim of live Windows I/O.
"""
import ast
import builtins
import ctypes
import itertools
from pathlib import Path
import symtable
import threading
import time
import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch

from browser_bridge import Mailbox
from local_transport import SerialTransport
from mpv_client import MpvClient, StampedMpv
from mpv_support import ReplyReader, PROPERTIES
from recovery_metrics import TimingWindow
from recovery_logging import safe_failure

ROOT=Path(__file__).resolve().parents[1]
STAMP=(42,1.0)
EPOCH='12345678-1234-4234-8234-123456789abc'
ORIGIN='chrome-extension://'+'a'*32


class PipeIdentity(unittest.TestCase):
    def client(self):
        c=MpvClient.__new__(MpvClient)
        c._ipc_lock=threading.RLock()
        c._request_ids=itertools.count(1)
        c._kernel32=Mock()
        c._kernel32.CreateFileW.return_value=123
        c._kernel32.CreateEventW.return_value=456
        c._pipe=lambda:'p'
        return c

    def kernel_pid(self,c,pid):
        def identify(handle,out):
            self.assertEqual(handle,123)
            out._obj.value=pid
            return True
        c._kernel32.GetNamedPipeServerProcessId.side_effect=identify

    def test_single_reply_rejects_bool_and_float_ids(self):
        r=ReplyReader(1)
        self.assertIsNone(r.feed(b'{"request_id":true,"error":"success"}\n'))
        self.assertIsNone(r.feed(b'{"request_id":1.0,"error":"success"}\n'))
        self.assertEqual(r.feed(b'{"request_id":1,"error":"success","data":45}\n')['data'],45)

    def test_different_pid_on_actual_opened_handle_never_writes(self):
        c=self.client();self.kernel_pid(c,43)
        bound=c.for_stamp(STAMP)
        self.assertIsNone(bound.send(['set_property','volume',33],pipe_path='p'))
        c._kernel32.WriteFile.assert_not_called()
        c._kernel32.CloseHandle.assert_called_once_with(123)

    def test_reused_pid_new_creation_time_never_writes(self):
        c=self.client();self.kernel_pid(c,42)
        with patch('psutil.Process',return_value=NS(is_running=lambda:True,create_time=lambda:2.)):
            self.assertIsNone(c.for_stamp(STAMP).send(['set_property','mute',True],pipe_path='p'))
            self.assertIsNone(c.for_stamp(STAMP).get_many(('path','volume'),pipe_path='p'))
        c._kernel32.WriteFile.assert_not_called()
        self.assertEqual(c._kernel32.CloseHandle.call_count,2)

    def test_matching_incarnation_reaches_same_opened_handle(self):
        c=self.client();self.kernel_pid(c,42)
        # Simulate no write acknowledgement; the production code may not claim success.
        c._kernel32.WriteFile.return_value=False
        with patch('psutil.Process',return_value=NS(is_running=lambda:True,create_time=lambda:1.)):
            self.assertIsNone(c.for_stamp(STAMP).send(['set_property','volume',33],pipe_path='p'))
        self.assertEqual(c._kernel32.WriteFile.call_args.args[0],123)
        self.assertEqual([x.args[0] for x in c._kernel32.CloseHandle.call_args_list],[456,123])

    def test_snapshot_not_published_after_pipe_replacement(self):
        c=self.client();c.pipe_server_stamp=Mock(side_effect=[STAMP,(42,2.)])
        c.get_many=Mock(return_value=['a',0,{'lyrics':'Words'}]+[None]*(len(PROPERTIES)-1)+['a',0])
        c.feishin_smtc_binding=Mock(return_value=None)
        self.assertEqual(c.read_snapshot(),{})
        self.assertEqual(c.get_many.call_args.kwargs['expected_stamp'],STAMP)

    def test_missing_identity_never_writes(self):
        c=self.client()
        self.assertIsNone(c.for_stamp(None).send(['set_property','mute',True],pipe_path='p'))
        c._kernel32.CreateFileW.assert_not_called()


class BrowserRevocation(unittest.TestCase):
    def test_old_manual_code_cannot_take_over_native(self):
        m=Mailbox()
        old=m.token
        native=m.redeem_native_grant(m.issue_native_grant(),ORIGIN,EPOCH)
        self.assertTrue(native)
        self.assertFalse(m.authorize_exchange(old,ORIGIN,EPOCH+':old'))
        fresh=m.issue_manual_code()
        self.assertTrue(m.authorize_exchange(fresh,ORIGIN,EPOCH+':new'))
        self.assertFalse(m.authorize_exchange(native,ORIGIN,EPOCH+':native'))

    def test_manual_disconnect_invalidates_outstanding_native_grant(self):
        m=Mailbox();grant=m.issue_native_grant();old=m.token
        self.assertTrue(m.disconnect(old,ORIGIN,EPOCH))
        self.assertIsNone(m.redeem_native_grant(grant,ORIGIN,EPOCH))
        self.assertFalse(m.authorize_exchange(old,ORIGIN,EPOCH+':old'))

    def test_active_manual_poll_does_not_destroy_new_native_pairing_grant(self):
        m=Mailbox();grant=m.issue_native_grant()
        self.assertTrue(m.authorize_exchange(m.token,ORIGIN,EPOCH+':old'))
        self.assertTrue(m.redeem_native_grant(grant,ORIGIN,EPOCH))

    def test_fresh_manual_code_cancels_old_pending(self):
        m=Mailbox();old=m.token
        st=dict(session=EPOCH+':doc',track='html:x',title='Song',playing=True,muted=False,
                volume=50,position=2,duration=100,actions=['next'],protocol=2,seeking=False)
        m.exchange({'state':st})
        self.assertTrue(m.submit('command',1,'next',{},st['session'],m.clock()+10))
        self.assertNotEqual(m.issue_manual_code(),old)
        self.assertIsNone(m.snapshot())
        self.assertEqual(m.take_result('command'),'cancelled')


class LocalePrefixes(unittest.TestCase):
    def test_all_twelve_dynamic_prefixes_keep_suffix(self):
        from ui_locale import EN_PREFIXES, LANGUAGE_CODES, CORE, translate_text
        from ui_locale_uk import UK_PREFIXES
        from ui_locale_prefixes import PREFIXES, LANGS
        from ui_strings import I18N
        self.assertEqual(set(PREFIXES),{key for key,_ in EN_PREFIXES})
        for key,translations in PREFIXES.items():
            self.assertEqual(set(translations),set(LANGS))
            for lang in LANGUAGE_CODES:
                suffix='Track ID 42 / 95%'
                displayed=translate_text(key+suffix,lang,I18N)
                self.assertTrue(displayed.endswith(suffix),(key,lang))
                expected=(key if lang=='ru' else dict(EN_PREFIXES)[key] if lang=='en'
                          else UK_PREFIXES[key] if lang=='uk' else translations[lang])
                if lang!='ru' and key.endswith(': ') and key[:-2] in CORE:
                    expected=CORE[key[:-2]][lang]+': '
                self.assertEqual(displayed,expected+suffix,(key,lang))

class SourceWiring(unittest.TestCase):
    def test_render_module_is_independent_and_globals_resolve(self):
        p=ROOT/'hud_state_view.py';source=p.read_text()
        for node in ast.walk(ast.parse(source)):
            if isinstance(node,ast.ImportFrom):self.assertNotEqual(node.module,'nathud')
            elif isinstance(node,ast.Import):self.assertNotIn('nathud',{alias.name for alias in node.names})
        st=symtable.symtable(source,str(p),'exec')
        allowed={s.get_name() for s in st.get_symbols() if s.is_assigned() or s.is_namespace() or s.is_imported()}|set(dir(builtins))
        def check(t):
            for s in t.get_symbols():
                if s.is_global() and s.is_referenced():self.assertIn(s.get_name(),allowed,(t.get_name(),s.get_name()))
            for child in t.get_children():check(child)
        check(st)
        self.assertLess(len((ROOT/'nathud.pyw').read_text().splitlines()),4100)

    def test_real_close_exits_and_tray_close_does_not(self):
        # Compile the actual closeEvent method with a base widget fixture,
        # retaining the real super() call and both branches.
        source=(ROOT/'nathud.pyw').read_text()
        tree=ast.parse(source)
        cls=next(x for x in tree.body if isinstance(x,ast.ClassDef) and x.name=='NatHUDWindow')
        method=next(x for x in cls.body if isinstance(x,ast.FunctionDef) and x.name=='closeEvent')
        fixture=ast.parse('class View(Base):\n    pass\n')
        fixture.body[0].body=[method]
        app=Mock()
        class Base:
            def closeEvent(self,event):event.accept()
        ns={'Base':Base,'QApplication':NS(instance=lambda:app)}
        exec(compile(ast.fix_missing_locations(fixture),'close-fixture','exec'),ns)
        gui=ns['View']()
        gui.cfg={'close_to_tray':True}
        gui.tray_icon=Mock();gui.tray_icon.isVisible.return_value=True
        gui._manual_hide=Mock();gui._on_app_about_to_quit=Mock()
        event=Mock();gui.closeEvent(event)
        event.ignore.assert_called_once();app.quit.assert_not_called()
        gui.cfg['close_to_tray']=False;gui.closeEvent(event)
        gui._on_app_about_to_quit.assert_called_once();event.accept.assert_called_once();app.quit.assert_called_once()

    def test_real_local_command_has_observed_stamp(self):
        source=(ROOT/'nathud.pyw').read_text()
        tree=ast.parse(source)
        method=next(x for x in ast.walk(tree) if isinstance(x,ast.FunctionDef) and x.name=='_local_target_key')
        ns={}
        exec(compile(ast.Module(body=[method],type_ignores=[]),'scope','exec'),ns)
        state={'_pipe_path':'p','path':'track'}
        gui=NS(_command_source=lambda:'feishin',_mpv_poller=NS(current=lambda:dict(state)),media_source='auto')
        self.assertIsNone(ns['_local_target_key'](gui))
        state['_pipe_server_stamp']=STAMP
        a=ns['_local_target_key'](gui)
        state['_pipe_server_stamp']=(42,2.)
        self.assertNotEqual(a,ns['_local_target_key'](gui))


class Diagnostics(unittest.TestCase):
    def test_rolling_window_bounds_and_percentiles(self):
        w=TimingWindow(4)
        for x in (.001,.002,.003,.004,.005,float('nan'),-1,True,10**1000):w.record(x)
        self.assertEqual(len(w.samples),4)
        self.assertEqual(w.summary(),'n=4 p50=3.0ms p95=5.0ms p99=5.0ms max=5.0ms')

    def test_real_serial_worker_records_timings(self):
        transport=SerialTransport()
        self.addCleanup(transport.close)
        transport.select('test')
        self.assertTrue(transport.submit('test','volume',lambda valid:('acknowledged',42)))
        end=time.monotonic()+1
        results=[]
        while not results and time.monotonic()<end:
            results=transport.take()
            time.sleep(.005)
        self.assertEqual(results[0].value,42)
        self.assertTrue(transport.queue_timings.summary().startswith('n=1 '))
        self.assertTrue(transport.execution_timings.summary().startswith('n=1 '))

    def test_exception_log_never_contains_exception_message(self):
        try:
            raise RuntimeError('SECRET-FIXTURE-DO-NOT-LOG')
        except RuntimeError as exc:
            with self.assertLogs('NatHUD',level='WARNING') as log:
                safe_failure('Test',exc)
        line=log.output[0]
        self.assertIn('RuntimeError',line);self.assertIn('test_recovery_r6.py',line)
        self.assertNotIn('SECRET-FIXTURE-DO-NOT-LOG',line)


class WindowsAuditFixes(unittest.TestCase):
    def test_slider_focus_qss_selector_valid_and_borderless(self):
        import hud_theme
        qss=hud_theme.build_app_stylesheet(hud_theme.THEMES['tokyo_night'])
        self.assertNotIn('QSlider:focus::handle:horizontal',qss)
        self.assertIn('QSlider::handle:horizontal:focus',qss)
        self.assertIn('QSlider {\n    border: none;\n    background: transparent;\n}',qss)

    def test_strip_extras_syncs_tooltip_and_active_style(self):
        source=(ROOT/'hud_state_view.py').read_text(encoding='utf-8')
        self.assertIn("_last_rendered_paused",source)
        self.assertIn("write_if_changed(b, 'toolTip', 'setToolTip', source.toolTip())",source)
        self.assertIn("write_if_changed(b, 'styleSheet', 'setStyleSheet'",source)

if __name__=='__main__':unittest.main()
