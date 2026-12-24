"""Grammar and mechanics the dictionary can prove wrong: agreement, prepositions, «вона пішов», doubled words, lost numbers.

  venv_uk/Scripts/python -I grammar_uk.py <translation_uk.json | qa.json> [units.json]

Few rules on purpose: each fires only when NO reading of the words in VESUM is right, and was measured on finished translations
(Norse, The Mound and one more). «Просякнутий кров'ю», «оповита тінню» are correct, so a case mismatch alone is not reported.
Meaning, style, case government and most agreement over a distance are not for rules: an editor or «Перевірка з Claude» reads them.
ЇҐЄ Studio (spell_worker.py) and pipeline.py check use this module.
"""
import json, os, re, sys

CASES = {'nomn', 'gent', 'datv', 'accs', 'ablt', 'loct', 'voct'}; GENDERS = {'masc', 'femn', 'neut'}; PERSONS = {'1per', '2per', '3per'}
GOV = {**dict.fromkeys('без від од для біля окрім посеред замість задля'.split(), {'gent'}), 'до': {'gent'}, 'крізь': {'accs'}, 'при': {'loct'},
       'над': {'ablt', 'accs'}, 'під': {'ablt', 'accs'}, 'між': {'ablt', 'accs', 'gent'}, 'перед': {'ablt', 'accs'}}
PRON = {'я': ('1per', 'sing'), 'ми': ('1per', 'plur'), 'ти': ('2per', 'sing'), 'ви': ('2per', 'plur'), 'він': ('masc', 'sing'), 'вона': ('femn', 'sing'),
        'воно': ('neut', 'sing'), 'вони': ('3per', 'plur')}
FREE = set('сам самий весь увесь один інший перший другий який такий цей той мій твій свій наш ваш їхній ніякий жоден кожен всякий винний можний'.split())
TOKEN = re.compile(r"[А-Яа-яІіЇїЄєҐґ]+(?:['’ʼ-][А-Яа-яІіЇїЄєҐґ]+)*|[^\sА-Яа-яІіЇїЄєҐґ]+")
TWICE_OK = set('ні так ну ой ха хе га далі ледве дуже геть тихо швидше давай стій іди йди біжи ось он все що то де сто раз бах бум тук кап гав хай нехай ще хто як до мало багато довго'.split())
_seen = {}


def clean(s): return re.sub(r'\s+', ' ', re.sub(r'<[^>]*>', '', re.sub(r'\{[^}]*\}|%\d*\$?[sdif]', ' # ', s.replace('\\n', ' ')))).strip()


def tags(m, w):
    w = w.lower().replace('’', "'").replace('ʼ', "'")
    if len(_seen) > 200000: _seen.clear()
    if (id(m), w) not in _seen: _seen[id(m), w] = m.parse(w) if m.word_is_known(w) else []
    return _seen[id(m), w]


def forms(parses):
    """{(case, gender or plur)} of all readings; None: some reading has no case (an indeclinable word fits everywhere)."""
    out = set()
    for p in parses:
        g = p.tag.grammemes; c = g & CASES
        if not c or 'Fixd' in g: return None
        out |= {(a, b) for a in c for b in ({'plur'} if 'plur' in g else g & GENDERS or GENDERS)}
    return out


def agree(pron, parses):
    who, num = PRON[pron]
    for p in parses:
        g = p.tag.grammemes
        if 'impr' in g or not ('past' in g or g & PERSONS): return True
        if 'past' in g:
            if ('plur' in g) == (num == 'plur') and (num == 'plur' or who in PERSONS or who in g): return True
        elif ('3per' if who in GENDERS else who) in g and num in g: return True
    return False


