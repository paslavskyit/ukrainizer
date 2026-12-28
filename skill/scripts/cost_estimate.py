"""Cost estimate (before) and actual cost (after) of a localization project, in tokens and USD.

  python -I cost_estimate.py estimate <words | units.json> [--complexity simple|medium|complex]
                                      [--agents tr=8,ed=4,pr=4,ge=2,au=1]
                                      [--models tr=fable,ed=fable,pr=opus]   # per role; default ../references/models.json
                                      [--model opus|sonnet|fable]            # one model for every role
                                      [--local-words N [--local-speed W]]    # N words go to a local model (translate_llm.py), W words/s
                                      [--local-name Gemini --local-usd 1.2] # ...or to a cloud API: its name and what it will cost
  python -I cost_estimate.py actual  [<session.jsonl> | --latest]      # real usage of a Claude Code session + its subagents
  python -I cost_estimate.py calibrate [--note "..."]                  # the numbers ЇҐЄ Studio hears from Claude Code (limits.json)
  python -I cost_estimate.py calibrate --plan pro|max|ultra [--session-pct 34 --session-reset "2026-12-09 14:30"]
                                       [--week-pct 18 --week-reset "2026-12-14 10:00"]      # the same by hand, LOCAL time
                                       [--week-other-pct 23]           # part of the bar used outside local Claude Code
       (Fable has its own weekly bar = 50% of the weekly limit on Max/Ultra: Fable bar 46% -> --week-other-pct 23)
  python -I cost_estimate.py quota                                     # plan budgets, and how much of the limits is used right now

Subscription quota (Pro / Max / Ultra). Anthropic publishes NO absolute limits — only multipliers (claude.com/pricing,
support.claude.com/en/articles/11145838): Pro = 1x (5-hour session + weekly), Max = 5x Pro (both), Ultra = 10x Pro weekly
and no 5-hour limit. Limits are shared with claude.ai chat. So budgets are MEASURED: from Studio's limits.json (or by hand) we take the
"% used" + reset time, sum the API-equivalent USD of all local Claude Code sessions inside that window, and
budget = spent / pct. Stored in ../references/quota.json; other plans are derived via the multipliers.
claude.ai usage is invisible to us, so a measurement taken after chatting underestimates the budget.

complexity (coordinator work — reconnaissance, fonts, test builds, packing, release):
  simple  — texts in open files (JSON/CSV/XML), fonts already have Ukrainian letters
  medium  — engine containers (pak/locres/assets), encryption, font replacement           (Norse, NWTD)
  complex — custom/binary formats, glyphs drawn into fonts, many test runs, save-area tricks (CONSCRIPT)

Calibrated on real sessions (Claude Opus 5.5, full cycle incl. release; API-equivalent USD):
  NWTD      ~50k words, medium,  28 agents  -> $48   (early process: no glossary audit)
  Norse     53.5k words, medium, 28 agents  -> $66
  CONSCRIPT 22.3k words, complex, 20 agents -> $79   (full current process + font patching)
  The Mound 25.9k words, medium, 14 agents -> $70   (UE5.6 locres, all fonts replaced; translation 5 Fable + coordinator parts; no release yet)
  Reshine    5.9k words, simple, 10 agents  -> $22   (UE5.8 locres, fonts OK; one stage = one session; estimate was $49:
                                              coordinator $9 vs 14, glossary audit $1.2 vs 8.2, translation $7 vs 15.4)
  SILENT HILL f 56.9k words, medium, 26 agents -> $83 (UE5.4 IoStore locres, font swapped to the game's PT Sans Narrow;
                                              estimate was $91 — within range, no change)
  Amnesia: The Bunker 16.8k words, complex, 10 agents -> $49 (HPL3 open XML, glyphs drawn into 4 bitmap fonts, 7k words by a local
                                              model; estimate was $54 — within range, no change)
  -> since Reshine: the glossary audit scales with words, simple coordinator lowered (one stage = one session).
Per-agent overhead (reading guides/glossary, scripts, checks) dominates; words matter less than agent count and
technical complexity. Accuracy: roughly ±35%. Add new projects' `actual` numbers here to recalibrate.
"""
import collections, datetime as dt, glob, json, math, os, re, statistics, sys
if (_here := os.path.dirname(os.path.abspath(__file__))) not in sys.path: sys.path.insert(0, _here)
import where  # noqa: E402

