"""Long lists for the user go to their own tabs of ЇҐЄ Studio, not into the talk: there every item has its buttons.

  python -I ask.py terms   <WORK> <terms.json>   # [{"en", "uk", "alt": ["…"], "why"}] -> «Глосарій»: uk = your recommendation, already in glossary.md
  python -I ask.py lines   <WORK> <lines.json>   # [{"id", "type", "why", "fix"}] -> «Перевірка» (ai_check.json): a doubtful line, what is wrong, a ready text
  python -I ask.py answers <WORK>                # what the user has decided about the terms and how many still wait
  python -I ask.py accept  <WORK>                # the user said «take all you recommend»: nothing waits any more

Afterwards ask with one card (AskUserQuestion): «Прийняти всі мої варіанти (радимо)» — then `accept` — or «Перегляну сам» — then stop:
the user presses «Продовжити етап» when done. A term decided otherwise is already changed in glossary.md by Studio; lines the user accepts or
edits get into edits/ like any other edit. A line's remark disappears by itself when its text changes.
"""
import json, os, sys, time, zlib
if (_here := os.path.dirname(os.path.abspath(__file__))) not in sys.path: sys.path.insert(0, _here)
import pipeline as PL  # noqa: E402
import release_snapshot as R  # noqa: E402

TERMS = os.path.join('proposals', 'ai.jsonl')  # beside the members' own proposals; decisions.json holds the answers to all
DECISIONS = os.path.join('proposals', 'decisions.json')
LINES = 'ai_check.json'


def crc(s): return format(zlib.crc32(s.encode('utf-8')), 'x')


def answer(x):
    """decisions.json: "accepted" | "rejected" | {"state", "uk": the variant the user chose} -> (state, uk)."""
    return (str(x.get('state') or 'open'), str(x.get('uk') or '')) if isinstance(x, dict) else (str(x or 'open'), '')


def asked(work):
    """[{pid, en, uk, alt, why, t, state, chosen}] in the order they were asked."""
    dec = PL.soft(os.path.join(work, DECISIONS)); out = []
    try:
        with open(os.path.join(work, TERMS), encoding='utf-8') as f: lines = f.read().splitlines()
    except OSError: return []
    for l in lines:
        try: x = json.loads(l)
        except ValueError: continue
        if isinstance(x, dict) and x.get('pid') and x.get('en'): st, uk = answer(dec.get(x['pid'])); out.append({**x, 'state': st, 'chosen': uk or x.get('uk') or ''})
    return out


def terms(work, rows):
    """-> how many were added; a term that waits already is not asked twice."""
    wait = {x['en'].lower() for x in asked(work) if x['state'] == 'open'}; t = int(time.time() * 1000); new = []
    for x in rows:
        en, uk = (str(x.get(k) or '').strip() for k in ('en', 'uk'))
        if not en or not uk: raise ValueError(f'Потрібні en та uk: {json.dumps(x, ensure_ascii=False)}')
        if en.lower() in wait: continue
        wait.add(en.lower()); alt = list(dict.fromkeys(str(a).strip() for a in x.get('alt') or [] if str(a).strip() and str(a).strip() != uk))
        new.append({'pid': f'ai-{t}-{len(new)}', 'en': en[:200], 'uk': uk[:200], 'alt': [a[:200] for a in alt[:4]], 'why': str(x.get('why') or '').strip()[:500], 'by': 'ШІ', 't': time.strftime('%Y-%m-%d %H:%M')})
    if new:
        os.makedirs(os.path.join(work, 'proposals'), exist_ok=True)
        with open(os.path.join(work, TERMS), 'a', encoding='utf-8') as f: f.writelines(json.dumps(x, ensure_ascii=False) + '\n' for x in new)
    return len(new)


def lines(work, rows):
    """-> (added, ids that are not in the translation)."""
    tr = R.current_strings(work); f = os.path.join(work, LINES); d = PL.soft(f); items = d.setdefault('items', {}); n, bad = 0, []
    for x in rows:
        k = str(x.get('id', x.get('key'))); uk = tr.get(k)
        if not uk: bad.append(k); continue
        if not str(x.get('why') or '').strip(): raise ValueError(f'{k}: напишіть у why, що не так')
        items[k] = {'sum': crc(uk), 'type': str(x.get('type') or 'сумнівне')[:40], 'why': str(x['why']).strip()[:500], 'fix': '' if x.get('fix') == uk else str(x.get('fix') or '')}; n += 1
    if n: PL.save(f, {'seen': {}, **d})
    return n, bad


def main():
    a = sys.argv[1:]
    if len(a) < 2 or a[0] not in ('terms', 'lines', 'answers', 'accept') or not os.path.isdir(a[1]) or a[0] in ('terms', 'lines') and len(a) < 3: print(__doc__); return
    cmd, work = a[0], os.path.abspath(a[1])
    if os.path.basename(work).lower() == 'work': work = os.path.dirname(work)  # older projects: Studio reads both files from the project folder only
    if cmd in ('terms', 'lines'):
        rows = PL.load(a[2])
        if not isinstance(rows, list): sys.exit(f'{a[2]}: потрібен список')
        try:
            if cmd == 'terms': print(f'Термінів у «Глосарії» чекає рішення: +{terms(work, rows)}'); return
            n, bad = lines(work, rows); print(f'Зауважень у «Перевірці»: +{n}' + (f'; немає в перекладі: {", ".join(bad[:10])}' if bad else '')); return
        except ValueError as e: sys.exit(str(e))
    xs = asked(work); wait = [x for x in xs if x['state'] == 'open']
    if cmd == 'accept':
        f = os.path.join(work, DECISIONS); PL.save(f, {**PL.soft(f), **{x['pid']: 'accepted' for x in wait}}); print(f'Прийнято: {len(wait)}'); return
    print(f'Вирішено: {len(xs) - len(wait)}, ще чекають: {len(wait)}')
    for x in xs:
        if x['state'] == 'accepted' and x['chosen'] != x['uk']: print(f'  {x["en"]} → {x["chosen"]} (не «{x["uk"]}»): glossary.md уже змінено, виправте в перекладеному')
        elif x['state'] == 'rejected': print(f'  {x["en"]}: користувач не вибрав, лишити «{x["uk"]}»')


if __name__ == '__main__': main()
