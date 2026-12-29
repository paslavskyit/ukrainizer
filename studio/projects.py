"""Local project directory discovery, including pre-games/ installations."""
import glob, os, re, subprocess, time
import pipeline as PL
import project as PROJ
import providers as PV
import session as SESS
import share as SH
import tasks as TK


def project_path(HOME, GAMES, pid):
    """The folder of an existing project, or None."""
    return next((d for d in (os.path.join(HOME, GAMES, pid), os.path.join(HOME, pid)) if os.path.isdir(d)), None)


def new_project_path(HOME, GAMES, name):
    """-> (id, folder) for a new project: the first free <name>_UA, <name>2_UA, ... The folder is not created."""
    games = os.path.join(HOME, GAMES); os.makedirs(games, exist_ok=True); pid = name + '_UA'; n = 2
    while any(os.path.exists(os.path.join(b, pid)) for b in (games, HOME)): pid = f'{name}{n}_UA'; n += 1
    return pid, os.path.join(games, pid)


def project_dirs(HOME, GAMES):
    ids = {os.path.basename(d) for b in (os.path.join(HOME, GAMES), HOME) for d in glob.glob(os.path.join(b, '*_UA'))}
    return [d for d in (project_path(HOME, GAMES, k) for k in sorted(ids)) if d]