sys.stdout.reconfigure(encoding='utf-8')
QUOTA_SHIPPED = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'references', 'quota.json')
QUOTA_FILE = where.own('quota.json', QUOTA_SHIPPED)  # an installed copy starts from the shipped measurements and keeps its own
MODELS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'references', 'models.json')
FABLE_CAP = 0.5   # Max/Ultra: Fable has its own weekly cap = 50% of the weekly limit (support.claude.com 11145838)
PLANS = {  # multiplier vs Pro: (5-hour session, weekly); None = no such limit
    'pro':   ('Pro', 1, 1),
    'max':   ('Max (5x)', 5, 5),
    'ultra': ('Ultra', None, 10),
}

# USD per 1M tokens: input, 5-min cache write, 1-hour cache write, cache read, output
PRICES = {
    'opus':   {'name': 'Claude Opus 5.5',   'in': 4.0, 'w5': 5.0,  'w1h': 8.0,  'cr': 0.20, 'out': 20.0},
    'sonnet': {'name': 'Claude Sonnet 5.5', 'in': 2.0, 'w5': 2.5,  'w1h': 4.0,  'cr': 0.10, 'out': 10.0},
    'fable':  {'name': 'Claude Fable 5.2',  'in': 8.0, 'w5': 10.0, 'w1h': 16.0, 'cr': 0.20, 'out': 40.0},
    'haiku':  {'name': 'Claude Haiku 5.5',  'in': 0.1, 'w5': 0.125, 'w1h': 0.2, 'cr': 0.01, 'out': 0.5},  # prompts ≤100K
}
MODEL_KEY = {'claude-opus-5-5': 'opus', 'claude-sonnet-5-5': 'sonnet', 'claude-fable-5-2': 'fable', 'claude-haiku-5-5': 'haiku'}

ROLES = [  # key, Ukrainian label
    ('main', 'Координація: аналіз гри, шрифти, тести, збірка, реліз'),
    ('tr', 'Переклад'),
    ('au', 'Аудит глосарія'),
    ('ed', 'Літературна редактура'),
    ('pr', 'Коректура'),
    ('ge', 'Перевірка роду персонажів'),
]
# coordinator (1-hour cache writes): write, read, out tokens
MAIN = {'simple': (400e3, 22e6, 120e3), 'medium': (800e3, 46e6, 205e3), 'complex': (1.45e6, 80e6, 284e3)}
# subagents (5-min cache writes): per agent = base + per_word * words_per_agent  -> (write, read, out)
AGENT = {
    'tr': ((130e3, 1.6e6, 40e3), (2, 40, 1.5)),
    'ed': ((130e3, 1.2e6, 30e3), (2, 30, 0.5)),
    'pr': ((110e3, 1.0e6, 20e3), (2, 30, 1.0)),
    'ge': ((110e3, 1.2e6, 8e3), (4, 60, 0.4)),
    'au': ((150e3, 3e6, 30e3), (8, 550, 2.5)),   # glossary grows with the text: ≈ old flat value at 25k words
}
TABLE_EXTRA = 1.15              # with table counts: coordinators usually spawn a few more agents / re-runs
RANGE = {'main': (0.75, 1.35), 'sub': (0.7, 1.35)}


def opt(name, default=None):
    if name in sys.argv:
        i = sys.argv.index(name); v = sys.argv[i + 1]; del sys.argv[i:i + 2]; return v
    return default


def count_words(arg):
    if re.fullmatch(r'[\d_ ]+', arg): return int(arg.replace('_', '').replace(' ', ''))
    units = json.load(open(arg, encoding='utf-8'))
    if isinstance(units, dict): units = [{'en': v} for v in units.values()]
    return sum(len(u['en'].split()) for u in units if re.search(r'[A-Za-zÀ-ÿ]{2,}', u.get('en', '')))


def agent_counts(words):  # SKILL.md table
    if words <= 30000: c = {'tr': min(8, max(4, math.ceil(words / 3000))), 'ed': 2, 'pr': 2, 'ge': 1}
    elif words <= 80000: c = {'tr': 8, 'ed': 4, 'pr': 4, 'ge': 2}
    else: c = {'tr': 8, 'ed': 8, 'pr': 8, 'ge': 4}
    c['au'] = 1
    return c


