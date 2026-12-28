"""Translation pipeline for any engine once texts are in units.json = [{"key","en", <ref langs>}] (game-file order).

Context travels with the line: "cat" / "ctx" / "file" of units.json (short lines) and "not" — references of OTHER lines with
the same English text ("Green": pl "Zielony", not ["Green"]) — reach translators, editors and gender checkers (units.py).

Reference localizations (only for speaker/addressee gender, ти/ви, meaning — never calqued), priority order:
  "pl" (Polish, MAIN) > "cs" (Czech) > "ru" (Russian, only a fallback / second cross-check).
Put every one the game has into units.json; the pipeline passes along whichever are present.

Work dir layout (WORK = folder with units.json):
  units.json  auto.json  batches/bNN.json  out/bNN.json  translation_uk.json  overrides.json  rules.py  qa.json
  imported_uk.json  (someone else's finished translation, import_l10n.py)

  python -I pipeline.py batches   <WORK> <N> [--missing] [--no-memory]  # weight-balanced (words+3/line) translator batches;
                                                             # auto-fills strings w/o words and common UI labels (memory.py);
                                                             # bNN.terms.txt = video-game dictionary terms of the batch (terms.py)
                                                             # bNN.glossary.md = glossary.md with only the batch's terms (glossary.py)
                                                             # --missing: only lines still empty in translation_uk.json and out/
                                                             # --by claude|mixed|local: who translates (default: "translator" of project.json).
                                                             #   bNN.json — for Claude's translators, blNN.json — for a local model
                                                             #   (translate_llm.py); mixed: dialogue and notes -> Claude, the rest -> local;
                                                             #   --spoken REGEX (or "spoken" of project.json): which lines are dialogue
  python -I pipeline.py merge     <WORK>                     # auto.json + imported_uk.json + out/b*.json + reviewers' edits
                                                             # (review_out -> proof_out -> gender_out) + rules.py + overrides -> translation_uk.json
  python -I pipeline.py apply     <WORK> [--reviews "review_out/*.json"] [--backup v2]
                                                             # validated review edits -> translation_uk.json -> rules.py -> overrides.json
  python -I pipeline.py check     <WORK> <out-file.json>     # helpers' self-check before handing in: ids, tags, dictionary, Russianisms
  python -I pipeline.py qa        <WORK>                     # regenerate qa.json = [{id,en,<refs>,uk}] for qa_check.py / rusisms.py
  python -I pipeline.py split     <WORK> <prefix> <N> [--fields id,en,pl,ru,uk] [--min-words 3] [--gendered]
                                                             # review/proof/gender files <prefix>/<prefix>N.json from current text
  python -I pipeline.py fix       <WORK> <fixes.json> [--why "..."] [--force]  # [{"id", "uk"[, "why"]}] -> edits/<you>.jsonl and
                                                             # translation_uk.json: manual / coordinator fixes (overrides.json is read, not written)

translation_uk.json is the MASTER after merge (keep backups). Manual / coordinator / user fixes are applied last:
overrides.json (older projects, read only), then edits/<member>.jsonl of every member in time order (`fix`, ЇҐЄ Studio's
editor) — one file per person, so people working on one game never write the same file. rules.py (optional) =
RULES = [(compiled_regex, replacement), ...] applied to every value.
Review outputs are lists of {"id","uk","why"}; edits that break placeholders / newline count / edge spaces are rejected.
merge re-applies every reviewer file in stage order (REVIEW_DIRS; files inside a folder in numeric order: proof2 before
proof10), so re-merging never loses editors', proofreaders' or gender checkers' work (it used to keep only overrides).
Run each stage's split AFTER the previous stage is applied, so its reviewers see the current text.
"""
import collections, glob, json, os, re, shutil, subprocess, sys, tempfile, time, threading

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
PH = re.compile(r'\$[A-Za-z]\w*(?:\{[^}]*\})?|\[br\]|%n\d?(?![A-Za-zА-Яа-яІіЇїЄєҐґ])|\{[^}]*\}|<[^>]*>|%(?:\d+\$)?[sdifuvx](?![A-Za-zА-Яа-яІіЇїЄєҐґ])|\[\[[^\]]*\]\]|\\n')
# default global rule: full stop goes after the closing quote; ? ! ... stay inside
DEFAULT_RULES = [(re.compile(r'(?<!\.)\.»(?=\s*(?:\n|$))'), '».')]
REFS = ('pl', 'cs', 'ru')  # reference localizations, priority order
REVIEW_DIRS = ('review_out', 'proof_out', 'gender_out')  # reviewer outputs, in stage order (re-applied by merge)
# speaker/addressee gender is visible in these forms (uk/ru past tense, short adjectives, vocatives)
GENDERED = re.compile(r'\b(я|ти|ви|сам[аи]?|рад[аи]?|певн[аи]|готов[аи]?|ладна|винен|винна|повинна|я\s+\w+(?:ла|в))\b|\w+(?:ла|ал|ил|ыл|ел)\b', re.I)
# Polish: past tense / conditional (zrobiłem/zrobiłam, zrobiłeś/zrobiłaś, zrobił/zrobiła, zrobiłbym/zrobiłabym),
# gendered adjectives and pronouns (sam/sama, gotów/gotowa, powinienem/powinnam, on/ona, Pan/Pani)
GENDERED_PL = re.compile(r'\b(?:ja|ty|on|ona|pan|pani|sam|sama|gotów|gotowy|gotowa|pewien|pewny|pewna|rad|rada|winien|winna|'
                         r'powinienem|powinnam|powinieneś|powinnaś)\b|\b\w+ł(?:em|am|eś|aś|abym|bym|abyś|byś|a)?\b', re.I)


