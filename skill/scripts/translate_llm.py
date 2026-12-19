"""Free translation of batches without Claude: a local model (Ollama) or the free quota of a cloud provider.

Reads the same batches/bNN.json as a translator helper and writes the same out/bNN.json, so `pipeline.py merge` and
everything after it does not care who translated.

  python -I translate_llm.py run  <WORK> --model <model> [--provider ollama] [--only bl01,bl02]
  python -I translate_llm.py file <in.json> <out.json> --model <model> [--glossary glossary.md] [--provider …]
  python -I translate_llm.py providers                  # names, addresses, which key each one needs

  --only bl*      which parts; by default blNN (made for a local model by pipeline.py batches), without them all bNN
  --size 20       lines per request (cloud models with a small daily number of requests: 60-100)
  --rules 2500    how many first characters of glossary.md (setting, tone) the model gets; terms are always picked per request
  --refs pl,cs    which reference localizations to show (the first one the line has); "" = none. Russian is off by default:
                  small models copy it instead of translating (seen in the Norse test); add ru only for a strong model
  --rpm 10        not more than so many requests a minute
  --with-parent   stop when the program that started this one is gone (ЇҐЄ Studio)
  --limit 100     stop after so many new lines (a trial)

Safe to stop and run again: the output is saved after each request and finished lines are never asked or overwritten.
The model repeats the first words of each original, so a translation that slipped to a neighbour line is caught. Every line is
checked as pipeline.py does (tags, line breaks, Russian letters); a broken one is asked again on its own, and
if it stays broken it is NOT written: the report lists it, `pipeline.py batches --missing` gives it to a better translator.
Exit code: 0 all done, 2 some lines are left, 3 the quota is over (run again later), 5 stopped to spare the computer or because the
model does not answer (the reason is printed; what is done is saved).
A local run looks after the computer: it pauses when the card is hot or memory runs out, gives up when the model hangs or answers
rubbish, keeps Windows from falling asleep, and takes the model out of the card when it ends, however it ends.
Keys are read only from the environment (see `providers`). Free cloud tiers may train on what you send.
"""
import ctypes, fnmatch, glob, json, os, re, sys, threading, time, urllib.error, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path: sys.path.insert(0, HERE)  # python -I does not add the script's folder
import glossary as G  # noqa: E402
import ollama_setup as OS_  # noqa: E402
import pipeline as PL  # noqa: E402

PROVIDERS = {  # name: (address, environment variable with the key)
    'ollama': (OS_.address(), None),
    'gemini': ('https://generativelanguage.googleapis.com/v1beta/openai', 'GEMINI_API_KEY'),
    'openrouter': ('https://openrouter.ai/api/v1', 'OPENROUTER_API_KEY'),
    'groq': ('https://api.groq.com/openai/v1', 'GROQ_API_KEY'),
}
SYSTEM = '''Ти — досвідчений перекладач відеоігор з англійської українською. Перекладай живою, природною українською, у стилі гри.
Правила:
- Перекладай поле "en" кожного рядка. "ref" — офіційний переклад іншою мовою: дивись у нього ЛИШЕ щоб зрозуміти зміст, рід мовця і «ти» чи «ви». Не копіюй його слів і будови.
- "ctx" — де текст стоїть у грі. "not" — переклади ІНШИХ рядків із таким самим англійським текстом: це не той зміст. "mem" — звичні українські варіанти напису.
- Теги <…>, змінні {…}, %s залишай точно як в оригіналі, нічого в них не перекладай.
- Скільки переносів рядка в оригіналі, стільки й у перекладі.
- Жодних русизмів і кальок. Лапки «…», апостроф '.
- Терміни й імена — точно за глосарієм, у потрібному відмінку.
- Написи інтерфейсу — короткі. Не додавай пояснень.
'''
ANSWER = 'Відповідь — лише JSON: {"<номер рядка>": {"en": "<перші 3–4 слова оригіналу цього рядка>", "uk": "<переклад саме цього рядка>"}, …}'
ANSWER_ONE = 'Відповідь — лише JSON: {"1": "<повний переклад рядка>"}'  # one line cannot slip to a neighbour, so nothing to repeat