def price(tok, p, w_key):
    return (tok[0] * p[w_key] + tok[1] * p['cr'] + tok[2] * p['out']) / 1e6


def fmt_tok(n):
    return f'{n / 1e6:.1f} млн' if n >= 1e6 else f'{n / 1e3:.0f} тис.'


def role_models():
    roles = {k: 'opus' for k, _ in ROLES}
    if os.path.exists(MODELS_FILE):
        for k, v in json.load(open(MODELS_FILE, encoding='utf-8'))['roles'].items():
            if k in roles: roles[k] = v['model']
    one = opt('--model')
    if one: roles = {k: one for k in roles}
    for kv in filter(None, (opt('--models', '') or '').split(',')):
        k, v = kv.split('='); roles[k.strip()] = v.strip()
    bad = {v for v in roles.values() if v not in PRICES}
    if bad: sys.exit(f'unknown model(s) {bad}; known: {list(PRICES)}')
    return roles


def estimate():
    words = count_words(sys.argv[2]); cx = opt('--complexity', 'medium'); models = role_models()
    counts = agent_counts(words); manual = opt('--agents', '')
    for kv in filter(None, (manual or '').split(',')):
        k, v = kv.split('='); counts[k.strip()] = int(v)
    sub_extra = 1.0 if manual else TABLE_EXTRA
    local = min(words, int(opt('--local-words', '0'))); speed = float(opt('--local-speed', '0')); saved = 0.0
    other, other_usd = opt('--local-name', ''), float(opt('--local-usd', '0'))  # a cloud API instead of the graphics card
    rows, tot, lo, hi, toks, fable = [], 0.0, 0.0, 0.0, [0.0, 0.0, 0.0], 0.0
    for key, label in ROLES:
        p = PRICES[models[key]]
        if key == 'main':
            n, t, wk, (rl, rh), extra = 1, MAIN[cx], 'w1h', RANGE['main'], 1.0
        else:
            n = counts.get(key, 0)
            if not n: continue
            if key == 'tr' and local:  # fewer translators; what they would have cost otherwise is the saving
                (b, k) = AGENT[key]; cost = lambda m, ws: price(tuple((b[i] * m + k[i] * ws) * sub_extra for i in range(3)), p, 'w5')
                full, n = n, math.ceil(n * (words - local) / words); saved = cost(full, words) - cost(n, words - local)
                if not n: continue
            wpa = (words - local if key == 'tr' else words) / n if key != 'au' else min(words, 25000)  # au: glossary grows with the text, levels off
            (b, k) = AGENT[key]; t = tuple(b[i] + k[i] * wpa for i in range(3))
            t = tuple(x * n for x in t); wk, (rl, rh), extra = 'w5', RANGE['sub'], sub_extra
        t = tuple(x * extra for x in t); c = price(t, p, wk)
        rows.append((label, n, t, c, p['name'].replace('Claude ', ''))); tot += c; lo += c * rl; hi += c * rh
        if models[key] == 'fable': fable += c
        for i in range(3): toks[i] += t[i]
    print(f'Оцінка витрат: {words:,} англ. слів'.replace(',', ' ') + f', складність «{cx}»')
    print(f'{"Етап":52} {"Модель":>11} {"Агентів":>7} {"Токени (запис / кеш / вихід)":>30} {"≈ USD":>8}')
    for label, n, t, c, mname in rows:
        print(f'{label:52} {mname:>11} {n:>7} {fmt_tok(t[0]) + " / " + fmt_tok(t[1]) + " / " + fmt_tok(t[2]):>30} {c:>8.2f}')
    if local:
        sec = local / (speed or 12)  # 12 words/s: Lapa 12B on an RTX 4070 SUPER with checks and repeats
        print(f'{("Переклад: " + other) if other else "Переклад локальною моделлю":52} {"—":>11} {"—":>7} {f"{local:,} слів".replace(",", " "):>30} {other_usd:>8.2f}')
    total_tok = sum(toks)
    print(f'{"РАЗОМ":52} {"":>11} {sum(r[1] for r in rows):>7} {fmt_tok(total_tok):>30} {tot:>8.2f}')
    print(f'Діапазон: ${lo:.0f}–{hi:.0f}. Токенів ≈ {fmt_tok(total_tok)}, з них {toks[1] / total_tok:.0%} — дешеве читання з кешу; '
          f'згенеровано ≈ {fmt_tok(toks[2])}')
    if local and other:
        print(f'{other}: ≈ ${other_usd:.2f} справжніх грошей з його балансу (у РАЗОМ не входить). Економія на перекладачах основного ШІ: ≈ ${saved:.0f}.\n'
              'Редактура такого перекладу може забрати більше, ніж тут пораховано.')
    elif local:
        t = f'{sec / 3600:.1f} год'.replace('.', ',') if sec > 5400 else f'{max(1, round(sec / 60))} хв'
        print(f'Локальна модель: ≈ {t} роботи відеокарти' + (' (за швидкістю на цьому комп\'ютері)' if speed else ' (на слабшій карті довше)') + f'. Економія на перекладі: ≈ ${saved:.0f}.\n'
              'Редактура локального перекладу може забрати більше, ніж тут пораховано.')
    print('Це API-еквівалент. На підписці окремо не списується, але витрачає ліміти використання:')
    print_quota(tot, lo, hi, fable)


