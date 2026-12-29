"""ProgressService operations for Studio."""
import glob, json, os, re, time
import pipeline as PL
import session as SESS
import tasks as TK


class ProgressService:
    def __init__(self, app):
        self.app = app

    def parts(self, d):
        """Per pipeline stage: input part files (batches/, review/ ...) vs finished outputs with the same name."""
        res = {}
        for key, inp, out in self.app.PARTS:
            ip = self.app.first(d, inp, 'work/' + inp); op = self.app.first(d, out, 'work/' + out)
            own = lambda fs: [x for x in fs if not os.path.basename(x).startswith('bl')]  # bl*.json: the local model's, counted in lines (local_info)
            ins = own(glob.glob(os.path.join(ip, '*.json'))) if ip else []
            outs = own(glob.glob(os.path.join(op, '*.json'))) if op else []
            names = {os.path.basename(x) for x in ins}
            done = sum(1 for o in outs if os.path.basename(o) in names) if names else len(outs)
            res[key] = {'done': done, 'total': len(ins), 'last': max((os.path.getmtime(x) for x in ins + outs), default=0)}
        return res

    def dir_mtime(self, d, *names):
        """Newest modification time among the given sub-folders/files (one level deep)."""
        best = 0
        for n in names:
            p = os.path.join(d, n)
            if not os.path.exists(p): continue
            best = max(best, os.path.getmtime(p))
            if os.path.isdir(p):
                for e in os.scandir(p):
                    try: best = max(best, e.stat().st_mtime)
                    except OSError: pass
        return best

    def tasks_board(self, d):
        w = self.app.local_work(d)
        if not w: return None
        return self.app.cached('tasks:' + w, (self.app.dir_mtime(w, *self.app.TASK_DIRS), int(time.time() // 600), PL.me()['id']), lambda: TK.board(w))

    def tasks_prompt(self, p, stage, ids):
        """A new agent session that does exactly these parts (already taken under the user's name) and nothing else."""
        return (self.app.start_prompt(p) + f' Етап «{dict((s[0], s[1]) for s in TK.STAGES)[stage]}», інструкція {self.app.TASK_FILE[stage]} скіла. {self.app.TASK_DO[stage].capitalize()} лише частини: {", ".join(ids)} — '
                f'вони вже взяті на мене (tasks.py mine). Решту частин не чіпай: їх роблять інші люди або вони ще вільні; нових частин не роби (split/batches) і переклад не збирай заново, '
                f'якщо їх не взято на мене. Коли мої частини готові — виконай pipeline.py merge і скажи, що зроблено.')

    def tasks_set(self, body):
        """Take or give back parts; take the next free ones of a stage; ai — and hand them to a new agent session."""
        p = self.app.load_project(body.get('id', '')); w = self.app.local_work(p['dir'])
        if not w: raise ValueError('У проєкті ще немає частин')
        ids = [str(x) for x in body.get('parts') or []]
        if body.get('next'):
            try: got, bad = TK.take_next(w, str(body['next']), int(body['n']) if body.get('n') else None)
            except ValueError as e: raise ValueError(str(e))
        elif body.get('drop'): got, bad = TK.drop(w, ids, bool(body.get('force')))
        else: got, bad = TK.take(w, ids, bool(body.get('force')))
        if bad and not got: raise ValueError('; '.join(f'{k}: {v}' for k, v in bad.items()))
        stage = next((x['stage'] for x in TK.part_map(w).values() if x['id'] in got), '')
        return {'got': got, 'bad': bad, 'tasks': self.app.tasks_board(p['dir']),
                'prompt': self.app.tasks_prompt(p, stage, got) if body.get('ai') and got and not body.get('drop') else None}

    def pipeline(self, p, st, pr=None, act=None):
        d = p['dir']; rel = self.app.release_info(p); pr = pr or self.app.parts(d)
        def has(*names): return any(self.app.first(d, n) for n in names)
        tr_pct = st['tr_words'] / st['words'] if st['words'] else (1.0 if st['tr_lines'] else 0)
        order = [k for k, _ in self.app.STAGES]; later_started = {}
        started = {'recon': st['lines'] > 0 or bool(p.get('words_en')), 'test_mod': has('mod_test', 'build', 'test_legacy'),
                   'glossary': has('glossary.md', 'work/glossary.md'), 'release': bool(rel['packages']),
                   'translate': pr['translate']['total'] > 0 or st['tr_lines'] > 0}
        for k in ('edit', 'proof', 'gender'): started[k] = pr[k]['total'] > 0
        for i, k in enumerate(order): later_started[k] = any(started.get(x) for x in order[i + 1:])
        if started['test_mod'] or started['glossary']: started['recon'] = True
        # translation begins only after these stages (the skill's order), but their files are not always where we look
        if any(v['total'] for v in pr.values()) or started['release']:
            started.update(recon=True, test_mod=True, glossary=True)
        live_stage = act['stage'] if act and act.get('live') else None
        out = []
        for k, name in self.app.STAGES:
            item = {'key': k, 'name': name, 'state': 'todo'}
            if k in pr and pr[k]['total']:
                item['done'], item['total'] = pr[k]['done'], pr[k]['total']
                finished = pr[k]['done'] >= pr[k]['total']
            elif k == 'translate':
                finished = tr_pct >= 0.999; item['pct'] = tr_pct
            else:
                finished = started.get(k, False)
            if finished or (started.get(k) and later_started[k]): item['state'] = 'done'
            elif started.get(k): item['state'] = 'partial'
            if live_stage == k:
                item['state'] = 'active'
                if act.get('total'): item['done'], item['total'] = act.get('done') or 0, act['total']  # same numbers as the live banner
            out.append(item)
        if live_stage and live_stage not in order:  # e.g. build / audit / fonts: mark the next unfinished step as active
            nxt = next((x for x in out if x['state'] != 'done'), None)
            if nxt: nxt['state'] = 'active'
        return out

    def first_prompt(self, f):
        """First real user prompt of a Claude Code transcript (system reminders / memory stripped)."""
        if f in self.app._prompt_cache: return self.app._prompt_cache[f]
        t = ''
        try:
            for i, line in enumerate(open(f, encoding='utf-8', errors='replace')):
                if i > 300: break
                try: d = json.loads(line)
                except ValueError: continue
                if d.get('type') != 'user' or d.get('isMeta'): continue
                c = (d.get('message') or {}).get('content')
                t = c if isinstance(c, str) else ' '.join(b.get('text', '') for b in c or [] if isinstance(b, dict) and b.get('type') == 'text')
                t = re.sub(r'<(system-reminder|local-command-[a-z]+|command-[a-z]+)[^>]*>.*?</\1>', ' ', t, flags=re.S).strip()
                if t: break
        except OSError:
            pass
        if t: self.app._prompt_cache[f] = t
        return t

    def game_names(self, p):
        """How a prompt may call the game itself: its folder and the name of that folder."""
        gp = (p.get('game_path') or '').lower().rstrip('\\/')
        return [k for k in (gp, os.path.basename(gp)) if len(k) > 3]

    def project_sessions(self, p):
        """Sessions about this project: the first prompt names the project, or its game and no other one (a pasted list of games is about none of them)."""
        mine, game = [p['dir'].lower(), p['id'].lower()], self.app.game_names(p)
        others = [k for d in self.app.project_dirs() if d != p['dir'] for k in [os.path.basename(d).lower()] +
                  self.app.cached('names:' + d, self.app.mtime(os.path.join(d, 'project.json'), os.path.join(d, 'local.json')), lambda: self.app.game_names(self.app.load_project(os.path.basename(d))))
                  if not any(k in g for g in game)]
        out = []
        for f in glob.glob(os.path.expanduser('~/.claude/projects/*/*.jsonl')):
            fp = self.app.first_prompt(f).lower()
            if any(k in fp for k in mine) or any(k in fp for k in game) and not any(k in fp for k in others): out.append(f)
        return out

    def claude_activity(self, p):
        if self.app.active_agent() == 'codex': return None
        ss = self.app.project_sessions(p)
        if not ss: return None
        f = max(ss, key=os.path.getmtime); now = time.time()
        subs = glob.glob(os.path.join(os.path.splitext(f)[0], 'subagents', '*.jsonl'))
        return {'session': os.path.basename(f)[:8], 'age': now - os.path.getmtime(f),
                'agents_active': sum(1 for s in subs if now - os.path.getmtime(s) < 90), 'agents_total': len(subs)}

    def activity(self, pid):
        p = self.app.load_project(pid); d = p['dir']; now = time.time(); pr = self.app.parts(d)
        stj = self.app.jload(os.path.join(d, 'status.json'), None); st_age = None
        if isinstance(stj, dict):
            try: st_age = now - os.path.getmtime(os.path.join(d, 'status.json'))
            except OSError: pass
        ca = self.app.claude_activity(p)
        dirs = ['build', 'mod_test', 'fonts', 'extract', 'work', 'release'] + ([] if self.app.tr_path(d) and self.app.mtime(self.app.tr_path(d)) == self.app.MERGED.get(d) else ['translation_uk.json']) \
            + ([] if self.app.mtime(os.path.join(d, 'glossary.md')) == (self.app.MERGED.get(os.path.join(d, 'glossary.md')),) else ['glossary.md'])
        file_last = max([v['last'] for v in pr.values()] + [0 if self.app.own_run(d, t) else t for t in (self.app.dir_mtime(d, x) for x in dirs)])
        ages = [a for a in (ca and ca['age'], st_age, now - file_last if file_last else None) if a is not None]
        age = min(ages) if ages else None
        live = bool(age is not None and age < self.app.LIVE_SEC)
        hs = self.app.hook_state(p)
        if hs and hs['state'] == 'working': live = True
        elif hs and (age is None or hs['age'] <= age + 5): live = False  # Claude said it stopped after the last file change
        a = {'live': live, 'age': age, 'agents_active': ca['agents_active'] if ca else 0, 'agents_total': ca['agents_total'] if ca else 0,
             'session': ca['session'] if ca else None, 'stage': None, 'label': '', 'done': None, 'total': None, 'note': '',
             'claude': hs, 'term': self.app.term_running(p['id']), 'full': (lm := self.app.limits()).get('full') and lm['resets'] or 0, **self.app.chat_part(p['id']), 'local': self.app.local_running(p['id'])}
        if isinstance(stj, dict) and st_age is not None and st_age < 1800 and stj.get('stage') not in (None, 'idle', 'done'):
            a.update(stage=stj['stage'], label=self.app.STAGE_LABEL.get(stj['stage']) or stj.get('label') or stj['stage'],  # Studio's own names win over Claude's label
                     **{k: stj[k] if isinstance(stj.get(k), (int, float)) else None for k in ('done', 'total')}, note=stj.get('note') or '')
        else:
            open_parts = [(v['last'], k) for k, v in pr.items() if v['total'] and v['done'] < v['total']]
            if open_parts:
                k = max(open_parts)[1]; a.update(stage=k, label=self.app.STAGE_LABEL[k], done=pr[k]['done'], total=pr[k]['total'])
            elif live:
                translated = pr['translate']['total'] > 0 or self.app.first(d, 'translation_uk.json', 'work/translation_uk.json')
                cands = [(self.app.dir_mtime(d, 'build', 'mod_test'), 'build' if translated else 'test_mod'),
                         (self.app.dir_mtime(d, 'fonts'), 'build' if translated else 'test_mod'),
                         (self.app.dir_mtime(d, 'extract', 'tools', 'bin', 'dl', 'legacy', 'project.json'), 'recon'),
                         (self.app.dir_mtime(d, 'release'), 'release'), (self.app.dir_mtime(d, 'glossary.md', 'characters.md'), 'glossary')]
                cands = [c for c in cands if c[0] > 0]
                key = max(cands)[1] if cands else 'recon'
                a.update(stage=key, label=self.app.STAGE_LABEL[key])
        return a, pr, p

    def activity_full(self, pid):
        a, pr, p = self.app.activity(pid)
        return {'activity': a, 'pipeline': self.app.pipeline(p, self.app.stats(p), pr, a), 'next': self.app.next_session(p), 'stage': SESS.current(p['dir']), 'local': self.app.local_info(p), 'mod': self.app.mod_info(p), 'ver': self.app.data_version(p['dir'])}

    def activity_all(self):
        def run():
            res = {}
            for d in self.app.project_dirs():
                try:
                    a, _, p = self.app.activity(os.path.basename(d))
                    res[os.path.basename(d)] = {k: a[k] for k in ('live', 'label', 'done', 'total', 'agents_active', 'age', 'stage', 'claude', 'term', 'chat', 'asks', 'local')}
                    res[os.path.basename(d)]['building'] = bool((self.app.BUILDS.get(os.path.basename(d)) or {}).get('on'))
                    res[os.path.basename(d)]['status'] = self.app.project_status(p)
                except Exception:
                    pass
            return res
        now = [t.state for t in list(self.app.TERMS.values()) if t.kind == 'chat'] + [k for k, b in list(self.app.BUILDS.items()) if b.get('on')] + ['llm:' + k for k in list(self.app.RUNS) if self.app.local_running(k)]
        return self.app.cached('act_all', (int(time.time() // 3), *now), run)  # what has just started counts at once: closing the window must ask about it
