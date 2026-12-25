"""R5: preserve behavior when settings move; check locale completeness and expiry."""
import ast
import string
import unittest
from pathlib import Path
from browser_bridge import Mailbox
from native_sessions import SESSION_TTL
from ui_locale import ALIASES, CORE, EN, EN_PREFIXES, translate_text
from ui_locale_uk import UK, UK_PREFIXES
from ui_strings import I18N

ROOT=Path(__file__).resolve().parents[1]
EPOCH='12345678-1234-4234-8234-123456789abc'
ORIGIN='chrome-extension://'+'a'*32

class LocaleCoverage(unittest.TestCase):
    def test_ukrainian_catalog_has_no_english_only_keys(self):
        expected=set(EN)-set(CORE)-set(ALIASES)-set(I18N['ru'].values())
        self.assertEqual(expected,set(UK))
        self.assertTrue(all(value.strip() for value in UK.values()))
        for key,value in UK.items():
            self.assertEqual(translate_text(key,'uk',I18N),value)
    def test_template_fields_preserved(self):
        def fields(s):
            return sorted(field for _,field,_,_ in string.Formatter().parse(s) if field is not None)
        for key,value in UK.items():
            self.assertEqual(fields(key),fields(value),key)
    def test_dynamic_prefixes_preserve_values(self):
        self.assertEqual(set(UK_PREFIXES),{key for key,_ in EN_PREFIXES})
        for key,value in UK_PREFIXES.items():
            suffix='Player 123 — 50%'
            translated=translate_text(key+suffix,'uk',I18N)
            self.assertTrue(translated.endswith(suffix),key)
            self.assertNotEqual(translated,key+suffix,key) if key!=value and key[:-2] not in CORE else None
    def test_language_switch_back_keeps_static_source(self):
        self.assertEqual(translate_text('Неверный PIN или ошибка проверки сертификата.','uk',I18N),'Неправильний PIN або помилка перевірки сертифіката.')
        self.assertEqual(translate_text('Неверный PIN или ошибка проверки сертификата.','ru',I18N),'Неверный PIN или ошибка проверки сертификата.')
        self.assertEqual(translate_text('Literal song title','uk',I18N),'Literal song title')

class SettingsBoundary(unittest.TestCase):
    def test_override_and_persistence_forwarding(self):
        source=(ROOT/'nathud.pyw').read_text()
        cls=next(x for x in ast.parse(source).body if isinstance(x,ast.ClassDef) and x.name=='NatHUDWindow')
        methods={n.name:n for n in cls.body if isinstance(n,ast.FunctionDef)}
        self.assertIn('HudSettings.contextMenuEvent(self,event)',ast.get_source_segment(source,methods['contextMenuEvent']))
        self.assertIn('save_config(self.cfg)',ast.get_source_segment(source,methods['_persist_settings']))
        self.assertIn('CONFIG_PATH',ast.get_source_segment(source,methods['_settings_profile_path']))
        self.assertNotIn('_open_organized_settings',methods)
        self.assertNotIn('_build_full_settings_menu',methods)
    def test_menu_and_settings_callbacks_are_present(self):
        source=(ROOT/'hud_settings.py').read_text()
        cls=next(x for x in ast.parse(source).body if isinstance(x,ast.ClassDef) and x.name=='HudSettings')
        methods={x.name for x in cls.body if isinstance(x,ast.FunctionDef)}
        self.assertEqual(methods,{'_build_tray_menu','_build_full_settings_menu','_open_organized_settings','contextMenuEvent'})
        self.assertNotIn('save_config(',source)
        self.assertNotIn('CONFIG_PATH',source)
        self.assertIn('self._settings_profile_path()',source)

class LeaseExpiry(unittest.TestCase):
    def test_snapshot_and_pending_cancel_at_lease_deadline(self):
        clock=[100.]
        m=Mailbox(clock=lambda:clock[0])
        grant=m.issue_native_grant()
        lease=m.redeem_native_grant(grant,ORIGIN,EPOCH)
        self.assertTrue(lease)
        clock[0]+=SESSION_TTL-1
        st=dict(session=EPOCH+':document',track='html:x',title='Track',playing=True,muted=False,
                volume=50,position=0,duration=100,actions=['next'],protocol=2,seeking=False)
        self.assertTrue(m.authorize_exchange(lease,ORIGIN,st['session']))
        m.exchange({'state':st})
        self.assertTrue(m.submit('cmd',1,'next',{},st['session'],clock[0]+4))
        self.assertTrue(m.snapshot())
        clock[0]+=1
        self.assertIsNone(m.snapshot())
        self.assertEqual(m.take_result('cmd'),'cancelled')
        self.assertFalse(m.authorize_exchange(lease,ORIGIN,st['session']))
        self.assertFalse(m.pending)
    def test_expired_authorization_clears_before_polling(self):
        clock=[0.]
        m=Mailbox(clock=lambda:clock[0])
        lease=m.redeem_native_grant(m.issue_native_grant(),ORIGIN,EPOCH)
        clock[0]+=SESSION_TTL-0.1
        st=dict(session=EPOCH+':document',track='html:x',title='T',playing=True,muted=False,
                volume=50,position=0,duration=1,actions=['next'],protocol=2,seeking=False)
        m.exchange({'state':st})
        clock[0]+=0.1
        self.assertFalse(m.authorize_exchange(lease,ORIGIN,st['session']))
        self.assertIsNone(m.state)

if __name__=='__main__': unittest.main()
