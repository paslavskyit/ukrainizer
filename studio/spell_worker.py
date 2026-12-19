"""ЇҐЄ Studio — dictionary worker. Runs inside venv_uk (pymorphy3 + VESUM) and stays alive, so checks are instant.

Protocol: one JSON line in  {"text": "..."}  ->  one JSON line out  {"unknown": [...], "marked": [[word, tags], ...], "gram": [[what, words], ...]}.
{"rows": ["...", ...]}  ->  {"unknown": [], "gram": [[row number, what, words], ...]}: grammar_uk.py on many lines.
Rules are the same as skill/scripts/spellcheck_uk.py; its STOP list (function words missing from VESUM) is read
from that script, so there is one list to maintain.  Usage:  python -I spell_worker.py <path to spellcheck_uk.py>
"""
import ast, json, os, re, sys

sys.stdin.reconfigure(encoding='utf-8')
sys.stdout.reconfigure(encoding='utf-8', newline='\n')
import pymorphy3

WORD = re.compile(r"[А-Яа-яІіЇїЄєҐґ'’ʼ]+(?:-[А-Яа-яІіЇїЄєҐґ'’ʼ]+)*")
MARK = {'Slng', 'Infr', 'Arch', 'Dist', 'alt', 'v-u'}


def stop_words(path):
    """STOP = set('...'.split()) in spellcheck_uk.py -> the words."""
    try:
        for node in ast.parse(open(path, encoding='utf-8').read()).body:
            if isinstance(node, ast.Assign) and any(getattr(t, 'id', None) == 'STOP' for t in node.targets):
                return set(node.value.args[0].func.value.value.split())
    except Exception:  # noqa: BLE001 — a missing list only makes the check stricter
        pass
    return set()


STOP = stop_words(sys.argv[1]) if len(sys.argv) > 1 else set()
m = pymorphy3.MorphAnalyzer(lang='uk')
if len(sys.argv) > 1: sys.path.insert(0, os.path.dirname(os.path.abspath(sys.argv[1])))
try: from grammar_uk import grammar
except ImportError: grammar = lambda m, s: []
cache = {}


def check(text):
    unknown, marked, seen = [], [], set()
    if len(cache) > 300000: cache.clear()  # it lives as long as Studio
    for w in WORD.findall(text):
        w = w.strip("'’ʼ").replace('’', "'").replace('ʼ', "'")
        lw = w.lower()
        if len(w) < 2 or lw in STOP or w in seen:
            continue
        seen.add(w)
        if lw not in cache:
            known = m.word_is_known(lw) or all(m.word_is_known(p) for p in lw.split('-') if p)
            mk = set()
            if known and m.word_is_known(lw):
                tags = [set(p.tag.grammemes) & MARK for p in m.parse(lw)]
                if tags and all(tags):
                    mk = set().union(*tags)
            cache[lw] = (known, sorted(mk))
        known, mk = cache[lw]
        if not known:
            unknown.append(w)
        elif mk:
            marked.append([w, ','.join(mk)])
    return {'unknown': unknown, 'marked': marked}


print(json.dumps({'ready': True}), flush=True)
for line in sys.stdin:
    try:
        q = json.loads(line)
        if 'rows' in q: res = {'unknown': [], 'gram': [[i, *x] for i, s in enumerate(q['rows']) for x in grammar(m, s)]}
        else: res = {**check(q.get('text', '')), 'gram': grammar(m, q.get('text', ''))}
    except Exception as e:  # noqa: BLE001
        res = {'error': f'{type(e).__name__}: {e}'}
    print(json.dumps(res), flush=True)