def load_quota():
    f = next((x for x in (QUOTA_FILE, QUOTA_SHIPPED) if os.path.exists(x)), None)
    return json.load(open(f, encoding='utf-8')) if f else {'measurements': []}


def live():
    """What the subscription has used, as Claude Code told ЇҐЄ Studio last: {'t', 'plan', 'session': (%, reset), 'week': (%, reset)}; only windows still running."""
    x = where.read(os.path.join(where.APPDATA, 'limits.json')); now = dt.datetime.now().timestamp(); out = {}
    for kind, k in (('session', 'hours'), ('week', 'week')):
        w = x.get(k)
        if isinstance(w, dict) and isinstance(w.get('used'), (int, float)) and (w.get('resets') or 0) > now: out[kind] = (round(w['used'] * 100, 1), w['resets'])
    return {**out, 't': x.get('t') or now, 'plan': next((p for p in PLANS if p in str(x.get('plan') or '').lower()), '')} if out else {}


def print_live():
    x = live(); clock = lambda t: f'{dt.datetime.fromtimestamp(t):%d.%m %H:%M}'
    if x: print('  Використано зараз: ' + ', '.join(f'{n} — {x[k][0]:g}% (відновиться {clock(x[k][1])})' for k, n in (('session', '5 годин'), ('week', 'тиждень')) if k in x) + f'. Дані ЇҐЄ Studio від {clock(x["t"])}.')


def pro_budgets(q):
    """Median measured budgets converted to Pro units (USD API-equivalent): (session, week)."""
    out = []
    for kind, idx in (('session', 1), ('week', 2)):
        vals = [m['budget_usd'] / PLANS[m['plan']][idx] for m in q['measurements']
                if m['kind'] == kind and m.get('budget_usd') and PLANS[m['plan']][idx]]
        out.append(statistics.median(vals) if vals else None)
    return out


def print_quota(tot, lo, hi, fable=0.0):
    s_pro, w_pro = pro_budgets(load_quota())
    if not (s_pro or w_pro):
        print('  Ліміти підписки ще не виміряно: `calibrate` зробить це сам, коли ЇҐЄ Studio матиме дані (після першої відповіді ШІ у вкладці «ШІ»).'); print_live(); return
    print(f'  {"План":10} {"5-годинних сесій":>18} {"частка тижневого ліміту":>26}')
    for key, (name, sm, wm) in PLANS.items():
        ses = '—' if not sm else (f'≈ {math.ceil(tot / (s_pro * sm))} ({math.ceil(lo / (s_pro * sm))}–{math.ceil(hi / (s_pro * sm))})'
                                   if s_pro else 'н/д')
        wk = f'≈ {tot / (w_pro * wm):.0%} ({lo / (w_pro * wm):.0%}–{hi / (w_pro * wm):.0%})' if w_pro else 'н/д (ще не виміряно)'
        print(f'  {name:10} {ses:>18} {wk:>26}')
    if fable and w_pro:
        print(f'  Частина на Fable: ≈ ${fable:.0f}. Окремий тижневий ліміт Fable (половина тижневого): '
              + ', '.join(f'{PLANS[k][0]} ≈ {fable / (w_pro * PLANS[k][2] * FABLE_CAP):.0%}' for k in ('max', 'ultra'))
              + '; на Pro Fable — лише через usage credits.')
    print_live()
    print('  Оцінка за виміряними лімітами і офіційними множниками Pro 1× / Max 5× / Ultra 10× тижня (без 5-год. ліміту).')
    print('  Понад 100% тижня — проєкт розтягнеться на кілька тижнів або знадобляться usage credits. Чат у claude.ai їсть ті самі ліміти.')


