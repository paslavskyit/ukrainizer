"""Dictionary check of a Ukrainian translation: lists words that are NOT in the Ukrainian morphological
dictionary (VESUM via pymorphy3-dicts-uk), plus forms the dictionary marks as Russian-like/slang/archaic.

Setup (one time, in a venv; PyPI packages — ask the user before installing):
  python -m venv venv && venv/Scripts/pip install pymorphy3 pymorphy3-dicts-uk
  optional hunspell second opinion: venv/Scripts/pip install spylls  + LibreOffice uk_UA.dic/.aff
Usage:
  venv/Scripts/python -I spellcheck_uk.py <translation_uk.json|qa.json> [--hunspell path/to/uk_UA] [--out report.txt]

Report sections:
  LOWERCASE UNKNOWN — most likely real errors (typos, wrong plural like «фриці», Russian forms): check each by eye.
  CAPITALISED UNKNOWN — mostly names; check transliteration rules / user decisions in the glossary.
  MARKED — known only as slang/archaic/colloquial/variant forms: OK in dialogue, suspicious in UI and notes.
Glossary terms are NOT exempt: an approved term can still be misspelled.
"""
import collections, json, re, sys

sys.stdout.reconfigure(encoding='utf-8')
import pymorphy3


def opt(name):
    if name in sys.argv:
        i = sys.argv.index(name); v = sys.argv[i + 1]; del sys.argv[i:i + 2]; return v


hun_path, out_path = opt('--hunspell'), opt('--out')
data = json.load(open(sys.argv[1], encoding='utf-8'))
items = list(data.items()) if isinstance(data, dict) else [(x['id'], x['uk']) for x in data]

m = pymorphy3.MorphAnalyzer(lang='uk')
hun = None
if hun_path:
    from spylls.hunspell import Dictionary
    hun = Dictionary.from_files(hun_path)

WORD = re.compile(r"[А-Яа-яІіЇїЄєҐґ'’ʼ]+(?:-[А-Яа-яІіЇїЄєҐґ'’ʼ]+)*")
MARK = {'Slng', 'Infr', 'Arch', 'Dist', 'alt', 'v-u'}
# function words / interjections missing from pymorphy3-dicts-uk (verified correct)
STOP = set('вже уже ще теж також немає нема бо аж ж же б би хоч хоча мов мовби наче неначе ніби нібито ба ой ох ах ага угу ха га еге '
           'авжеж атож отож оце ось от осьде тож навіть лише лиш тільки ані ні так зате проте однак отже адже чи хіба невже '
           'ха-ха ха-ха-ха хе-хе тсс гей агов цить ну'.split())
unknown = collections.defaultdict(list); marked = collections.defaultdict(list)
cache = {}
for key, text in items:
    for w in WORD.findall(text):
        w = w.strip("'’ʼ").replace('’', "'").replace('ʼ', "'")
        if len(w) < 2: continue
        lw = w.lower()
        if lw in STOP: continue
        if lw not in cache:
            parts = lw.split('-')
            known = m.word_is_known(lw) or all(m.word_is_known(p) for p in parts if p)
            if not known and hun:
                known = hun.lookup(w) or hun.lookup(lw)
            mk = set()
            if known and m.word_is_known(lw):
                tags = [set(p.tag.grammemes) & MARK for p in m.parse(lw)]
                if tags and all(tags): mk = set().union(*tags)
            cache[lw] = (known, mk)
        known, mk = cache[lw]
        if not known: unknown[w].append(key)
        elif mk: marked[(lw, ','.join(sorted(mk)))].append(key)

lines = []
low = {w: k for w, k in unknown.items() if w[0].islower()}
cap = {w: k for w, k in unknown.items() if not w[0].islower()}
lines.append(f'## LOWERCASE UNKNOWN ({len(low)}) — check each')
for w, ks in sorted(low.items(), key=lambda x: x[0].lower()):
    lines.append(f'{w}\t{len(ks)}\t{" ".join(ks[:5])}')
lines.append(f'\n## CAPITALISED UNKNOWN ({len(cap)}) — names: check transliteration / glossary decisions')
for w, ks in sorted(cap.items(), key=lambda x: x[0].lower()):
    lines.append(f'{w}\t{len(ks)}\t{" ".join(ks[:5])}')
lines.append(f'\n## MARKED ({len(marked)}) — slang/archaic/colloquial/variant: fine in dialogue, suspicious in UI/notes')
for (w, mk), ks in sorted(marked.items()):
    lines.append(f'{w}\t{mk}\t{len(ks)}\t{" ".join(ks[:5])}')
report = '\n'.join(lines)
if out_path:
    open(out_path, 'w', encoding='utf-8').write(report); print('report', out_path)
print(report if not out_path else report[:3000])