class Quota(Exception): pass
class Trouble(Exception): """The computer or the model cannot go on: the text is for the user."""


HOT, COOL, MIN_RAM = 85, 76, 1.5  # °C of the card: pause / go on; GB of free memory
PATIENCE = 600  # seconds to wait for it
nap = time.sleep


def guard():
    """Before every local request. Lines with «! » are shown in ЇҐЄ Studio."""
    end = time.time() + PATIENCE; why = ''; told = 0
    while True:
        g, ram = OS_.load(), OS_.free_ram()
        if g and g['temp'] >= (COOL if why == 'heat' else HOT): why = 'heat'; text = f'Відеокарта нагрілася до {g["temp"]} °C: пауза, поки охолоне до {COOL} °C'
        elif ram is not None and ram < MIN_RAM: why = 'ram'; text = f'Вільно лише {ram:.1f} ГБ оперативної пам\'яті: пауза'
        else: return
        if time.time() > end: raise Trouble(text.split(':')[0] + f', і за {PATIENCE // 60} хв це не минуло. ' + ('Перевірте охолодження.' if why == 'heat' else 'Закрийте зайві програми.'))
        if time.time() - told > 60: told = time.time(); print('! ' + text, flush=True)
        nap(5)


LOG = 'llm_usage.jsonl'  # in the project's folder: what every request cost (ЇҐЄ Studio, «Витрати»)


def log_usage(cl, work, kind, rows):
    """One line per request, with what it took since the last call: a stopped run is counted too."""
    now = [getattr(cl, k, 0) for k in ('tin', 'tokens', 'seconds', 'wh', 'usd')]; was = getattr(cl, 'logged', [0] * 5); cl.logged = now
    tin, out, sec, wh, usd = (a - b for a, b in zip(now, was))
    if not sec: return
    row = {'t': round(time.time()), 'by': cl.by, 'model': cl.model, 'kind': kind, 'lines': len(rows), 'words': sum(len(x['en'].split()) for x in rows),
           'in': tin, 'out': out, 'sec': round(sec, 1), 'wh': round(wh, 3), 'usd': round(usd, 5)}
    with open(os.path.join(work, LOG), 'a', encoding='utf-8') as f: f.write(json.dumps(row, ensure_ascii=False) + '\n')


class Watts:
    """Energy of the graphics card during a local request, Wh (the whole card: the desktop's share is in it too)."""
    last = 0
    def __enter__(self): self.t = time.time(); self.seen = []; self.stop = threading.Event(); threading.Thread(target=self.run, daemon=True).start(); return self
    def run(self):
        while not self.stop.wait(1.5):
            if not (g := OS_.load()) or not g['watt']: return
            self.seen.append(g['watt'])
    def __exit__(self, *_):
        self.stop.set()
        if self.seen: Watts.last = sum(self.seen) / len(self.seen)
        self.wh = Watts.last * (time.time() - self.t) / 3600  # a request too short to measure: as the one before


def split_edges(s):
    """(leading spaces, text with \\n only, trailing spaces, had \\r\\n): models lose these, so they never see them."""
    core = s.strip(' ')
    if not core: return s, '', '', False
    i = s.index(core)
    return s[:i], core.replace('\r\n', '\n'), s[i + len(core):], '\r\n' in core


def join_edges(parts, uk):
    pre, core, post, crlf = parts; uk = uk.replace('\r\n', '\n').strip(' ')
    if core == core.strip(): uk = uk.strip()
    uk = rewrap(core, uk)
    if re.search(r'\w$', core) and re.search(r'\w\.$', uk): uk = uk[:-1]  # «Б'ярне.» for a name without a full stop
    return pre + (uk.replace('\n', '\r\n') if crlf else uk) + post