def gendered(s): return bool(s) and bool(GENDERED.search(s) or GENDERED_PL.search(s))


def ref_langs(units): return tuple(l for l in REFS if any(u.get(l) for u in units))


def opt(name, default=None):
    if name in sys.argv:
        i = sys.argv.index(name); v = sys.argv[i + 1]; del sys.argv[i:i + 2]; return v
    return default


def flag(name):
    if name in sys.argv: sys.argv.remove(name); return True
    return False


def load(p, default=None):
    if not os.path.exists(p): return default
    try:
        with open(p, encoding='utf-8-sig') as f: return json.load(f)
    except ValueError as e: sys.exit(f'Пошкоджений JSON: {p}: {e}')  # say which file, instead of a traceback


def save(p, data):
    """Atomic write (temp file + replace): a reader such as ЇҐЄ Studio never sees half a file. Retried while busy."""
    os.makedirs(os.path.dirname(os.path.abspath(p)), exist_ok=True)
    tmp = f'{p}.{os.getpid()}.{threading.get_ident()}.tmp'  # Studio saves the same file from several threads
    with open(tmp, 'w', encoding='utf-8') as f: json.dump(data, f, ensure_ascii=False, indent=1)
    for _ in range(30):
        try: os.replace(tmp, p); return
        except PermissionError: time.sleep(0.1)
    os.remove(tmp); raise OSError(f'Файл {os.path.basename(p)} зайнятий іншою програмою — спробуйте ще раз')


def save_rows(p, rows):
    """Helpers' input: a JSON array, one compact row per line, no empty fields — a third fewer tokens than indented JSON."""
    os.makedirs(os.path.dirname(os.path.abspath(p)), exist_ok=True)
    with open(p, 'w', encoding='utf-8') as f:
        f.write('[\n' + ',\n'.join(json.dumps({k: v for k, v in r.items() if v not in ('', None, [])}, ensure_ascii=False) for r in rows) + '\n]\n')


def main_ref(u):
    """The line's best reference only (pl > cs > ru): the others would only cost tokens. Gender checks get all of them."""
    return next(({l: u[l]} for l in REFS if u.get(l)), {})


def memory():
    """The shared UI memory module + data (memory.py)."""
    if HERE not in sys.path: sys.path.insert(0, HERE)  # python -I does not add the script's folder
    import memory as M
    return M, M.load()


def check(work, path):
    """Everything a helper must verify in its output, in one call (so that nobody writes such a script again)."""
    en = {str(u['key']): u['en'] for u in load(os.path.join(work, 'units.json'))}; bad = 0
    rows = load(path)
    if rows is None: print('NO FILE', path); return 1
    src = os.path.join(work, 'batches', os.path.basename(path))
    if os.path.basename(os.path.dirname(os.path.abspath(path))) == 'out' and os.path.exists(src):
        want, got = [str(x['id']) for x in load(src)], [str(x.get('id')) for x in rows]
        miss = [k for k in want if k not in set(got)]; dup = sorted({k for k in got if got.count(k) > 1})
        for name, ks in (('MISSING', miss), ('DUPLICATE', dup)):
            if ks: print(name, len(ks), ks[:20]); bad += len(ks)
    ok = []
    for x in rows:
        k, v = str(x.get('id')), x.get('uk')
        if k not in en: print('UNKNOWN id', k); bad += 1; continue
        pr = ['empty'] if not isinstance(v, str) or (not v.strip() and en[k].strip()) else problems(en[k], v)
        if pr: print('BAD', k, ', '.join(pr), '|', repr(en[k][:60]), '->', repr(str(v)[:60])); bad += 1
        if isinstance(v, str): ok.append({'id': k, 'uk': v})
    print(f'{len(rows)} lines, {bad} errors (fix them all)\n--- to review by eye:\n{lint(work, ok)}')
    return 1 if bad else 0


