"""Вигадана гра для тестів (selftest.py, uitest.py): проєкт B_UA з власним скриптом збірки, першим релізом і знімком.

Скрипт збірки слухається файлів у теці проєкту: `fail` — впасти з цим текстом, `slow` — працювати довго.
"""
import json, os, zipfile

BUILD = '''import json, os, sys, time
W = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); f = lambda n: os.path.join(W, n)
sys.stdout.reconfigure(encoding='utf-8'); print('читаю рядки')
if os.path.exists(f('slow')): print('збираю повільно'); time.sleep(60)
if os.path.exists(f('fail')): sys.exit(open(f('fail'), encoding='utf-8').read())
units, tr = (json.load(open(f(n), encoding='utf-8')) for n in ('units.json', 'translation_uk.json'))
text = '\\n'.join('[ЇҐЄ] ' + u['en'] if '--test' in sys.argv else tr[u['key']] for u in units)
os.makedirs(f('build'), exist_ok=True); open(f('build/ua.txt'), 'w', encoding='utf-8').write(text)
if '--install' in sys.argv: open(os.path.join(json.load(open(f('local.json'), encoding='utf-8'))['game_path'], 'Mods', 'ua.txt'), 'w', encoding='utf-8', newline='\\n').write(text)
print('готово')
'''
README = '''==============
 GAME — Українізатор / Ukrainian Translation
 Версія / Version: 1.0            Автор / Author: Тест
 Гра / Game version: Steam, build 100
==============

ВСТАНОВЛЕННЯ
  Розпакуйте в теку гри.

INSTALL
  Extract into the game folder.
'''


class Notes:
    """Замість одного запиту до Claude («Що нового»)."""
    by, model, via, usd, tin, tokens, seconds, wh = 'claude', 'Claude', '', .01, 9, 9, 1, 0
    def ask(self, messages): return '{"uk": ["Виправлено напис «Вихід»."], "en": ["Fixed the Exit label."]}'


def put(d, f, x):
    with open(os.path.join(d, f), 'w', encoding='utf-8', newline='\n') as h: h.write(x if isinstance(x, str) else json.dumps(x, ensure_ascii=False))


def make(home):
    """-> (тека проєкту B_UA, тека гри)"""
    d, g = os.path.join(home, 'B_UA'), os.path.join(home, 'game_b')
    for x in (os.path.join(d, 'tools'), os.path.join(d, 'release'), os.path.join(d, 'release_history'), os.path.join(g, 'Mods')): os.makedirs(x)
    put(d, 'project.json', {'format': 1, 'uid': 'BBBB-2222', 'name': 'B', 'title': 'Гра зі збіркою', 'mod_dir': 'Mods', 'build': 'tools/build.py'}); put(d, 'local.json', {'game_path': g}); put(d, 'tools/build.py', BUILD)
    put(d, 'units.json', [{'key': 'a', 'en': 'Play'}, {'key': 'b', 'en': 'Exit'}]); tr = {'a': 'Грати', 'b': 'Вийти'}; put(d, 'translation_uk.json', tr)
    put(d, 'release_history/v1.0.json', {'version': '1.0', 'date': '2026-01-01 10:00', 'ts': 1767254400, 'strings': tr}); put(d, 'release/nexus_description.txt', '=== Mod version ===\n1.0\n\nПеревірено на версії гри 1.0\nФайл: Game_Ukrainian_v1.0.zip, 1.0\n')
    put(g, 'Mods/ua.txt', 'Грати\nВийти')
    with zipfile.ZipFile(os.path.join(d, 'release', 'Game_Ukrainian_v1.0.zip'), 'w') as z:
        z.writestr('README_UA_EN.txt', b'\xef\xbb\xbf' + README.replace('\n', '\r\n').encode('utf-8')); z.writestr('LICENSE.txt', 'OFL'); z.write(os.path.join(g, 'Mods', 'ua.txt'), 'Mods/ua.txt')
    return d, g
