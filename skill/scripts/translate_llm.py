"""Translation of batches without Claude Code: a local model (Ollama, LM Studio) or a cloud API with your key (providers.py).

Reads the same batches/bNN.json as a translator helper and writes the same out/bNN.json, so `pipeline.py merge` and
everything after it does not care who translated.

  python -I translate_llm.py run  <WORK> --model <model> [--provider ollama] [--only bl01,bl02]
  python -I translate_llm.py file <in.json> <out.json> --model <model> [--glossary glossary.md] [--provider …]
  python -I translate_llm.py providers                  # names, addresses, which key each one needs (providers.py)

  --only bl*      which parts; by default blNN (made for a local model by pipeline.py batches), without them all bNN
  --size 20       lines per request (cloud models with a small daily number of requests: 60-100)
  --rules 2500    how many first characters of glossary.md (setting, tone) the model gets; terms are always picked per request
  --refs pl,cs    which reference localizations to show (the first one the line has); "" = none. Russian is off by default:
                  small models copy it instead of translating (seen in the Norse test); add ru only for a strong model
  --rpm 10        not more than so many requests a minute
  --with-parent   stop when the program that started this one is gone (ЇҐЄ Studio)
  --limit 100     stop after so many new lines (a trial)
  --url URL       another address of the provider (LM Studio on another port, «custom»: required)
  --price-in 0.5 --price-out 2     $ per million tokens, when providers.py does not know the model's price
  --budget-usd 3 --budget-tokens 2000000   stop before a request once this run has spent so much (ЇҐЄ Studio passes what is left of the month)
  --effort low    Anthropic only: how much the model thinks (low is plenty for translation; medium, high cost more)

Safe to stop and run again: the output is saved after each request and finished lines are never asked or overwritten.
The model repeats the first words of each original, so a translation that slipped to a neighbour line is caught. Every line is
checked as pipeline.py does (tags, line breaks, Russian letters); a broken one is asked again on its own, and
if it stays broken it is NOT written: the report lists it, `pipeline.py batches --missing` gives it to a better translator.
Exit code: 0 all done, 2 some lines are left, 3 the quota is over (run again later), 5 stopped to spare the computer or because the
model does not answer, 6 the money limit is reached (yours or the provider's balance); the reason is the last line, what is done is saved.
A local run looks after the computer: it pauses when the card is hot or memory runs out, gives up when the model hangs or answers
rubbish, keeps Windows from falling asleep, and takes the model out of the card when it ends, however it ends.
Keys are read only from the environment (see `providers`). Free cloud tiers may train on what you send.
Every request goes to usage/<member>.jsonl (PL.me(); older projects have one llm_usage.jsonl) with its tokens, dollars and the rate limits the provider reported (ЇҐЄ Studio, «Витрати»).
"""
import ctypes, fnmatch, glob, json, os, re, sys, threading, time, urllib.error, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path: sys.path.insert(0, HERE)  # python -I does not add the script's folder
import glossary as G  # noqa: E402
import ollama_setup as OS_  # noqa: E402
import pipeline as PL  # noqa: E402
import providers as PV  # noqa: E402

PROVIDERS = {n: (c['url'], c['env']) for n, c in PV.CATALOG.items()}  # name: (address, environment variable with the key)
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
class Budget(Exception): """The money or token limit is reached: the text is for the user."""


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


LOG = 'llm_usage.jsonl'  # older projects: one file for everyone (read by ЇҐЄ Studio, no longer written)
USAGE = 'usage'  # usage/<member>.jsonl in the project's folder: what every request of this person cost (ЇҐЄ Studio, «Витрати»)


def usage_path(work): return os.path.join(work, USAGE, PL.me()['id'] + '.jsonl')


def log_usage(cl, work, kind, rows):
    """One line per request, with what it took since the last call: a stopped run is counted too."""
    now = [getattr(cl, k, 0) for k in ('tin', 'tokens', 'seconds', 'wh', 'usd')]; was = getattr(cl, 'logged', [0] * 5); cl.logged = now
    tin, out, sec, wh, usd = (a - b for a, b in zip(now, was))
    if not sec: return
    row = {'t': round(time.time()), 'by': cl.by, 'model': cl.model, 'kind': kind, 'lines': len(rows), 'words': sum(len(x['en'].split()) for x in rows),
           'in': tin, 'out': out, 'sec': round(sec, 1), 'wh': round(wh, 3), 'usd': round(usd, 10)}
    cached = getattr(cl, 'cached_tokens', 0)
    row['cached'] = max(0, cached - getattr(cl, 'logged_cached', 0))
    cl.logged_cached = cached
    if getattr(cl, 'limits', None): row['rl'] = cl.limits  # what the provider said about its limits in the last answer
    if getattr(cl, 'via', ''): row['via'] = cl.via  # Claude Code through an API key: real money, not the subscription
    if getattr(cl, 'price', 1) is None and (tin or out) and not usd: row['unpriced'] = True
    os.makedirs(os.path.join(work, USAGE), exist_ok=True)
    with open(usage_path(work), 'a', encoding='utf-8') as f: f.write(json.dumps(row, ensure_ascii=False) + '\n')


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