def lint(work, rows):
    """Russianisms + dictionary report for [{id, uk}], without what the user has already called fine in ЇҐЄ Studio (check_ok.json)."""
    fine = {}
    for d in (work, os.path.dirname(os.path.abspath(work))):  # units.json may live in <project>/work
        if os.path.exists(os.path.join(d, 'check_ok.json')): fine = load(os.path.join(d, 'check_ok.json'), {}); break
    words = {k.split('|', 1)[1] for k in fine if k.startswith('spell|')}; rus = {k.rsplit('|', 1)[1] for k in fine if k.startswith('rus|')}
    def keep(line):
        m = re.match(r'\s+\S.*?\[([^\]]+)\]', line)
        return not (m and m.group(1).lower() in rus) and line.split('\t')[0] not in words
    res = []
    with tempfile.TemporaryDirectory() as t:
        p = os.path.join(t, 'x.json'); save(p, rows); hun = os.path.join(HERE, '..', '..', 'dicts', 'uk_UA', 'uk_UA')
        for title, args in (('Russianisms (many false hits)', ['rusisms.py', p, '4']),
                            ('Dictionary', ['spellcheck_uk.py', p] + (['--hunspell', hun] if os.path.exists(hun + '.dic') else [])),
                            ('Agreement, prepositions, doubled words, numbers', ['grammar_uk.py', p, os.path.join(work, 'units.json')])):
            r = subprocess.run([sys.executable, '-I', os.path.join(HERE, args[0]), *args[1:]], capture_output=True, encoding='utf-8', errors='replace')
            out = r.stdout if r.returncode == 0 else f'FAILED (run with venv_uk): {r.stderr.strip().splitlines()[-1:]}'
            res.append(f'# {title}\n' + '\n'.join(x for x in out.split('\n## MARKED')[0].strip().splitlines() if keep(x))[:6000])
    return '\n'.join(res)


def overrides(work):
    """The last word on lines: overrides.json ({key: uk}, or a list of {id|key, uk[, why]}), then every member's journal
    edits/*.jsonl in time order — the latest edit of a line wins."""
    ov = load(os.path.join(work, 'overrides.json'), {})
    ov = {str(x.get('id', x.get('key'))): x['uk'] for x in ov} if isinstance(ov, list) else dict(ov or {})
    for x in journal(work): ov[x['id']] = x['new']
    return ov


def weight(x): return len(x['en'].split()) + 3


def prefix(k): return re.sub(r'[\d_]+[A-Za-z]?$', '', k)[:12]


def chunks(items, n):
    target = sum(map(weight, items)) / n; out, cur, w = [], [], 0
    for i, x in enumerate(items):
        cur.append(x); w += weight(x); nxt = items[i + 1] if i + 1 < len(items) else None
        key = x.get('key', x.get('id')); nkey = nxt and nxt.get('key', nxt.get('id'))
        if len(out) < n - 1 and w >= target and nxt and (prefix(nkey) != prefix(key) or w >= target * 1.12):
            out.append(cur); cur, w = [], 0
    out.append(cur); return out


def edge(s): return (len(s) - len(s.lstrip(' ')), len(s) - len(s.rstrip(' ')))


MOD = re.compile(r'\{([^{}]*)\}\|(plural|ordinal|gender)\(')  # Unreal text format: {N} {N}|plural(one=день,few=дні,many=днів,other=дня)
PLURALS = {'zero', 'one', 'two', 'few', 'many', 'other'}


def modifiers(s):
    """Unreal's {x}|plural(…) / |gender(…) -> (text with every modifier replaced by its last form, [(arg, kind, [forms])]).
    forms is None when the bracket is not closed."""
    out, mods, i = '', [], 0
    while True:
        m = MOD.search(s, i)
        if not m: return out + s[i:], mods
        out += s[i:m.start()]; depth, quoted, parts, j = 1, False, [''], m.end()
        while j < len(s) and depth:
            c = s[j]; j += 1
            if c == '"': quoted = not quoted
            if not quoted: depth += {'(': 1, ')': -1}.get(c, 0)
            if not depth: break
            if c == ',' and depth == 1 and not quoted: parts.append('')
            else: parts[-1] += c
        mods.append((m.group(1), m.group(2), None if depth else [p.strip() for p in parts]))
        out += s[m.start():] if depth else re.sub(r'^\w+\s*=', '', parts[-1].strip())
        i = len(s) if depth else j


