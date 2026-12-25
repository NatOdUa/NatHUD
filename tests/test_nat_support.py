import sys as _sys; from pathlib import Path as _Path
if str(_Path(__file__).resolve().parent.parent) not in _sys.path: _sys.path.insert(0, str(_Path(__file__).resolve().parent.parent))
import ast
import hashlib
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from nat_support import load_destinations, load_labels, resource_root, MENU_LABELS, NETWORKS

ROOT=Path(__file__).resolve().parent.parent

class NatSupportTests(unittest.TestCase):
    def test_all_recipients_exact(self):
        raw=json.loads((resource_root()/'support_destinations.json').read_text(encoding='utf-8'))
        rows=load_destinations(); self.assertEqual(len(rows),14)
        self.assertEqual(tuple(r.id for r in rows[1:]),NETWORKS)
        self.assertEqual([r.value for r in rows[:1]],[raw['binance_pay']])
        self.assertEqual([(r.title,r.assets,r.value) for r in rows[1:]],[(n['network'],n['assets'],n['address']) for n in raw['networks']])
        self.assertEqual([r.id for r in rows if r.link],['binance_pay'])
        self.assertEqual(sum(r.qr is not None for r in rows),14)
        raw_text=(resource_root()/'support_destinations.json').read_text(encoding='utf-8').lower()
        self.assertNotIn('paypal',raw_text)
        self.assertNotIn('monobank',raw_text)
        self.assertEqual(next(r.assets for r in rows if r.id=='ton'),'USDT, GRAM')
        self.assertEqual(len({r.value for r in rows if r.id in ('bsc','eth','base','arb','pol')}),1)

    def test_missing_qr_fails_closed(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'assets';shutil.copytree(resource_root(),p);(p/'qr/ton.png').unlink()
            with self.assertRaises(OSError):load_destinations(p)

    def test_tampered_data_fails_closed(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'assets';shutil.copytree(resource_root(),p)
            (p/'support_destinations.json').write_text('{}')
            with self.assertRaises(ValueError):load_destinations(p)

    def test_wrong_url_even_with_updated_hash(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'assets';shutil.copytree(resource_root(),p)
            f=p/'support_destinations.json';data=json.loads(f.read_text());data['binance_pay']='https://app.binance.com.evil.invalid/uni-qr/abc';f.write_text(json.dumps(data))
            m=p/'integrity.json';manifest=json.loads(m.read_text());manifest[f.name]=hashlib.sha256(f.read_bytes()).hexdigest();m.write_text(json.dumps(manifest))
            with self.assertRaises(ValueError):load_destinations(p)

    def test_localization_matches_controller(self):
        from ui_strings import LANGUAGES,I18N
        def get(name):return {'LANGUAGES':LANGUAGES,'I18N':I18N}[name]
        langs={x[0] for x in get('LANGUAGES')}; self.assertEqual(langs,set(load_labels())); self.assertEqual(langs,set(MENU_LABELS))
        for lang in langs:
            self.assertEqual(get('I18N')[lang]['about_support'],MENU_LABELS[lang]);self.assertNotIn('VisioNAT',str(load_labels()[lang]))

    def test_entrypoints_and_integration(self):
        src=(ROOT/'nathud.pyw').read_bytes()
        self.assertNotIn(b'SUPPORT_CHANNELS',src);self.assertNotIn(b'support_wallets',src)
        tree=ast.parse(src.decode('utf-8')); methods={n.name:ast.get_source_segment(src.decode('utf-8'),n) for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name in ('_build_tray_menu','contextMenuEvent','_build_full_settings_menu','_open_support_dialog','_open_support')}
        settings_src=(ROOT/'hud_settings.py').read_text(encoding='utf-8'); methods.update({n.name:ast.get_source_segment(settings_src,n) for n in ast.walk(ast.parse(settings_src)) if isinstance(n,ast.FunctionDef) and n.name in ('_build_tray_menu','contextMenuEvent','_build_full_settings_menu')})
        dialog_src=(ROOT/'hud_dialogs.py').read_text(encoding='utf-8'); methods.update({n.name:ast.get_source_segment(dialog_src,n) for n in ast.walk(ast.parse(dialog_src)) if isinstance(n,ast.FunctionDef) and n.name=='_open_support'})
        for k in ('_build_tray_menu','contextMenuEvent','_build_full_settings_menu'): self.assertIn('self._open_support_dialog',methods[k])
        for k in ('_open_support_dialog','_open_support'):self.assertIn('NatSupportDialog',methods[k])
        spec=(ROOT/'NatHUD.spec').read_text(encoding='utf-8'); self.assertIn("('nat_support_assets', 'nat_support_assets')",spec);self.assertIn("'nat_support_dialog'",spec)
        self.assertIn('unittest discover -s tests',(ROOT/'.github'/'workflows'/'ci.yml').read_text(encoding='utf-8'))

    def test_qr_png_headers(self):
        for row in load_destinations():
            if row.qr: self.assertEqual(row.qr.read_bytes()[:8],b'\x89PNG\r\n\x1a\n')

if __name__=='__main__':unittest.main()
