"""R9.1 targeted checks: meaningful coverage and literal Qt menu text."""
import unittest

from tools.audit_ui_locales import audit_catalogs
from ui_locale import LANGUAGE_CODES, translate_text, localize_property
from ui_strings import I18N
from tests.test_v225_ui_locale import Action, methods
from types import SimpleNamespace


class LocalePolish(unittest.TestCase):
    def test_explicit_catalog_coverage_including_shared_terms(self):
        rows, failures = audit_catalogs()
        self.assertFalse(failures, failures)
        self.assertEqual(set(rows), set(LANGUAGE_CODES))
        for lang, (explicit, total, prefixes, prefix_total, _, _) in rows.items():
            self.assertEqual(explicit, total, lang)
            self.assertEqual(prefixes, prefix_total, lang)
        self.assertEqual(translate_text('Громкость','fr',I18N),'Volume')
        self.assertEqual(translate_text('Монитор','de',I18N),'Monitor')
        self.assertEqual(translate_text('Пароль','uk',I18N),'Пароль')

    def test_localized_menu_escapes_and_retains_literal_source(self):
        ns = methods('_localize_menu','ui')
        gui = SimpleNamespace(current_lang='ru')
        gui.ui = lambda text: ns['ui'](gui,text)
        gui._localize_menu = lambda m: ns['_localize_menu'](gui,m)
        dock_source = '🧲 Автоскрытие за край (Dock & Peek)'
        dock = Action(dock_source)
        media = Action('AC/DC & Friends && Live')
        menu = SimpleNamespace(actions=lambda: [dock,media])
        for lang in ('ru','en','de','uk','ru','de'):
            gui.current_lang=lang
            gui._localize_menu(menu)
            self.assertEqual(dock.text(),translate_text(dock_source,lang,I18N).replace('&','&&'))
            self.assertEqual(media.text(),'AC/DC && Friends &&&& Live')
            self.assertEqual(media.property('_nathud_l10n_source_text'),'AC/DC & Friends && Live')
        media.setText('New & Title')
        gui._localize_menu(menu)
        self.assertEqual(media.text(),'New && Title')
        self.assertEqual(media.property('_nathud_l10n_source_text'),'New & Title')

    def test_rich_text_is_not_escaped(self):
        label=Action('<b>A &amp; B</b>')
        localize_property(label,'text',label.text,label.setText,lambda v:v)
        self.assertEqual(label.text(),'<b>A &amp; B</b>')

    def test_contact_and_ukrainian_polish(self):
        for lang in LANGUAGE_CODES:
            author=I18N[lang]['about_author']
            self.assertEqual(author.count('github.com/NatOdUa/NatHUD'),1)
            self.assertNotIn('<b>TG:</b>',author)
        self.assertEqual(translate_text('Browser (вкладка)','uk',I18N),'Браузер (вкладка)')
        self.assertEqual(translate_text('🔇 Мут','uk',I18N),'🔇 Звук вимкнено')
        self.assertEqual(translate_text('⏯ Пауза/Плей','de',I18N),'⏯ Pause/Wiedergabe')


if __name__=='__main__':
    unittest.main()