def form_problems(en_mods, uk_mods, en):
    """What breaks Unreal's plural / gender forms: the player would see the raw «|plural(…)» or a wrong word."""
    p, args = [], {a for a, _, _ in en_mods} | set(re.findall(r'\{([^{}]*)\}', en))
    for arg, kind, forms in uk_mods:
        if arg not in args: p.append(f'|{kind}: змінної {{{arg}}} немає в оригіналі')
        if forms is None: p.append(f'|{kind}(…): немає закривальної дужки'); continue
        body = forms
        if kind == 'gender':
            if len(forms) not in (2, 3): p.append('|gender(…): потрібно 2 або 3 форми через кому — чоловічий, жіночий, середній')
        else:
            keys = [f.split('=', 1)[0].strip() for f in forms]; body = [f.split('=', 1)[-1] for f in forms]
            if any('=' not in f for f in forms) or set(keys) - PLURALS or len(set(keys)) < len(keys):
                p.append(f'|{kind}(…): форми — лише one=, few=, many=, other=, кожна один раз')
            elif 'other' not in keys: p.append(f'|{kind}(…): немає обов’язкової форми other=')
        if len({tuple(sorted(PH.findall(b))) for b in body}) > 1: p.append(f'|{kind}(…): у формах різні змінні чи теги')
    return p


def same_tags(en, uk):
    """Placeholders and tags match; {N}|plural(…) / |gender(…) may be added or dropped («Ходів: {N}»), so only what they show counts."""
    return sorted(PH.findall(modifiers(en)[0])) == sorted(PH.findall(modifiers(uk)[0]))


def problems(en, uk):
    p = form_problems(modifiers(en)[1], modifiers(uk)[1], en)
    if not same_tags(en, uk): p.append('placeholders/tags')
    if en.count('\n') != uk.count('\n'): p.append('newlines')
    if edge(en) != edge(uk): p.append('edge spaces')
    if re.search('[ыэъёЫЭЪЁ]', uk): p.append('ru letters')
    return p


def passport(work):
    """project.json of the project (WORK may be its work/ folder) with this computer's local.json over it."""
    for d in (work, os.path.dirname(os.path.abspath(work))):
        if isinstance(x := load(os.path.join(d, 'project.json')), dict): return with_local(x, d)
    return {}


# ---- one game, several people (ROADMAP.md): what belongs to this computer, who is working here, whose edit is whose
APPDATA = os.path.join(os.environ.get('LOCALAPPDATA') or os.path.expanduser('~'), 'YiGeYe')  # ЇҐЄ Studio's settings of this Windows user
LOCAL = 'local.json'  # next to project.json: this computer's part of the passport, never handed to anyone
LOCAL_KEYS = ('game_path', 'translator', 'llm_provider', 'llm_model')
EDITS = 'edits'  # edits/<member>.jsonl next to translation_uk.json


def soft(p):
    """A small settings file, or {} when it is missing or broken (ЇҐЄ Studio reads these too: no sys.exit here)."""
    try:
        with open(p, encoding='utf-8-sig') as f: x = json.load(f)
    except (OSError, ValueError): return {}
    return x if isinstance(x, dict) else {}


def soft_list(p):
    """A list file (a part, an output), or [] when it is missing, half-written or broken."""
    try:
        with open(p, encoding='utf-8-sig') as f: x = json.load(f)
    except (OSError, ValueError): return []
    return x if isinstance(x, list) else []


def with_local(p, d):
    """The passport with local.json of folder d over it (only LOCAL_KEYS)."""
    loc = soft(os.path.join(d, LOCAL))
    return {**p, **{k: loc[k] for k in LOCAL_KEYS if k in loc}}


def member_id(name):
    """A name -> the part of a file name: letters, digits, dashes (Cyrillic stays)."""
    s = re.sub(r'[^\w-]+', '-', str(name).strip().lower()).strip('-_')[:40]
    return s + '-1' if re.fullmatch(r'(con|prn|aux|nul|com\d|lpt\d)', s) else s or 'me'


