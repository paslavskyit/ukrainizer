"""QualityService operations for Studio."""
from agents import codex as CX
from concurrent.futures import ThreadPoolExecutor
import glob, json, os, re, threading, zlib
import grammar_uk as GRAM
import pipeline as PL
import translate_llm as TL
import units as UNITS


class QualityService:
    def __init__(self, app):
        self.app = app

    def crc(self, s): return format(zlib.crc32(s.encode('utf-8')), 'x')

    def quality_items(self, d):
        """([{kind, key, sum, label, note, ids}], is the dictionary there) — all findings; recounted only when the translation changes."""
        def run():
            rows = [r for r in self.app.project_data(d)['rows'] if r['uk'].strip()]; out, spell, rus, same = [], {}, {}, {}
            clean = lambda w: w.strip("'’ʼ").replace('’', "'").replace('ʼ', "'")
            unknown, ok, found = set(), True, {}
            for i in range(0, len(rows), 300):
                res = self.app.SPELL.check('\n'.join(r['uk'] for r in rows[i:i + 300]))
                if res is None: ok = False; break
                unknown |= {w for w in res['unknown'] if w[0].islower()}  # capitalised ones are mostly names
                for n, w, x in (self.app.SPELL.check(rows=[r['uk'] for r in rows[i:i + 300]]) or {}).get('gram', []): found.setdefault(rows[i + n]['id'], []).append((w, x))
            for r in rows:
                k, en, uk = r['id'], r['en'], r['uk']
                for pr in self.app.problems(en, uk): out.append({'kind': 'tags', 'key': f'{k}|{pr}', 'sum': self.app.crc(uk), 'label': pr, 'note': '', 'ids': [k]})
                if unknown:
                    for w in {clean(x) for x in self.app.UK_WORD.findall(uk)} & unknown: spell.setdefault(w, []).append(k)
                gram = [(w, x) for w, x in GRAM.mechanics(en, uk)] + found.get(k, [])
                for w, x in gram: out.append({'kind': 'gram', 'key': f'{k}|{w}|{x}', 'sum': self.app.crc(uk), 'label': x, 'note': w, 'ids': [k]})
                for x in self.app.rusisms(uk): rus.setdefault((x['name'], x['match'].lower()), {})[k] = 1
                e = en.strip()
                if self.app.has_letters(e) and self.app.words(e) <= 6: same.setdefault(e.lower().rstrip('.:!'), []).append((uk.strip().rstrip('.:!'), k))
                if e and len(e) <= 40 and self.app.words(e) <= 4 and e[-1] not in '.!?…' and '\n' not in e and len(uk) > 1.5 * len(e) and len(uk) - len(e) >= 8:
                    out.append({'kind': 'long', 'key': k, 'sum': self.app.crc(uk), 'label': f'довший на {round((len(uk) / len(e) - 1) * 100)}%', 'note': '', 'ids': [k]})
            out += [{'kind': 'spell', 'key': w, 'sum': '', 'label': w, 'note': '', 'ids': ks} for w, ks in spell.items()]
            out += [{'kind': 'rus', 'key': f'{n}|{m}', 'sum': '', 'label': m, 'note': n, 'ids': list(ks)} for (n, m), ks in rus.items()]
            for e, vs in same.items():
                forms = {}
                for uk, k in vs: forms.setdefault(uk.lower(), []).append(k)
                if len(forms) > 1:
                    out.append({'kind': 'same', 'key': e, 'sum': self.app.crc('|'.join(sorted(forms))), 'label': e, 'note': '', 'ids': [ks[0] for ks in forms.values()], 'forms': list(forms.values())})
            return out, ok
        key = self.app.pdata_src(d)[3]; res = self.app.cached('quality:' + d, key, run)
        if not res[1]: self.app._cache.pop('quality:' + d, None)  # no dictionary this time: try again next time
        return res

    def ai_notes(self, d): return self.app.cached('ai:' + d, self.app.mtime(os.path.join(d, self.app.AI_FILE)), lambda: self.app.jload(os.path.join(d, self.app.AI_FILE), {}) or {})

    def ai_items(self, d):
        """Claude's remarks about the text as it is now (a changed line drops its remark)."""
        pd = self.app.project_data(d); out = []
        for k, x in self.app.ai_notes(d).get('items', {}).items():
            i = pd['index'].get(k)
            if i is None or self.app.crc(pd['rows'][i]['uk']) != x['sum']: continue
            out.append({'kind': 'ai', 'key': k, 'sum': x['sum'], 'label': x['why'], 'note': x['type'], 'ids': [k], 'fix': x.get('fix') or '', 'base': pd['rows'][i]['uk']})
        return out

    def review_rows(self, d, scope):
        """Lines Claude has not read yet in their present form: all, only those the local model translated, or of one part (b07)."""
        part = self.app.part_ids(d, scope) if scope and scope not in ('all', 'local') else None
        seen = self.app.ai_notes(d).get('seen', {}); w = self.app.local_work(d); own = None
        if scope == 'local':
            files = glob.glob(os.path.join(w, 'out', 'bl*.json')) if w else []
            own = {str(x.get('id')): x.get('uk') for f in files for x in self.app.jload(f, []) or []}
        return [r for r in self.app.project_data(d)['rows'] if r['uk'].strip() and self.app.has_letters(r['en']) and seen.get(r['id']) != self.app.crc(r['uk']) and (own is None or own.get(r['id']) == r['uk']) and (part is None or r['id'] in part)]

    def usage_logs(self, d, mine=False):
        """What AI requests of a project cost: the old llm_usage.jsonl (one for everyone) and usage/<member>.jsonl — everyone's,
        or (mine) only this computer's person: a monthly limit counts what you spent, not your teammates."""
        out = []
        for w in dict.fromkeys(x for x in (self.app.local_work(d), d) if x):
            out += [f for f in [os.path.join(w, TL.LOG)] + sorted(glob.glob(os.path.join(w, TL.USAGE, '*.jsonl'))) if os.path.isfile(f)]
        return [f for f in out if not mine or os.path.basename(os.path.dirname(f)) != TL.USAGE or f.endswith(os.sep + PL.me()['id'] + '.jsonl')]

    def review_info(self, p, part=''):
        d = p['dir']; al, lo = self.app.review_rows(d, 'all'), self.app.review_rows(d, 'local'); n = lambda rs: [len(rs), sum(self.app.words(r['en']) for r in rs)]
        fs = self.app.usage_logs(d); mine = [x for x in self.app.cached('rev:' + d, (tuple(fs),) + self.app.mtime(*fs), lambda: self.app.review_log(fs))]; w = sum(x['words'] for x in mine)
        return {'all': n(al), 'local': n(lo), 'part': n(self.app.review_rows(d, part)) if part else None, 'usd': sum(x['usd'] for x in mine) / w if w > 1000 else self.app.REVIEW_USD, 'run': {k: v for k, v in self.app.REVIEW.get(p['id'], {}).items()} or None}

    def review_log(self, fs):
        out = []
        for p in fs:
            try:
                with open(p, encoding='utf-8', errors='replace') as f:
                    for line in f:
                        try: x = json.loads(line)
                        except ValueError: continue
                        if isinstance(x, dict) and x.get('kind') == 'review': out.append(x)
            except OSError: pass
        return out

    def review_part(self, d, rows, gl, many):
        """One request: -> ({key: remark}, client)."""
        cl = self.app.once_client(d); full = [{**(r['unit'] or {}), 'id': r['id'], 'en': r['en']} for r in rows]; lines = []
        for n, (r, u) in enumerate(zip(rows, full), 1):
            ref = next((u[l] for l in self.app.REF_ORDER if u.get(l)), None); c = UNITS.context(u, many)
            lines.append(json.dumps({'n': n, 'en': r['en'], 'uk': r['uk'], **({'ref': ref} if ref else {}), **({'ctx': c['ctx']} if c.get('ctx') else {})}, ensure_ascii=False))
        terms = gl.terms(full)
        with self.app.allowance('claude'):
            messages = [{'content': self.app.REVIEW_PROMPT}, {'content': '# Про гру\n' + gl.rules + '\n\n# Глосарій\n' + '\n'.join(terms) + '\n\n# Рядки\n' + '\n'.join(lines)}]
            memo = self.app.memory.request_key(d, cl, messages, ['review', self.app.agent_info()['auth']])
            a = self.app.memory.reuse(memo)
            if a is None:
                try: a = cl.ask(messages)
                finally: TL.log_usage(cl, d, 'review', rows)
        out = {}
        for x in json.loads(a[a.index('{'):a.rindex('}') + 1], strict=False)['issues']:
            n = x.get('n'); r = rows[n - 1] if isinstance(n, int) and 0 < n <= len(rows) else None
            if not r or not x.get('why'): continue
            fix = x.get('fix') if isinstance(x.get('fix'), str) else ''
            if fix == r['uk']: continue  # nothing to change: not a remark
            out[r['id']] = {'sum': self.app.crc(r['uk']), 'type': str(x.get('type', ''))[:40], 'why': str(x['why'])[:300], 'fix': '' if self.app.problems(r['en'], fix) else fix}
        if getattr(cl, 'seconds', 0): self.app.memory.remember(memo, a, cl)
        return out, cl

    def review_start(self, body):
        """Claude reads the translation next to the original, a part after a part; every part is saved, so it can be stopped any time."""
        p = self.app.load_project(body.get('id', '')); d, pid = p['dir'], p['id']; rows = self.app.review_rows(d, str(body.get('scope') or 'all')); lim = int(body.get('limit') or 0)
        if self.app.REVIEW.get(pid, {}).get('on'): return self.app.review_info(p)
        if lim: rows = rows[:lim]
        if not rows: raise ValueError('ШІ вже прочитав ці рядки')
        CX.command() if self.app.active_agent() == 'codex' else self.app.claude_exe()
        full = lambda r: {**(r['unit'] or {}), 'en': r['en']}; al = [full(r) for r in self.app.project_data(d)['rows']]
        gl, many = TL.Glossary(self.app.first(d, 'glossary.md', 'work/glossary.md'), al, 1500), UNITS.senses(al)
        parts_, cur, size = [], [], 0
        for r in rows:
            cur.append(r); size += len(r['en']) + len(r['uk'])
            if len(cur) >= 80 or size > 14000: parts_.append(cur); cur, size = [], 0
        if cur: parts_.append(cur)
        st = self.app.REVIEW[pid] = {'on': True, 'stop': False, 'done': 0, 'total': len(rows), 'usd': 0, 'found': 0, 'failed': 0, 'error': ''}; lock = threading.Lock()
        def one(part):
            if st['stop'] or st['error']: return
            try: found, cl = self.app.review_part(d, part, gl, many)
            except (ValueError, KeyError, TypeError) as e:  # ValueError of ClaudeOnce: a limit, no login; of JSON: one bad answer
                if str(e).startswith('ШІ'): st['error'] = str(e)
                else:
                    st['failed'] += len(part); st['row'] = st.get('row', 0) + 1
                    if st['row'] >= 3: st['error'] = 'ШІ тричі поспіль відповів не так, як треба. Спробуйте пізніше'
                return
            with lock, self.app.SAVE_LOCK:
                f = os.path.join(d, self.app.AI_FILE); x = self.app.jload(f, {}) or {}; seen, items = x.setdefault('seen', {}), x.setdefault('items', {})
                for r in part: seen[r['id']] = self.app.crc(r['uk']); items.pop(r['id'], None)
                items.update(found); PL.save(f, x)
                st['row'] = 0; st['done'] += len(part); st['usd'] += cl.usd; st['found'] += len(found)
        def run():
            try:
                with ThreadPoolExecutor(3) as ex: list(ex.map(one, parts_))
            except Exception as e: self.app.log_error('review'); st['error'] = f'{type(e).__name__}: {e}'
            st['on'] = False
        threading.Thread(target=run, daemon=True).start(); return self.app.review_info(p)

    def review_stop(self, body):
        p = self.app.load_project(body.get('id', ''))
        if p['id'] in self.app.REVIEW: self.app.REVIEW[p['id']]['stop'] = True
        return self.app.review_info(p)

    def place(self, pd, key):
        """Where a line stands in the game — what tells two translations of the same English apart: its section, what is known
        of the place, the best reference translation and the neighbouring lines of the same section
        (of the file, if the game's keys have no sections)."""
        i = pd['index'][key]; rows = pd['rows']; r = rows[i]; u = r['unit'] or {}; g = self.app.row_group(r)
        near = lambda j: (rows[j]['uk'].strip() or rows[j]['en'].strip())[:160] if 0 <= j < len(rows) and (g == key or self.app.row_group(rows[j]) == g) else ''
        ref = next((l for l in self.app.REF_ORDER if u.get(l)), None); ctx = str(u.get('ctx') or '')
        return {'id': key, 'en': r['en'][:300], 'uk': r['uk'][:300], 'group': g, 'ctx': '' if ctx in key or re.fullmatch(r'[0-9a-f]{6,}', ctx) else ctx[:120],
                'ref': str(u[ref])[:200] if ref else '', 'lang': ref or '', 'before': near(i - 1), 'after': near(i + 1)}

    def sentences(self, s):
        """[(start, end)] of the sentences of a text."""
        out, a = [], 0
        for m in self.app.SENTENCE.finditer(s):
            if s[a:m.start()].strip(): out.append((a, m.start()))
            a = m.end()
        return out + ([(a, len(s))] if s[a:].strip() else [])

    def around(self, en, uk, word, size=300):
        """(English, Ukrainian) of a long line cut down to the sentence with the word and its neighbours; a short line stays whole."""
        if len(uk) <= size and len(en) <= size: return en, uk
        at = uk.replace('’', "'").replace('ʼ', "'").lower().find(word.replace('’', "'").lower()); su, se = self.app.sentences(uk), self.app.sentences(en)
        n = next((i for i, (a, b) in enumerate(su) if at < b), 0) if at >= 0 else 0
        def cut(s, parts, i, hit=None):
            if not parts: return s[:size]
            lo = hi = i; length = lambda a, b: parts[b][1] - parts[a][0]
            if hi + 1 < len(parts) and length(lo, hi + 1) <= size: hi += 1
            if lo and length(lo - 1, hi) <= size: lo -= 1
            a, b = parts[lo][0], parts[hi][1]
            if b - a > size:  # one very long sentence
                a = max(a, (hit if hit is not None else a) - size // 2); b = min(b, a + size)
            return ('… ' if a > parts[0][0] else '') + s[a:b].strip() + (' …' if b < parts[-1][1] else '')
        m = n if len(se) == len(su) else min(len(se) - 1, n * len(se) // max(1, len(su)))  # the English sentence at about the same place
        return cut(en, se, max(0, m)), cut(uk, su, n, at if at >= 0 else None)

    def variants(self, pd, forms, limit=8):
        """[{uk, n, places}] of one English text, the most used translation first; places of different sections go first."""
        out = []
        for ks in sorted(forms, key=len, reverse=True):
            ks = [k for k in ks if k in pd['index']]; seen, new, more = set(), [], []
            for k in ks:
                g = self.app.row_group(pd['rows'][pd['index'][k]]); (more if g in seen else new).append(k); seen.add(g)
            if ks: out.append({'uk': pd['rows'][pd['index'][ks[0]]]['uk'].strip()[:300], 'n': len(ks), 'places': [self.app.place(pd, k) for k in (new + more)[:limit]]})
        return out

    def quality(self, pid, part=''):
        d = self.app.load_project(pid)['dir']; pd = self.app.project_data(d)
        items, dict_ok = self.app.quality_items(d); items = self.app.ai_items(d) + items; seen = self.app.jload(os.path.join(d, self.app.CHECK_OK), {}) or {}
        res, counts = [], {k: 0 for k, _ in self.app.CHECKS}; shown = dict(counts)
        for x in sorted(items, key=lambda x: -len(x['ids'])):
            ok = seen.get(f'{x["kind"]}|{x["key"]}') == x['sum']
            counts[x['kind']] += not ok
            if not ok and shown[x['kind']] >= 300: continue  # one page is enough: the next ones come as these are dealt with
            shown[x['kind']] += not ok
            word = x['label'] if x['kind'] in ('spell', 'rus') else ''
            rows = [pd['rows'][pd['index'][k]] for k in x['ids'][:6 if word else 4] if k in pd['index']]
            if rows: res.append({**{k: x[k] for k in ('kind', 'key', 'sum', 'label', 'note')}, 'n': len(x['ids']), 'ok': ok,
                                 'rows': [{'id': r['id'], 'group': self.app.row_group(r), **dict(zip(('en', 'uk'), self.app.around(r['en'], r['uk'], word) if word else (r['en'][:300], r['uk'][:300])))} for r in rows],
                                 **({'fix': x['fix'], 'base': x['base']} if 'fix' in x else {}),
                                 **({'forms': self.app.variants(pd, x['forms'])} if x.get('forms') and not ok else {})})
        return {'kinds': [{'key': k, 'name': n, 'count': counts[k]} for k, n in self.app.CHECKS], 'items': res, 'dict': dict_ok, 'ai': self.app.review_info(self.app.load_project(pid), part)}

    def tags_left(self, d):
        """Lines with broken variables / tags / line breaks nobody called fine: the release checklist."""
        seen = self.app.check_seen(d)
        return sum(1 for r in self.app.project_data(d)['rows'] if r['uk'].strip() and self.app.warned(r, seen))

    def quality_prompt(self, body):
        """«Розібрати з Claude»: what is left of one check -> check_todo.json + the request (Claude reads only these lines)."""
        p = self.app.load_project(body['id']); d = p['dir']; kind = body.get('kind')
        if kind not in dict(self.app.CHECKS): raise ValueError('Невідома перевірка')
        pd = self.app.project_data(d); seen = self.app.jload(os.path.join(d, self.app.CHECK_OK), {}) or {}
        todo = [{'what': x['label'], **({'why': x['note']} if x['note'] else {}),
                 'lines': [{'id': k, 'en': pd['rows'][pd['index'][k]]['en'], 'uk': pd['rows'][pd['index'][k]]['uk']} for k in x['ids'][:6] if k in pd['index']],
                 **({'variants': self.app.variants(pd, x['forms'], 3)} if x.get('forms') else {}),  # with the context of each
                 'lines_total': sum(map(len, x['forms'])) if x.get('forms') else len(x['ids'])}
                for x in self.app.ai_items(d) + self.app.quality_items(d)[0] if x['kind'] == kind and seen.get(f'{kind}|{x["key"]}') != x['sum']]
        if not todo: raise ValueError('Тут уже немає зауважень')
        PL.save(os.path.join(d, 'check_todo.json'), todo)
        return {'prompt': f'Використай скіл ukrainizer для гри «{p["title"]}» (робоча тека {d}). У файлі check_todo.json — зауваження автоматичної перевірки '
                          f'«{dict(self.app.CHECKS)[kind]}» ({len(todo)}); багато з них хибні. Перечитай лише ці рядки (весь переклад не читай), звір з глосарієм і склади короткий список справжніх помилок: '
                          f'було → стане, чому. Нічого не змінюй, доки я не погоджу; погоджене внеси через pipeline.py fix (він запише правки в журнал і translation_uk.json).'}

    def quality_ok(self, body):
        """«Залишити» (on) or back (off)."""
        d = self.app.load_project(body['id'])['dir']; p = os.path.join(d, self.app.CHECK_OK); key = f'{body["kind"]}|{body["key"]}'
        if body['kind'] not in dict(self.app.CHECKS): raise ValueError('Невідома перевірка')
        with self.app.SAVE_LOCK:
            seen = {}
            if os.path.exists(p):
                with open(p, encoding='utf-8-sig') as f: seen = json.load(f)  # broken -> an error, never overwritten
            if body.get('on', True): seen[key] = str(body.get('sum', ''))
            else: seen.pop(key, None)
            PL.save(p, seen)
        return {'ok': True}

    def check_text(self, body):
        p = self.app.load_project(body['id']); pd = self.app.project_data(p['dir']); key = str(body.get('k', '')); text = body.get('text', '')
        i = pd['index'].get(key); en = pd['rows'][i]['en'] if i is not None else ''
        return {'problems': self.app.problems(en, text), 'mech': GRAM.mechanics(en, text), 'rusisms': self.app.rusisms(text), 'spell': self.app.SPELL.check(text) if text.strip() else None,
                'dict': os.path.exists(self.app.VENV_PY)}