def rewrap(en, uk):
    """Subtitle breaks: as many as the original has, at about the same places. Paragraphs and lines without breaks are left alone."""
    n, words = en.count('\n'), uk.split()
    if not n or uk.count('\n') == n or '\n\n' in en + uk or len(words) <= n: return uk
    ends, total = [len(x) for x in en.split('\n')], len(en); out, at, text = [], 0, ' '.join(words)
    for i in range(n):
        goal = sum(ends[:i + 1]) / total * len(text); left = n - i  # every later line keeps a word
        k = min(range(at + 1, len(words) - left + 1), key=lambda j: abs(len(' '.join(words[:j])) - goal))
        out.append(' '.join(words[at:k])); at = k
    return '\n'.join(out + [' '.join(words[at:])])


class Glossary:
    """Beginning of glossary.md (setting and tone) + the term rows whose English term occurs in the asked lines."""
    def __init__(self, path, rows, limit):
        md = ''
        if path and os.path.isfile(path):
            with open(path, encoding='utf-8-sig') as f: md = f.read()
        self.low = G.lowercase([G.text(x) for x in rows]); self.rows = []; prose = []
        for x in G.tables(md):
            if isinstance(x, str): prose.append(x)
            else: self.rows += [(row, t) for row, t in x[1] if t]
        text = '\n'.join(prose).strip(); self.rules = text
        if len(text) > limit: self.rules = text[:limit].rsplit('\n', 1)[0] if limit else ''

    def terms(self, rows):
        L = G.Lines([G.text(x) for x in rows])
        return [row for row, t in self.rows if L.has(t, self.low)]


LINE = {'type': 'object', 'properties': {'en': {'type': 'string'}, 'uk': {'type': 'string'}}, 'required': ['en', 'uk']}


