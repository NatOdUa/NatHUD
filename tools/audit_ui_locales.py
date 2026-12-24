"""Audit known UI catalog coverage, not equality-based translation guesses."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ui_locale import ALIASES, CORE, EN, EN_PREFIXES, LANGUAGE_CODES, PREFIXES, translate_text
from ui_locale_uk import UK, UK_PREFIXES
from ui_locale_extended import EXTENDED, EXTENDED_LANGUAGES
from ui_strings import I18N


def audit_catalogs():
    """Return explicit coverage and failures for the known exact keys.

    A translation may intentionally equal the English or Russian string
    (Volume in French, Monitor in German, Пароль in Ukrainian).
    This checks presence in the language's actual selected catalog, not
    whether two strings look different. Unknown UI keys are out of scope.
    """
    keys = sorted(set(EN) | set(CORE) | set(ALIASES) | set(I18N['ru'].values()))
    reverse = {}
    for key, value in I18N['ru'].items():
        reverse.setdefault(value, key)
    rows, failures = {}, []
    for lang in LANGUAGE_CODES:
        explicit = equal_en = equal_ru = 0
        for source in keys:
            if lang == 'ru':
                expected = source
            elif source in CORE:
                expected = CORE[source].get(lang)
            elif (key := ALIASES.get(source) or reverse.get(source)):
                expected = I18N[lang].get(key)
            elif lang == 'en':
                expected = EN.get(source)
            elif lang == 'uk':
                expected = UK.get(source)
            else:
                values = EXTENDED.get(source)
                index = EXTENDED_LANGUAGES.index(lang)
                expected = values[index] if values and len(values) > index else None
            actual = translate_text(source, lang, I18N)
            if not isinstance(expected, str) or not expected.strip() or actual != expected:
                failures.append((lang, source, 'missing/incorrect exact entry'))
            else:
                explicit += 1
            equal_en += actual == translate_text(source, 'en', I18N)
            equal_ru += actual == source
        prefix_count = 0
        for source, english in EN_PREFIXES:
            target = (source if lang == 'ru' else english if lang == 'en'
                      else UK_PREFIXES.get(source) if lang == 'uk'
                      else PREFIXES.get(source, {}).get(lang))
            suffix = ' NatHUD fixture & title 1849'
            actual = translate_text(source + suffix, lang, I18N)
            # The renderer intentionally prefers exact core labels for these prefixes.
            if lang != 'ru' and source.endswith(': ') and source[:-2] in CORE:
                target = CORE[source[:-2]].get(lang, '') + ': '
            if not isinstance(target, str) or not target or actual != target + suffix:
                failures.append((lang, source, 'missing dynamic prefix or altered value'))
            else:
                prefix_count += 1
        rows[lang] = (explicit, len(keys), prefix_count, len(EN_PREFIXES), equal_en, equal_ru)
    return rows, failures


def main():
    rows, failures = audit_catalogs()
    print('Language | exact entries | dynamic prefixes | same as EN | same as RU')
    for lang, (n, total, p, pt, equal_en, equal_ru) in rows.items():
        print(f'{lang:>8} | {n:>4}/{total:<4} | {p:>2}/{pt:<2} | {equal_en:>4} | {equal_ru:>4}')
    for failure in failures:
        print('FAIL', repr(failure))
    print('CATALOG_AUDIT:', 'FAIL' if failures else 'PASS')
    print('Equal strings are not missing entries; this is not linguistic certification.')
    return int(bool(failures))


if __name__ == '__main__':
    raise SystemExit(main())
