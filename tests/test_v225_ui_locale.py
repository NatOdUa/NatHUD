"""Portable tests of live language switching, reversible source text & config."""
import ast
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import Mock
from ui_locale import LANGUAGE_CODES,language_code,translate_text,localize_property,CORE,EN

ROOT=Path(__file__).resolve().parent.parent
TREE=ast.parse((ROOT/'nathud.pyw').read_text(encoding='utf-8'))
from ui_strings import I18N, LANGUAGES

class Action:
    def __init__(self,text,menu=None,code=None):
        self.value=text;self.child=menu;self.props={};self.selected=False
        if code:self.props['nathud_language_option']=code
    def property(self,key):return self.props.get(key)
    def setProperty(self,key,value):self.props[key]=value
    def text(self):return self.value
    def setText(self,value):self.value=value
    def isSeparator(self):return False
    def menu(self):return self.child
    def setChecked(self,v):self.selected=v

def methods(*names):
    cls=next(n for n in TREE.body if isinstance(n,ast.ClassDef) and n.name=='NatHUDWindow')
    ns={'I18N':I18N,'LANGUAGES':LANGUAGES,'translate_text':translate_text,
        'localize_property':localize_property,'save_config':Mock()}
    exec(compile(ast.Module(body=[n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name in names],type_ignores=[]),'ui','exec'),ns)
    return ns

class LocaleTests(unittest.TestCase):
    def test_all_twelve_core_labels(self):
        self.assertEqual(tuple(code for code,_ in LANGUAGES),LANGUAGE_CODES)
        for lang in LANGUAGE_CODES:
            self.assertEqual(language_code(lang),lang)
            for label in ('Все настройки…','Режим окна','Виджет панели Windows 11','Громкость','Язык интерфейса'):
                self.assertEqual(translate_text(label,lang,I18N),CORE[label][lang])
                if lang!='ru':self.assertNotEqual(translate_text(label,lang,I18N),label)
    def test_english_full_primary_settings_and_old_catalog(self):
        self.assertEqual(translate_text('Громкость Feishin','en',I18N),'Feishin volume')
        self.assertEqual(translate_text(I18N['ru']['menu_lang'],'de',I18N),I18N['de']['menu_lang'])
        self.assertEqual(translate_text('Привязать вкладку YouTube / YouTube Music…','en',I18N),'Pair YouTube / YouTube Music tab…')
        self.assertEqual(translate_text('Привязать вкладку YouTube / YouTube Music…','ja',I18N),'YouTube / YouTube Music タブを連携…')
    def test_preserve_identifiers_and_input_values(self):
        for text in ('dQw4w9WgXcQ','C:\\Apps\\Feishin.exe','\x20Ctrl+Shift+F8','Мастер и Маргарита','https://git.example/','12345'):
            for lang in LANGUAGE_CODES:self.assertEqual(translate_text(text,lang,I18N),text)
    def test_round_trip_preserves_original(self):
        a=Action('Все настройки…')
        for lang in ('en','uk','ja','ru','de','ru'):
            localize_property(a,'text',a.text,a.setText,lambda s:translate_text(s,lang,I18N))
            self.assertEqual(a.text(),CORE['Все настройки…'][lang])
    def test_dynamic_text_source_is_replaced_not_restored_stale(self):
        a=Action('Сейчас активен: Chrome')
        localize_property(a,'text',a.text,a.setText,lambda s:translate_text(s,'en',I18N))
        self.assertEqual(a.text(),'Currently active: Chrome')
        a.setText('Сейчас активен: Feishin')
        localize_property(a,'text',a.text,a.setText,lambda s:translate_text(s,'en',I18N))
        self.assertEqual(a.text(),'Currently active: Feishin')
        localize_property(a,'text',a.text,a.setText,lambda s:translate_text(s,'ru',I18N))
        self.assertEqual(a.text(),'Сейчас активен: Feishin')
    def test_invalid_language(self):
        self.assertEqual(language_code('xx'),'ru')
        self.assertEqual(language_code(None),'ru')
        from config_support import normalize_config
        self.assertEqual(normalize_config({'language':'xx'},{'language':'ru'})['language'],'ru')
        self.assertEqual(normalize_config({'language':'uk'},{'language':'ru'})['language'],'uk')
    def test_live_actual_handler_retranslates_recursive_menu_and_saves(self):
        ns=methods('_set_language','_localize_menu','ui')
        a=Action('Режим окна');b=Action('Все настройки…',NS(actions=lambda:[a]))
        ru=Action('Русский',code='ru');en=Action('English',code='en')
        menu=NS(actions=lambda:[b,ru,en])
        gui=NS(current_lang='ru',cfg={'language':'ru','w':420,'h':48,'media_source':'feishin','custom':'keep'},_show_toast=Mock())
        gui.ui=lambda x:ns['ui'](gui,x)
        gui._localize_menu=lambda m:ns['_localize_menu'](gui,m)
        gui._refresh_language_ui=lambda:gui._localize_menu(menu)
        ns['_set_language'](gui,'en')
        self.assertEqual((a.text(),b.text()),('Window mode','All settings…'))
        self.assertTrue(en.selected);self.assertFalse(ru.selected)
        self.assertEqual(gui.cfg,{'language':'en','w':420,'h':48,'media_source':'feishin','custom':'keep'})
        ns['save_config'].assert_called_once_with(gui.cfg)
        ns['_set_language'](gui,'ru')
        self.assertEqual((a.text(),b.text()),('Режим окна','Все настройки…'))
        self.assertFalse(en.selected);self.assertTrue(ru.selected)
        ns['_set_language'](gui,'bogus');self.assertEqual(gui.current_lang,'ru')
    def test_settings_selector_uses_stable_language_code(self):
        source=(ROOT/'hud_settings.py').read_text(encoding='utf-8')
        cls=next(n for n in ast.parse(source).body if isinstance(n,ast.ClassDef) and n.name=='HudSettings')
        fn=next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=='_open_organized_settings')
        src=ast.get_source_segment(source,fn)
        self.assertIn('language_select.currentData()',src)
        self.assertIn('language_select.findData(self.current_lang)',src)
        self.assertIn('self._language_settings_refresh=translate_settings',src)
        self.assertIn('localize_property(widget',src)
        self.assertIn('forms[name]=form',src) # stable internal category keys
        self.assertNotIn('widget.setItemData(',src)

if __name__=='__main__':unittest.main()