class Client:
    def __init__(self, provider, model, rpm=0, url=None):
        base, env = PROVIDERS[provider]
        self.url = (url or base).rstrip('/'); self.local = provider == 'ollama'; self.model = model
        self.gap = 60 / rpm if rpm else 0; self.last = 0; self.by = 'local' if self.local else provider
        self.warm = False
        self.tin = self.tokens = self.seconds = self.wh = 0  # tokens of requests and of answers, time, energy
        self.headers = {'Content-Type': 'application/json', 'User-Agent': 'translate-llm'}
        if env:
            key = os.environ.get(env, '').strip()
            if not key: sys.exit(f'Немає ключа: задайте змінну середовища {env}')
            self.headers['Authorization'] = 'Bearer ' + key

    def post(self, path, body):
        data = json.dumps(body, ensure_ascii=False).encode('utf-8'); err = None
        for n in range(5):
            time.sleep(max(0, self.last + self.gap - time.time())); self.last = time.time()
            try:
                with urllib.request.urlopen(urllib.request.Request(self.url + path, data, self.headers), timeout=900) as r: return json.load(r)
            except urllib.error.HTTPError as e:
                text = e.read().decode('utf-8', 'replace')[:400]; err = f'HTTP {e.code}: {text}'
                if e.code == 429:
                    try: wait = float(e.headers.get('Retry-After') or 20 * (n + 1))
                    except ValueError: wait = 20 * (n + 1)
                    if wait > 120 or n == 4: raise Quota(err)
                elif e.code >= 500: wait = 5 * (n + 1)
                else: sys.exit(f'{self.url}: {err}')
            except (urllib.error.URLError, OSError) as e:
                err = str(e); wait = 3 * (n + 1)
            time.sleep(wait)
        sys.exit(f'{self.url}: {err}')

    def local_post(self, body):
        """A local request with one second chance: a hung or crashed model is thrown out of the card and loaded anew."""
        for again in (False, True):
            guard(); err = ''
            try:
                data = json.dumps(body, ensure_ascii=False).encode('utf-8')
                with urllib.request.urlopen(urllib.request.Request(self.url + '/api/chat', data, self.headers), timeout=240 if self.warm else 600) as r: res = json.load(r)
                if not self.warm:
                    self.warm = True; gb, share = OS_.loaded(self.url).get(self.model, (0, 1))
                    if gb and share < 0.95: print(f'!! Модель не вмістилася у відеопам\'ять (у ній {share:.0%}), решту рахує процесор: буде значно повільніше', flush=True)
                return res
            except urllib.error.HTTPError as e:
                err = e.read().decode('utf-8', 'replace')[:300]
                if e.code == 404: raise Trouble(f'Моделі «{self.model}» немає в Ollama') from None
                if e.code < 500: raise Trouble(f'Ollama відмовила: {err}') from None
                err = 'Не вистачає пам\'яті для моделі' if re.search(r'memory|alloc|cuda', err, re.I) else f'Модель аварійно зупинилася ({err[:120]})'
            except TimeoutError: err = 'Модель не відповідає'
            except (urllib.error.URLError, OSError, ValueError) as e: err = 'Модель не відповідає' if 'timed out' in str(e) else f'Зв\'язок з Ollama обірвався ({e})'
            self.warm = False; OS_.unload(self.model, self.url)
            if again: raise Trouble(err + '. Закрийте програми, що займають відеокарту, або перезапустіть Ollama й продовжіть.')
            print(f'! {err}: перезапускаю модель', flush=True); nap(5)
            if OS_.models(self.url) is None and self.url == OS_.address() and not OS_.serve(self.url): raise Trouble('Ollama не запускається. Відкрийте її з меню «Пуск»')

    def close(self):
        if self.local: OS_.unload(self.model, self.url)

    def ask(self, messages, keys=None, temperature=0.3):
        """Answer text. keys: the JSON object must have exactly these."""
        t = time.time()
        if self.local:
            body = {'model': self.model, 'messages': messages, 'stream': False, 'keep_alive': '2m', 'options': {'temperature': temperature, 'num_ctx': 8192, 'num_predict': 4096}}
            if keys: body['format'] = {'type': 'object', 'properties': {k: LINE if len(keys) > 1 else {'type': 'string'} for k in keys}, 'required': keys}
            with Watts() as w: r = self.local_post(body)
            out = r['message']['content']; self.tokens += r.get('eval_count', 0); self.tin += r.get('prompt_eval_count', 0); self.wh += w.wh
        else:
            body = {'model': self.model, 'messages': messages, 'temperature': temperature}
            if keys: body['response_format'] = {'type': 'json_object'}
            r = self.post('/chat/completions', body); out = (r.get('choices') or [{}])[0].get('message', {}).get('content') or ''
            u = r.get('usage') or {}; self.tokens += u.get('completion_tokens', 0); self.tin += u.get('prompt_tokens', 0)
        self.seconds += time.time() - t
        return out


def letters(s): return re.sub(r'<[^>]*>?|[\W_]+', '', s.replace('\\n', ' ')).lower()


def parse(s, rows):
    """{row number: translation} of a model's answer, also when it is wrapped in ```json. Only lines whose repeated original is right."""
    a, b = s.find('{'), s.rfind('}')
    try: d = json.loads(s[a:b + 1], strict=False)
    except ValueError: return {}
    out = {}
    for i, x in enumerate(rows, 1):
        v = d.get(str(i)) if isinstance(d, dict) else None
        if len(rows) == 1 and isinstance(v, (str, dict)): out[i] = v if isinstance(v, str) else v.get('uk'); continue
        if not isinstance(v, dict) or not isinstance(v.get('uk'), str): continue
        en, said = letters(x['en']), letters(str(v.get('en', '')))
        if not en or said and (en.startswith(said[:12]) or said.startswith(en)): out[i] = v['uk']
    return out


