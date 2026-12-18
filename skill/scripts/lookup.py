"""Online dictionaries, one word at a time: what an English word or slang means, whether a Ukrainian word or phrase is right.

  python -I lookup.py en "<word or phrase>" [...]    # meaning: vocabulary.com + Urban Dictionary (slang, memes, dirty jokes)
  python -I lookup.py uk "<слово чи зворот>" [...]   # тлумачення й «як сказати правильно»: slovnyk.ua + goroh.pp.ua «Слововживання»
  python -I lookup.py syn "<слово>" [...]            # синоніми: goroh.pp.ua

When: a pun or slang you are not sure of, a term for the glossary, a word the checks doubt. NOT for every line and not for whole
files: at most LIMIT words a run, a pause between requests to one site, answers are kept for 60 days.
Only the word itself goes out — never game texts, names of unreleased games or anything about the user.
Order of trust: the user's decisions and glossary.md > terms.py (game terms) > these pages. Urban Dictionary is written by anyone:
it explains slang, its tone is no model. slovnyk.ua marks some advice as made by AI and unchecked («ШІ») — shown here as [?].
Merriam-Webster refuses programs, so there is only a link: open it by hand. slovnyk.ua knows single words: for a phrase
its advice is looked up on the page of the first long word. «НЕ» = a mistake; «краще» (goroh) is often only a livelier phrase.
"""
import hashlib, html, json, os, re, sys, tempfile, time, urllib.error, urllib.parse, urllib.request

LIMIT, PAUSE, KEEP = 15, 2.1, 60 * 86400
CACHE = os.path.join(tempfile.gettempdir(), 'ukrainizer_lookup')
_last = {}


def get(url):
    """Page text ('' — no such page), from the cache when it is fresh. Raises OSError when the site does not answer."""
    p = os.path.join(CACHE, hashlib.sha1(url.encode()).hexdigest())
    if os.path.exists(p) and time.time() - os.path.getmtime(p) < KEEP:
        with open(p, encoding='utf-8') as f: return f.read()
    host = urllib.parse.urlsplit(url).netloc
    time.sleep(max(0, _last.get(host, 0) + PAUSE - time.time()))
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (compatible; ukrainizer-lookup)'}), timeout=20) as r:
            t = r.read().decode('utf-8', 'replace')
    except urllib.error.HTTPError as e:
        if e.code != 404: raise
        t = ''
    finally: _last[host] = time.time()
    os.makedirs(CACHE, exist_ok=True)
    with open(p, 'w', encoding='utf-8') as f: f.write(t)
    return t


