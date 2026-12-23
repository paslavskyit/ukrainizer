"""LICENSES.txt of the installed program: every bundled component with its license. python -I licenses.py <app folder>"""
import glob, importlib.metadata as im, os, sys

sys.stdout.reconfigure(encoding='utf-8'); app = sys.argv[1]; site = os.path.join(app, 'venv_uk', 'Scripts', 'Lib', 'site-packages'); out = []
out.append('''Сторонні компоненти ЇҐЄ Studio. Права на них належать їхнім авторам.

Словник ВЕСУМ (pymorphy3-dicts-uk) — проєкт dict_uk, https://github.com/brown-uk/dict_uk
Hunspell uk_UA (dicts/uk_UA) — MPL 1.1, на основі dict_uk
Словник відеоігрових термінів (dicts/videogame_terms) — CC BY-NC-SA, автори й джерело в README.md поруч
xterm.js (studio/vendor) — MIT, текст у studio/vendor/LICENSE.txt
Python — PSF License, текст у venv_uk/Scripts/LICENSE.txt
Microsoft Edge WebView2 SDK (studio/shell/bin) — ліцензія Microsoft, https://www.nuget.org/packages/Microsoft.Web.WebView2
Бібліотеку FMOD (звук в іграх на Unity) не додано: вона закрита.
''')
for d in sorted(im.distributions(path=[site]), key=lambda d: d.metadata['Name'].lower()):
    m = d.metadata; lic = m.get('License-Expression') or next((c.split(' :: ')[-1] for c in m.get_all('Classifier') or [] if c.startswith('License ::')), '') or (m.get('License') or '?').splitlines()[0]
    out.append(f'\n{"=" * 78}\n{m["Name"]} {d.version} — {lic}\n')
    if lic == '?': print('! ліцензія невідома:', m['Name'])
    base = str(d._path)
    for f in sorted(x for x in glob.glob(os.path.join(glob.escape(base), '**', '*'), recursive=True) if os.path.isfile(x) and os.path.basename(x).upper().startswith(('LICEN', 'COPYING', 'NOTICE', 'AUTHORS'))):
        with open(f, encoding='utf-8', errors='replace') as h: out.append(h.read().strip() + '\n')
with open(os.path.join(app, 'LICENSES.txt'), 'w', encoding='utf-8') as f: f.write('\n'.join(out))