LIMIT_HEADERS = ('x-ratelimit-', 'anthropic-ratelimit-')


def rate_limits(headers):
    """{limit name: value} of the rate-limit headers (requests and tokens left, when they reset)."""
    out = {}
    for k, v in (headers or {}).items():
        k = k.lower(); p = next((x for x in LIMIT_HEADERS if k.startswith(x)), None)
        if p and len(out) < 16: out[k[len(p):]] = str(v)[:40]
    return out


class Client:
    def __init__(self, provider, model, rpm=0, url=None, key=None, price=None, budget_usd=None, budget_tokens=None, effort='low'):
        c = PV.CATALOG[provider]; env = c['env']
        self.url = (url or c['url']).rstrip('/'); self.local = provider == 'ollama'; self.model = model; self.api = c['api']; self.name = provider
        if not self.url: sys.exit(f'{c["title"]}: вкажіть адресу сервера (--url)')
        rpm = rpm or c.get('rpm', 0)
        self.gap = 60 / rpm if rpm else 0; self.last = 0; self.by = 'local' if self.local else provider
        self.warm = False; self.ac = None; self.effort = effort
        self.tin = self.tokens = self.seconds = self.wh = self.usd = 0  # tokens of requests and of answers, time, energy, dollars
        self.price = PV.price(provider, model, price); self.limits = {}
        self.budget_usd, self.budget_tokens = budget_usd, budget_tokens  # what this run may spend; None: no limit
        self.cached_tokens = 0
        self.max_output = 16000
        if budget_usd is not None and not self.price:
            sys.exit(f'Ціна моделі «{model}» невідома, тож ліміт у доларах не спрацює. Впишіть ціну в налаштуваннях ЇҐЄ Studio (--price-in, --price-out) або поставте ліміт у токенах')
        self.headers = {'Content-Type': 'application/json', 'User-Agent': 'translate-llm'}
        self.key = (key if key is not None else os.environ.get(env, '') if env else '').strip()
        if PV.needs_key(provider) and not self.key: sys.exit(f'Немає ключа {c["title"]}: задайте змінну середовища {env} або додайте ключ у Studio')
        if self.key and self.api == 'openai': self.headers['Authorization'] = 'Bearer ' + self.key

    def spend(self):
        """Before every request: stop once the run has used what it may."""
        if self.budget_usd is not None and self.usd >= self.budget_usd:
            raise Budget(f'Досягнуто ліміту витрат: ${self.usd:.2f} з дозволених ${self.budget_usd:.2f}. Підніміть ліміт у налаштуваннях ЇҐЄ Studio або продовжіть наступного місяця')
        if self.budget_tokens is not None and self.tin + self.tokens >= self.budget_tokens:
            raise Budget(f'Досягнуто ліміту токенів: {self.tin + self.tokens} з дозволених {self.budget_tokens}. Підніміть ліміт у налаштуваннях ЇҐЄ Studio')

    def output_limit(self, messages):
        """Conservatively reserve UTF-8 bytes plus framing, then cap generated tokens."""
        if self.budget_tokens is None and self.budget_usd is None: return None
        prompt = len(json.dumps(messages, ensure_ascii=False).encode()) + 64 + 16 * len(messages)
        self.reserved_input = prompt
        limit = 16000
        if self.budget_tokens is not None:
            limit = min(limit, int(self.budget_tokens - self.tin - self.tokens - prompt))
            if limit < 1: raise Budget('Недостатньо токенів для наступного запиту')
        if self.budget_usd is not None:
            pin, pout = self.price
            left = (self.budget_usd - self.usd) * 1e6 - prompt * pin
            if pout: limit = min(limit, int(left / pout))
            if left < 0 or limit < 1: raise Budget('Недостатньо ліміту витрат для наступного запиту')
        return limit

    def cost(self, tin, out, reported=None):
        """Dollars of one answer: what the provider says it cost, else tokens × price; an unknown price counts as 0 (marked in the log)."""
        if reported is not None: return float(reported)
        return (tin * self.price[0] + out * self.price[1]) / 1e6 if self.price else 0

    def post(self, path, body):
        data = json.dumps(body, ensure_ascii=False).encode('utf-8'); err = None
        for n in range(5):
            time.sleep(max(0, self.last + self.gap - time.time())); self.last = time.time()
            try:
                with urllib.request.urlopen(urllib.request.Request(self.url + path, data, self.headers), timeout=900) as r:
                    self.limits = rate_limits(r.headers) or self.limits; return json.load(r)
            except urllib.error.HTTPError as e:
                text = e.read().decode('utf-8', 'replace')[:400]; err = f'HTTP {e.code}: {text}'; self.limits = rate_limits(e.headers) or self.limits
                if e.code == 400 and 'temperature' in text and 'temperature' in body:  # reasoning models take only their own
                    body = {k: v for k, v in body.items() if k != 'temperature'}; data = json.dumps(body, ensure_ascii=False).encode('utf-8'); self.last = 0; continue
                if e.code == 402: raise Budget(f'{PV.CATALOG[self.name]["title"]}: на балансі закінчилися гроші ({text[:160]})')
                if e.code == 429:
                    try: wait = float(e.headers.get('Retry-After') or 20 * (n + 1))
                    except ValueError: wait = 20 * (n + 1)
                    if wait > 120 or n == 4: raise Quota(err)
                elif e.code >= 500: wait = 5 * (n + 1)
                else: sys.exit(f'{self.url}: {err}')
            except (urllib.error.URLError, OSError) as e:
                err = PV.CATALOG[self.name].get('down') or PV.unreachable(self.url, e); wait = 3 * (n + 1)
            time.sleep(wait)
        sys.exit(f'{PV.CATALOG[self.name]["title"]}: {err}')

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

    def anthropic(self, messages):
        """Claude through the official SDK (it retries overloads and short rate limits itself)."""
        if not self.ac:
            try: self.sdk, self.ac = PV.anthropic_client(self.key, base_url=self.url, max_retries=4, timeout=600)
            except ValueError as e: sys.exit(str(e))
        A = self.sdk; kw = {'model': self.model, 'max_tokens': self.max_output, 'system': messages[0]['content'], 'messages': messages[1:]}
        if self.effort and not re.match(r'claude-(haiku-4|sonnet-4-5|opus-4-[01]|3)', self.model): kw['output_config'] = {'effort': self.effort}
        try: raw = self.ac.messages.with_raw_response.create(**kw)
        except (A.EnforcedSpendLimitReachedError, A.ContractSpendLimitReachedError, A.PaymentRequiredError) as e:  # before RateLimitError: they are its kind
            raise Budget(f'Anthropic: досягнуто ліміту витрат організації ({e.message}). Підніміть його в platform.claude.com → Limits') from None
        except A.RateLimitError as e: self.limits = rate_limits(e.response.headers) or self.limits; raise Quota(e.message) from None
        except A.AuthenticationError: sys.exit('Anthropic: ключ API не підходить. Перевірте його у налаштуваннях ЇҐЄ Studio')
        except A.PermissionDeniedError as e: sys.exit(f'Anthropic: ключ не має доступу ({e.message})')
        except A.NotFoundError: sys.exit(f'Anthropic: моделі «{self.model}» немає')
        except A.BadRequestError as e:
            if 'credit balance' in e.message.lower(): raise Budget('На балансі Anthropic API закінчилися гроші: поповніть його в platform.claude.com → Billing') from None
            sys.exit(f'Anthropic: {e.message}')
        except A.APIStatusError as e: sys.exit(f'Anthropic: {e.status_code} {e.message}')
        except A.APIConnectionError: sys.exit('Немає зв\'язку з Anthropic. Перевірте інтернет і продовжіть')
        self.limits = rate_limits(raw.headers) or self.limits; m = raw.parse(); u = m.usage
        self.cached_tokens += u.cache_read_input_tokens or 0
        tin = u.input_tokens + (u.cache_creation_input_tokens or 0) + (u.cache_read_input_tokens or 0)
        text = '' if m.stop_reason == 'refusal' else ''.join(b.text for b in m.content if b.type == 'text')
        return text, tin, u.output_tokens

    def ask(self, messages, keys=None, temperature=0.3):
        """Answer text. keys: the JSON object must have exactly these."""
        self.spend(); t = time.time()
        limit = self.output_limit(messages)
        self.max_output = limit or 16000
        if self.api == 'anthropic':
            out, tin, tout = self.anthropic(messages); self.tin += tin; self.tokens += tout; self.usd += self.cost(tin, tout)
        elif self.local:
            body = {'model': self.model, 'messages': messages, 'stream': False, 'keep_alive': '2m', 'options': {'temperature': temperature, 'num_ctx': 8192, 'num_predict': 4096}}
            if keys: body['format'] = {'type': 'object', 'properties': {k: LINE if len(keys) > 1 else {'type': 'string'} for k in keys}, 'required': keys}
            with Watts() as w: r = self.local_post(body)
            out = r['message']['content']; self.tokens += r.get('eval_count', 0); self.tin += r.get('prompt_eval_count', 0); self.wh += w.wh
        else:
            body = {'model': self.model, 'messages': messages, 'temperature': temperature}
            if limit:
                body['max_completion_tokens' if self.name == 'openai' else 'max_tokens'] = limit
            if keys: body['response_format'] = {'type': 'json_object'}
            if self.name == 'openrouter': body['usage'] = {'include': True}  # the answer then says what it cost
            r = self.post('/chat/completions', body); out = (r.get('choices') or [{}])[0].get('message', {}).get('content') or ''
            u = r.get('usage') or {}; tin, tout = u.get('prompt_tokens') or 0, u.get('completion_tokens') or 0
            if limit and ('prompt_tokens' not in u or 'completion_tokens' not in u):
                # No reliable usage: charge the reservation and stop instead of retrying for free.
                self.tokens += limit
                self.tin += self.reserved_input
                self.usd += self.cost(self.reserved_input, limit)
                self.seconds += time.time() - t
                raise Budget('Провайдер не повернув даних про токени. Враховано резерв запиту.')
            self.cached_tokens += (u.get('prompt_tokens_details') or {}).get('cached_tokens') or 0
            self.tokens += tout; self.tin += tin; self.usd += self.cost(tin, tout, u.get('cost'))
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
        again = miss = good = 0
        try:
            got = parse(cl.ask(request(part, gl, before, refs), [str(n) for n in range(1, len(part) + 1)]), part)
            for n, x in enumerate(part, 1):
                uk, pr = checked(x, got.get(n))
                if pr and miss < 5:  # five broken lines in a row: the rest of the portion is not worth heating the card for
                    again += 1; uk, pr = one(cl, x, gl, before, refs); miss = miss + 1 if pr else 0
                if pr: failed.append((x['id'], pr))
                else: done[str(x['id'])] = uk; good += 1
        finally:  # also when a limit, the network or the key stops it half-way: what is paid for stays and is counted
            if work: log_usage(cl, work, 'batch', [x for x in part if str(x['id']) in done])
            if good: store()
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
    if cmd == 'providers': sys.argv[1:] = []; return PV.main()
    provider, model = opt('--provider', 'ollama'), opt('--model'); size, limit = opt('--size', 20, int), opt('--limit', 0, int)
    pin, pout, bu, bt = opt('--price-in', None, float), opt('--price-out', None, float), opt('--budget-usd', None, float), opt('--budget-tokens', None, int)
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
    cl = Client(provider, model, rpm, url, price=(pin, pout), budget_usd=bu, budget_tokens=bt, effort=opt('--effort', 'low')); failed = []; code = 0
    if parent: threading.Thread(target=lambda: (sys.stdin.read(), cl.close(), os._exit(4)), daemon=True).start()  # the pipe closes when Studio stops us or is gone
    if cl.local and os.name == 'nt': ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)  # no sleep in the middle; ends with the process
    try:
        for rows, out in loaded: failed += translate(cl, rows, out, gl, size, refs, limit, sys.argv[2] if cmd == 'run' else None)
    except Quota as e: print(f'{e}\nКвоту провайдера вичерпано (запити чи токени на хвилину або день), готове збережено. Продовжте пізніше.'); code = 3
    except Budget as e: print(f'Зупинено: {e}. Готове збережено.'.replace('..', '.')); code = 6
    except Trouble as e: print(f'Зупинено: {e}. Готове збережено.'.replace('..', '.')); code = 5
    except OSError as e: print(f'Зупинено: не вдалося записати файл ({e}). Перевірте місце на диску.'); code = 5
    finally: cl.close()
    if cl.seconds: print(f'{cl.tokens} токенів відповіді за {cl.seconds:.0f} с ({cl.tokens / cl.seconds:.0f}/с)' + (f', ${cl.usd:.3f}' if cl.usd else ''))
    for k, pr in failed: print('НЕ ПЕРЕКЛАДЕНО', k, ', '.join(pr))
    return code or (2 if failed else 0)


if __name__ == '__main__': sys.exit(main())