def text(h): return re.sub(r'\s+([,.;:!?])', r'\1', re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', h))).strip()).replace('\u0301', '')


def cut(s, n=260): return s if len(s) <= n else s[:n].rsplit(' ', 1)[0] + '…'


def q(s): return urllib.parse.quote(s.strip())


def vocabulary(w, t=None):
    t = get(f'https://www.vocabulary.com/dictionary/{q(w)}') if t is None else t
    out = [cut(text(x), 400) for x in re.findall(r'<p class="short">(.*?)</p>', t, re.S)[:1]]
    for pos, d in re.findall(r'<div class="definition">\s*<div[^>]*class="pos-icon[^"]*"[^>]*>(.*?)</div>(.*?)</div>', t, re.S)[:8]: out.append(f'{text(pos)} {cut(text(d), 160)}')
    return out


def urban(w, t=None):
    t = get(f'https://api.urbandictionary.com/v0/define?term={q(w)}') if t is None else t
    xs = [x for x in json.loads(t or '{}').get('list', []) if x['word'].lower() == w.strip().lower()]
    clean = lambda s: cut(re.sub(r'\s+', ' ', re.sub(r'\[([^\]]*)\]', r'\1', s)))
    return [clean(x['definition']) + (f"  | {clean(x['example'])}" if x['example'] else '') for x in xs[:3]]


def slovnyk(w, t=None, phrase=''):
    t = get(f'https://slovnyk.ua/{q(w.lower())}') if t is None else t
    out = [] if phrase else [f'{i}. {cut(text(x), 200)}' for i, x in enumerate(re.findall(r'<span class="definition-text">(.*?)</span>', t, re.S)[:5], 1)]
    i = t.find('id="advisor"'); seen = set()
    if i < 0: return out
    end = re.search(r'<section[^>]*class="module', t[i:]); t = t[i:i + end.start()] if end else t[i:]
    bare = lambda h: text(re.sub(r'<details.*?</details>', ' ', h, flags=re.S)).split(' ✗')[0].split(' Повідомити про')[0].strip(' ·')
    for a in re.split(r'<(?:div|li) class="advice-pair', t)[1:]:
        arrow = re.search(r'<[^<>]*class="(arrow|advice-eq)"', a)
        if not arrow: continue
        before, right = bare('<' + a[:arrow.start()]), a[arrow.start():]
        vs = [v for v in (cut(bare(v), 120) for v in right.split('<div class="advice-variant">')[1:]) if v]
        if not before or not vs or before in seen or (phrase and phrase.lower() not in before.lower() and before.lower() not in phrase.lower()): continue
        seen.add(before); wrong = arrow.group(1) == 'arrow'
        out.append(f"{'НЕ ' if wrong else ''}«{before}» {'→' if wrong else '='} {'; '.join(vs[:4])}{'  [?]' if 'data-trust-author="ШІ"' in right else ''}")
    return out[:14]


def goroh(w, section, t=None):
    t = get(f'https://goroh.pp.ua/{q(section)}/{q(w.lower())}') if t is None else t
    i = t.find('<div class="list">'); j = t.find('Найцікавіші слова', i); s = t[i:j if j > 0 else len(t)] if i >= 0 else ''
    s = re.sub(r'<script.*?</script>|<style.*?</style>|<button.*?</button>', ' ', s, flags=re.S)
    lines = [x for x in (text(x) for x in re.split(r'</(?:div|li|p|h\d|tr)>', s)) if len(x) > 2 and 'Відключити рекламу' not in x]
    if section != 'Слововживання': return [cut(x, 200) for x in lines[:16] if not x.startswith('Словник')]
    out = []  # «wrong» / «Правильніше: right <book>», and longer explanations
    for prev, x in zip([''] + lines, lines):
        if x.startswith('Правильніше:'): out.append(f'«{cut(prev, 80)}» → краще {cut(x[12:].strip(), 160)}')
        elif len(x) > 90: out.append(cut(x, 300))
    return list(dict.fromkeys(out))[:10]


def show(title, fn, *a, **k):
    try: rows = fn(*a, **k)
    except (OSError, ValueError) as e: print(f'  {title}: не відповідає ({e})'); return
    print(f'  {title}:' + ('' if rows else ' нічого'))
    for r in rows: print('    ' + r)


def main():
    sys.stdout.reconfigure(encoding='utf-8'); a = sys.argv[1:]
    if len(a) < 2 or a[0] not in ('en', 'uk', 'syn'): print(__doc__); return
    if len(a) - 1 > LIMIT: sys.exit(f'Не більше {LIMIT} слів за раз: це довідка для сумнівних слів, а не перевірка всього тексту.')
    for w in a[1:]:
        print(f'# {w}')
        if a[0] == 'en':
            show('vocabulary.com', vocabulary, w); show('Urban Dictionary', urban, w)
            print(f'  Merriam-Webster (відкрити вручну): https://www.merriam-webster.com/dictionary/{q(w)}')
        elif a[0] == 'uk':
            words = w.split(); key = next((x for x in words if len(x) > 3), w)
            show('slovnyk.ua', slovnyk, key, phrase=w if len(words) > 1 else '')
            show('goroh.pp.ua, слововживання', goroh, key, 'Слововживання')
        else: show('goroh.pp.ua, синоніми', goroh, w, 'Синонімія')


if __name__ == '__main__': main()
