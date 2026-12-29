"""Reserve the remaining allowance for one Studio operation until usage is logged."""
import json, os, re, time
import pipeline as PL
import providers as PV
from contextlib import contextmanager
from threading import Lock, Thread
import sqlite3
import hashlib

_locks = {}
_guard = Lock()


def remaining(cfg, month):
    return tuple(None if cfg[k] is None else max(0, cfg[k] - month.get(unit, 0))
                 for k, unit in (('budget_usd', 'usd'), ('budget_tokens', 'tokens')))


@contextmanager
def reserve(provider, limited, running):
    if not limited:
        yield
        return
    with _guard:
        lock = _locks.setdefault(provider, Lock())
    with lock:
        if running():
            raise ValueError('ШІ вже використовує бюджет цього провайдера для перекладу. Дочекайтеся завершення.')
        yield


@contextmanager
def process_limit(folder, provider, limited):
    """Hold an OS-backed SQLite write lease through usage logging or batch exit."""
    if not limited:
        yield None
        return
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, hashlib.sha256(provider.encode()).hexdigest()+'.sqlite')
    db = sqlite3.connect(path, timeout=0, check_same_thread=False)
    batch = []
    try:
        try: db.execute("BEGIN IMMEDIATE")
        except sqlite3.OperationalError as e:
            raise ValueError("Бюджет провайдера зайнятий іншою операцією Studio.") from e
        yield batch
    finally:
        if batch:
            def finish():
                try: batch[0].wait()
                finally: db.close()
            Thread(target=finish, daemon=True).start()
        else:
            db.close()