def msg_cost(model, u):
    p = PRICES.get(MODEL_KEY.get(model, ''), PRICES['opus']); cc = u.get('cache_creation') or {}
    w1 = cc.get('ephemeral_1h_input_tokens'); w5 = cc.get('ephemeral_5m_input_tokens')
    if w1 is None and w5 is None: w1, w5 = 0, u.get('cache_creation_input_tokens') or 0
    parts = {'in': u.get('input_tokens') or 0, 'w5': w5 or 0, 'w1h': w1 or 0,
             'cr': u.get('cache_read_input_tokens') or 0, 'out': u.get('output_tokens') or 0}
    return sum(parts[k] * p[k] for k in parts) / 1e6, parts


def spend_between(a, b):
    """API-equivalent USD of every local Claude Code message (all projects, subagents too) with a <= time <= b."""
    files = glob.glob(os.path.expanduser('~/.claude/projects/*/*.jsonl')) + \
        glob.glob(os.path.expanduser('~/.claude/projects/*/*/subagents/*.jsonl'))
    seen = {}
    for f in files:
        if os.path.getmtime(f) < a.timestamp(): continue
        for line in open(f, encoding='utf-8', errors='replace'):
            if '"usage"' not in line: continue
            try: d = json.loads(line)
            except ValueError: continue
            m = d.get('message') or {}; u = m.get('usage'); ts = d.get('timestamp')
            if d.get('type') != 'assistant' or not u or not ts or not str(m.get('model', '')).startswith('claude'): continue
            t = dt.datetime.fromisoformat(ts.replace('Z', '+00:00'))
            if a <= t <= b: seen[m.get('id') or d.get('uuid')] = msg_cost(m['model'], u)[0]
    return sum(seen.values())


def local_time(s):
    return dt.datetime.strptime(s, '%Y-%m-%d %H:%M').astimezone()