def grammar(m, text):
    """[(what is wrong, the words)]"""
    t = TOKEN.findall(clean(text)); out = []
    for i, (a, b) in enumerate(zip(t, t[1:])):
        y = tags(m, b); l = a.lower()
        if not y: continue
        prev = t[i - 1].lower() if i else ''; nxt = t[i + 2].lower() if i + 2 < len(t) else ''
        if nxt.startswith('.') and len(b) < 6 and i + 3 < len(t) and t[i + 3][0].islower(): continue  # «до макс. здоров'я»
        if l in GOV and not b[0].isupper() and '-' not in b and all(p.tag.POS in ('NOUN', 'ADJF') for p in y):
            f = forms(y)
            if f and not {c for c, _ in f} & GOV[l] and not b.endswith('ів'): out.append(('відмінок після прийменника', f'{a} {b}'))
        x = tags(m, a)
        if x and (not b[0].isupper() or a.isupper() and b.isupper() and len(a) > 1) and all(p.tag.POS == 'ADJF' for p in x) and all(p.tag.POS == 'NOUN' for p in y) and not {p.normal_form for p in x} & FREE:
            f, g = forms(x), forms(y)
            joined = {c for _, c in f or ()} == {'plur'} and nxt in ('і', 'й', 'та', 'або', 'чи', ',') or {c for _, c in g or ()} == {'plur'} and prev in ('і', 'й', 'та', 'або', 'чи', ',')
            if f and g and not f & g and not joined:  # «вкрадені порох і матеріали», «лівий і правий боки»
                same_case = {c for c, _ in f} & {c for c, _ in g}; relational = re.search(r'[сц]ьк(ий|а|е|і|ого|ої|ому|ій|у|им|ою|их|ими)$', l)
                depends = {c for c, _ in g} & {'ablt', 'gent', 'datv'}  # «гідний престолу», «вкритий снігом»: the noun hangs on the adjective
                if relational or same_case and not depends: out.append(('рід, число чи відмінок', f'{a} {b}'))
        if l in PRON and prev not in ('#', 'і', 'й', 'та', 'ні') and all(p.tag.POS == 'VERB' for p in y) and not agree(l, y): out.append(('підмет і дієслово', f'{a} {b}'))
    return out


def mechanics(en, uk):
    """What needs no dictionary: [(what, the words)]"""
    out, u, e = [], clean(uk), clean(en)
    for m in re.finditer(r"(?<![\w'’-])([А-Яа-яІіЇїЄєҐґ'’]{2,}) \1(?![\w'’-])", u, re.I):
        if m.group(1).lower() not in TWICE_OK and not re.search(r'\b(\w+) \1\b', e, re.I): out.append(('слово двічі', m.group(0)))
    for m in re.finditer(r'\b(?=\w*[A-Za-z])(?=\w*[А-Яа-яІіЇїЄєҐґ])[A-Za-zА-Яа-яІіЇїЄєҐґ]{3,}\b', u): out.append(('латинська літера в слові', m.group(0)))
    if len(re.findall(r'\b(?:the|you|your|is|are|was|to|and|in|on|for|with|this|that|it|have|has|not|will|can|be|my|we|they|he|she)\b', e, re.I)) >= 2 and not re.search('[А-Яа-яІіЇїЄєҐґ]', u): out.append(('лишилося англійською', u[:60]))
    d = lambda s: sorted(x.lstrip('0') for x in re.findall(r'\d+', re.sub(r'(?<=\d)[ ,.  ](?=\d)', '', s)))
    units = re.search(r'\b(?:feet|foot|ft|inch(?:es)?|miles?|mph|pounds?|lbs?|ounces?|oz|gallons?|yards?|degrees|fahrenheit|[ap]\.?m)\b|°|\d\s*[\'"″′]', e, re.I)  # converted on purpose
    if not units and d(e) and d(u) and d(e) != d(u) and len(d(e)) == len(d(u)): out.append(('інше число', ', '.join(d(e)) + ' → ' + ', '.join(d(u))))
    return out


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    if len(sys.argv) < 2: print(__doc__); return
    import pymorphy3
    load = lambda p: json.load(open(p, encoding='utf-8-sig')); data = load(sys.argv[1]); m = pymorphy3.MorphAnalyzer(lang='uk')
    units = {str(u.get('key', u.get('id'))): u.get('en', '') for u in load(sys.argv[2])} if len(sys.argv) > 2 and os.path.exists(sys.argv[2]) else {}
    rows = [(k, units.get(k, ''), v) for k, v in data.items()] if isinstance(data, dict) else [(str(x.get('id', x.get('key'))), x.get('en') or units.get(str(x.get('id')), ''), x.get('uk')) for x in data]
    n = 0
    for k, en, uk in rows:
        for what, w in grammar(m, uk or '') + mechanics(en or '', uk or ''): n += 1; print(f'{k}\t{what}\t{w}\t{clean(uk)[:120]}')
    print(f'{len(rows)} lines, {n} findings')


if __name__ == '__main__': main()
