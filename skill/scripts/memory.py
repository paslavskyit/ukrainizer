"""Shared interface memory: "Settings", "New game", "V-Sync"… are translated once for all games, always the same way.

references/ui_memory.json: {"auto": {en: uk}, "hint": {en: [variants]}}. English in lower case, no trailing : or ...
  auto — unambiguous labels: `pipeline.py batches` fills them without a translator (file <WORK>/mem.json)
  hint — depend on context or gender (Medium, Open, Aim): the translator gets the variants in the field "mem"

  python -I memory.py suggest             # labels two or more projects share that are not in the memory yet
                                          # (the user ticks them in ЇҐЄ Studio: «Глосарій» → «Спільні написи»)
  python -I memory.py add "<en>" "<uk>"   # add / change an auto label (with the user's agreement)
"""
import collections, json, os, re, sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.realpath(__file__))  # realpath: suggest() needs studio/ next to the real folder, not the link ~/.claude/skills
if HERE not in sys.path: sys.path.insert(0, HERE)
import where  # noqa: E402
SHIPPED = os.path.join(HERE, '..', 'references', 'ui_memory.json')
FILE = where.own('ui_memory.json', SHIPPED)  # installed copy: only own labels, over the shipped ones
TAIL = re.compile(r'\s*(?::|\.\.\.|…)\s*$')


def read(f): return json.load(open(f, encoding='utf-8')) if os.path.exists(f) else {'auto': {}, 'hint': {}}


def load():
    mem = read(SHIPPED)
    if FILE != SHIPPED:
        for k, v in read(FILE)['auto'].items(): mem['hint'].pop(k, None); mem['auto'][k] = v
    return mem


def norm(en): return TAIL.sub('', en).strip().lower()


def auto(mem, en):
    """Ukrainian for a whole-string match (letter case, trailing ":" / "..." and edge spaces as in the original), else None."""
    uk = mem['auto'].get(norm(en))
    if not uk or '\n' in en: return None
    core, tail = en.strip(), TAIL.search(en.strip())
    letters = [c for c in core if c.isalpha()]
    if len(letters) > 2 and all(c.isupper() for c in letters): uk = uk.upper()
    elif letters and letters[0].islower(): uk = uk[0].lower() + uk[1:]
    if tail: uk = uk.rstrip(".") + tail.group(0).strip()
    return en[:len(en) - len(en.lstrip())] + uk + en[len(en.rstrip()):]


def hint(mem, en): return mem['hint'].get(norm(en))


def candidates(games):
    """{game: [{en, uk}]} -> [(en, [variants, the commonest first], how many games)]: labels of two or more games the memory does not know."""
    mem = load(); seen = collections.defaultdict(dict)
    for g, rows in games.items():
        for r in rows:
            k = norm(r['en'] or '')
            if r['uk'] and len(k) > 2 and len(k.split()) <= 3 and not re.search(r'[.!?]', k):
                seen[k].setdefault(g, TAIL.sub('', r['uk']).strip())
    out = []
    for k, v in sorted(seen.items(), key=lambda x: (-len(x[1]), x[0])):
        if len(v) < 2 or k in mem['auto'] or k in mem['hint']: continue
        u = {}  # «Гучність», «ГУЧНІСТЬ» and «гучність» are one label; auto() gives it the case of the original
        for x in v.values(): u.setdefault(x.lower(), []).append(x)
        out.append((k, [x[0][:1].upper() + (x[0][1:].lower() if x[0].isupper() and len(x[0]) > 3 else x[0][1:]) for x in sorted(u.values(), key=len, reverse=True)], len(v)))
    return out


def suggest():
    sys.path.insert(0, os.path.join(HERE, '..', '..', 'studio'))
    import studio as S  # knows every project's file layout
    for k, u, n in candidates({d: S.project_data(d)['rows'] for d in S.project_dirs()}): print(f'{n} ігри  {"=" if len(u) == 1 else "РІЗНО"}  {k}  ->  {" / ".join(u)}')


def add(en, uk):
    mem = read(FILE); k = norm(en); mem['hint'].pop(k, None); mem['auto'][k] = uk; mem['auto'] = dict(sorted(mem['auto'].items()))
    j = lambda x: json.dumps(x, ensure_ascii=False)
    part = lambda n: f' "{n}": {{\n' + ',\n'.join(f'  {j(a)}: {j(b)}' for a, b in mem[n].items()) + '\n }'
    os.makedirs(os.path.dirname(FILE), exist_ok=True); tmp = FILE + '.tmp'
    with open(tmp, 'w', encoding='utf-8', newline='\n') as f:
        f.write('{\n "_": ' + j(mem.get('_', '')) + ',\n' + part('auto') + ',\n' + part('hint') + '\n}\n')
    os.replace(tmp, FILE); print(k, '->', uk)


if __name__ == '__main__':
    a = sys.argv[1:]
    if a == ['suggest']: suggest()
    elif len(a) == 3 and a[0] == 'add': add(a[1], a[2])
    else: print(__doc__)
