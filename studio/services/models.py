"""ModelsService operations for Studio."""
import glob, os, re, shutil, subprocess, sys, threading, time
from agents.isolation import clean_env
import ollama_setup as OLL
import pipeline as PL
import providers as PV
import session as SESS
import share as SH
import translate_llm as TL
import units as UNITS


class ModelsService:
    def __init__(self, app):
        self.app = app

    def local_running(self, pid):
        r = self.app.RUNS.get(pid); return bool(r and r['proc'].poll() is None)

    def local_work(self, d):
        """The folder with units.json, when its lines have keys (old list formats are not for the pipeline)."""
        up = os.path.join(d, 'units.json') if os.path.isfile(os.path.join(d, 'units.json')) else os.path.join(d, 'work', 'units.json')
        def ok():
            u = self.app.jload(up); return isinstance(u, list) and bool(u) and isinstance(u[0], dict) and 'key' in u[0]
        return os.path.dirname(up) if os.path.isfile(up) and self.app.cached('lwork:' + d, self.app.mtime(up), ok) else None

    def local_info(self, p):
        d, pid = p['dir'], p['id']; w = self.app.local_work(d); run = self.app.RUNS.get(pid); on = self.app.local_running(pid)
        ins = glob.glob(os.path.join(w, 'batches', 'bl*.json')) if w else []; outs = glob.glob(os.path.join(w, 'out', 'bl*.json')) if w else []
        done, total = self.app.cached('local:' + d, self.app.mtime(*ins, *outs), lambda: SESS.local_left(w)) if ins else (0, 0)
        if on and (quiet := time.time() - self.app.mtime(run['log'])[0]) > self.app.STALL:  # every wait of translate_llm.py is shorter and prints a line
            run['stalled'] = True; self.app.local_kill(run); on = False
        mode = p.get('translator') if p.get('translator') in self.app.MODES else 'claude'; tp = self.app.tr_path(d); note = ''; left = None
        prov = self.app.project_provider(p); cfg = self.app.prov_cfg(prov); model = p.get('llm_model') or ('' if prov == 'ollama' else cfg['model'])
        if on and done > run['done0']: left = round((total - done) * (time.time() - run['t']) / (done - run['done0']))
        if run and not on and not run.get('stopped'):
            code = run['proc'].poll() if not run.get('stalled') else None
            if run.get('stalled'): note = f'Переклад не відповідав {self.app.STALL // 60} хв, тож Studio його зупинила. Готове збережено, можна продовжити.'
            if code == 2: note = f'Рядків, які модель не подолала: {total - done}. Спробуйте ще раз або виправте їх у редакторі.'
            elif code == 3: note = 'Квоту провайдера вичерпано (запити чи токени на хвилину або день). Готове збережено — продовжте пізніше.'
            elif code: note = ('' if code == 6 else 'Переклад зупинився: ') + self.app.run_reason(run['log'])[:300]
        return {'mode': mode, 'provider': prov, 'ptitle': cfg['title'], 'pkind': cfg['kind'], 'why': '' if prov == 'ollama' else self.app.prov_ready(prov),
                'month_usd': ((self.app.spent().get(prov) or {}).get('month') or {}).get('usd', 0), 'budget_usd': cfg['budget_usd'],
                'model': model, 'ready': bool(w), 'done': done, 'total': total, 'running': on, 'left': left, 'note': note, 'warn': self.app.local_warn(run['log']) if on else '',
                'merged': bool(outs and tp and os.path.getmtime(tp) >= max(map(os.path.getmtime, outs)))}

    def project_provider(self, p):
        return p.get('llm_provider') if p.get('llm_provider') in PV.CATALOG else 'ollama'

    def run_reason(self, log):
        """Why translate_llm.py stopped: its «Зупинено: …» line, else its last line that is not a report of single lines."""
        t = [x for x in self.app.read_tail(log, 40) if not x.startswith(('НЕ ПЕРЕКЛАДЕНО', '! ', '!! ')) and 'токенів відповіді за' not in x]
        return next((x for x in reversed(t) if x.startswith('Зупинено:')), t[-1] if t else 'невідома помилка')

    def local_warn(self, log):
        """What the running program says about the computer: «!! » for the whole run, «! » while it is the last line."""
        t = self.app.read_tail(log, 400); last = t[-1] if t else ''
        return last[2:] if last.startswith('! ') else next((x[3:] for x in reversed(t) if x.startswith('!! ')), '')

    def local_kill(self, run):
        """Ask to stop (it unloads the model), then make it stop."""
        try: run['proc'].stdin.close()
        except OSError: pass
        try: run['proc'].wait(8)
        except subprocess.TimeoutExpired:
            run['proc'].kill(); run['proc'].wait(5)
            if run.get('provider', 'ollama') == 'ollama': OLL.unload(run['model'], self.app.OLLAMA)

    def read_tail(self, path, n=5):
        try:
            with open(path, encoding='utf-8', errors='replace') as f: return [x.strip() for x in f.read()[-4000:].splitlines() if x.strip()][-n:]
        except OSError: return []

    def local_models(self):
        """What this computer has for local translation (ollama_setup.py)."""
        j = dict(self.app.LOCAL_JOB); ms = OLL.models(self.app.OLLAMA)  # the job first: a download that ends in between must not look like «finished, no model»
        return {'ok': ms is not None, 'models': ms or [], 'program': bool(OLL.program()), 'gpu': self.app.cached('gpu', 0, OLL.graphics), 'job': j or None,
                'gb': OLL.MODEL_GB + (0 if ms is not None or OLL.program() else OLL.APP_GB)}

    def local_install(self, _body):
        """The user's button: install Ollama, start it, download a model — only what is missing."""
        if self.app.LOCAL_JOB.get('on'): return self.app.local_models()
        self.app.LOCAL_JOB.clear(); self.app.LOCAL_JOB.update(on=True, text='Готую…', share=None, error='')
        def run():
            try: OLL.install(lambda t, s: self.app.LOCAL_JOB.update(text=t, share=s), self.app.OLLAMA)
            except RuntimeError as e: self.app.LOCAL_JOB['error'] = str(e)
            except Exception as e: self.app.log_error('local_install'); self.app.LOCAL_JOB['error'] = f'{type(e).__name__}: {e}'
            self.app.LOCAL_JOB['on'] = False
        threading.Thread(target=run, daemon=True).start(); return self.app.local_models()

    def gpu_status(self):
        """The graphics card while a local model works on it (and a little after a single line), else None."""
        on = [x for x in list(self.app.RUNS) if self.app.local_running(x) and self.app.RUNS[x].get('provider', 'ollama') == 'ollama']
        if not on and not self.app.LAST_ROW[0] and time.time() - self.app.LAST_ROW[1] > 15: return None
        g = self.app.cached('gpu_load', int(time.time() // 2), OLL.load)
        return {**(g or {'name': ''}), 'project': on[0] if on else ''}

    def claude_busy(self, p):
        h = self.app.hook_state(p); return self.app.term_running(p['id']) and bool(h) and h['state'] == 'working'

    def local_set(self, body):
        p = self.app.load_project(body.get('id', '')); f = os.path.join(p['dir'], PL.LOCAL); raw = {**{k: p[k] for k in PL.LOCAL_KEYS if k in p}, **PL.soft(f)}  # project.json's choice is the start
        if self.app.local_running(p['id']): raise ValueError('Спершу зупиніть переклад, тоді змініть, хто перекладає. Готові рядки лишаться')
        if 'mode' in body:
            if body['mode'] not in self.app.MODES: raise ValueError('Невідомий вибір')
            raw['translator'] = body['mode']
        if 'provider' in body:
            if body['provider'] not in PV.CATALOG: raise ValueError('Невідомий провайдер')
            if body['provider'] != raw.get('llm_provider', 'ollama') and 'model' not in body: raw.pop('llm_model', None)  # the model of another provider means nothing here
            raw['llm_provider'] = body['provider']
        if 'model' in body: raw['llm_model'] = str(body['model'])
        PL.save(f, raw); return self.app.local_info(self.app.load_project(p['id']))

    def local_start(self, body):
        """Translate batches/bl*.json; in «лише локально» the parts are made here too, so no Claude is needed for it."""
        p = self.app.load_project(body.get('id', '')); d = p['dir']; w = self.app.local_work(d); i = self.app.local_info(p); prov = i['provider']; cfg = self.app.prov_cfg(prov)
        with self.app.allowance(prov, starting=True) as lease:
            return self.app._local_start(body, p, d, w, i, prov, cfg, lease)

    def _local_start(self, body, p, d, w, i, prov, cfg, lease=None):
        if i['running']: return i
        if other := next((x for x in list(self.app.RUNS) if self.app.local_running(x) and self.app.RUNS[x].get('provider', 'ollama') == prov), None):
            raise ValueError(f'Відеокарта вже перекладає «{self.app.load_project(other)["title"]}». Дві гри одразу вона не потягне — дочекайтеся або зупиніть' if prov == 'ollama'
                             else f'{cfg["title"]} вже перекладає «{self.app.load_project(other)["title"]}». Одна гра за раз, щоб ліміт витрат рахувався точно')
        if shutil.disk_usage(d).free < 1 << 30: raise ValueError('На диску з проєктом менше ніж 1 ГБ — звільніть місце')
        if i['mode'] == 'claude': raise ValueError('Спершу оберіть у «Перекладає», яка модель перекладає, крім агента')
        if not w: raise ValueError('Рядків гри ще немає: спершу аналіз')
        env, extra = clean_env(), ['--url', self.app.OLLAMA]
        if prov == 'ollama':
            have = self.app.local_models()
            if not have['ok']: raise ValueError('Ollama не запущено')
            model = i['model'] or (have['models'] or [''])[0]
            if model not in have['models']: raise ValueError(f'Моделі «{model}» немає в Ollama')
            if not body.get('force') and (bad := OLL.obstacles(model, self.app.OLLAMA)): return {**i, 'ask': 'Зараз краще не починати: ' + '; '.join(bad) + '.'}
        else:
            key = self.app.prov_key(prov); model = i['model']
            if why := self.app.prov_ready(prov, key): raise ValueError(why[0].upper() + why[1:] + ': налаштування Studio (шестерня внизу бічної панелі)')
            if not model: raise ValueError(f'Оберіть модель {cfg["title"]}')
            pr = self.app.prov_price(cfg, model); lu, lt = self.app.prov_left(prov); extra = ['--url', cfg['url']]
            if lu is not None and not pr: raise ValueError(f'Ціна моделі «{model}» невідома, тож ліміт у доларах не спрацює. Впишіть її в налаштуваннях Studio або поставте ліміт у токенах')
            if pr: extra += ['--price-in', str(pr[0]), '--price-out', str(pr[1])]
            if lu is not None: extra += ['--budget-usd', f'{lu:.6f}']
            if lt is not None: extra += ['--budget-tokens', str(lt)]
            env = {**env, **({cfg['env']: key} if cfg['env'] and key else {})}
        py = self.app.VENV_PY if os.path.exists(self.app.VENV_PY) else sys.executable
        if not i['total']:
            if i['mode'] == 'mixed': raise ValueError('Частини для локальної моделі підготує ШІ в сесії «Глосарій і переклад»')
            if self.app.claude_busy(p): raise ValueError('ШІ зараз працює з цим проєктом — дочекайтеся, поки закінчить')
            r = subprocess.run([py, '-I', os.path.join(self.app.SKILL, 'scripts', 'pipeline.py'), 'batches', w, '1', '--missing', '--by', 'local'], env=clean_env(), capture_output=True,
                               encoding='utf-8', errors='replace', timeout=600, creationflags=0x08000000)
            if r.returncode: raise ValueError('Не вдалося підготувати частини: ' + (r.stderr or r.stdout).strip()[-300:])
            i = self.app.local_info(p)
            if not i['total']: raise ValueError('Перекладати нічого: усі рядки вже мають переклад')
        log = os.path.join(w, 'llm_log.txt')
        with open(log, 'w', encoding='utf-8') as f:
            proc = subprocess.Popen([py, '-I', os.path.join(self.app.SKILL, 'scripts', 'translate_llm.py'), 'run', w, '--provider', prov, '--model', model, '--only', 'bl*', '--with-parent'] + extra,
                                    stdin=subprocess.PIPE, stdout=f, stderr=subprocess.STDOUT, creationflags=0x08000000, env=env)
        if lease is not None: lease.append(proc)
        self.app.RUNS[p['id']] = {'proc': proc, 't': time.time(), 'done0': i['done'], 'log': log, 'model': model, 'provider': prov}
        return self.app.local_info(p)

    def ai_row(self, body):
        """A translation of one line for the editor's field. Nothing is saved: the user reads it first."""
        p = self.app.load_project(body.get('id', '')); d = p['dir']; pd = self.app.project_data(d); key = str(body.get('k')); i = pd['index'].get(key)
        if i is None: raise KeyError(key)
        r = pd['rows'][i]; u = {**(r['unit'] or {}), 'en': r['en']}
        if not self.app.has_letters(r['en']): raise ValueError('У цьому рядку немає тексту для перекладу')
        gp = self.app.first(d, 'glossary.md', 'work/glossary.md'); prov = self.app.project_provider(p) if body.get('engine') == 'local' else 'claude'; local = prov == 'ollama'
        full = lambda x: {**(x['unit'] or {}), 'en': x['en']}
        many, gl = self.app.cached(f'ai:{d}:{local}', self.app.mtime(gp, self.app.units_path(d)), lambda: (UNITS.senses([full(x) for x in pd['rows']]), TL.Glossary(gp, [full(x) for x in pd['rows']], 2500 if local else 6000)))
        x = {'id': key, 'en': r['en'], **{l: u[l] for l in self.app.REF_ORDER if u.get(l)}, **UNITS.context(u, many)}
        before = [(b['en'], b['uk']) for b in pd['rows'][max(0, i - 3):i] if b['uk']]
        with self.app.allowance(prov):
            if local:
                ms = OLL.models(self.app.OLLAMA)
                if not ms: raise ValueError('Локальної моделі немає або Ollama не запущено: «Огляд» → плитка «Переклад» → «Перекладає» → Ollama')
                model = p.get('llm_model') if p.get('llm_model') in ms else ms[0]; cl = TL.Client('ollama', model, url=self.app.OLLAMA)
            elif prov != 'claude':
                cfg = self.app.prov_cfg(prov); key = self.app.prov_key(prov); model = p.get('llm_model') or cfg['model']
                if why := self.app.prov_ready(prov, key): raise ValueError(why[0].upper() + why[1:] + ': налаштування Studio (шестерня внизу бічної панелі)')
                if not model: raise ValueError(f'Оберіть модель {cfg["title"]} у вкладці «ШІ», у смужці «ШІ-перекладач»')
                lu, lt = self.app.prov_left(prov)
                try: cl = TL.Client(prov, model, url=cfg['url'], key=key, price=self.app.prov_price(cfg, model) or (None, None), budget_usd=lu, budget_tokens=lt)
                except SystemExit as e: raise ValueError(str(e)) from None
            else: model, cl = 'ШІ', self.app.once_client(d)
            memo = None
            if prov == 'claude':
                memo = self.app.memory.request_key(d, cl, TL.request([x], gl, before, self.app.REF_ORDER),
                                                   ['row', self.app.agent_info()['auth'], r['uk']])
                if not body.get('fresh') and (hit := self.app.memory.reuse(memo)):
                    return {'uk': hit, 'by': 'ШІ · кеш', 'usd': 0, 'cached': True}
            self.app.LAST_ROW[0] += local
            try: uk, bad = TL.one(cl, x, gl, before, ('pl', 'cs') if local else self.app.REF_ORDER, 3 if local else 2)
            except (SystemExit, TL.Quota, TL.Trouble, TL.Budget) as e: raise ValueError(str(e)) from None  # translate_llm.py is a program: it ends with a text for the user
            finally:
                if local: self.app.LAST_ROW[0] -= 1; self.app.LAST_ROW[1] = time.time()
                TL.log_usage(cl, self.app.local_work(d) or d, 'row', [x])
        if uk is None: raise ValueError('ШІ не зміг перекласти рядок без помилок (' + ', '.join(bad) + '). Спробуйте ще раз або перекладіть вручну')
        if memo: self.app.memory.remember(memo, uk, cl)
        return {'uk': uk, 'by': re.sub(r'^hf\.co/[^/]+/|:[^:]*$', '', model) if local else model, 'usd': round(cl.usd, 5)}

    def local_stop(self, body):
        p = self.app.load_project(body.get('id', '')); r = self.app.RUNS.get(p['id'])
        if r and r['proc'].poll() is None:
            r['stopped'] = True; self.app.local_kill(r)
        return self.app.local_info(p)

    def rules_wait(self, d):
        """pipeline.py merge executes rules.py: not while it has come from another person and nobody has looked at it."""
        return os.path.exists(os.path.join(self.app.local_work(d) or d, 'rules.py')) and (os.path.exists(os.path.join(d, self.app.RECEIVED))
            or 'rules.py' in [str(x).split('/')[-1].lower() for x in self.app.jload(os.path.join(d, SH.CODE_NEW), []) or []])

    def local_merge(self, body):
        """out/ -> translation_uk.json by the pipeline itself (it keeps manual fixes and reviewers' edits and leaves a copy of the old file)."""
        p = self.app.load_project(body.get('id', '')); w = self.app.local_work(p['dir'])
        if self.app.local_running(p['id']) or self.app.claude_busy(p): raise ValueError('Зараз із перекладом працюють — дочекайтеся завершення')
        if not w: raise ValueError('Рядків гри ще немає')
        if self.app.rules_wait(p['dir']): raise ValueError(self.app.RULES_WAIT[0].upper() + self.app.RULES_WAIT[1:])
        with self.app.SAVE_LOCK:
            r = subprocess.run([self.app.VENV_PY if os.path.exists(self.app.VENV_PY) else sys.executable, '-I', os.path.join(self.app.SKILL, 'scripts', 'pipeline.py'), 'merge', w], env=clean_env(), capture_output=True,
                               encoding='utf-8', errors='replace', timeout=600, creationflags=0x08000000)
        if r.returncode: raise ValueError('Не вдалося зібрати переклад: ' + (r.stderr or r.stdout).strip()[-300:])
        self.app.MERGED[p['dir']] = self.app.mtime(self.app.tr_path(p['dir']))
        return self.app.local_info(p)