def me():
    """Who works at this computer: {'name', 'id'} — the name typed in ЇҐЄ Studio's settings, else the Windows user."""
    name = str(soft(os.path.join(APPDATA, 'me.json')).get('name') or os.environ.get('USERNAME') or 'me').strip()[:60]
    return {'name': name, 'id': member_id(name)}


ROLES = {'coordinator': 'Координатор', 'editor': 'Редактор', 'translator': 'Перекладач'}


def role(work):
    """Your role in this game: 'coordinator' (also every game that is not shared), 'editor' or 'translator' (a newcomer).
    members.json of the shared folder (local.json → share) says it; the coordinator sets it in ЇҐЄ Studio."""
    for d in (work, os.path.dirname(os.path.abspath(work))):
        if s := soft(os.path.join(d, LOCAL)).get('share'):
            m = soft(os.path.join(s, 'members.json')); me_ = me()['id']
            if not m.get('coordinator') or m['coordinator'] == me_: return 'coordinator'
            r = (m.get('roles') or {}).get(me_); return r if r in ('editor', 'translator') else 'translator'
    return 'coordinator'


def journal(work, every=False):
    """Every member's edits, oldest first: [{t, ts, id, new, old?, why?, by, src, who}] (who = the file's member id).
    A translator's edit is only suggested ("kind": "suggest") until an editor accepts it (an edit with "accepted": <ref>) or
    rejects it ({"kind": "reject", "ref"}); those rows are left out unless every=True."""
    rows = []
    for f in sorted(glob.glob(os.path.join(work, EDITS, '*.jsonl'))):
        who = os.path.splitext(os.path.basename(f))[0]
        with open(f, encoding='utf-8', errors='replace') as fh:
            for line in fh:
                try: x = json.loads(line)
                except ValueError: continue  # a line cut by a sudden stop
                if isinstance(x, dict) and x.get('id') is not None and (isinstance(x.get('new'), str) or every and x.get('kind') == 'reject') and (every or not x.get('kind')):
                    rows.append({**x, 'id': str(x['id']), 'who': who, 'ts': x.get('ts') if isinstance(x.get('ts'), (int, float)) else 0})
    rows.sort(key=lambda x: x['ts'])
    return rows


def ref(x): return f'{x["who"]}:{x["ts"]}'  # with the line's id: one suggestion, for an editor's answer (lines saved together share ts)


def suggestions(work):
    """Suggested edits nobody has answered yet: {key: [row]} (row as in journal(), with "ref")."""
    rows = journal(work, every=True); done = {(x['id'], x.get('accepted') or x.get('ref')) for x in rows if x.get('accepted') or x.get('kind') == 'reject'}
    out = {}
    for x in rows:
        if x.get('kind') == 'suggest' and (x['id'], ref(x)) not in done: out.setdefault(x['id'], []).append({**x, 'ref': ref(x)})
    return out


def add_edits(work, rows, src='studio'):
    """Append [{id, new[, old][, why]}] to this computer's member journal; src: studio (the editor) | claude (`fix`)."""
    m = me(); t = time.time(); os.makedirs(os.path.join(work, EDITS), exist_ok=True)
    head = {'t': time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(t)), 'ts': t, 'by': m['name'], 'src': src}
    with open(os.path.join(work, EDITS, m['id'] + '.jsonl'), 'a', encoding='utf-8') as f:
        f.writelines(json.dumps({**head, **r}, ensure_ascii=False) + '\n' for r in rows)


def share(units, by, pattern):
    """Who translates: ([lines for Claude], [lines for the local model])."""
    import units as UN
    if by == 'claude': return units, []
    if by == 'local': return [], units
    talk = [UN.spoken(u, pattern) for u in units]
    if units and (all(talk) or not any(talk)):
        sys.exit('Не видно, де діалоги, а де інтерфейс: за ключами й контекстом усі рядки однакові. Вкажіть --spoken "<regex ключа, cat, ctx чи file>" '
                 '(або поле «spoken» у project.json) чи --by claude / --by local')
    for title, side in (('Claude (dialogue, notes)', True), ('local model', False)):
        groups = collections.Counter()
        for u, t in zip(units, talk):
            if t == side: groups[re.split(r'[|/.\-]|_(?=\d|$)', u['key'].lstrip('|'))[0][:30]] += len(u['en'].split())
        print(f'{title}: {talk.count(side)} lines, {sum(groups.values())} words:', ', '.join(f'{g} {n}' for g, n in groups.most_common(14)))
    return [u for u, t in zip(units, talk) if t], [u for u, t in zip(units, talk) if not t]


def nat(p):
    """Sort key: natural order of file names (proof2 before proof10)."""
    return [int(t) if t.isdigit() else t for t in re.split(r'(\d+)', os.path.basename(p))]