def request(rows, gl, before, refs, notes=None):
    lines = []
    for i, x in enumerate(rows, 1):
        r = {'n': i, 'en': split_edges(x['en'])[1]}
        ref = next((x[l] for l in PL.REFS if l in refs and x.get(l)), None)
        if ref: r['ref'] = ref
        for k in ('ctx', 'cat', 'not', 'mem'):
            if x.get(k) and (ref or k != 'not'): r[k] = x[k]
        lines.append(json.dumps(r, ensure_ascii=False))
    parts = []
    if gl.rules: parts.append('# Про гру і стиль\n' + gl.rules)
    if t := gl.terms(rows): parts.append('# Глосарій (англійською | українською | примітка)\n' + '\n'.join(t))
    if before: parts.append('# Попередні рядки, вже перекладені (лише контекст)\n' + '\n'.join(f'{json.dumps(e, ensure_ascii=False)} → {json.dumps(u, ensure_ascii=False)}' for e, u in before))
    parts.append('# Перекласти\n' + '\n'.join(lines))
    if notes: parts.append('# Увага\n' + notes)
    return [{'role': 'system', 'content': SYSTEM + (ANSWER_ONE if len(rows) == 1 else ANSWER)}, {'role': 'user', 'content': '\n\n'.join(parts)}]


def checked(x, uk):
    """(translation ready for the game, [problems])."""
    if not isinstance(uk, str) or not uk.strip(): return None, ['empty']
    v = join_edges(split_edges(x['en']), uk); pr = PL.problems(x['en'], v)
    if len(x['en']) > 40 and len(v) > 3 * len(x['en']): pr.append('too long')
    if len(x['en']) > 80 and len(v) < 0.5 * len(x['en']): pr.append('too short')  # small models drop the end of a long text
    if len(x['en'].split()) > 5 and not re.search('[А-Яа-яІіЇїЄєҐґ]', v): pr.append('not translated')
    return v, pr


def one(cl, x, gl, before, refs, tries=3):
    """A line on its own, up to `tries` times. -> (uk or None, problems)"""
    pr, bad = [], None
    for n in range(tries):
        note = f'Минула спроба хибна ({", ".join(pr)}): {json.dumps(bad, ensure_ascii=False)}. Збережи всі теги, змінні й переноси рядка оригіналу.' if bad else None
        bad, pr = checked(x, parse(cl.ask(request([x], gl, before, refs, note), ['1'], 0.2 + 0.3 * n), [x]).get(1))
        if not pr: return bad, []
    return None, pr


def translate(cl, rows, out, gl, size=20, refs=('pl', 'cs'), limit=0, work=None):
    """rows of a batch -> file `out`. Returns [(id, problems)] of the lines that stayed broken."""
    done = {str(x['id']): x['uk'] for x in PL.load(out, []) or [] if str(x.get('uk') or '').strip()}
    todo = [x for x in rows if str(x['id']) not in done]; failed = []; name = os.path.basename(out)
    if limit: todo = todo[:limit]
    ids = {str(x['id']) for x in rows}; extra = [{'id': k, 'uk': v} for k, v in done.items() if k not in ids]  # lines of an older division stay
    def store(): PL.save(out, [{'id': x['id'], 'uk': done[str(x['id'])]} for x in rows if str(x['id']) in done] + extra)
    if len(done) > len(extra): print(f'{name}: вже готово {len(done) - len(extra)} з {len(rows)}', flush=True)
    barren = 0  # portions in a row that gave nothing
    for i in range(0, len(todo), size):
        part = todo[i:i + size]; at = rows.index(part[0]); t = time.time()
        before = [(x['en'], done[str(x['id'])]) for x in rows[max(0, at - 3):at] if str(x['id']) in done]
        got = parse(cl.ask(request(part, gl, before, refs), [str(n) for n in range(1, len(part) + 1)]), part)
        again = miss = good = 0
        for n, x in enumerate(part, 1):
            uk, pr = checked(x, got.get(n))
            if pr and miss < 5:  # five broken lines in a row: the rest of the portion is not worth heating the card for
                again += 1; uk, pr = one(cl, x, gl, before, refs); miss = miss + 1 if pr else 0
            if pr: failed.append((x['id'], pr))
            else: done[str(x['id'])] = uk; good += 1
        store()
        if work: log_usage(cl, work, 'batch', [x for x in part if str(x['id']) in done])
        barren = 0 if good or len(part) < 5 else barren + 1
        if barren == 2: raise Trouble('Модель двічі поспіль не дала жодного придатного рядка. Оберіть іншу модель або перезапустіть Ollama')
        print(f'{name}: {min(i + size, len(todo))}/{len(todo)}, {time.time() - t:.0f} с' + (f', повторно {again}' if again else ''), flush=True)
    return failed


