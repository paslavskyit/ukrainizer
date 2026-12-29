"""ReleasesService operations for Studio."""
from agents import claude as AG
import glob, json, os, re, subprocess, sys, threading, time, zipfile, zlib
import pipeline as PL
import project as PROJ
import release_pack as PK
import share as SH
import translate_llm as TL


class ReleasesService:
    def __init__(self, app):
        self.app = app

    def picture(self, path):
        """(content, extension) of a picture the user chose in Studio's own window; the type is told by what is inside."""
        if os.path.normcase(os.path.abspath(path)) not in self.app._picked: raise ValueError('Оберіть картинку через кнопку «Обкладинка…»')
        if os.path.getsize(path) > 20 << 20: raise ValueError('Картинка завелика: до 20 МБ')
        with open(path, 'rb') as f: b = f.read()
        ext = '.jpg' if b[:3] == b'\xff\xd8\xff' else '.png' if b[:8] == b'\x89PNG\r\n\x1a\n' else '.webp' if b[:4] == b'RIFF' and b[8:12] == b'WEBP' else ''
        if not ext: raise ValueError('Це не картинка JPG, PNG чи WebP')
        return b, ext

    def cover_set(self, d, pic):
        """pic: what picture() gave; None takes the user's cover away."""
        was = glob.glob(os.path.join(glob.escape(d), self.app.COVER + '-*.*')); new = None
        if pic:
            new = os.path.join(d, f'{self.app.COVER}-{zlib.crc32(pic[0]):08x}{pic[1]}')
            with open(new + '.tmp', 'wb') as f: f.write(pic[0])
            os.replace(new + '.tmp', new)
        for x in was:
            if not new or os.path.normcase(x) != os.path.normcase(new): os.remove(x)

    def game_set(self, body):
        """The name and the picture of a game (the game's «Налаштування»): {title} and / or {cover: path | ''}."""
        p = self.app.load_project(body.get('id', '')); d = p['dir']; f = os.path.join(d, 'project.json')
        if not self.app.is_coord(p): raise ValueError('Назву й обкладинку спільної гри змінює координатор')
        title = self.app.clean_title(body['title']) if 'title' in body else ''; pic = self.app.picture(str(body['cover'])) if body.get('cover') else None  # all is checked before anything is written
        if title:
            with self.app.SAVE_LOCK:
                if not isinstance(x := self.app.jload(f), dict): raise ValueError('project.json не читається. Виправте його або попросіть ШІ')
                PL.save(f, {**x, 'title': title})
        if 'cover' in body: self.app.cover_set(d, pic)
        return {'ok': True}

    def clean_title(self, t):
        t = ' '.join(str(t or '').split())[:120]
        if not t: raise ValueError('Напишіть назву гри')
        return t

    def images(self, p):
        d = p['dir']; art = self.app.steam_art(p['appid']) if p.get('store') == 'steam' and p.get('appid') else {}
        def best(*pats):
            for pat in pats:
                hits = sorted(glob.glob(os.path.join(d, pat)))
                if hits: return hits[0]
        own = best(self.app.COVER + '-*.*')
        ua = best('release/cover_1920x1080.jpg', 'release/cover_1920x1080.png', 'cover/cover_1920x1080.jpg', 'cover/cover_uk.png')
        return {'own': own, 'portrait': own or art.get('portrait') or best('release/cover_616x353.jpg', 'cover/*.jpg'),
                'hero': art.get('hero') or best('cover/library_hero.jpg', 'prev_bg.jpg', 'release/cover_1920x1080.jpg', 'cover/*.jpg'),
                'logo': art.get('logo') or best('cover/logo.png'), 'ua_cover': ua,
                'ua_small': best('release/cover_616x353.jpg', 'cover/cover_616x353.jpg')}

    def release_info(self, p):
        d = os.path.join(p['dir'], 'release')
        if not os.path.isdir(d): return {'dir': None, 'packages': [], 'texts': [], 'covers': []}
        return self.app.cached('rel:' + d, tuple(sorted((e.name, e.stat().st_mtime) for e in os.scandir(d))), lambda: self.app._release_info(d))

    def _release_info(self, d):
        out = {'dir': d, 'packages': [], 'texts': [], 'covers': []}
        for z in sorted(glob.glob(os.path.join(d, '*.zip')), key=os.path.getmtime, reverse=True):
            pk = {'name': os.path.basename(z), 'size': os.path.getsize(z), 'mtime': os.path.getmtime(z), 'ok': False,
                  'forbidden': [], 'readme': False, 'files': 0, 'version': '', 'game_version': '', 'build': ''}
            try:
                with zipfile.ZipFile(z) as zf:
                    pk['ok'] = zf.testzip() is None; names = zf.namelist(); pk['files'] = len(names)
                    pk['forbidden'] = [n for n in names if os.path.splitext(n.lower())[1] in self.app.FORBIDDEN]
                    rd = [n for n in names if n.lower().endswith('readme_ua_en.txt')]
                    if rd:
                        pk['readme'] = True; t = zf.read(rd[0]).decode('utf-8-sig', 'replace')
                        m = re.search(r'Version:\s*([\w.]+)', t); pk['version'] = m.group(1) if m else ''
                        m = re.search(r'Game version:\s*([^\r\n]+)', t); pk['game_version'] = m.group(1).strip() if m else ''
                        m = re.search(r'build\s+(\d+)', t); pk['build'] = m.group(1) if m else ''
            except (zipfile.BadZipFile, zlib.error, OSError, RuntimeError, NotImplementedError):
                pass  # a damaged archive is shown as damaged
            out['packages'].append(pk)
        optional = [(f, l) for f, l in self.app.OPTIONAL_TEXTS if os.path.exists(os.path.join(d, f))]
        for f, label in self.app.RELEASE_TEXTS + optional:
            fp = os.path.join(d, f); t = open(fp, encoding='utf-8-sig').read() if os.path.exists(fp) else ''
            if (f, label) in optional:  # hotfix changelog: no Twitch/monobank block needed
                out['texts'].append({'file': f, 'label': label, 'exists': bool(t), 'links': True, 'optional': True}); continue
            out['texts'].append({'file': f, 'label': label, 'exists': bool(t), 'links': 'twitch.tv/tarasavg' in t and 'send.monobank.ua' in t})
        out['covers'] = [os.path.join(d, f) for f in ('cover_1920x1080.jpg', 'cover_616x353.jpg') if os.path.exists(os.path.join(d, f))]
        return out

    def rs(self):
        if os.path.join(self.app.SKILL, 'scripts') not in sys.path: sys.path.insert(0, os.path.join(self.app.SKILL, 'scripts'))
        import release_snapshot
        return release_snapshot

    def hotfix_info(self, p, rel):
        """What changed since the last released version (snapshot in release_history/) -> next hotfix."""
        if not rel['packages']: return None
        d = p['dir']; R = self.app.rs(); snaps = R.snapshots(d)
        last_v = max([pk['version'] for pk in rel['packages'] if pk['version']] or ['1.0'], key=R.vkey)
        if not snaps: return {'snapshot': None, 'released': last_v, 'next': R.next_version(last_v)}
        tp = self.app.tr_path(d); logp = os.path.join(d, self.app.EDITS_LOG); js = self.app.journal_files(d)
        def run():
            meta, rows = R.changes(d)
            base_v = max(meta['version'], last_v, key=R.vkey)
            return {'snapshot': meta['version'], 'date': meta.get('date', ''), 'source': meta.get('source', ''), 'released': last_v,
                    'next': R.next_version(base_v), 'major': R.next_major(base_v), 'count': len(rows), 'mine': sum(r['by'] == 'user' for r in rows),
                    'rows': rows[:300], 'draft': R.changelog_md(meta['version'], R.next_version(base_v), rows)}
        return self.app.cached('hotfix:' + d, (self.app.mtime(tp, logp, *js, *[s[1] for s in snaps]), last_v), run)

    def version_history(self, p):
        """Released versions (release_history/v*.json), newest first: date, game build, lines changed vs the previous one,
        and its «Що нового» draft (changes_v<prev>_to_v<this>.md) when it was written."""
        d = p['dir']; R = self.app.rs(); snaps = R.snapshots(d)
        if not snaps: return []
        notes = glob.glob(os.path.join(d, R.HIST, 'changes_*.md'))
        def run():
            out, prev = [], None
            for v, path in snaps:
                s = self.app.jload(path, {}) or {}; cur = s.get('strings') or {}
                md = os.path.join(d, R.HIST, f'changes_v{prev[0]}_to_v{v}.md') if prev else ''
                out.append({'version': v, 'date': s.get('date', ''), 'build': s.get('game_build', ''),
                            'changed': len(R.diff(prev[1], cur)) if prev else None,
                            'notes': open(md, encoding='utf-8').read() if md and os.path.exists(md) else ''})
                prev = (v, cur)
            return out[::-1]
        return self.app.cached('vers:' + d, self.app.mtime(*[x[1] for x in snaps], *notes), run)

    def hotfix_prompt(self, body):
        p = self.app.load_project(body['id']); d = p['dir']; rel = self.app.release_info(p); hf = self.app.hotfix_info(p, rel)
        build = self.app.current_build(p); game = p.get('game_path', '')
        outdated = any(pk.get('build') and build and pk['build'] != build for pk in rel['packages'][:1])
        where = f'робоча тека {d}, гра {game}' + (f', поточна збірка гри {build}' if build else '')
        if not hf: return {'prompt': f'Використай скіл ukrainizer: підготуй реліз v1.0 для проєкту «{p["title"]}» ({where}).'}
        if not hf['snapshot']:
            return {'prompt': f'Використай скіл ukrainizer для проєкту «{p["title"]}» ({where}): немає знімка релізу v{hf["released"]} '
                              f'(release_history). Віднови його через release_snapshot.py snapshot — якщо файли перекладу змінювалися '
                              f'після архіву v{hf["released"]}, спершу скажи мені.'}
        major = bool(body.get('major')); nv = self.app.rs().next_major(hf['next']) if major else hf['next']
        what = f'нову велику версію v{nv} (велика переробка, не хотфікс)' if major else f'хотфікс v{nv}'
        if hf['count']:
            _, _, pj, pm = self.app.rs().write_changes(d, hf['snapshot'], nv)
            return {'prompt': f'Використай скіл ukrainizer: підготуй {what} для проєкту «{p["title"]}» ({where}). '
                              f'Від v{hf["snapshot"]} змінено рядків перекладу: {hf["count"]} (з них моїх правок у {self.app.APP}: {hf["mine"]}); '
                              f'список змін: {pj}, чернетка «Що нового»: {pm}. Перевір змінені рядки (qa_check, словник, русизми), '
                              f'перезбери й встанови мод, запакуй реліз v{nv}, допиши «Що нового» в README_UA_EN.txt і release/nexus_changelog.txt, '
                              f'збережи знімок v{nv} (release_snapshot.py snapshot).' + (' Гра також оновилася — перевір сумісність.' if outdated else ''),
                    'file': pj}
        return {'prompt': f'Використай скіл ukrainizer: гра «{p["title"]}» оновилася ({where}), а переклад від v{hf["snapshot"]} не змінювався. '
                          f'Перевір, чи мод ще працює; якщо треба — перезбери під нову версію гри, запакуй v{nv} з «Що нового» '
                          f'(сумісність з новою версією гри) і збережи знімок v{nv}.'}

    def mod_info(self, p):
        """Can Studio build the mod itself, what it does now and how the last run ended."""
        d = p['dir']; b = self.app.BUILDS.get(p['id']) or {}; why = need = ''; test = False; code = self.app.jload(os.path.join(d, SH.CODE_NEW), []) or []
        if os.path.exists(os.path.join(d, self.app.RECEIVED)): why, need = 'скрипти цього проєкту прийшли від іншої людини: спершу їх має переглянути ШІ', 'received'
        elif code: why, need = 'зі спільної теки прийшли змінені скрипти: ' + ', '.join(code[:4]), 'code'
        else:
            try: PROJ.command(d, p)
            except ValueError as e: why, need = str(e), 'teach'
            else:
                try: test = bool(PROJ.command(d, p, True))
                except ValueError: pass
                if not p.get('game_path') or not os.path.isdir(p['game_path']): why, need, test = 'теки гри немає на цьому комп\'ютері', 'game', False
        x = self.app.built(d); t = self.app.built_at(d); tail = self.app.read_tail(os.path.join(d, SH.BUILD_LOG), 1) if b.get('on') else []
        return {'can': not why, 'test': test, 'why': why, 'need': need, 'at': t or None, 'marked': bool(x.get('test')) and x['test'][1] > max(t, (x.get('build') or [0, 0])[1]), 'log': os.path.exists(os.path.join(d, SH.BUILD_LOG)),
                **{k: b.get(k) or '' for k in ('on', 'kind', 'step', 't', 'end', 'error', 'note', 'stopped')}, 'line': tail[-1][:200] if tail else ''}

    def mod_time(self, p):
        """The newest file of the mod in the game (0 = there is none)."""
        m = PROJ.load(p['dir']).get('mod_dir') if p.get('mod_dir') else ''
        if m and os.path.isdir(m): return max([os.path.getmtime(os.path.join(r, f)) for r, _, fs in os.walk(m) for f in fs[:500]] or [0])
        if not PK.archives(p['dir']): return None  # nowhere to look
        return max([os.path.getmtime(s) for _, s in PK.plan(p['dir'], '999', rebuild=True)['files'] if os.path.isabs(s)] or [0])

    def build_start(self, body):
        """kind: build — the translation into the game; test — the marker instead of it; hotfix — build, then the archive, texts and snapshot of `version`."""
        p = self.app.load_project(body.get('id', '')); d, pid, kind = p['dir'], p['id'], body.get('kind') or 'build'; i = self.app.mod_info(p)
        if kind not in ('build', 'test', 'hotfix'): raise ValueError('Невідома дія')
        if i['on']: return i
        if i['why']: raise ValueError('Studio не може зібрати мод: ' + i['why'])
        if self.app.claude_busy(p): raise ValueError('ШІ зараз працює з цим проєктом. Дочекайтеся, поки закінчить')
        if kind != 'test' and not self.app.tr_path(d): raise ValueError('Переклад ще не зібрано: немає translation_uk.json')
        from backups import checksum
        cmd = PROJ.command(d, p, kind == 'test'); b = {'on': True, 'kind': kind, 'step': 'build', 't': time.time()}
        if kind == 'hotfix':
            ver = str(body.get('version') or ''); hf = self.app.hotfix_info(p, self.app.release_info(p)) or {}
            if ver not in (hf.get('next'), hf.get('major')): raise ValueError('Такої версії не може бути: оновіть сторінку')
            notes = {k: str(body.get(k) or '').strip() for k in ('uk', 'en')}
            if not all(PK.lines(x) for x in notes.values()): raise ValueError('Напишіть, що нового: українською й англійською')
            if bad := PK.plan(d, ver, rebuild=True)['problems']: raise ValueError('Архіву не зробити: ' + '; '.join(bad))
            self.app.notes_save({'id': pid, 'version': ver, **notes}); b.update(version=ver, notes=notes)
        b['script_sha256'] = checksum(cmd[0])
        self.app.BUILDS[pid] = b; threading.Thread(target=self.app.build_run, args=(p, b, cmd), daemon=True).start(); return self.app.mod_info(p)

    def build_run(self, p, b, cmd):
        d = p['dir']; log = os.path.join(d, SH.BUILD_LOG)
        try:
            strings = PK.R.current_strings(d) if b['kind'] == 'hotfix' else None  # the editor stays open during the build: later edits are not in this version
            with open(log, 'w', encoding='utf-8') as f:
                from agents.isolation import clean_env
                from backups import checksum
                if (os.path.exists(os.path.join(d, SH.CODE_NEW)) or os.path.exists(os.path.join(d, self.app.RECEIVED))
                        or PROJ.command(d, p, b['kind'] == 'test') != cmd or checksum(cmd[0]) != b['script_sha256']):
                    raise ValueError('Змінився скрипт збірки. Перевірте проєкт перед запуском.')
                proc = b['proc'] = subprocess.Popen([self.app.VENV_PY if os.path.exists(self.app.VENV_PY) else sys.executable, '-I', '-X', 'utf8', '-u'] + cmd, cwd=d, env=clean_env(), stdin=subprocess.DEVNULL, stdout=f, stderr=subprocess.STDOUT, creationflags=0x08000000)
                job = b['job'] = AG.Job(proc._handle); code = proc.wait(); job.close()
            if b.get('stopped'): return
            if code:
                said = self.app.read_tail(log, 12)
                b['error'] = 'Файли мода зайняті. Закрийте гру й спробуйте ще раз' if self.app.BUILD_BUSY.search('\n'.join(said)) else (said[-1][:300] if said else f'скрипт закінчив з кодом {code}'); return
            test = b['kind'] == 'test'; PL.save(os.path.join(d, SH.BUILT), {**self.app.built(d), 'test' if test else 'build': [b['t'], time.time()]})
            if (m := self.app.mod_time(p)) is not None and m < b['t'] - 2:
                b['error' if b['kind'] == 'hotfix' else 'note'] = 'Скрипт закінчив без помилок, але файли мода в теці гри не змінилися. Перевірте в журналі, чи він їх установлює'
                if b.get('error'): return  # the archive would get the old mod
            if b['kind'] == 'hotfix':
                b['step'] = 'pack'; t = time.time(); r = PK.pack(d, b['version'], b['notes']['uk'], b['notes']['en'], self.app.current_build(p), strings)
                PL.save(os.path.join(d, SH.BUILT), {**self.app.built(d), 'pack': [t, time.time()]}); b['note'] = '; '.join(r['notes'])
                if os.path.exists(f := os.path.join(d, self.app.NOTES_FILE)): os.remove(f)
        except (ValueError, OSError) as e: b['error'] = str(e)
        except Exception as e: self.app.log_error('build'); b['error'] = f'{type(e).__name__}: {e}'
        finally:
            b.update(on=False, end=time.time())
            if b['end'] - b['t'] > 20 and not b.get('stopped'): self.app.notice_add(p['id'], 'local', 'Мод не зібрано: ' + b['error'] if b.get('error') else {'build': 'Мод зібрано й установлено в гру', 'test': 'Тестовий мод у грі. Запустіть її й подивіться, чи видно [ЇҐЄ]'}.get(b['kind'], f'Версія {b.get("version")} готова'))

    def build_stop(self, body):
        p = self.app.load_project(body.get('id', '')); b = self.app.BUILDS.get(p['id']) or {}
        if b.get('on') and b['step'] == 'build': b['stopped'] = True; b['job'].close() if b.get('job') else b['proc'].kill() if b.get('proc') else None
        elif body.get('hide'): b.pop('error', None); b.pop('note', None)
        return self.app.mod_info(p)

    def notes_save(self, body):
        PL.save(os.path.join(self.app.load_project(body.get('id', ''))['dir'], self.app.NOTES_FILE), {k: str(body.get(k) or '')[:8000] for k in ('version', 'uk', 'en')}); return {'ok': True}

    def hotfix_extra(self, p, hf):
        """For the hotfix steps on the page: the notes written so far, what stands in the way of the archive."""
        n = self.app.jload(os.path.join(p['dir'], self.app.NOTES_FILE), {}) or {}; x = PK.plan(p['dir'], hf['next'], rebuild=True) if hf.get('snapshot') else {'problems': [], 'notes': []}
        return {'notes': {k: n.get(k) or '' for k in ('version', 'uk', 'en')}, 'pack': x['problems'], 'extra': x['notes']}

    def hotfix_check(self, pid):
        """What Studio's own checks say about the changed lines only."""
        p = self.app.load_project(pid); d = p['dir']; rows = R[1] if (R := self.app.rs().changes(d))[0] else []; ids = {r['id'] for r in rows if r['new'] is not None}
        seen = self.app.jload(os.path.join(d, self.app.CHECK_OK), {}) or {}; items, ok = self.app.quality_items(d); pd = self.app.project_data(d)
        bad = [{'id': k, 'kind': dict(self.app.CHECKS)[x['kind']], 'label': x['label'], 'note': x['note'], 'uk': pd['rows'][pd['index'][k]]['uk'][:200]} for x in self.app.ai_items(d) + items
               if x['kind'] != 'long' and seen.get(f'{x["kind"]}|{x["key"]}') != x['sum'] and (k := next((k for k in x['ids'] if k in ids), None))]
        return {'n': len(ids), 'bad': bad[:80], 'total': len(bad), 'dict': ok}

    def hotfix_notes(self, body):
        """«Написати з ШІ»: one request about the changed lines -> {uk, en}, one change a line."""
        p = self.app.load_project(body.get('id', '')); hf = self.app.hotfix_info(p, self.app.release_info(p)) or {}; rows = hf.get('rows') or []
        if not rows: raise ValueError('Змін від останнього релізу немає')
        cl = self.app.once_client(p["dir"]); size, data = 0, []
        for r in rows:
            s = json.dumps({'en': (r['en'] or '')[:300], 'було': (r['old'] or '')[:300], 'стало': (r['new'] or '')[:300]}, ensure_ascii=False); size += len(s)
            if size > 24000: break
            data.append(s)
        with self.app.allowance('claude'):
            try: a = cl.ask([{'content': self.app.NOTES_PROMPT}, {'content': f'Гра: {p["title"]}\n\n' + '\n'.join(data)}])
            finally: TL.log_usage(cl, p['dir'], 'notes', [{'en': r['en'] or ''} for r in rows[:len(data)]])
        try: x = json.loads(a[a.index('{'):a.rindex('}') + 1], strict=False); out = {k: '\n'.join(PK.lines('\n'.join(map(str, x[k])))) for k in ('uk', 'en')}
        except (ValueError, KeyError, TypeError): raise ValueError('ШІ відповів не так, як треба. Спробуйте ще раз') from None
        self.app.notes_save({'id': p['id'], 'version': body.get('version') or hf['next'], **out}); return out

    def code_trust(self, body):
        f = os.path.join(self.app.load_project(body.get('id', ''))['dir'], SH.CODE_NEW)
        if os.path.exists(f): os.remove(f)
        return {'ok': True}

    def rel_text(self, pid, f):
        if f not in dict(self.app.RELEASE_TEXTS + self.app.OPTIONAL_TEXTS): raise ValueError('Невідомий файл')
        fp = os.path.join(self.app.load_project(pid)['dir'], 'release', f)
        return {'text': open(fp, encoding='utf-8-sig').read(), 'mtime': os.path.getmtime(fp)} if os.path.exists(fp) else {'text': '', 'mtime': 0}

    def rel_text_set(self, body):
        p = self.app.load_project(body.get('id', '')); f = body.get('file'); was = self.app.rel_text(p['id'], f); fp = os.path.join(p['dir'], 'release', f); text = str(body.get('text') or '')
        if len(text) > 300_000: raise ValueError('Текст задовгий')
        if was['mtime'] and abs(was['mtime'] - float(body.get('mtime') or 0)) > 1e-3: raise ValueError('Текст змінився, поки ви редагували (мабуть, ШІ). Скопіюйте своє, закрийте й відкрийте його ще раз')
        raw = open(fp, 'rb').read() if was['mtime'] else b''; os.makedirs(os.path.dirname(fp), exist_ok=True); tmp = fp + '.tmp'
        with open(tmp, 'w', encoding='utf-8-sig' if raw[:3] == b'\xef\xbb\xbf' else 'utf-8', newline='\r\n' if b'\r\n' in raw else '\n') as h: h.write(text)
        os.replace(tmp, fp); self.app.MERGED[p['dir'] + '|own'] = time.time(); return {'ok': True}