class BillingService:
    def __init__(self, app):
        self.app = app

    def usage(self, pid):
        """What the AI work on this game has taken, everyone's: per model, from usage/*.jsonl (and the old llm_usage.jsonl). Claude's sessions are counted apart (actual_sessions)."""
        d = self.app.load_project(pid)['dir']; res = {}
        for f in self.app.usage_logs(d):
            with open(f, encoding='utf-8', errors='replace') as fh:
                for line in fh:
                    try: x = json.loads(line); g = res.setdefault((x['by'], x['model'], x.get('via')), {'by': x['by'], 'model': x['model'], 'via': x.get('via') or '', 'lines': 0, 'words': 0, 'in': 0, 'cached': 0, 'out': 0, 'sec': 0, 'wh': 0, 'usd': 0, 'first': x['t'], 'last': 0})
                    except (ValueError, KeyError, TypeError): continue  # a line cut by a sudden stop
                    for k in ('lines', 'words', 'in', 'cached', 'out', 'sec', 'wh', 'usd'): g[k] += x.get(k) or 0
                    if x.get('unpriced'): g['unpriced'] = True
                    g['first'] = min(g['first'], x['t']); g['last'] = max(g['last'], x['t'])
        return sorted(res.values(), key=lambda g: -g['lines'])

    def prov_raw(self):
        return self.app.jload(self.app.PROV_FILE, {}) or {}

    def prov_key(self, name):
        """The key: the one typed in Studio, else the Windows variable."""
        k = (self.app.prov_raw().get(name) or {}).get('key')
        if k:
            try: return self.app._dpapi(bytes.fromhex(k), False).decode()
            except (ValueError, OSError): return ''
        env = PV.CATALOG[name]['env']
        return os.environ.get(env, '').strip() if env else ''

    def prov_cfg(self, name):
        c = PV.CATALOG[name]; r = self.app.prov_raw().get(name) or {}
        return {**c, 'name': name, 'url': (r.get('url') or c['url']).rstrip('/'), 'model': r.get('model') or c.get('model') or '',
                **{k: r.get(k) for k in ('price_in', 'price_out', 'budget_usd', 'budget_tokens', 'balance', 'checked')},
                'models': r.get('models') or [], 'listed': r.get('listed') or {}}

    def prov_price(self, cfg, model):
        return PV.price(cfg['name'], model, (cfg['price_in'], cfg['price_out']), cfg['listed'])

    def month_start(self):
        t = time.localtime(); return time.mktime((t.tm_year, t.tm_mon, 1, 0, 0, 0, 0, 0, -1))

    def usage_files(self):
        return sorted({f for d in self.app.project_dirs() for f in self.app.usage_logs(d, mine=True)})

    def spent(self):
        """{provider: {'month': {usd, tokens, lines, words, unpriced}, 'all': {...}, 'rl': last rate limits, 'rl_t': when}} over every game.
        Ollama's rows say «local»; single lines and checks by Claude Code say «claude», and with «via: key» they are Anthropic's money."""
        fs = self.app.usage_files(); m0 = self.app.month_start()
        def run():
            res = {}
            for f in fs:
                with open(f, encoding='utf-8', errors='replace') as fh:
                    for line in fh:
                        try: x = json.loads(line); name = 'anthropic' if x.get('via') == 'key' else PV.by_name(x['by']); t = x['t']
                        except (ValueError, KeyError, TypeError): continue  # a line cut by a sudden stop
                        g = res.setdefault(name, {'month': {}, 'all': {}, 'rl': None, 'rl_t': 0})
                        for part in ('all',) + (('month',) if t >= m0 else ()):
                            s = g[part]
                            for k, v in (('usd', x.get('usd') or 0), ('tokens', (x.get('in') or 0) + (x.get('out') or 0)), ('lines', x.get('lines') or 0), ('words', x.get('words') or 0)):
                                s[k] = s.get(k, 0) + v
                            if x.get('unpriced'): s['unpriced'] = True
                        if x.get('rl') and t >= g['rl_t']: g['rl'], g['rl_t'] = x['rl'], t
            return res
        return self.app.cached('spent', (m0,) + tuple((f, os.stat(f).st_mtime_ns, os.path.getsize(f)) for f in fs), run)

    def prov_left(self, name):
        """(dollars, tokens) still allowed this month; None where no limit is set."""
        cfg = self.app.prov_cfg(name); m = (self.app.spent().get(name) or {}).get('month') or {}
        return remaining(cfg, m)

    @contextmanager
    def allowance(self, name, *, starting=False):
        if name == 'claude':
            name = 'anthropic' if self.app.agent_info()['auth'] == 'key' else None
        cfg = self.app.prov_cfg(name) if name and name != 'ollama' else {}
        limited = any(cfg.get(k) is not None for k in ('budget_usd', 'budget_tokens'))
        def running():
            return not starting and any(run.get('provider') == name and run['proc'].poll() is None
                                        for run in list(self.app.RUNS.values()))
        folder = os.path.join(os.path.dirname(self.app.PROV_FILE), 'budget-locks')
        with reserve(name, limited, running), process_limit(folder, name, limited) as lease:
            yield lease

    def prov_ready(self, name, key=None):
        """'' when the provider can work, else what is missing (for the user)."""
        cfg = self.app.prov_cfg(name); key = self.app.prov_key(name) if key is None else key
        if PV.needs_key(name) and not key: return f'немає ключа {cfg["title"]}'
        if not cfg['url']: return 'не вказано адресу сервера'
        lu, lt = self.app.prov_left(name)
        if lu is not None and lu <= 0 or lt is not None and lt <= 0: return f'місячний ліміт {cfg["title"]} вичерпано'
        return ''

    def providers_info(self):
        sp = self.app.spent(); raw = self.app.prov_raw(); out = []
        for n, c in PV.CATALOG.items():
            cfg = self.app.prov_cfg(n); k = self.app.prov_key(n); s = sp.get(n) or {}; lu, lt = self.app.prov_left(n)
            own = bool((raw.get(n) or {}).get('key')); src = 'own' if own else 'env' if k else ''
            out.append({'name': n, 'title': c['title'], 'kind': c['kind'], 'note': c.get('note', ''), 'keys': c.get('keys', ''), 'billing': c.get('billing', ''),
                        'env': c['env'] or '', 'needs_key': PV.needs_key(n), 'key': bool(k), 'tail': k[-4:] if k else '', 'key_from': src,
                        'url': cfg['url'], 'url_edit': n in self.app.URL_EDIT, 'model': cfg['model'], 'models': cfg['models'][:500],
                        'price_in': cfg['price_in'], 'price_out': cfg['price_out'], 'price': self.app.prov_price(cfg, cfg['model']),
                        'budget_usd': cfg['budget_usd'], 'budget_tokens': cfg['budget_tokens'], 'left_usd': lu, 'left_tokens': lt,
                        'month': s.get('month') or {}, 'all': s.get('all') or {}, 'rl': s.get('rl'), 'rl_t': s.get('rl_t'),
                        'balance': cfg['balance'], 'checked': cfg['checked'], 'ready': not self.app.prov_ready(n, k), 'why': self.app.prov_ready(n, k),
                        'running': [self.app.load_project(x)['title'] for x, r in list(self.app.RUNS.items()) if r.get('provider', 'ollama') == n and self.app.local_running(x)]})
        return {'providers': out, 'claude': (sp.get('claude') or {}).get('month') or {}, 'month': time.strftime('%m.%Y'), 'agent': self.app.agent_info()}

    def _num(self, v, kind=float):
        if v is None or str(v).strip() == '': return None
        try: x = kind(str(v).replace(',', '.').replace(' ', ''))
        except ValueError: raise ValueError(f'«{v}» — не число') from None
        if x < 0: raise ValueError('Число не може бути від\'ємним')
        return x

    def providers_set(self, body):
        """The user's changes to one provider: key (or forget it), address, model, own price, monthly limits. Empty = not set."""
        n = body.get('name')
        if n not in PV.CATALOG: raise ValueError('Невідомий провайдер')
        if any(k in body for k in ('budget_usd', 'budget_tokens', 'price_in', 'price_out')):
            if any(x.get('provider') == n and x['proc'].poll() is None for x in list(self.app.RUNS.values())):
                raise ValueError('Зупиніть пакетний переклад, перш ніж змінювати ціну чи ліміт.')
            directory = os.path.join(os.path.dirname(self.app.PROV_FILE), 'budget-locks')
            with process_limit(directory, n, True), self.app.PROV_LOCK:
                self.app._providers_set(n, body)
        else:
            with self.app.PROV_LOCK: self.app._providers_set(n, body)
        return self.app.providers_info()

    def _providers_set(self, n, body):
        raw = self.app.prov_raw(); e = raw.setdefault(n, {})
        if body.get('forget'):
            e.pop('key', None)
            if n == 'anthropic': raw['agent'] = {'auth': 'account'}  # never quietly go on with a key from Windows' variables
        if body.get('key'):
            k = str(body['key']).strip()
            if n == 'anthropic' and not self.app.API_KEY.fullmatch(k): raise ValueError('Це не схоже на ключ Anthropic API: він починається з «sk-ant-». Скопіюйте його з platform.claude.com → API keys')
            if not re.fullmatch(r'\S{8,500}', k): raise ValueError('Це не схоже на ключ API: скопіюйте його цілим, без пробілів')
            e['key'] = self.app._dpapi(k.encode(), True).hex(); e.pop('checked', None); e.pop('balance', None)  # they were about the old key
        if 'url' in body and n in self.app.URL_EDIT:
            u = str(body['url']).strip().rstrip('/')
            if u and not re.match(r'https?://[^\s/]+', u): raise ValueError('Адреса має починатися з http:// або https://')
            e['url'] = u
        if 'model' in body: e['model'] = str(body['model']).strip()[:200]
        for k in ('price_in', 'price_out', 'budget_usd'):
            if k in body: e[k] = self.app._num(body[k])
        if 'budget_tokens' in body: e['budget_tokens'] = None if (t := self.app._num(body['budget_tokens'])) is None else int(t)
        os.makedirs(os.path.dirname(self.app.PROV_FILE), exist_ok=True); PL.save(self.app.PROV_FILE, raw)

    def providers_check(self, body):
        """The user's button: ask the provider which models it has (and their prices) and, where it can tell, the money left."""
        n = body.get('name')
        if n not in PV.CATALOG: raise ValueError('Невідомий провайдер')
        cfg = self.app.prov_cfg(n); key = self.app.prov_key(n)
        if PV.needs_key(n) and not key: raise ValueError('Спершу вставте ключ')
        ms, listed = PV.models(n, key, cfg['url']); bal = None
        try: bal = PV.balance(n, key)
        except ValueError as x: bal = {'error': str(x)}
        with self.app.PROV_LOCK:
            raw = self.app.prov_raw(); e = raw.setdefault(n, {}); e.update(models=ms[:2000], listed={m: listed[m] for m in ms[:2000] if m in listed}, checked=round(time.time()))
            if bal is not None: e['balance'] = {**bal, 't': round(time.time())}
            if ms and not e.get('model'): e['model'] = cfg.get('model') if cfg.get('model') in ms else ms[0]
            os.makedirs(os.path.dirname(self.app.PROV_FILE), exist_ok=True); PL.save(self.app.PROV_FILE, raw)
        return {**self.app.providers_info(), 'found': len(ms)}
