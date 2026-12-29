"""UpdatesService operations for Studio."""
import glob, hashlib, json, os, re, subprocess, threading, time
import urllib.error, urllib.request
import where as WHERE


class UpdatesService:
    def __init__(self, app):
        self.app = app

    def changelog_sections(self, text):
        """[(version, section)] newest first, from headings like '## 0.2.0 — 2026-12-09'."""
        return [(m.group(1), m.group(0).strip()) for m in re.finditer(r'^## (\d+(?:\.\d+)+).*?(?=^## |\Z)', text, re.M | re.S)]

    def app_info(self):
        text = open(self.app.CHANGELOG, encoding='utf-8').read() if os.path.exists(self.app.CHANGELOG) else ''
        secs = self.app.changelog_sections(text)
        return {'version': secs[0][0] if secs else '', 'changelog': text, 'root': self.app.ROOT, 'update': dict(self.app._update) or None, 'update_error': self.app._update_state['error'], 'installed': WHERE.INSTALLED, 'agent': self.app.agent_info(), 'first': WHERE.INSTALLED and not WHERE.settings().get('seen'), 'job': dict(self.app.UPDATE_JOB) or None, 'shell': os.path.exists(self.app.SHELL)}

    def check_update_git(self):
        """git fetch, then compare origin's CHANGELOG.md with ours. -> '' or why it could not be checked (shown to the user)."""
        env = {**os.environ, 'GIT_TERMINAL_PROMPT': '0', 'GCM_INTERACTIVE': 'never', 'GIT_ASKPASS': 'echo', 'LC_ALL': 'C'}  # saved sign-ins work, no sign-in windows
        def git(*a): return subprocess.run(['git', '-C', self.app.ROOT, *a], capture_output=True, encoding='utf-8', errors='replace',
                                           timeout=60, creationflags=0x08000000, env=env)
        if not os.path.exists(os.path.join(self.app.ROOT, '.git')): return 'noclone'
        try:
            r = git('fetch', '--quiet', '--no-recurse-submodules', 'origin')
            if r.returncode: return 'offline' if re.search(r'resolve host|connect to|timed out|unable to access.*(?:SSL|reset)', r.stderr, re.I) else 'noaccess'
            r = next((x for x in (git('show', f'origin/{b}:CHANGELOG.md') for b in ('HEAD', 'main')) if not x.returncode), None)
            if not r: return 'noaccess'
            mine = self.app.rs().vkey(self.app.app_info()['version'] or '0')
            new = [(v, s) for v, s in self.app.changelog_sections(r.stdout) if self.app.rs().vkey(v) > mine]
            self.app._update.clear()
            if new: self.app._update.update(version=new[0][0], notes='\n\n'.join(s for _, s in new))
            return ''
        except FileNotFoundError: return 'nogit'
        except subprocess.TimeoutExpired: return 'offline'
        except (OSError, subprocess.SubprocessError): self.app.log_error('check_update_git'); return 'noaccess'

    def newer_releases(self, rels, mine):
        """GitHub's list of releases -> {version, notes, url, sha256, size} of the newest installer above our version, or {}."""
        out = []
        for r in rels if isinstance(rels, list) else []:
            if r.get('draft') or r.get('prerelease'): continue
            for a in r.get('assets') or []:
                m = self.app.RELEASE_FILE.fullmatch(a.get('name') or ''); sha = re.fullmatch(r'sha256:([0-9a-f]{64})', a.get('digest') or '')
                if m and sha and str(a.get('browser_download_url')).startswith('https://github.com/') and self.app.rs().vkey(m.group(1)) > self.app.rs().vkey(mine):
                    out.append({'version': m.group(1), 'notes': (r.get('body') or '').strip(), 'url': a['browser_download_url'], 'sha256': sha.group(1), 'size': a.get('size') or 0})
        out.sort(key=lambda x: self.app.rs().vkey(x['version']), reverse=True)
        return {**out[0], 'notes': '\n\n'.join(x['notes'] for x in out if x['notes'])} if out else {}

    def check_update_release(self):
        """Installed copy: the public releases on GitHub (installed.json -> "releases": "owner/repo"). The request says nothing about the user."""
        repo = WHERE.read(os.path.join(self.app.ROOT, 'installed.json')).get('releases') or ''
        if not re.fullmatch(r'[\w.-]+/[\w.-]+', repo): return 'norelease'
        try:
            req = urllib.request.Request(f'https://api.github.com/repos/{repo}/releases?per_page=30', headers={'Accept': 'application/vnd.github+json', 'User-Agent': 'YiGeYe-Studio'})
            with urllib.request.urlopen(req, timeout=30) as r: new = self.app.newer_releases(json.load(r), self.app.app_info()['version'] or '0')
        except urllib.error.HTTPError as e: return 'norelease' if e.code == 404 else 'offline'
        except (OSError, ValueError): return 'offline'
        self.app._update.clear(); self.app._update.update(new); return ''

    def check_update(self): return self.app.check_update_release() if WHERE.INSTALLED else self.app.check_update_git()

    def at_work(self):
        """What an update would cut short: a text, or ''."""
        if any(self.app.ai_open(t) for t in list(self.app.TERMS.values())): return 'працює ШІ'
        if any(self.app.local_running(x) for x in list(self.app.RUNS)): return 'модель перекладає'
        if any(x.get('on') for x in list(self.app.BUILDS.values())): return 'збирається мод'
        if self.app.LOCAL_JOB.get('on') or self.app.CLAUDE_JOB.get('on'): return 'щось встановлюється'
        if any(x.get('on') for x in list(self.app.REVIEW.values())): return 'ШІ читає переклад'
        return ''

    def update_install(self, _body):
        """«Оновити зараз»: download the installer, compare SHA-256 with GitHub's, run it and leave; it starts the new Studio itself."""
        if not WHERE.INSTALLED: raise ValueError('Ця копія оновлюється через git')
        if self.app.UPDATE_JOB.get('on'): return dict(self.app.UPDATE_JOB)
        u = dict(self.app._update)
        if not u.get('url'): raise ValueError('Нової версії немає')
        if why := self.app.at_work(): raise ValueError(f'Зараз не можна оновити: {why}. Завершіть це й спробуйте ще раз')
        self.app.UPDATE_JOB.clear(); self.app.UPDATE_JOB.update(on=True, share=0, error='', ready=False)
        def run():
            try:
                exe = self.app.download_update(u, os.path.join(WHERE.APPDATA, 'updates'), lambda x: self.app.UPDATE_JOB.update(share=x))
                if why := self.app.at_work(): raise ValueError(f'Завантажено, але зараз не можна оновити: {why}. Завершіть це й натисніть ще раз')
                scope = '/ALLUSERS' if os.path.isfile(os.path.join(WHERE.ROOT, 'install-mode.ini')) else '/CURRENTUSER'
                subprocess.Popen([exe, scope, '/DIR=' + WHERE.ROOT, '/SILENT', '/SUPPRESSMSGBOXES', '/NORESTART', '/UPDATE'], cwd=os.path.dirname(exe))
                self.app.UPDATE_JOB['ready'] = True; time.sleep(4); self.app.stop_now()  # the page closes its window meanwhile
            except (OSError, ValueError) as e: self.app.UPDATE_JOB.update(on=False, error=str(e) if type(e) is ValueError else f'Не вдалося завантажити оновлення ({e})')
            except Exception as e: self.app.log_error('update_install'); self.app.UPDATE_JOB.update(on=False, error=f'{type(e).__name__}: {e}')
        threading.Thread(target=run, daemon=True).start(); return dict(self.app.UPDATE_JOB)

    def download_update(self, u, folder, say, opener=urllib.request.urlopen):
        """-> path of the verified installer. Older downloads of ours are removed."""
        os.makedirs(folder, exist_ok=True); exe = os.path.join(folder, f'YiGeYe-Studio-Setup-{u["version"]}.exe'); part = exe + '.part'
        for f in glob.glob(os.path.join(glob.escape(folder), 'YiGeYe-Studio-Setup-*')):
            try: os.remove(f)
            except OSError: pass
        h, n = hashlib.sha256(), 0
        with opener(urllib.request.Request(u['url'], headers={'User-Agent': 'YiGeYe-Studio'}), timeout=60) as r, open(part, 'wb') as f:
            while b := r.read(1 << 18): f.write(b); h.update(b); n += len(b); say(min(1, n / u['size']) if u.get('size') else None)
        if h.hexdigest() != u['sha256']: os.remove(part); raise ValueError('Завантажений файл пошкоджено (контрольна сума не збігається). Спробуйте ще раз')
        os.replace(part, exe); return exe

    def update_now(self):
        with self.app._update_lock: self.app._update_state['error'] = self.app.check_update(); self.app._update_state['t'] = time.time()
        self.app._update_checked.set()

    def check_updates(self):
        """At start and every 6 h; after a failure (no network yet) again in 10 minutes."""
        while True:
            if self.app.prefs()['updates']: self.app.update_now()
            else: self.app._update_checked.set()  # the page's first call waits for it
            time.sleep(600 if self.app._update_state['error'] == 'offline' else 6 * 3600)