def load_tr(p):
    """translation_uk.json as {key: text}; older projects keep it as a list of {id | key, uk}."""
    x = load(p, {}) or {}
    return x if isinstance(x, dict) else {str(r.get('id', r.get('key'))): r.get('uk') or '' for r in x if isinstance(r, dict)}


def review_files(work):
    """Reviewer outputs in stage order; inside a folder files go in natural order."""
    out = []
    for d in REVIEW_DIRS:
        out += sorted(glob.glob(os.path.join(work, d, '*.json')), key=nat)
    return out


def apply_reviews(tr, en, files, quiet=False):
    """Validated reviewer edits into tr (in place). Returns (applied, rejected)."""
    applied = rejected = 0
    for p in files:
        for x in load(p) or []:
            k, v = str(x.get('id')), x.get('uk')
            if k not in en or not isinstance(v, str):
                if not quiet: print('UNKNOWN', os.path.basename(p), k)
                rejected += 1; continue
            pr = problems(en[k], v)
            if pr:
                if not quiet: print('REJECT', os.path.basename(p), k, pr, repr(v[:70]))
                rejected += 1; continue
            if tr.get(k) != v: tr[k] = v; applied += 1
    return applied, rejected


def rules(work):
    rs = list(DEFAULT_RULES); rp = os.path.join(work, 'rules.py')
    if os.path.exists(rp):
        ns = {'re': re}; exec(open(rp, encoding='utf-8').read(), ns); rs += ns.get('RULES', [])
    return rs


def write_qa(work, units, tr):
    rf = ref_langs(units)
    save(os.path.join(work, 'qa.json'), [{'id': u['key'], 'en': u['en'], **{l: u.get(l, '') for l in rf}, 'uk': tr.get(u['key'], '')} for u in units])


def fix(work, units, src, why, force=False):
    """Manual fixes [{"id", "uk"[, "why"]}] -> this member's journal + translation_uk.json; broken lines are refused."""
    en = {u['key']: u['en'] for u in units}; tr = load(os.path.join(work, 'translation_uk.json'), {})
    if not isinstance(tr, dict): return 'translation_uk.json не є таблицею «ключ → текст» — виправте спершу її'
    rows, bad = [], []
    for x in load(src, []) or []:
        k, v = str(x.get('id', x.get('key'))), x.get('uk')
        if k not in en or not isinstance(v, str): bad.append(f'{k}: немає в units.json' if k not in en else f'{k}: немає «uk»'); continue
        if (pr := problems(en[k], v)) and not force: bad.append(f'{k}: {", ".join(pr)}'); continue
        if tr.get(k) != v: rows.append({'id': k, 'new': v, 'old': tr.get(k, ''), **({'why': x.get('why') or why} if x.get('why') or why else {})})
    if rows and role(work) == 'translator':  # a translator suggests: an editor or the coordinator decides in ЇҐЄ Studio
        add_edits(work, [{**r, 'kind': 'suggest'} for r in rows], 'claude'); rows = []
        print('Ви перекладач у спільній грі: виправлення записано як пропозиції — їх прийме редактор чи координатор («Редактор» → «Чекають рішення»).')
    if rows:
        add_edits(work, rows, 'claude')
        for r in rows: tr[r['id']] = r['new']
        save(os.path.join(work, 'translation_uk.json'), tr); write_qa(work, units, tr)
    print(f'fixed {len(rows)} -> {EDITS}/{me()["id"]}.jsonl' + (f' | REFUSED {len(bad)}:\n  ' + '\n  '.join(bad) if bad else ''))
    return 1 if bad else 0