def calibrate():
    note = opt('--note'); plan = opt('--plan'); q = load_quota(); now = dt.datetime.now().astimezone(); x = {}
    if '--session-pct' not in sys.argv and '--week-pct' not in sys.argv:
        x = live(); plan = plan or x.get('plan')
        if not x: print('Свіжих даних про ліміти немає: Studio отримує їх, коли ШІ відповідає у вкладці «ШІ» (з ключем API лімітів немає). Вимір пропущено.'); quota(); return
        if not plan: sys.exit('план підписки невідомий: додайте --plan pro|max|ultra')
        now = dt.datetime.fromtimestamp(x['t']).astimezone()  # what was spent later is not in these percents
    plan = plan or 'max'
    for kind, span in (('session', dt.timedelta(hours=5)), ('week', dt.timedelta(days=7))):
        pct, reset = opt(f'--{kind}-pct'), opt(f'--{kind}-reset')
        if kind in x: pct, reset = x[kind][0], f'{dt.datetime.fromtimestamp(x[kind][1]):%Y-%m-%d %H:%M}'
        if pct is None: continue
        if not reset: sys.exit(f'--{kind}-reset is required with --{kind}-pct')
        other = float(opt(f'--{kind}-other-pct', 0))   # share of the bar used outside local Claude Code (e.g. Fable/chat)
        pct = float(pct); end = local_time(reset); spent = spend_between(end - span, now); own = pct - other
        if own < 5: print(f'{kind}: {own}% — замало для надійного виміру, пропущено'); continue
        m = {'date': now.isoformat(timespec='minutes'), 'plan': plan, 'kind': kind, 'pct': pct, 'other_pct': other,
             'usd': round(spent, 2), 'budget_usd': round(spent / (own / 100), 1)}
        if note: m['note'] = note
        if any(o['kind'] == kind and o['date'] == m['date'] for o in q['measurements']): print(f'{kind}: цей вимір уже записано'); continue
        q['measurements'].append(m)
        print(f'{kind}: Claude Code витратив ${spent:.2f} API-еквівалента у вікні {end - span:%d.%m %H:%M}–{now:%d.%m %H:%M} '
              f'= {own:g}% ліміту ({pct:g}% усього − {other:g}% поза Claude Code) → ліміт {PLANS[plan][0]} ≈ ${m["budget_usd"]}')
    os.makedirs(os.path.dirname(QUOTA_FILE), exist_ok=True)
    json.dump(q, open(QUOTA_FILE, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    quota()


def quota():
    q = load_quota(); s_pro, w_pro = pro_budgets(q)
    for name, b, idx in (('5-годинна сесія', s_pro, 1), ('тиждень', w_pro, 2)):
        if not b: print(f'{name}: не виміряно'); continue
        print(f'{name}: ' + ', '.join(f'{PLANS[k][0]} ≈ ${b * PLANS[k][idx]:.0f}' for k in PLANS if PLANS[k][idx]))
    print(f'вимірів: {len(q["measurements"])} ({QUOTA_FILE})'); print_live()


def role_of(first):
    t = (first or '').lower()
    ref = re.search(r'[a-z]:[\\/]\S+?\.(?:txt|md)', t)  # "your full task is in <file>": the role is written in that file
    if 'full task is in' in t and ref and os.path.exists(ref.group(0)):
        t += open(ref.group(0), encoding='utf-8', errors='replace').read(4000).lower()
    for k, pat in [('tr', r'you are translating'), ('ed', r'literary editor'), ('au', r'auditor'),
                   ('pr', r'proofreader'), ('ge', r'grammatical gender')]:
        if re.search(pat, t): return k
    return 'other'


def scan(path):
    seen, first = {}, None
    for line in open(path, encoding='utf-8', errors='replace'):
        try: d = json.loads(line)
        except ValueError: continue
        if first is None and d.get('type') == 'user':
            c = (d.get('message') or {}).get('content')
            first = c if isinstance(c, str) else ' '.join(b.get('text', '') for b in c or [] if isinstance(b, dict))
        m = d.get('message') or {}; u = m.get('usage')
        if d.get('type') == 'assistant' and u and str(m.get('model', '')).startswith('claude'):
            seen[m.get('id') or d.get('uuid')] = (m['model'], u)
    usd, tok = 0.0, collections.Counter()
    for model, u in seen.values():
        c, parts = msg_cost(model, u); usd += c; tok.update(parts); BY_MODEL[model] += c
    return role_of(first), usd, tok


BY_MODEL = collections.Counter()


def actual():
    if len(sys.argv) > 2 and sys.argv[2] != '--latest': path = sys.argv[2]
    else:
        files = glob.glob(os.path.expanduser('~/.claude/projects/*/*.jsonl'))
        path = max(files, key=os.path.getmtime)
    sid = os.path.basename(path)[:-6]
    by = collections.defaultdict(lambda: [0, 0.0, collections.Counter()])
    _, usd, tok = scan(path); by['main'] = [1, usd, tok]
    for s in glob.glob(os.path.join(os.path.dirname(path), sid, 'subagents', '*.jsonl')):
        r, usd, tok = scan(s); by[r][0] += 1; by[r][1] += usd; by[r][2].update(tok)
    labels = dict(ROLES); labels['other'] = 'Інші помічники'
    print(f'Фактичні витрати сесії {sid}')
    total, tt = 0.0, collections.Counter()
    for key in [k for k, _ in ROLES] + ['other']:
        if key not in by: continue
        n, usd, tok = by[key]; total += usd; tt.update(tok)
        print(f'{labels[key]:52} {n:>3} агентів  {fmt_tok(sum(tok.values())):>10}  ${usd:7.2f}')
    print(f'{"РАЗОМ":52} {sum(v[0] for v in by.values()):>3} агентів  {fmt_tok(sum(tt.values())):>10}  ${total:7.2f}'
          f'   (кеш-читання {tt["cr"] / max(sum(tt.values()), 1):.0%}, згенеровано {fmt_tok(tt["out"])})')
    print('За моделями: ' + ', '.join(f'{m.replace("claude-", "")} ${c:.2f}' for m, c in BY_MODEL.most_common()))


if __name__ == '__main__':
    cmds = {'estimate': estimate, 'actual': actual, 'calibrate': calibrate, 'quota': quota}
    if len(sys.argv) < 2 or sys.argv[1] not in cmds: print(__doc__)
    else: cmds[sys.argv[1]]()
