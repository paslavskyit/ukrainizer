"""CollaborationService operations for Studio."""
import ask as ASK, memory as MEM
import glob, json, os, re, shutil, subprocess, sys, time
import pipeline as PL
import share as SH


class CollaborationService:
    def __init__(self, app):
        self.app = app

    def share_run(self, pid):
        """One sync; then, when parts or edits came in, translation_uk.json is rebuilt here (not while an agent works on it)."""
        p = self.app.load_project(pid); d = p['dir']; s = self.app.SHARE.setdefault(pid, {})
        if not SH.folder(d): return s
        with self.app.SHARE_LOCK:
            try: r = SH.sync(d); s.update(t=time.time(), rep=r, error='')
            except (ValueError, OSError) as e: s.update(t=time.time(), error=str(e)); return s
            wait = os.path.join(d, SH.MERGE_WAIT); s['merge'] = os.path.exists(wait); w = self.app.local_work(d)  # on disk: Studio may be closed before the merge
            if s.get('merge') and self.app.rules_wait(d): s['merge_error'] = self.app.RULES_WAIT
            elif s.get('merge') and w and self.app.tr_path(d) and not self.app.local_running(pid) and not self.app.claude_busy(p):
                with self.app.SAVE_LOCK:
                    m = subprocess.run([self.app.VENV_PY if os.path.exists(self.app.VENV_PY) else sys.executable, '-I', os.path.join(self.app.SKILL, 'scripts', 'pipeline.py'), 'merge', w], capture_output=True,
                                       encoding='utf-8', errors='replace', timeout=600, creationflags=0x08000000)
                s['merge_error'] = (m.stderr or m.stdout).strip()[-300:] if m.returncode else ''
                if not m.returncode: self.app.MERGED[d] = self.app.mtime(self.app.tr_path(d)); s['merge'] = False; os.remove(wait)
        return s

    def share_loop(self):
        while True:
            time.sleep(60)
            for d in self.app.project_dirs():
                if SH.folder(d):
                    try: self.app.share_run(os.path.basename(d))
                    except Exception: self.app.log_error('share')  # one project's trouble must not stop the others

    def share_info(self, p):
        d = p['dir']; f = SH.folder(d)
        if not f: return None
        s = self.app.SHARE.get(p['id']) or {}; r = s.get('rep') or {}; t = SH.team(f) if os.path.isdir(f) else {'coordinator': '', 'names': {}}; me = PL.me()
        return {'path': f, 'me': me['name'], 'coordinator': t['names'].get(t['coordinator'], t['coordinator']), 'coord': t['coordinator'] == me['id'],
                'members': sorted(t['names'].values()), 'others': [{'id': k, 'name': v, 'role': t['roles'].get(k, 'translator')} for k, v in sorted(t['names'].items(), key=lambda x: x[1]) if k != me['id']],
                'role': PL.role(d), 'role_name': PL.ROLES[PL.role(d)], 't': s.get('t'), 'error': s.get('error', ''), 'merge_wait': bool(s.get('merge')),
                'merge_error': s.get('merge_error', ''), **{k: r.get(k, []) for k in ('pulled', 'pushed', 'removed', 'kept', 'conflicts', 'errors', 'code')}}

    def share_pick(self, body):
        path = self.app.pick_folder(body.get('title') or 'Оберіть спільну теку (Google Drive, OneDrive, Dropbox…)')
        if path: self.app._picked.add(os.path.normcase(os.path.abspath(path)))
        return {'path': path, 'project': os.path.isfile(os.path.join(path, SH.MEMBERS)) if path else False}

    def picked(self, path):
        if not path or os.path.normcase(os.path.abspath(path)) not in self.app._picked: raise ValueError('Оберіть теку через кнопку Studio')
        return path

    def share_create(self, body):
        p = self.app.load_project(body.get('id', '')); root = self.app.picked(str(body.get('path') or ''))
        if os.path.isfile(os.path.join(root, SH.MEMBERS)): raise ValueError('Це вже тека спільного проєкту — оберіть теку, у якій вона буде створена (наприклад, «Мій диск»)')
        SH.create(p['dir'], root, p.get('uid') or ''); self.app.SHARE.pop(p['id'], None); self.app.share_run(p['id']); return self.app.share_info(self.app.load_project(p['id']))

    def subdirs(self, d):
        try: return [e.path for e in os.scandir(d) if e.is_dir() and e.name[0] not in '.$']
        except OSError: return []

    def cloud_roots(self):
        """Folders of the cloud programs of this computer, and the ones where this user's shared projects already lie.
        Google Drive has its own disk; what others opened to you lies in its hidden .shortcut-targets-by-id/<id>/."""
        out = [os.environ.get(k) for k in ('OneDrive', 'OneDriveConsumer', 'OneDriveCommercial')]
        for k in ('LOCALAPPDATA', 'APPDATA'):
            x = self.app.jload(os.path.join(os.environ.get(k) or '', 'Dropbox', 'info.json'), {})
            out += [v.get('path') for v in x.values() if isinstance(v, dict)] if isinstance(x, dict) else []
        for disk in os.listdrives():
            if os.path.isdir(links := os.path.join(disk, '.shortcut-targets-by-id')): out += self.app.subdirs(disk) + self.app.subdirs(links)
        out += [os.path.dirname(f) for d in self.app.project_dirs() if (f := SH.folder(d))]
        return list({os.path.normcase(x): x for x in out if isinstance(x, str) and x}.values())

    def share_found(self):
        """Shared projects in the cloud folders of this computer that are not joined yet: the invited person does not look for the
        folder. A big or slow cloud is searched for a few seconds; «Обрати теку…» stays for the rest."""
        have = {os.path.normcase(SH.folder(d)) for d in self.app.project_dirs() if SH.folder(d)}; end = time.time() + 6; found = {}
        def look(d, deep):
            for x in self.app.subdirs(d):
                if time.time() > end: return
                if re.fullmatch(self.app.SHARED_NAME, os.path.basename(x)):
                    if os.path.isfile(os.path.join(x, SH.MEMBERS)) and os.path.normcase(x) not in have: found[os.path.normcase(x)] = x
                elif deep: look(x, deep - 1)
        for r in self.app.cloud_roots(): look(r, 1)
        out = []
        for x in found.values():
            self.app._picked.add(os.path.normcase(os.path.abspath(x))); t = SH.team(x)  # found by Studio itself: may be joined
            out.append({'path': x, 'title': str(PL.soft(os.path.join(x, 'project.json')).get('title') or os.path.basename(x)), 'coordinator': t['names'].get(t['coordinator'], ''), 'members': len(t['names'])})
        return sorted(out, key=lambda x: x['title'].lower())

    def share_join(self, body):
        """A new local project from someone's shared folder; it is checked by Claude first, like a received archive."""
        path = self.app.picked(str(body.get('path') or '')); name = os.path.basename(os.path.normpath(path))
        if not os.path.isfile(os.path.join(path, SH.MEMBERS)): raise ValueError('У цій теці немає спільного проєкту (members.json). Оберіть теку гри, яку вам відкрили, — наприклад «Norse_UA»')
        if not (m := re.fullmatch(self.app.SHARED_NAME, name)): raise ValueError('Тека спільного проєкту має зватися як проєкт: «Назва_UA»')
        if other := next((x for x in self.app.project_dirs() if os.path.normcase(SH.folder(x)) == os.path.normcase(path)), None):
            raise ValueError(f'Ви вже приєдналися до цього проєкту: «{os.path.basename(other)}»')
        me = self.app.me_info(); same = SH.team(path)['names'].get(me['id'], '')
        if same and not me['set']: raise ValueError(f'Учасник «{same}» тут уже є. Впишіть своє ім\'я в налаштуваннях Studio й приєднайтеся ще раз. Якщо це ви з іншого комп\'ютера, впишіть те саме')
        uid = SH.uid_of(path)
        if mine := next((x for x in self.app.local_by_uid(uid) if not SH.folder(self.app.project_path(x))), None):  # this very translation is already here
            d = self.app.project_path(mine); self.app.export_project({'id': mine, 'show': False})  # an archive of it first: the first sync takes the coordinator's files
            f = os.path.join(d, PL.LOCAL); PL.save(f, {**PL.soft(f), 'share': path}); r = self.app.share_run(mine)
            if r.get('error'): f_ = PL.soft(f); f_.pop('share', None); PL.save(f, f_); raise ValueError(r['error'])
            return {'id': mine, 'game': bool(self.app.load_project(mine).get('game_path')), 'attached': True, 'same': same}
        pid, d = self.app.new_project_path(m.group(1)); os.makedirs(d)
        PL.save(os.path.join(d, self.app.RECEIVED), {'date': time.strftime('%Y-%m-%d %H:%M'), 'from': path, 'shared': True})  # before the first file comes
        PL.save(os.path.join(d, PL.LOCAL), {'share': path}); r = self.app.share_run(pid)
        if r.get('error'): shutil.rmtree(d, ignore_errors=True); raise ValueError(r['error'])
        pj = self.app.jload(os.path.join(d, 'project.json'), {}) or {}; appid = str(pj.get('appid') or '')
        if g := next((g for g in self.app.installed_games() if appid and g['appid'] == appid), None):
            f = os.path.join(d, PL.LOCAL); PL.save(f, {**PL.soft(f), 'game_path': g['path']})
        return {'id': pid, 'game': bool(self.app.load_project(pid).get('game_path')), 'same': same}

    def share_leave(self, body):
        p = self.app.load_project(body.get('id', '')); f = os.path.join(p['dir'], PL.LOCAL); x = PL.soft(f); x.pop('share', None); PL.save(f, x)
        for x in (SH.STATE, SH.MERGE_WAIT):
            if os.path.exists(st := os.path.join(p['dir'], x)): os.remove(st)
        self.app.SHARE.pop(p['id'], None); return {'ok': True}

    def proposals(self, d):
        """[{pid, en, uk, why, by, t, alt, ai, state: open|accepted|rejected}], newest first. ai: the agent asks (ask.py), uk is what it recommends."""
        root = os.path.join(d, SH.PROPOSALS); dec = PL.soft(os.path.join(root, 'decisions.json')); out = []
        for f in sorted(glob.glob(os.path.join(root, '*.jsonl'))):
            for line in open(f, encoding='utf-8', errors='replace'):
                try: x = json.loads(line)
                except ValueError: continue
                if isinstance(x, dict) and x.get('pid') and x.get('en'): out.append({**{k: str(x.get(k) or '') for k in ('pid', 'en', 'uk', 'why', 'by', 't')}, 'alt': [str(a) for a in x.get('alt') or []] if isinstance(x.get('alt'), list) else [], 'ai': os.path.basename(f) == 'ai.jsonl', 'state': ASK.answer(dec.get(x['pid']))[0]})
        return sorted(out, key=lambda x: x['t'], reverse=True)

    def is_coord(self, p):
        sh = self.app.share_info(p); return not sh or sh['coord']

    def propose(self, body):
        p = self.app.load_project(body.get('id', '')); en, uk = str(body.get('en') or '').strip(), str(body.get('uk') or '').strip()
        if not en or not uk: raise ValueError('Вкажіть англійський термін і як його перекладати')
        if len(en) > 200 or len(uk) > 200: raise ValueError('Задовго для терміна')
        m = PL.me(); x = {'pid': f'{m["id"]}-{int(time.time() * 1000)}', 'en': en, 'uk': uk, 'why': str(body.get('why') or '').strip()[:500], 'by': m['name'], 't': time.strftime('%Y-%m-%d %H:%M')}
        os.makedirs(os.path.join(p['dir'], SH.PROPOSALS), exist_ok=True)
        with open(os.path.join(p['dir'], SH.PROPOSALS, m['id'] + '.jsonl'), 'a', encoding='utf-8') as f: f.write(json.dumps(x, ensure_ascii=False) + '\n')
        return {'proposals': self.app.proposals(p['dir'])}

    def gloss_term(self, d, en, uk, was=''):
        """The term already has a row in a table of glossary.md: put uk there instead of `was`, keeping the notes around it.
        -> was it found (its text may stay the same)."""
        f = self.app.gloss_path(d, 'glossary')
        if not f: return False
        text = open(f, encoding='utf-8-sig').read(); ls = text.split('\n'); plain = lambda s: re.sub(r'[`*]', '', s).strip().lower()
        for r in (r for s in self.app.gloss_parse(text) for t in s['tables'] for r in t['rows']):
            if len(r['cells']) > 1 and plain(r['cells'][0]) == plain(en):
                old = r['cells'][1]; word = re.compile(rf'(?<!\w){re.escape(was or uk)}(?!\w)', re.I)
                new = uk if not word.search(old) else old if uk == was else word.sub(lambda m: uk, old)
                if new != old:
                    r['cells'][1] = new.replace('|', '/'); ls[r['line']] = '| ' + ' | '.join(r['cells']) + ' |'; tmp = f + '.tmp'
                    with open(tmp, 'w', encoding='utf-8', newline='\n') as h: h.write('\n'.join(ls))
                    os.replace(tmp, f); self.app.MERGED[f] = os.path.getmtime(f)
                return True
        return False

    def decide_all(self, body):
        """«Прийняти всі рекомендовані»: every term the agent still asks about."""
        p = self.app.load_project(body.get('id', ''))
        for x in self.app.proposals(p['dir']):
            if x['ai'] and x['state'] == 'open': self.app.decide({'id': p['id'], 'pid': x['pid'], 'accept': True})
        return {'proposals': self.app.proposals(p['dir'])}

    def memory_find(self):
        ds = self.app.project_dirs(); src = tuple(m for d in ds for m in self.app.pdata_src(d)[3:4])
        rows = self.app.cached('memory', (src, self.app.mtime(MEM.FILE)), lambda: MEM.candidates({d: self.app.project_data(d)['rows'] for d in ds}))
        return {'known': len(MEM.load()['auto']), 'games': len(ds), 'total': len(rows), 'rows': [{'en': en, 'uk': uk, 'n': n} for en, uk, n in rows[:200]]}

    def memory_add(self, body):
        todo = [(str(x.get('en') or '').strip(), str(x.get('uk') or '').strip()) for x in body.get('items') or []][:500]
        if not todo or not all(a and b and len(a) < 200 and len(b) < 200 for a, b in todo): raise ValueError('Позначте написи, які треба запам\'ятати, і перевірте, чи в кожного є переклад')
        for en, uk in todo: MEM.add(en, uk)
        return self.app.memory_find()

    def decide(self, body):
        """Accept (a row in glossary.md, in its own table at the end) or leave a proposal. Only the coordinator of a shared game."""
        p = self.app.load_project(body.get('id', '')); d = p['dir']
        if not self.app.is_coord(p): raise ValueError('Пропозиції приймає координатор')
        x = next((x for x in self.app.proposals(d) if x['pid'] == body.get('pid')), None)
        if not x: raise ValueError('Такої пропозиції немає')
        f = os.path.join(d, SH.PROPOSALS, 'decisions.json'); dec = PL.soft(f)
        uk = str(body.get('uk') or x['uk']).strip()[:200]  # another variant or the coordinator's own
        if body.get('accept') and not self.app.gloss_term(d, x['en'], uk, x['uk']):
            gp = self.app.first(d, 'glossary.md', 'work/glossary.md') or os.path.join(d, 'glossary.md')
            text = open(gp, encoding='utf-8-sig').read() if os.path.exists(gp) else '# Глосарій\n'
            cell = lambda v: v.replace('|', '/').replace('\n', ' ')
            if self.app.GLOSSARY_ADDED not in text: text = text.rstrip('\n') + f'\n\n{self.app.GLOSSARY_ADDED}\n| EN | UK | Примітка |\n|---|---|---|\n'
            ls = text.split('\n'); i = ls.index(self.app.GLOSSARY_ADDED) + 1
            while i < len(ls) and (ls[i].lstrip().startswith('|') or not ls[i].strip() and i + 1 < len(ls) and ls[i + 1].lstrip().startswith('|')): i += 1  # the end of its table
            ls.insert(i, f'| {cell(x["en"])} | {cell(uk)} | {cell(x["why"] + (" — " if x["why"] and not x["ai"] else ""))}{"" if x["ai"] else "запропонував(-ла) " + cell(x["by"])} |'); text = '\n'.join(ls)
            tmp = gp + '.tmp'; open(tmp, 'w', encoding='utf-8').write(text); os.replace(tmp, gp); self.app.MERGED[gp] = os.path.getmtime(gp)  # Studio's own write: not the AI at work
        dec[x['pid']] = 'rejected' if not body.get('accept') else 'accepted' if uk == x['uk'] else {'state': 'accepted', 'uk': uk}; PL.save(f, dec)
        return {'proposals': self.app.proposals(d)}

    def share_hand(self, body):
        p = self.app.load_project(body.get('id', '')); SH.hand_over(p['dir'], str(body.get('to') or '')); self.app.share_run(p['id']); return self.app.share_info(self.app.load_project(p['id']))