def main():
    if len(sys.argv) < 3 or sys.argv[1] not in ('batches', 'merge', 'apply', 'qa', 'split', 'check', 'fix'):
        print(__doc__); return
    cmd, work = sys.argv[1], sys.argv[2]
    U = os.path.join(work, 'units.json'); TR = os.path.join(work, 'translation_uk.json')
    if HERE not in sys.path: sys.path.insert(0, HERE)
    import project as PJ
    up = os.path.dirname(os.path.abspath(work))
    if not PJ.is_new(work) and PJ.is_new(up): sys.exit(f'Новий формат: файли мають лежати в корені проєкту ({up}), а не в «{os.path.basename(work)}»')
    if PJ.is_new(work) and cmd in ('batches', 'merge', 'apply') and (bad := PJ.check(work)):  # a wrong file is caught before it spoils the work
        print('project.py check:\n' + '\n'.join('  ! ' + x for x in bad))
        if any(x.startswith('units.json') or 'пошкоджений' in x for x in bad): sys.exit('Спершу виправте це.')
    if cmd == 'check': sys.exit(check(work, sys.argv[3]))
    units = load(U); rf = ref_langs(units)
    if cmd == 'fix': why, force = opt('--why') or '', flag('--force'); sys.exit(fix(work, units, sys.argv[3], why, force))
    if cmd == 'batches':
        print('reference localizations:', ', '.join(rf) or 'NONE', '' if 'pl' in rf or not rf else '(no Polish — fallback)')
        by = opt('--by') or passport(work).get('translator') or 'claude'; pattern = opt('--spoken') or passport(work).get('spoken')
        if by not in ('claude', 'mixed', 'local'): sys.exit(f'--by {by}: є claude, mixed, local')
        missing = flag('--missing'); use_mem = not flag('--no-memory'); n = int(sys.argv[3]); auto, todo = {}, []
        have = {k for k, v in load_tr(TR).items() if str(v).strip()} if missing else set()
        outs = glob.glob(os.path.join(work, 'out', 'b*.json'))
        if missing: have |= {str(x['id']) for p in outs for x in load(p) or [] if str(x.get('uk') or '').strip()}
        import units as UN; many = UN.senses(units)
        M, mem = memory(); import terms as T; MEM = os.path.join(work, 'mem.json')
        known = load(MEM, {}) if missing else {}  # a later --missing run keeps what the memory filled before
        for x in units:
            if not re.search(r'[A-Za-zÀ-ÿ]{2,}', x['en']): auto[x['key']] = x['en']
            elif x['key'] in have: pass
            elif use_mem and M.auto(mem, x['en']) and 'not' not in UN.context(x, many): known[x['key']] = M.auto(mem, x['en'])
            else: todo.append(x)  # already translated (imported) lines go to review, not to translators
        if missing: print('already translated, skipped:', len(have))
        mine, local = share(todo, by, pattern)
        # new parts never take the number of a finished one (--missing): its out/ file would be overwritten
        used = {k: max([int(m.group(1)) for p in outs if (m := re.fullmatch(k + r'(\d+)\.json', os.path.basename(p)))], default=0) if missing else 0 for k in ('b', 'bl')}
        for p in glob.glob(os.path.join(work, 'batches', 'b*')): os.remove(p)  # inputs of the last division: nobody should translate them now
        words = sum(len(x['en'].split()) for x in local)
        jobs = [(f'b{i:02d}', b) for i, b in enumerate(chunks(mine, n), used['b'] + 1) if b] + \
               [(f'bl{i:02d}', b) for i, b in enumerate(chunks(local, words // 3000 + 1), used['bl'] + 1) if b]
        for name, b in jobs:
            save_rows(os.path.join(work, 'batches', name + '.json'),
                      [{'id': x['key'], 'en': x['en'], **main_ref(x), **UN.context(x, many),
                        'mem': use_mem and (M.hint(mem, x['en']) or M.auto(mem, x['en'])) or None} for x in b])
            with open(os.path.join(work, 'batches', name + '.terms.txt'), 'w', encoding='utf-8') as f:
                f.write('\n'.join(T.report(b)) + '\n')  # only the dictionary terms this batch has
            print(name, len(b), 'lines', sum(len(x['en'].split()) for x in b), 'words')
        import glossary; print(glossary.write(work))
        save(os.path.join(work, 'auto.json'), auto); save(MEM, known); os.makedirs(os.path.join(work, 'out'), exist_ok=True)
        print('auto-filled', len(auto), '| from shared memory', len(known), '| to translate', len(todo), '| words', sum(len(x['en'].split()) for x in todo))
    elif cmd == 'merge':
        tr = dict(load(os.path.join(work, 'auto.json'), {}))
        tr.update(load(os.path.join(work, 'mem.json'), {}))  # common UI labels; everything below wins over them
        tr.update(load(os.path.join(work, 'imported_uk.json'), {}))  # someone else's translation is the base, translators fill the gaps
        for p in sorted(glob.glob(os.path.join(work, 'out', 'b*.json'))):
            for x in load(p): tr[str(x['id'])] = x['uk']
        en = {u['key']: u['en'] for u in units}
        rv, _ = apply_reviews(tr, en, review_files(work), quiet=True)  # editors / proofreaders / gender checkers survive a re-merge
        rs = rules(work)
        for k in tr:
            for rx, rep in rs: tr[k] = rx.sub(rep, tr[k])
        tr.update(overrides(work))  # manual / Studio fixes survive a re-merge and win over everything
        old = load_tr(TR)
        kept = [u['key'] for u in units if not str(tr.get(u['key']) or '').strip() and str(old.get(u['key']) or '').strip()]
        for k in kept: tr[k] = old[k]  # translated some other way: no part has this line, so a merge must not lose it
        if kept: print('kept from the old translation_uk.json (in no part):', len(kept), kept[:8])
        tr = {u['key']: tr[u['key']] for u in units if u['key'] in tr}
        if os.path.exists(TR): shutil.copyfile(TR, TR.replace('.json', '.before_merge.json'))
        save(TR, tr); write_qa(work, units, tr)
        miss = [u['key'] for u in units if u['key'] not in tr]
        import units as UN
        if found := UN.suspects(units, tr): print(f'CONTEXT: {len(found)} English lines with different references share one translation — look at them: units.py check')
        print('translated', len(tr), 'of', len(units), '| missing', len(miss), miss[:15], '| reviewer edits re-applied', rv)
    elif cmd == 'apply':
        rev = opt('--reviews'); bk = opt('--backup'); tr = load(TR); en = {u['key']: u['en'] for u in units}
        if not isinstance(tr, dict): sys.exit('translation_uk.json старого формату (список): спершу pipeline.py merge')
        if bk: shutil.copyfile(TR, TR.replace('.json', f'.{bk}.json'))
        applied, rejected = apply_reviews(tr, en, sorted(glob.glob(os.path.join(work, rev)), key=nat) if rev else [])
        if rev and not any(os.path.normpath(rev).startswith(d) for d in REVIEW_DIRS):
            print(f'WARNING: {rev} is not in {"/".join(REVIEW_DIRS)} — a later merge will not re-apply these edits')
        ruled = 0; rs = rules(work)
        for k in tr:
            nv = tr[k]
            for rx, rep in rs: nv = rx.sub(rep, nv)
            if nv != tr[k]: tr[k] = nv; ruled += 1
        ov = overrides(work)  # last, so a rule never rewrites a manual fix
        for k, v in ov.items():
            if k in en: tr[k] = v
            else: print('UNKNOWN override', k)
        save(TR, tr); write_qa(work, units, tr)
        print('reviews applied', applied, '| rejected', rejected, '| overrides', len(ov), '| rule changes', ruled)
    elif cmd == 'qa':
        write_qa(work, units, load_tr(TR)); print('qa.json written')
    elif cmd == 'split':
        pre, n = sys.argv[3], int(sys.argv[4])
        fields = opt('--fields'); minw = int(opt('--min-words', '0')); gend = flag('--gendered')
        fields = fields and fields.split(',')
        tr = load_tr(TR); auto = load(os.path.join(work, 'auto.json'), {}); import units as UN; many = UN.senses(units)
        items = []
        for u in units:
            if u['key'] in auto or len(u['en'].split()) < minw: continue
            row = {'id': u['key'], 'en': u['en'], **{l: u.get(l, '') for l in rf}, **UN.context(u, many), 'uk': tr.get(u['key'], '')}
            if gend and not any(gendered(row[f]) for f in ('uk',) + rf): continue
            if not fields and not gend: row = {'id': row['id'], 'en': row['en'], **main_ref(u), **UN.context(u, many), 'uk': row['uk']}
            items.append({f: row[f] for f in fields or row if f in row})
        # an old division goes away; new parts never take the number of a finished one: its edits stay and merge re-applies them
        for p in glob.glob(os.path.join(work, pre, pre + '*')): os.remove(p)
        used = max([int(m[1]) for p in glob.glob(os.path.join(work, pre + '_out', '*.json')) if (m := re.fullmatch(re.escape(pre) + r'(\d+)\.json', os.path.basename(p)))], default=0)
        for i, b in enumerate([b for b in chunks(items, n) if b], used + 1):
            save_rows(os.path.join(work, pre, f'{pre}{i}.json'), b)
            if pre == 'proof':  # the proofreader starts from a ready report instead of checking every word anew
                with open(os.path.join(work, pre, f'{pre}{i}.report.txt'), 'w', encoding='utf-8') as f: f.write(lint(work, b) + '\n')
            print(f'{pre}{i}', len(b), 'lines', b[0]['id'], '->', b[-1]['id'])
        if not items: print('no such lines: nothing to split')
        os.makedirs(os.path.join(work, pre + '_out'), exist_ok=True)
    else:
        print(__doc__)


if __name__ == '__main__':
    main()
