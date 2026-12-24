"""R9 tests: directly exercise queues, catalog and owned file handlers."""
import collections
import ctypes
from unittest.mock import patch
import logging
from pathlib import Path
import string
import tempfile
import threading
import unittest
from unittest.mock import Mock

from local_transport import SerialTransport
from recovery_logging import configure_logging, close_logging
from ui_locale import ALIASES, CORE, EN, EN_PREFIXES, PREFIXES, translate_text
from ui_locale_extended import EXTENDED, EXTENDED_LANGUAGES
from ui_strings import I18N
from tests.test_recovery_r7 import wait_for


class DirectTransport(unittest.TestCase):
    def queue(self):
        q = SerialTransport()
        q.select('A')
        self.addCleanup(q.close)
        return q

    def test_direct_40_events_without_index(self):
        q = self.queue()
        observed = []
        def volume(valid, delta):
            if valid():
                observed.append(delta)
            return 'acknowledged', delta
        for _ in range(40):
            self.assertTrue(q.submit('A', 'volume_delta', volume, 5))
        self.assertTrue(wait_for(lambda: sum(observed) == 200))
        self.assertLess(len(observed), 5)

    def test_invalid_ambiguous_args_do_not_dispatch(self):
        q = self.queue()
        fn = Mock(return_value=('acknowledged', 1))
        for args, opts in [
            ((42, 5), {}), ((5,), {'delta_index': True}),
            ((5,), {'delta_index': -1}), ((float('nan'),), {}),
            ((True,), {}), ((5,), {'ttl': float('inf')}),
            ((), {})]:
            self.assertFalse(q.submit('A','volume_delta',fn,*args,**opts))
        self.assertFalse(q.jobs)
        fn.assert_not_called()

    def test_merge_retains_earliest_expiry_and_order(self):
        now = [100.]
        q = SerialTransport(clock=lambda: now[0])
        self.addCleanup(q.close)
        q.select('A')
        fn = Mock(return_value=('acknowledged', 10))
        with q.cv:
            self.assertTrue(q.submit('A','seek_delta',fn,4,ttl=.1))
            now[0] += .01
            self.assertTrue(q.submit('A','seek_delta',fn,6,ttl=4))
            self.assertEqual(len(q.jobs),1)
            self.assertEqual(q.jobs[0][4],(10,))
            self.assertAlmostEqual(q.jobs[0][5],100.1)
            self.assertTrue(q.submit('A','seek_delta',fn,-3))
            self.assertEqual(len(q.jobs),2)
            now[0] = 100.2
            q.cv.notify()
        self.assertTrue(wait_for(lambda: len(q.results)==2))
        self.assertEqual([r.status for r in q.take()],['timeout','acknowledged'])
        self.assertEqual(fn.call_args.args[1],-3)

    def test_already_expired_delta_cannot_cancel_valid_pending(self):
        q=self.queue()
        fn=Mock(return_value=('acknowledged',5))
        with q.cv:
            self.assertTrue(q.submit('A','volume_delta',fn,5))
            self.assertTrue(q.submit('A','volume_delta',fn,10,ttl=-1))
            self.assertEqual(len(q.jobs),2)
        self.assertTrue(wait_for(lambda:len(q.results)==2))
        self.assertEqual([r.status for r in q.take()],['acknowledged','timeout'])
        fn.assert_called_once()
        self.assertEqual(fn.call_args.args[1],5)

    def test_bad_result_cannot_kill_transport(self):
        q = self.queue()
        self.assertTrue(q.submit('A','pause',lambda valid:None))
        self.assertTrue(q.submit('A','mute',lambda valid:('acknowledged',True)))
        self.assertTrue(wait_for(lambda:len(q.results)==2))
        self.assertEqual([r.status for r in q.take()],['error','acknowledged'])


