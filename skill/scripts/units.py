"""Which lines of a game are the same line, and which only look the same in English ("Green" = a colour and a surname).

The same English text gets ONE translation only when its references (pl / cs / ru) and, for short labels, its context agree too.
A game whose strings have their own keys (locres, JSON) needs no grouping: one key — one line of units.json. A game without keys
(Articy, text inside assets) groups its records here, never by the English text alone:

  import units
  lines, places = units.group([{"en": ..., "pl": ..., "ru": ..., "ctx": "Settings > Crosshair", "place": 12345}, ...])
      # lines  -> units.json ("key" does not depend on the order, so it survives a game update; "n" — how many places)
      # places -> {key: [place, ...]}: where the build script writes the translation of this key

ctx  — anything that says where the text stands: menu path, widget or table name, speaker, what a button belongs to.

  python -I units.py check <WORK>     # after the translation: one Ukrainian text for English lines whose references differ
"""
import collections, hashlib, json, os, re, sys

REFS = ('pl', 'cs', 'ru')  # as in pipeline.py: the first one a line has is its main reference
SHORT = 4   # words: longer lines hardly ever mean two things
LABEL = 6   # words: up to this long a line gets its context fields


def norm(s):
    """Text without case, punctuation and spaces; what has no letters or digits stays as it is."""
    s = (s or '').strip()
    return re.sub(r'[\W_]+', '', s).casefold() or s


def main_ref(u): return next((u[l] for l in REFS if u.get(l)), '')


def group(records):
    lines, places = {}, collections.defaultdict(list)
    for r in records:
        short = len(r['en'].split()) <= SHORT
        same = [r['en']] + [norm(r.get(l)) for l in REFS] + [str(r.get('ctx') or '') if short else '']
        key = 'u' + hashlib.sha1(json.dumps(same, ensure_ascii=False).encode('utf-8')).hexdigest()[:12]
        if key not in lines: lines[key] = {'key': key, **{k: v for k, v in r.items() if k not in ('key', 'place', 'n')}, 'n': 0}
        lines[key]['n'] += 1; places[key].append(r.get('place'))
    return list(lines.values()), dict(places)


def senses(units):
    """{norm(en): {norm(reference): reference}} of the short English lines that have more than one reference text."""
    out = collections.defaultdict(dict)
    for u in units:
        ref = main_ref(u)
        if ref and len(u['en'].split()) <= SHORT: out[norm(u['en'])].setdefault(norm(ref), ref.strip())
    return {k: v for k, v in out.items() if len(v) > 1}


def context(u, many):
    """What the translator must know about the line besides its text (many = senses(units))."""
    out = {}
    if len(u['en'].split()) <= LABEL:
        for k in ('cat', 'ctx', 'file'):
            v = u.get(k); v = ', '.join(map(str, v)) if isinstance(v, list) else str(v or '')
            if v: out[k] = v[:160]
    other = [t[:60] for n, t in many.get(norm(u['en']), {}).items() if n != norm(main_ref(u))] if main_ref(u) else []
    if other: out['not'] = other[:4]
    return out


SPOKEN = re.compile(r'(?<![a-z])(?:subtitles?|dialog(?:ue)?s?|dlg|narrat(?:ive|ion|or)|nar|barks?|quotes?|conversations?|speech|cutscenes?|ctsn|'
                    r'npc|voice|vo|notes?|diary|diaries|letters?|journals?|story|lore|poems?|songs?)(?![a-z])', re.I)
MENU = re.compile(r'(?<![a-z])(?:options?|settings?|menu|ui|hud|speakers?)(?![a-z])', re.I)


def where(u):
    """Everything that says where the line stands, as separate words: CamelCase is split (SubtitleSpeakers = subtitle speakers)."""
    s = ' '.join(str(x) for x in (u.get('key', u.get('id')), u.get('cat'), u.get('ctx'), u.get('file')) if x)
    return re.sub(r'(?<=[a-z])(?=[A-Z])', ' ', s)


def spoken(u, pattern=None):
    """Dialogue, barks, notes: the text a strong translator must get. pattern (project.json "spoken") replaces the guess by key and context."""
    if pattern: return bool(re.search(pattern, ' '.join(str(x) for x in (u.get('key', u.get('id')), u.get('cat'), u.get('ctx'), u.get('file')) if x), re.I))
    w = where(u); return bool(SPOKEN.search(w)) and not MENU.search(w)


def suspects(units, tr):
    """[(en, uk, [(key, reference)])]: one Ukrainian text stands for English lines with different references."""
    many, seen = senses(units), collections.defaultdict(dict)
    for u in units:
        uk = str(tr.get(str(u.get('key', u.get('id')))) or '')
        if uk and norm(u['en']) in many and main_ref(u):
            seen[norm(u['en']), norm(uk)].setdefault(norm(main_ref(u)), (u, uk))
    return [(next(iter(v.values()))[0]['en'], next(iter(v.values()))[1], [(u.get('key', u.get('id')), main_ref(u)) for u, _ in v.values()])
            for v in seen.values() if len(v) > 1]


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    if len(sys.argv) != 3 or sys.argv[1] != 'check': print(__doc__); return
    load = lambda n: json.load(open(os.path.join(sys.argv[2], n), encoding='utf-8-sig'))
    tr = load('translation_uk.json')
    if isinstance(tr, list): tr = {str(x.get('id', x.get('key'))): x.get('uk', '') for x in tr}
    found = suspects(load('units.json'), tr)
    print(f'{len(found)} — один переклад на різний зміст? (синоніми в довідці — не помилка)')
    for en, uk, where in found: print(f'  {en!r} -> {uk!r}: ' + ' / '.join(f'{k}: {r[:50]}' for k, r in where))


if __name__ == '__main__': main()