def opt(name, default=None, kind=str):
    v = PL.opt(name)
    return default if v is None else kind(v)


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    cmd = sys.argv[1] if len(sys.argv) > 1 else ''
    if cmd == 'providers':
        for n, (u, env) in PROVIDERS.items(): print(f'{n:11} {u}  ' + (f'ключ: {env} ({"є" if os.environ.get(env) else "немає"})' if env else 'без ключа'))
        return 0
    provider, model = opt('--provider', 'ollama'), opt('--model'); size, limit = opt('--size', 20, int), opt('--limit', 0, int)
    rules, rpm, only, gpath, url = opt('--rules', 2500, int), opt('--rpm', 0, float), opt('--only', ''), opt('--glossary'), opt('--url')
    parent = PL.flag('--with-parent'); refs = tuple(opt('--refs', 'pl,cs').split(','))
    if cmd not in ('run', 'file') or not model or provider not in PROVIDERS or len(sys.argv) != (3 if cmd == 'run' else 4): print(__doc__); return 1
    if cmd == 'run':
        work = sys.argv[2]; gpath = gpath or G.path(work)
        if not only and glob.glob(os.path.join(work, 'batches', 'bl*.json')): only = 'bl*'
        jobs = [(p, os.path.join(work, 'out', os.path.basename(p))) for p in sorted(glob.glob(os.path.join(work, 'batches', 'b*.json')))
                if not only or any(fnmatch.fnmatch(os.path.basename(p)[:-5], o) for o in only.split(','))]
        if not jobs: sys.exit('Немає частин: спершу pipeline.py batches <WORK> <N>')
    else: jobs = [(sys.argv[2], sys.argv[3])]
    loaded = [(PL.load(a) or [], b) for a, b in jobs]
    gl = Glossary(gpath, [x for rows, _ in loaded for x in rows], rules)
    cl = Client(provider, model, rpm, url); failed = []; code = 0
    if parent: threading.Thread(target=lambda: (sys.stdin.read(), cl.close(), os._exit(4)), daemon=True).start()  # the pipe closes when Studio stops us or is gone
    if cl.local and os.name == 'nt': ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)  # no sleep in the middle; ends with the process
    try:
        for rows, out in loaded: failed += translate(cl, rows, out, gl, size, refs, limit, sys.argv[2] if cmd == 'run' else None)
    except Quota as e: print(f'Квоту вичерпано, готове збережено. Запустіть ту саму команду пізніше.\n{e}'); code = 3
    except Trouble as e: print(f'Зупинено: {e}. Готове збережено.'.replace('..', '.')); code = 5
    except OSError as e: print(f'Зупинено: не вдалося записати файл ({e}). Перевірте місце на диску.'); code = 5
    finally: cl.close()
    if cl.seconds: print(f'{cl.tokens} токенів відповіді за {cl.seconds:.0f} с ({cl.tokens / cl.seconds:.0f}/с)')
    for k, pr in failed: print('НЕ ПЕРЕКЛАДЕНО', k, ', '.join(pr))
    return code or (2 if failed else 0)


if __name__ == '__main__': sys.exit(main())
