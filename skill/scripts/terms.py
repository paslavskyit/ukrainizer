"""Dictionary of Ukrainian video-game terms (dicts/videogame_terms/terms.csv, CC BY-NC-SA): 1400 English terms -> Ukrainian.

A reference, not a law: the project's glossary.md and the user's own decisions win over it.

  python -I terms.py find "<term>" [...]       # entries with the term, with descriptions
  python -I terms.py for <file.json> [--out f] # only the terms that occur in these lines ([{"en"}, ...]): units.json, a batch…
"""
import collections, csv, json, os, re, sys

# realpath: the skill is reached through the link ~/.claude/skills/ukrainizer, and dicts/ is next to the real folder
FILE = os.path.join(os.path.dirname(os.path.realpath(__file__)), '..', '..', 'dicts', 'videogame_terms', 'terms.csv')
WORD = re.compile(r"[A-Za-z0-9+]+(?:['’.-][A-Za-z0-9]+)*")
_index, _longest = None, 1


def entries():
    if not os.path.exists(FILE):
        print('terms.py: словника термінів немає:', os.path.normpath(FILE), file=sys.stderr); return []
    with open(FILE, encoding='utf-8') as f: rows = list(csv.reader(f))[1:]
    clean = lambda s: re.sub(r'\s*\n\s*', ' / ', s.strip())
    return [{'en': clean(x[1]), 'section': x[2].strip(), 'about': x[3].strip(), 'uk': [clean(y) for y in x[4:] if y.strip()]}
            for x in rows if any(y.strip() for y in x[4:])]


def forms(en):
    """"dexterity (dex)" -> dexterity, dex; "EXP / XP" -> EXP, XP; "advantage (on a roll)" -> advantage."""
    m = re.search(r'\(([^)]*)\)', en); out = [re.sub(r'\([^)]*\)', ' ', en)]
    if m and len(m.group(1).split()) == 1: out += m.group(1).split(',')
    return [' '.join(WORD.findall(p)) for o in out for p in o.split('/') if WORD.search(p)]


def index():
    global _index, _longest
    if _index is None:
        _index = collections.defaultdict(list)
        for e in entries():
            for f in forms(e['en']):
                key = f if len(f) <= 3 else f.lower()  # short abbreviations (AI, XP, con) only in their own letter case
                if len(f) <= 3 and f.islower() and '(' in e['en']: continue  # "con", "int": too many false hits
                if e not in _index[key]: _index[key].append(e)
                _longest = max(_longest, len(f.split()))
    return _index


def find(text):
    """Entries whose term occurs in the English text, longest terms first; a term inside a longer found one is skipped."""
    ix, ws, used, out = index(), WORD.findall(re.sub(r'<[^>]*>|\{[^}]*\}', ' . ', text or '')), set(), []
    for n in range(min(_longest, len(ws)), 0, -1):
        for i in range(len(ws) - n + 1):
            if used & set(range(i, i + n)): continue
            g = ' '.join(ws[i:i + n]); low = g.lower()
            for k in (g, low, low[:-1] if low.endswith('s') else '', low[:-2] if low.endswith('es') else ''):
                hit = ix.get(k) if k else None
                if hit and (len(k) > 3 or k == g or k.lower() != k):
                    used |= set(range(i, i + n)); out += [e for e in hit if e not in out]; break
    return out


def line(e): return f"{e['en']} — {'; '.join(e['uk'])}"


def report(rows):
    """"term — translations (how many lines)", for the lines given."""
    c, by = collections.Counter(), {}
    for x in rows:
        for t in {line(e) for e in find(x.get('en'))}: c[t] += 1
    return [f'{t}  ({n})' for t, n in sorted(c.items())]


def main():
    sys.stdout.reconfigure(encoding='utf-8'); a = sys.argv[1:]
    out = a[a.index('--out') + 1] if '--out' in a else None
    if out: i = a.index('--out'); del a[i:i + 2]
    if len(a) >= 2 and a[0] == 'find':
        for q in a[1:]:
            for e in entries():
                if q.lower() in e['en'].lower(): print(f"{line(e)}   [{e['section']}]" + (f"\n    {' '.join(e['about'].split())}" if e['about'] else ''))
    elif len(a) == 2 and a[0] == 'for':
        with open(a[1], encoding='utf-8-sig') as f: rep = report(json.load(f))
        if out:
            with open(out, 'w', encoding='utf-8') as f: f.write('\n'.join(rep) + '\n')
            print(len(rep), 'terms ->', out)
        else: print('\n'.join(rep))
    else: print(__doc__)


if __name__ == '__main__': main()