class HighUptimeMpv(unittest.TestCase):
    def test_pending_wait_does_not_round_up_an_extra_ms(self):
        from mpv_client import MpvClient
        client = MpvClient.__new__(MpvClient)
        client._kernel32 = k = Mock()
        k.CreateEventW.return_value = 456
        k.WaitForSingleObject.return_value = 258
        k.WriteFile.return_value = False
        client._pending_io = None
        now = 1234567.0
        self.assertGreater((now + .02 - now)*1000,20)
        with patch('mpv_client.time.monotonic',return_value=now), \
             patch.object(ctypes,'get_last_error',return_value=997,create=True):
            self.assertIsNone(client._io(123,k.WriteFile,ctypes.create_string_buffer(b'x'),1,now+.02))
        self.assertEqual(k.WaitForSingleObject.call_args.args,(456,20))
        self.assertIsNotNone(client._pending_io)
        k.CancelIoEx.assert_called_once()


class LoggingLifecycle(unittest.TestCase):
    def test_close_releases_file_keeps_unrelated_handlers(self):
        # Tests run in-process: do not alter the caller's existing handlers.
        logger = logging.getLogger('NatHUD')
        saved = tuple(logger.handlers)
        for h in saved:
            logger.removeHandler(h)
        old_level, old_propagate = logger.level, logger.propagate
        unrelated = logging.NullHandler()
        logger.addHandler(unrelated)
        try:
            with tempfile.TemporaryDirectory() as tmp:
                cfg = Path(tmp)/'test.json'
                log = configure_logging(cfg)
                old = next(h for h in log.handlers if h is not unrelated)
                log.info('test')
                path = Path(tmp)/'logs'/'nathud.log'
                self.assertTrue(path.exists())
                close_logging()
                self.assertEqual(log.handlers,[unrelated])
                self.assertIsNone(old.stream)
                path.unlink()  # Windows raises if handle is still open.
                old.handle(logging.LogRecord('NatHUD',logging.INFO,'test',1,'late worker',(),None))
                self.assertFalse(path.exists())
                configure_logging(cfg)
                log.info('new profile session')
                self.assertTrue(path.exists())
                close_logging()
                path.unlink()
        finally:
            close_logging()
            logger.removeHandler(unrelated)
            unrelated.close()
            for h in saved:
                logger.addHandler(h)
            logger.setLevel(old_level)
            logger.propagate=old_propagate


class ExtendedLocale(unittest.TestCase):
    def test_explicit_catalog_no_known_missing_entries(self):
        required=set(EN)-set(CORE)-set(ALIASES)-set(I18N['ru'].values())
        self.assertEqual(required,set(EXTENDED))
        self.assertEqual(set(EXTENDED_LANGUAGES),set(I18N)-{'ru','en','uk'})
        for key,values in EXTENDED.items():
            self.assertEqual(len(values),len(EXTENDED_LANGUAGES),key)
            for lang,translation in zip(EXTENDED_LANGUAGES,values):
                self.assertTrue(translation.strip(),(key,lang))
                self.assertEqual(translate_text(key,lang,I18N),translation,(key,lang))

    def test_template_markup_and_line_counts(self):
        def fields(s):
            return collections.Counter(f for _,f,_,_ in string.Formatter().parse(s) if f is not None)
        for key,values in EXTENDED.items():
            for lang,value in zip(EXTENDED_LANGUAGES,values):
                self.assertEqual(fields(key),fields(value),(key,lang))
                self.assertEqual(key.count('\n'),value.count('\n'),(key,lang))
                for tag in ('<b>','</b>','<br>','<br/>'):
                    self.assertEqual(key.count(tag),value.count(tag),(key,lang,tag))

    def test_prefixes_and_about_support_are_separate(self):
        self.assertEqual(set(PREFIXES),{key for key,_ in EN_PREFIXES})
        for lang in EXTENDED_LANGUAGES:
            for key,translations in PREFIXES.items():
                self.assertIn(lang,translations)
                suffix='Literal title 123 — 50%'
                self.assertTrue(translate_text(key+suffix,lang,I18N).endswith(suffix))
        for lang,catalog in I18N.items():
            about=translate_text(I18N['ru']['menu_about'],lang,I18N)
            support=translate_text(I18N['ru']['about_support'],lang,I18N)
            self.assertEqual(about,catalog['menu_about'])
            self.assertEqual(support,catalog['about_support'])
            self.assertNotIn('& Support',about)
            self.assertNotIn(support,about)


if __name__=='__main__':
    unittest.main()