class ProjectsService:
    def __init__(self, app):
        self.app = app

    def first(self, d, *names):
        for n in names:
            p = os.path.join(d, n)
            if os.path.exists(p): return p
        return None

    def give_uid(self, d, pjf, raw):
        """An older project gets its translation id once (project.py new_uid). In a shared game only the coordinator writes it."""
        f = SH.folder(d)
        if f and os.path.isdir(f) and SH.team(f)['coordinator'] not in ('', PL.me()['id']): return raw
        raw = {**raw, 'uid': PROJ.new_uid()}
        try: PL.save(pjf, raw)
        except OSError: pass
        return raw

    def kin(self, p):
        """Other local projects: the same translation (a copy: the same uid) and other translations of the same game."""
        me, uid, gk, out = p['id'], p.get('uid'), PROJ.game_key(p), {'twins': [], 'same_game': []}
        for d in self.app.project_dirs():
            pid = os.path.basename(d)
            if pid == me: continue
            x = self.app.jload(os.path.join(d, 'project.json'), {}) or {}
            if not isinstance(x, dict): continue
            x.setdefault('name', pid[:-3]); item = {'id': pid, 'title': str(x.get('title') or pid)}
            if uid and x.get('uid') == uid: out['twins'].append(item)
            elif PROJ.game_key(x) == gk: out['same_game'].append(item)
        return out

    def local_by_uid(self, uid): return [os.path.basename(d) for d in self.app.project_dirs() if uid and (self.app.jload(os.path.join(d, 'project.json'), {}) or {}).get('uid') == uid]

    def load_project(self, pid):
        d = self.app.project_path(pid) if pid.endswith('_UA') and not re.search(r'[\\/:]', pid) else None  # an id is a bare folder name
        if not d: raise KeyError(pid)
        pjf = os.path.join(d, 'project.json'); raw = self.app.jload(pjf, {}) or {}
        if isinstance(raw, dict) and raw and not raw.get('uid'): raw = self.app.give_uid(d, pjf, raw)  # not a file that could not be read: it would be written over
        p = PL.with_local(raw, d)  # local.json: this computer's game folder and translator
        p.setdefault('name', pid[:-3]); p.setdefault('title', p['name']); p['id'] = pid; p['dir'] = d
        if not p.get('game_path'):  # infer from installed games by name
            key = re.sub(r'[^a-z0-9]', '', p['name'].lower())
            for gm in self.app.installed_games():
                if key and key in re.sub(r'[^a-z0-9]', '', (gm['title'] + gm['path']).lower()):
                    p.update({'game_path': gm['path'], 'store': gm['store'], 'appid': gm['appid'], 'title': raw.get('title') or gm['title']}); break
        return p

    def kid(self, x):
        """Row key of a units / translation / review item ('key' in pipeline units, 'id' elsewhere)."""
        v = x.get('key', x.get('id')) if isinstance(x, dict) else None
        return None if v is None else str(v)

    def tr_path(self, d): return self.app.first(d, 'translation_uk.json', 'work/translation_uk.json')

    def units_path(self, d): return self.app.first(d, 'work/units.json', 'units.json', 'units_en.json')

    def draft_files(self, d):
        """Translators' outputs (out/b*.json) — shown read-only while translation_uk.json is not merged yet."""
        o = self.app.first(d, 'out', 'work/out')
        return sorted(glob.glob(os.path.join(o, '*.json'))) if o else []

    def pdata_src(self, d):
        """Files the strings come from and their change times (the cache key of project_data and project_status)."""
        tp, up = self.app.tr_path(d), self.app.units_path(d)
        outs = [] if tp else self.app.draft_files(d)
        return tp, up, outs, self.app.mtime(tp, up, *outs)

    def project_data(self, d):
        """All strings of a project in game order: [{id, en, uk, unit}] + where/how the translation is stored."""
        tp, up, outs, key = self.app.pdata_src(d)
        def run():
            tr = self.app.jload_good(tp) if tp else None; un = self.app.jload_good(up) if up else None
            uk, en_tr, order, kind = {}, {}, [], None
            if isinstance(tr, dict):
                kind = 'dict'; uk = {str(k): v or '' for k, v in tr.items()}; order = list(uk)
            elif isinstance(tr, list):
                kind = 'list'
                for x in tr:
                    k = self.app.kid(x)
                    if k is None: continue
                    uk[k] = x.get('uk') or ''; order.append(k)
                    if x.get('en'): en_tr[k] = x['en']
            draft = False
            for f in outs:
                for x in self.app.jload(f, []) or []:
                    if self.app.kid(x) is not None and x.get('uk'): uk[self.app.kid(x)] = x['uk']; draft = True
            rows, seen = [], set()
            for x in un if isinstance(un, list) else []:
                k = self.app.kid(x)
                if k is None or k in seen: continue
                seen.add(k); rows.append({'id': k, 'en': x.get('en') or en_tr.get(k, ''), 'uk': uk.get(k, ''), 'unit': x})
            for k in order:
                if k not in seen: seen.add(k); rows.append({'id': k, 'en': en_tr.get(k, ''), 'uk': uk.get(k, ''), 'unit': None})
            refs = [l for l in self.app.REF_ORDER if any(r['unit'] and r['unit'].get(l) for r in rows)]
            return {'rows': rows, 'index': {r['id']: i for i, r in enumerate(rows)}, 'kind': kind, 'tr_path': tp,
                    'has_en': any(r['en'] for r in rows),
                    'draft': draft, 'refs': refs}
        return self.app.cached('pdata:' + d, key, run)

    def load_strings(self, d):
        return self.app.project_data(d)['rows']

    def stage_ids(self, d, folder):
        p = self.app.first(d, folder, 'work/' + folder)
        if not p: return None
        files = glob.glob(os.path.join(p, '*.json'))
        def run():
            ids = set()
            for f in files:
                for x in self.app.jload(f, []) or []:
                    if isinstance(x, dict) and 'id' in x: ids.add(str(x['id']))
            return ids
        return self.app.cached('stage:' + p, self.app.mtime(*files) if files else (0,), run) if files else None

    def group_of(self, k):
        if k.isdigit(): return 'Усі рядки'
        head = re.split(r'[|/.:]', k)[0]
        return (re.sub(r'[\d_\-]+[A-Za-z]?$', '', head) or head)[:28]

    def row_group(self, r):
        u = r.get('unit') or {}
        return str(u.get('cat') or self.app.group_of(r['id']))[:28] or 'Без розділу'

    def stats(self, p):
        d = p['dir']; rows = self.app.load_strings(d)
        src = [r for r in rows if self.app.has_letters(r['en'])] if any(r['en'] for r in rows) else rows
        tot_w = sum(self.app.words(r['en']) for r in src) if any(r['en'] for r in rows) else 0
        tr_w = sum(self.app.words(r['en']) for r in src if r['uk'].strip())
        stages = {}
        for key, folder in (('edit', 'review_out'), ('proof', 'proof_out'), ('gender', 'gender_out')):
            ids = self.app.stage_ids(d, folder)
            stages[key] = None if ids is None else len(ids)
        groups = {}
        for r in src:
            g = groups.setdefault(self.app.row_group(r), {'name': self.app.row_group(r), 'lines': 0, 'words': 0, 'tr_words': 0})
            w = self.app.words(r['en']); g['lines'] += 1; g['words'] += w; g['tr_words'] += w if r['uk'].strip() else 0
        gl = sorted(groups.values(), key=lambda g: -g['words'])
        if len(gl) > 40:
            rest = {'name': 'Інше', 'lines': 0, 'words': 0, 'tr_words': 0}
            for g in gl[39:]:
                for k in ('lines', 'words', 'tr_words'): rest[k] += g[k]
            gl = gl[:39] + [rest]
        return {'lines': len(src), 'words': tot_w, 'tr_lines': sum(1 for r in src if r['uk'].strip()), 'tr_words': tr_w,
                'uk_words': sum(self.app.words(r['uk']) for r in rows), 'stages': stages, 'groups': gl, 'has_source': bool(tot_w)}

    def health(self, d):
        """What is wrong with the project's files (new format only), in plain words."""
        key = (self.app.data_version(d), self.app.dir_mtime(d, 'tools'), self.app.mtime(os.path.join(d, 'rules.py'), os.path.join(d, 'project.json')))
        res = self.app.cached('health:' + d, key, lambda: PROJ.check(d))
        if any(x.startswith('Теки гри немає') for x in res): self.app._cache.pop('health:' + d, None)  # the game may be installed any minute
        return res

    def health_prompt(self, p, bad):
        return (f'Використай скіл ukrainizer для гри «{p["title"]}» (робоча тека {p["dir"]}): перевірка файлів проєкту знайшла проблеми: ' + '; '.join(bad[:8])
                + '. Виправ їх за форматом зі skill/scripts/project.py, не втративши жодного рядка перекладу, і перевір через project.py check.')

    def overview(self, p):
        """Numbers for the «Огляд» dashboard: quality counters, glossary size, user edits, project files."""
        d = p['dir']; pd = self.app.project_data(d)
        counts = self.app.rows_query(p['id'], n=0)['counts']
        hi, edits, ov = self.app.hint_index(d), self.app.edits_log(d), self.app.overrides_map(d)
        def f(name, path, note=''):
            return {'name': name, 'mtime': os.path.getmtime(path), 'note': note} if path and os.path.exists(path) else None
        gl, ch = self.app.first(d, 'glossary.md', 'work/glossary.md'), self.app.first(d, 'characters.md', 'work/characters.md')
        hist = os.path.join(d, 'release_history')
        vers = sorted((x[1:-5] for x in os.listdir(hist) if re.fullmatch(r'v[\w.]+\.json', x)), key=lambda v: self.app.rs().vkey(v)) if os.path.isdir(hist) else []
        files = [f('translation_uk.json', pd['tr_path'], 'переклад'),
                 f('overrides.json', self.app.overrides_path(d), f'ручних виправлень: {len(ov)}'),
                 f(self.app.EDITS_LOG, os.path.join(d, self.app.EDITS_LOG), 'ваші правки до 0.10'),
                 f(PL.EDITS, os.path.join(os.path.dirname(self.app.overrides_path(d)), PL.EDITS), f'правок у редакторі: {sum(len(v) for v in edits.values())}'),
                 f('glossary.md', gl, 'глосарій'), f('characters.md', ch, 'персонажі'),
                 f(self.app.IMPORT_DIR, os.path.join(d, self.app.IMPORT_DIR), 'готовий переклад: ' + ', '.join(s.get('name', '') for s in self.app.import_sources(d))),
                 f('release_history', hist, 'знімки релізів: ' + ', '.join('v' + v for v in vers) if vers else '')]
        return {'counts': counts, 'refs': pd['refs'], 'draft': pd['draft'], 'editable': bool(pd['tr_path']),
                'terms': sum(h['kind'] == 'term' for h in hi), 'chars': sum(h['kind'] == 'char' for h in hi),
                'glossary': bool(gl), 'characters': bool(ch),
                'edits': sum(len(v) for v in edits.values()), 'edited_lines': len(edits), 'unbuilt': self.app.unbuilt_edits(d),
                'built': self.app.built_at(d) or None, 'files': [x for x in files if x]}

    def project_status(self, p):
        """The project's line in the sidebar: «Реліз 1.0» / «Переклад 45%» / «Новий». Polled for every project every few
        seconds, so it is recounted only when the translation files change."""
        rel = self.app.release_info(p)
        if rel['packages']: return f"Реліз {rel['packages'][0]['version'] or ''}".strip()
        def run():
            st = self.app.stats(p); pct = st['tr_words'] / st['words'] if st['words'] else (1.0 if st['tr_lines'] else 0)
            return f'Переклад {pct:.0%}' if st['tr_lines'] else 'Новий'
        return self.app.cached('status:' + p['dir'], self.app.pdata_src(p['dir'])[3], run)

    def data_version(self, d):
        """Changes whenever a file behind «Огляд», «Прогрес» or «Реліз» changes: the page re-reads the project then."""
        files = [self.app.tr_path(d), self.app.units_path(d), self.app.overrides_path(d), os.path.join(d, self.app.EDITS_LOG), os.path.join(d, self.app.CHECK_OK), os.path.join(d, self.app.RECEIVED), os.path.join(d, SH.CODE_NEW), os.path.join(d, SH.BUILT), os.path.join(d, 'project.json'),
                 os.path.join(d, 'session.json'), self.app.first(d, 'imported_uk.json', 'work/imported_uk.json'), self.app.first(d, 'import_report.json', 'work/import_report.json'),
                 os.path.join(d, self.app.IMPORT_DIR, 'import.json'), self.app.first(d, 'glossary.md', 'work/glossary.md'),
                 self.app.first(d, 'characters.md', 'work/characters.md')]
        dirs = [pre + x for x in ('out', 'review_out', 'proof_out', 'gender_out', PL.EDITS) + self.app.TASK_DIRS for pre in ('', 'work/')] + [SH.PROPOSALS]
        return format(hash(self.app.mtime(*files) + tuple(self.app.dir_mtime(d, x) for x in dirs + ['release', 'release_history', 'build', 'mod_final'])) & 0xffffffff, 'x')

    def summary(self, pid):
        p = self.app.load_project(pid)
        return {'id': pid, 'name': p['name'], 'title': p['title'], 'status': self.app.project_status(p), 'img': self.app.images(p)['portrait'],
                'engine': p.get('engine') or '', 'uid': p.get('uid') or '', 'game': PROJ.game_key(p)}

    def details(self, pid):
        p = self.app.load_project(pid); ver = self.app.data_version(p['dir'])  # before reading: a file written meanwhile makes the next poll re-read
        st = self.app.stats(p); scan = self.app.scan_game(p['game_path']) if p.get('game_path') and os.path.isdir(p['game_path']) else None
        if scan and not p.get('engine'): p['engine'] = scan['engine']
        rel = self.app.release_info(p); build = self.app.current_build(p); act, pr, _ = self.app.activity(pid)
        for pk in rel['packages']:
            pk['outdated'] = bool(pk['build'] and build and pk['build'] != build)
        src_words = st['words']
        we = p.get('words_en')  # written by the skill after reconnaissance: int, or a dict per text file
        if not src_words and we:
            src_words = we if isinstance(we, int) else we.get('total') or sum(
                v for k, v in we.items() if isinstance(v, int) and 'unique' not in k.lower() and k.lower() != 'legal')
            st['quick'] = {'words': src_words, 'lines': 0, 'file': 'project.json (аналіз)'}
        if not src_words and p.get('game_path'):
            q = self.app.quick_source_words(p['game_path'])
            if q: src_words = q[0]; st['quick'] = {'words': q[0], 'lines': q[1], 'file': q[2]}
        try: hf = self.app.hotfix_info(p, rel)
        except Exception as e: hf = {'error': f'{type(e).__name__}: {e}'}
        if hf and hf.get('next'):
            try: hf = {**hf, **self.app.hotfix_extra(p, hf)}
            except Exception: self.app.log_error('hotfix')
        try: vers = self.app.version_history(p)
        except Exception: vers = []
        try: ovw = self.app.overview(p)
        except Exception as e: ovw = {'error': f'{type(e).__name__}: {e}'}
        try: bad = self.app.health(p['dir'])
        except Exception: self.app.log_error('health'); bad = []
        try: imp = self.app.import_info(p)
        except Exception as e: imp = {'error': f'{type(e).__name__}: {e}', 'sources': [], 'lines': 0, 'changed': 0, 'report': None, 'prompt': ''}
        return {'project': {k: v for k, v in p.items()}, 'stats': st, 'scan': scan, 'pipeline': self.app.pipeline(p, st, pr, act), 'images': self.app.images(p),
                'release': rel, 'build': build, 'mod': self.app.mod_info(p), 'source_words': src_words, 'activity': act, 'hotfix': hf, 'versions': vers, 'overview': ovw,
                'tags_left': self.app.tags_left(p['dir']), 'import': imp, 'health': {'bad': bad, 'prompt': self.app.health_prompt(p, bad)} if bad else None, 'received': self.app.received_prompt(p) if os.path.exists(os.path.join(p['dir'], self.app.RECEIVED)) else None,
                'claude': self.app.start_prompt(p), 'next': self.app.next_session(p), 'starts': {k: {'name': v[0], 'prompt': self.app.session_prompt(p, k)} for k, v in SESS.STAGES.items()}, 'stage': SESS.current(p['dir']), 'local': self.app.local_info(p), 'tasks': self.app.tasks_board(p['dir']), 'me': PL.me()['name'], 'share': self.app.share_info(p),
                'proposals': self.app.proposals(p['dir']), 'clashes': len(self.app.clashes(p['dir'])), 'kin': self.app.kin(p), 'game_key': PROJ.game_key(p), 'role': self.app.my_role(p['dir']),
                'suggestions': sum(map(len, self.app.suggestions(p['dir']).values())), 'credits': TK.credits_md(self.app.local_work(p['dir'])) if self.app.local_work(p['dir']) else '', 'ver': ver}

    def start_prompt(self, p):
        return (f'Використай скіл ukrainizer для гри «{p["title"]}» ({p.get("game_path", "шлях не вказано")}). '
                f'Робоча тека проєкту: {p["dir"]}.')

    def session_prompt(self, p, stage):
        name, file, _ = SESS.STAGES[stage]; return self.app.start_prompt(p) + f' Почни сесію «{name}» (етап {stage}): інструкція {file} скіла.'

    def next_session(self, p):
        """The next stage waits for its own Claude session (the skill's session.py wrote session.json): its name and request, or None."""
        n = SESS.following(p['dir'])
        return n and {'stage': n['stage'], 'name': n['name'], 'done': n['done'], 'open': n['open'], 'prompt': self.app.session_prompt(p, n['stage'])}

    def create(self, body):
        gp = body.get('game_path', '').strip().strip('"')
        if not gp or not os.path.isdir(gp): raise ValueError('Тека гри не існує')
        name = re.sub(r'[^A-Za-z0-9]', '', body.get('name') or os.path.basename(gp)) or 'Game'
        name = name[0].upper() + name[1:]
        title = self.app.clean_title(body.get('title') or name); pic = self.app.picture(str(body['cover'])) if body.get('cover') else None
        mode, prov = body.get('translator') or 'claude', body.get('provider') or 'ollama'  # who translates: chosen in «Новий проєкт», changed in «Налаштування»
        if mode not in self.app.MODES or prov not in PV.CATALOG: raise ValueError('Невідомий вибір перекладача')
        pid, d = self.app.new_project_path(name); os.makedirs(d)
        eng, _ = self.app.detect_engine(gp)
        PL.save(os.path.join(d, PL.LOCAL), {'game_path': gp, 'translator': mode, **({'llm_provider': prov} if mode != 'claude' else {})})  # this computer's part
        PL.save(os.path.join(d, 'project.json'), {'format': PROJ.FORMAT, 'mod_dir': '', 'build': '', 'name': name, 'title': title,
              'store': body.get('store', ''), 'appid': body.get('appid', ''), 'engine': eng, 'created': time.strftime('%Y-%m-%d')})
        if pic: self.app.cover_set(d, pic)
        return pid

    def to_bin(self, folder):
        """A folder -> the Windows Recycle Bin."""
        ps = ("Add-Type -AssemblyName Microsoft.VisualBasic;"
              "[Microsoft.VisualBasic.FileIO.FileSystem]::DeleteDirectory($env:UK_TRASH,'OnlyErrorDialogs','SendToRecycleBin')")
        subprocess.run(['powershell', '-NoProfile', '-Command', ps], capture_output=True, timeout=300, creationflags=0x08000000,
                       env={**os.environ, 'UK_TRASH': folder})
        if os.path.exists(folder): raise ValueError('Не вдалося перемістити теку в кошик — можливо, файл з неї відкрито в іншій програмі')

    def trash_project(self, body):
        """Move a project's work folder to the Windows Recycle Bin. The game itself is never touched."""
        p = self.app.load_project(body.get('id', ''))
        ca = self.app.claude_activity(p)
        if self.app.local_running(p['id']): raise ValueError('Локальна модель зараз перекладає цей проєкт — спершу зупиніть її')
        if ca and ca['age'] < self.app.LIVE_SEC: raise ValueError('ШІ зараз працює з цим проєктом — спершу завершіть сесію')
        if (self.app.BUILDS.get(p['id']) or {}).get('on'): raise ValueError('Зараз збирається мод цієї гри — дочекайтеся або зупиніть збірку')
        self.app.chat_free(p['id'])  # an idle session holds the folder, and Windows would not move it
        self.app.to_bin(p['dir'])
        self.app._cache.clear()
        return {'ok': True}
