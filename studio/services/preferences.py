"""PreferencesService operations for Studio."""
from agents import Session
import ctypes, os, threading, time
import computer as PC
import session as SESS
import where as WHERE


class PreferencesService:
    def __init__(self, app):
        self.app = app

    def home_check(self, d):
        """A folder for games/: the user may point at games itself; never inside the program, which updates replace."""
        d = os.path.normpath(d)
        if os.path.basename(d).lower() == self.app.GAMES: d = os.path.dirname(d)
        if WHERE.inside(d, self.app.ROOT): raise ValueError('Це тека самої програми: оновлення її замінює. Оберіть іншу')
        return d

    def pref_clean(self, raw):
        """Only known settings of the right kind; numbers are kept within their range."""
        out = {}
        for k, d in self.app.PREFS.items():
            v = (raw or {}).get(k)
            if isinstance(d, bool):
                if isinstance(v, bool): out[k] = v
            elif isinstance(v, (int, float)) and not isinstance(v, bool): out[k] = int(min(self.app.PREF_RANGE[k][1], max(self.app.PREF_RANGE[k][0], v)))
        return out

    def prefs(self):
        p = WHERE.settings().get('prefs'); return {**self.app.PREFS, **self.app.pref_clean(p if isinstance(p, dict) else {})}

    def settings_info(self):
        return {'prefs': self.app.prefs(), 'autostart': PC.autostart_on(self.app.ROOT), 'installed': WHERE.INSTALLED, 'licenses': os.path.isfile(self.app.LICENSES),
                'paths': {'app': self.app.ROOT, 'home': self.app.HOME, 'data': WHERE.APPDATA, 'log': self.app.LOG if os.path.isfile(self.app.LOG) else ''}}

    def settings_set(self, body):
        """{prefs: {name: value}} | {autostart: bool} | {reset: true} | {open: home|data|log|app} — a folder from Studio's own list, never a path from the page."""
        if 'open' in body:
            f = self.app.settings_info()['paths'].get(str(body['open']))
            if not f or not os.path.exists(f): raise ValueError('Такого файлу чи теки ще немає')
            os.startfile(f)
        if body.get('reset'): self.app.studio_set(prefs={})
        if isinstance(body.get('prefs'), dict):
            new = self.app.pref_clean(body['prefs'])
            if set(body['prefs']) - set(new): raise ValueError('Невідоме налаштування')
            with self.app.STUDIO_LOCK: was = self.app.prefs(); self.app.studio_set(prefs={**{k: v for k, v in was.items() if v != self.app.PREFS[k]}, **new})
            if new.get('updates') and not was['updates']: threading.Thread(target=self.app.update_now, daemon=True).start()
        if 'autostart' in body: PC.autostart_set(PC.start_command(self.app.ROOT) if body['autostart'] else '')
        return self.app.settings_info()

    def ai_working(self):
        """Projects where the AI is in the middle of an answer (the terminal here or a session elsewhere)."""
        out = []
        for d in self.app.project_dirs():
            h = self.app.hook_state({'dir': d, 'id': os.path.basename(d)})
            if h and h['state'] == 'working': out.append(os.path.basename(d))
        return out

    def long_work(self):
        return bool(any(self.app.local_running(x) for x in list(self.app.RUNS)) or any(x.get('on') for x in list(self.app.BUILDS.values())) or self.app.LOCAL_JOB.get('on') or self.app.CLAUDE_JOB.get('on') or self.app.UPDATE_JOB.get('on') or any(x.get('on') for x in list(self.app.REVIEW.values())) or self.app.ai_working())

    def awake_loop(self):
        """Hours of translation must not be cut short by Windows going to sleep; the screen may still turn off.
        SetThreadExecutionState holds for the thread that asked, so this one thread asks and takes it back."""
        on = False
        while True:
            try:
                want = self.app.prefs()['awake'] and self.app.long_work()
                if want != on: ctypes.windll.kernel32.SetThreadExecutionState(0x80000001 if want else 0x80000000); on = want  # ES_CONTINUOUS | ES_SYSTEM_REQUIRED
            except Exception: self.app.log_error('awake')
            time.sleep(20)

    def notice_add(self, pid, kind, text):
        try: title = self.app.load_project(pid)['title']
        except Exception: title = pid
        with self.app.NOTICE_LOCK: self.app.NOTICES['seq'] += 1; self.app.NOTICES['items'].append({'seq': self.app.NOTICES['seq'], 'kind': kind, 'id': pid, 'title': title, 'text': text})

    def notice_scan(self):
        """Compare every project with the last look; what changed becomes an item {seq, kind: ai | local, id, title, text}."""
        with self.app.NOTICE_LOCK:
            for d in self.app.project_dirs():
                pid = os.path.basename(d); h = self.app.hook_state({'dir': d, 'id': pid}); st = h['state'] if h else None; loc = self.app.local_running(pid)
                t = self.app.TERMS.get(pid); card = next((x['rid'] for x in t.open()), '') if isinstance(t, Session) and st == 'waiting' else ''
                was = self.app.NOTICES['last'].get(pid); self.app.NOTICES['last'][pid] = (st, loc, card)
                if was is None: continue  # the first look: nothing to compare with
                new = []
                # «waiting» a minute after «idle» is Claude's own reminder of an answer we have told about already
                if was[0] == 'working' and st in ('waiting', 'idle') or card and card != was[2]:
                    nx = SESS.state(d).get('next') if st == 'idle' else None; over = isinstance(nx, dict) and time.time() - (nx.get('t') or 0) < 900 and SESS.following(d)
                    new.append(('ai', t.news() if card else f'Етап готовий. Далі — «{over["name"]}»' if over else h['text']))
                run = self.app.RUNS.get(pid)
                if was[1] and not loc and run and not run.get('stopped'):
                    new.append(('local', 'Модель переклала свої рядки' if run['proc'].poll() == 0 else 'Переклад моделлю зупинився: відкрийте «Огляд»'))
                if not new: continue
                try: title = self.app.load_project(pid)['title']
                except Exception: title = pid
                for kind, text in new:
                    self.app.NOTICES['seq'] += 1; self.app.NOTICES['items'].append({'seq': self.app.NOTICES['seq'], 'kind': kind, 'id': pid, 'title': title, 'text': text})
            del self.app.NOTICES['items'][:-50]

    def notices(self, since, hold=25):
        """Items after `since`; with nothing new the answer waits up to `hold` seconds. since < 0: where to start from."""
        end = time.time() + hold
        while True:
            self.app.notice_scan()
            with self.app.NOTICE_LOCK: seq = self.app.NOTICES['seq']; new = [x for x in self.app.NOTICES['items'] if x['seq'] > since] if since >= 0 else []
            if new or not 0 <= since <= seq or time.time() >= end: return {'seq': seq, 'items': new}
            time.sleep(2)
