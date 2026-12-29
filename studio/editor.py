"""Editor responses shared by conflict, validation and suggestion paths."""
import glob, json, os, re, shutil, time
import pipeline as PL
import share as SH
import tasks as TK
from services.search import norm, index_for


def save_result(code, r, key, unbuilt):
    if code != 200: return code, r
    if key in r['conflicts']: return 409, {'conflict': r['conflicts'][key]}
    if key in r['problems']: return 422, {'problems': r['problems'][key]}
    if not r['saved']: return 200, {'ok': True, 'unchanged': True}
    if r['saved'][0].get('kind') == 'suggest': return 200, {'ok': True, 'suggested': True}
    return 200, {'ok': True, 'unbuilt': unbuilt()}


def select_rows(pd, q, flt, grp, off, n, part, check, only, notes, filters, has_letters, row_group, flags):
    """Count every matching row even for a zero-length page (editor status refresh)."""
    ql = norm(q.strip()); qw = ql.split(); flt = flt if flt in filters else 'all'
    if part: notes = {k: v for k, v in notes.items() if any(str(x['uk']).strip() and check in ('', x['stage']) for x in v)}  # corrected, not just remarked on
    groups, counts, out, total = {}, dict.fromkeys(filters, 0), [], 0
    rows = pd['rows']
    indexed = bool(qw) and only is None and len(rows) >= 10000
    if indexed:
        idx = index_for(pd, has_letters, row_group)
        groups = idx.groups.copy()
        rows = idx.candidates(rows, qw)
    for r in rows:
        if pd['has_en'] and not has_letters(r['en']): continue  # empty / numbers / symbols: nothing to translate (as in stats)
        if only is not None and r['id'] not in only: continue
        g = row_group(r)
        if not indexed: groups[g] = groups.get(g, 0) + 1
        if grp and g != grp: continue
        if ql and not any(all(w in s for w in qw) for s in (norm(r['en']), norm(r['uk']), r['id'].lower())): continue  # every word, any order
        f = flags(r, notes)
        match = {'todo': f['todo'], 'done': not f['todo'], 'reviewed': f['rev'], 'overrides': f['ov'],
                 'mine': f['mine'], 'warn': f['warn'], 'imp': f['imp'], 'clash': f['clash'], 'sugg': f['sugg']}
        counts['all'] += 1
        for name, on in match.items(): counts[name] += on
        if flt != 'all' and not match[flt]: continue
        if off <= total < off + n: out.append({'id': r['id'], 'en': r['en'], 'uk': r['uk'], **f})
        total += 1
    return out, total, counts, groups


class EditorService:
    def __init__(self, app):
        self.app = app

    def problems(self, en, uk):
        if not uk or not en: return []
        p = PL.form_problems(PL.modifiers(en)[1], PL.modifiers(uk)[1], en)
        if not PL.same_tags(en, uk): p.append('Не збігаються змінні чи теги ({…}, <…>, %s, \\n) з оригіналом')
        if en.count('\n') != uk.count('\n'): p.append(f'Інша кількість переносів рядка: в оригіналі {en.count(chr(10))}, у перекладі {uk.count(chr(10))}')
        if PL.edge(en) != PL.edge(uk): p.append('Інші пробіли на початку чи в кінці, ніж в оригіналі')
        if re.search('[ыэъёЫЭЪЁ]', uk): p.append('Російські літери (ы, э, ъ, ё)')
        return p

    def overrides_path(self, d):
        tp = self.app.tr_path(d)
        return os.path.join(os.path.dirname(tp) if tp else d, 'overrides.json')

    def journal_files(self, d):
        """edits/<member>.jsonl — everyone's manual fixes, next to translation_uk.json (pipeline.py: journal, fix)."""
        return sorted(glob.glob(os.path.join(os.path.dirname(self.app.overrides_path(d)), PL.EDITS, '*.jsonl')))

    def journal(self, d):
        w = os.path.dirname(self.app.overrides_path(d)); fs = self.app.journal_files(d)
        return self.app.cached('journal:' + w, (tuple(fs),) + self.app.mtime(*fs), lambda: PL.journal(w))

    def my_role(self, d):
        """'coordinator' | 'editor' | 'translator' — yours in this game (pipeline.py role; a game that is not shared: coordinator)."""
        return PL.role(os.path.dirname(self.app.overrides_path(d)))

    def suggestions(self, d):
        w = os.path.dirname(self.app.overrides_path(d)); fs = self.app.journal_files(d)
        return self.app.cached('sugg:' + w, (tuple(fs),) + self.app.mtime(*fs), lambda: PL.suggestions(w))

    def sugg_decide(self, body):
        """An editor or the coordinator answers a translator's suggestion: accept = the line takes its text (an edit of yours that
        names it), reject = a row that says no. The suggester sees the answer in the line's history."""
        p = self.app.load_project(body.get('id', '')); d = p['dir']; key = str(body.get('k'))
        if self.app.my_role(d) == 'translator': raise ValueError('Пропозиції приймають редактор і координатор')
        x = next((x for x in self.app.suggestions(d).get(key, []) if x['ref'] == body.get('ref')), None)
        if not x: raise ValueError('Цієї пропозиції вже немає — мабуть, її хтось уже вирішив')
        if not body.get('accept'):
            PL.add_edits(os.path.dirname(self.app.overrides_path(d)), [{'id': key, 'kind': 'reject', 'ref': x['ref']}]); return {'ok': True}
        code, r = self.app.save_lines(d, [{'k': key, 'uk': x['new'], 'force': True, 'settle': True, 'accepted': x['ref']}])
        if code != 200: raise ValueError(r.get('error') or 'Не вдалося зберегти')
        return {'ok': True, 'unbuilt': self.app.unbuilt_edits(d)}

    def clashes(self, d):
        """key -> [the two versions] where two people edited a line at once: the latest edit did not start from the text of the
        edit before it (another person's). Editing the line again in Studio, from what is there now, settles it."""
        def run():
            last, out = {}, {}
            for x in self.app.journal(d):
                k, prev = x['id'], last.get(x['id'])
                if prev and prev['who'] != x['who'] and x.get('old', prev['new']) != prev['new'] and x['new'] != prev['new']:
                    out[k] = [{'by': prev.get('by') or prev['who'], 'uk': prev['new'], 't': prev.get('t', '')}, {'by': x.get('by') or x['who'], 'uk': x['new'], 't': x.get('t', '')}]
                else: out.pop(k, None)
                last[k] = x
            return out
        fs = self.app.journal_files(d); return self.app.cached('clash:' + d, (tuple(fs),) + self.app.mtime(*fs), run)

    def overrides_map(self, d):
        """The last word on lines, as merge applies it: overrides.json, then everyone's journals in time order."""
        p = self.app.overrides_path(d); fs = self.app.journal_files(d)
        def run():
            data = self.app.jload(p, None); out = {}
            if isinstance(data, dict): out = {str(k): {'uk': v, 'why': '', 'by': ''} for k, v in data.items()}
            if isinstance(data, list): out = {self.app.kid(x): {'uk': x.get('uk', ''), 'why': x.get('why', ''), 'by': ''} for x in data if self.app.kid(x) is not None}
            for x in self.app.journal(d): out[x['id']] = {'uk': x['new'], 'why': x.get('why') or '', 'by': x.get('by') or x['who'], 'src': x.get('src', '')}
            return out
        return self.app.cached('ov:' + p, (tuple(fs),) + self.app.mtime(p, *fs), run)

    def stage_notes(self, d):
        """key -> [{stage, uk, why}] from review_out / proof_out / gender_out."""
        files = []
        for folder, label in self.app.STAGE_DIRS:
            p = self.app.first(d, folder, 'work/' + folder)
            if p: files += [(f, label) for f in sorted(glob.glob(os.path.join(p, '*.json')))]
        def run():
            out = {}
            for f, label in files:
                for x in self.app.jload(f, []) or []:
                    if self.app.kid(x) is not None:
                        out.setdefault(self.app.kid(x), []).append({'stage': label, 'uk': x.get('uk', ''), 'why': x.get('why', '')})
            return out
        return self.app.cached('notes:' + d, self.app.mtime(*[f for f, _ in files]) if files else (0,), run)

    def edits_log(self, d):
        """key -> [{t, ts, id, old, new, by, who}]: people's edits in the editor — the old studio_edits.jsonl, then everyone's journal
        (fixes that Claude made with pipeline.py fix are not people's edits: they show as manual fixes)."""
        p = os.path.join(d, self.app.EDITS_LOG); fs = self.app.journal_files(d)
        def run():
            out = {}
            if os.path.exists(p):
                for line in open(p, encoding='utf-8'):
                    try: x = json.loads(line)
                    except ValueError: continue
                    out.setdefault(str(x.get('id')), []).append(x)
            for x in self.app.journal(d):
                if x.get('src') != 'claude': out.setdefault(x['id'], []).append(x)
            return out
        return self.app.cached('edits:' + p, (tuple(fs),) + self.app.mtime(p, *fs), run)

    def built(self, d): return self.app.jload(os.path.join(d, SH.BUILT), {}) or {}  # {build | test | pack: [start, end]}: what Studio itself has run

    def own_run(self, d, t, *kinds):
        """Were files changed at the moment t by Studio's own run, not by an agent?"""
        b = self.app.BUILDS.get(os.path.basename(d)) or {}
        return bool(b.get('on') and t >= b['t'] - 2 or abs(t - self.app.MERGED.get(d + '|own', 0)) < 2 or any(x[0] - 2 <= t <= x[1] + 2 for k, x in self.app.built(d).items() if not kinds or k in kinds))

    def built_at(self, d):
        """When the mod in the game was built from the translation: edits made later are not in it yet."""
        t, b = self.app.dir_mtime(d, 'build', 'mod_final'), self.app.built(d); mine = (b.get('build') or [0])[0]
        if not t and not mine:  # a game whose script builds elsewhere: by the files in the game
            try: return self.app.mod_time(self.app.load_project(os.path.basename(d))) or 0
            except (KeyError, OSError, ValueError): return 0
        return mine if self.app.own_run(d, t, 'build', 'test') else max(t, mine)

    def unbuilt_edits(self, d):
        b = self.app.built_at(d)
        return sum(1 for es in self.app.edits_log(d).values() if any(e.get('ts', 0) > b for e in es))

    def check_seen(self, d):
        """What the user called fine in «Перевірка» (check_ok.json)."""
        p = os.path.join(d, self.app.CHECK_OK)
        return self.app.cached('ok:' + p, self.app.mtime(p), lambda: self.app.jload(p, {}) or {})

    def warned(self, r, seen):
        """Problems of the line (variables, tags, line breaks, edge spaces) that nobody called fine."""
        return [x for x in self.app.problems(r['en'], r['uk']) if seen.get(f'tags|{r["id"]}|{x}') != self.app.crc(r['uk'])]

    def row_flags(self, r, ov, notes, mine, base, seen, cl=None, sg=None):
        k = r['id']
        return {'todo': not r['uk'].strip(), 'mine': k in mine, 'ov': k in ov, 'rev': k in notes,
                'warn': bool(self.app.warned(r, seen)), 'imp': k in base and base[k] != r['uk'], 'clash': k in (cl or {}), 'sugg': k in (sg or {})}

    def part_ids(self, d, part):
        """Keys of the lines of one part («Частини»)."""
        w = self.app.local_work(d); return {str(x.get('id', x.get('key'))) for x in TK.part_rows(w, part)} if w else set()

    def rows_query(self, pid, q='', flt='all', grp='', off=0, n=100, part=''):
        """part: only the lines of this part (b07, review2) or, for a check's key (review, proof, gender), all lines;
        «Змінені на перевірках» then means changed by that very check."""
        p = self.app.load_project(pid); d = p['dir']; pd = self.app.project_data(d)
        check = next((s[1] for s in TK.STAGES if s[0] in TK.CHECKED and (part == s[0] or re.fullmatch(s[4], part))), '')
        only = self.app.part_ids(d, part) if part and part not in TK.CHECKED else None
        ov, notes, mine, base, seen, cl, sg = self.app.overrides_map(d), self.app.stage_notes(d), self.app.edits_log(d), self.app.imported_map(d), self.app.check_seen(d), self.app.clashes(d), self.app.suggestions(d)
        out, total, counts, groups = select_rows(pd, q, flt, grp, off, n, part, check, only, notes,
            self.app.FILTERS, self.app.has_letters, self.app.row_group, lambda r, stage: self.app.row_flags(r, ov, stage, mine, base, seen, cl, sg))
        return {'rows': out, 'total': total, 'counts': counts, 'groups': sorted(groups.items(), key=lambda x: -x[1])[:80],
                'editable': bool(pd['tr_path']), 'draft': pd['draft'], 'unbuilt': self.app.unbuilt_edits(d), 'imported': bool(base),
                'file': os.path.relpath(pd['tr_path'], d) if pd['tr_path'] else None}

    def row_details(self, pid, key):
        p = self.app.load_project(pid); d = p['dir']; pd = self.app.project_data(d)
        i = pd['index'].get(key)
        if i is None: raise KeyError(key)
        r = pd['rows'][i]; u = r['unit'] or {}
        ctx = [[self.app.CTX_LABEL.get(k, k), ', '.join(map(str, v)) if isinstance(v, list) else str(v)] for k, v in u.items()
               if k not in self.app.NOT_CONTEXT and v not in (None, '', [])]
        hist = [{'stage': n['stage'], 'uk': n['uk'], 'why': n['why']} for n in self.app.stage_notes(d).get(key, [])]
        base = self.app.imported_map(d).get(key)
        if base is not None and base != r['uk']:  # someone else's translation this project started from
            au = next((s.get('author') for s in reversed(self.app.import_sources(d)) if s.get('author')), '')
            hist.insert(0, {'stage': 'Готовий переклад' + (f' ({au})' if au else ''), 'uk': base, 'why': 'до перевірки нашим конвеєром'})
        ov, mine = self.app.overrides_map(d).get(key), self.app.edits_log(d).get(key, [])
        if ov and not any(e.get('new') == ov['uk'] for e in mine):  # own edits are listed below, once
            hist.append({'stage': 'Ручне виправлення' + (f' ({ov["by"]}, через ШІ)' if ov.get('src') == 'claude' else f' ({ov["by"]})' if ov.get('by') else ''), 'uk': ov['uk'], 'why': ov['why']})
        me = PL.me()['id']
        w_ = os.path.dirname(self.app.overrides_path(d)); allj = PL.journal(w_, every=True); no = {x.get('ref') for x in allj if x['id'] == key and x.get('kind') == 'reject'}
        hist += [{'stage': f'Пропозицію {x.get("by") or x["who"]} відхилено', 'uk': x['new'], 'why': ''} for x in allj if x['id'] == key and x.get('kind') == 'suggest' and PL.ref(x) in no]
        hist += [{'stage': ('Ваша правка в ' + self.app.APP) if e.get('who', me) == me else f'Правка: {e.get("by") or e["who"]}', 'uk': e.get('new', ''),
                  'why': 'було: ' + (e.get('old') or '—'), 'old': e.get('old') or '', 't': e.get('t', '')} for e in mine]
        return {'id': key, 'en': r['en'], 'uk': r['uk'], 'group': self.app.row_group(r),
                'refs': [{'lang': l, 'label': self.app.REF_LABEL[l], 'text': u[l]} for l in self.app.REF_ORDER if u.get(l)],
                'ctx': ctx[:8], 'hints': self.app.hints(d, key, r['en'], r['uk']), 'history': hist, 'clash': self.app.clashes(d).get(key), 'role': self.app.my_role(d),
                'suggestions': [{'ref': x['ref'], 'by': x.get('by') or x['who'], 'uk': x['new'], 't': x.get('t', ''), 'mine': x['who'] == PL.me()['id']} for x in self.app.suggestions(d).get(key, [])],
                'editable': bool(pd['tr_path']), 'draft': pd['draft'] and not pd['tr_path']}

    def backup(self, d, *files):
        """Before the day's first edit: a copy of the translation files in <project>/studio_backup/<date>/ (the last 10 days kept)."""
        root = os.path.join(d, 'studio_backup'); day = os.path.join(root, time.strftime('%Y-%m-%d'))
        if os.path.isdir(day): return
        try:
            os.makedirs(day)
            for f in files:
                if os.path.exists(f): shutil.copy2(f, day)
            for old in sorted(x for x in os.listdir(root) if re.fullmatch(r'\d{4}-\d\d-\d\d', x))[:-10]:
                shutil.rmtree(os.path.join(root, old), ignore_errors=True)
        except OSError: self.app.log_error('backup')  # no room, no rights: the edit itself still goes on

    def save_lines(self, d, changes):
        """Writes the user's edits: this person's journal edits/<member>.jsonl, then translation_uk.json — all the lines in one go.
        changes: [{k, uk[, base][, force]}]. -> (http_code, payload): {'saved': [{id, old, new}], 'conflicts': {key: text now in the
        file}, 'problems': {key: [...]}}; the lines that could not be saved are skipped, the others are written."""
        tp = self.app.tr_path(d)
        if not tp: return 400, {'error': 'Переклад ще не зібрано (немає translation_uk.json) — редагувати можна після першого перекладу.'}
        suggest = self.app.my_role(d) == 'translator'  # a translator of a shared game suggests: the line stays as it is until an editor accepts
        with self.app.SAVE_LOCK:
            for _ in range(5):  # Claude's pipeline may rewrite translation_uk.json while we work: then start over
                mt = os.path.getmtime(tp); saved, conflicts, bad = [], {}, {}
                try:
                    with open(tp, encoding='utf-8-sig') as f: tr = json.load(f)
                except ValueError:  # half-written by the pipeline, or broken
                    time.sleep(0.3); tr = None; continue
                pd = self.app.project_data(d)
                tr_by = {self.app.kid(x): x for x in tr} if isinstance(tr, list) else {}
                for c in changes:
                    key, new = str(c['k']), c.get('uk', ''); item = tr_by.get(key)
                    cur = (tr.get(key, '') if isinstance(tr, dict) else (item or {}).get('uk', '')) or ''
                    if c.get('base') is not None and cur != c['base']: conflicts[key] = cur; continue
                    i = pd['index'].get(key); en = pd['rows'][i]['en'] if i is not None else ''
                    pr = self.app.problems(en, new)
                    if pr and not c.get('force'): bad[key] = pr; continue
                    if new == cur and not c.get('accepted'):
                        if c.get('settle') and not suggest: saved.append({'id': key, 'old': cur, 'new': new})  # «Лишити цю»: two people's versions, the one in place stays
                        continue
                    if suggest: saved.append({'id': key, 'old': cur, 'new': new, 'kind': 'suggest'}); continue
                    if isinstance(tr, dict): tr[key] = new
                    elif item is not None: item['uk'] = new
                    else: tr_by[key] = {'id': key, 'en': en, 'uk': new}; tr.append(tr_by[key])
                    saved.append({'id': key, 'old': cur, 'new': new, **({'accepted': c['accepted']} if c.get('accepted') else {})})
                if os.path.getmtime(tp) == mt: break
            else:
                if tr is None: return 500, {'error': 'translation_uk.json пошкоджений — правку не збережено. Попросіть ШІ виправити цей файл.'}
                return 500, {'error': 'translation_uk.json постійно змінюється (мабуть, ШІ саме збирає переклад) — спробуйте за хвилину.'}
            if saved:
                self.app.backup(d, tp)
                PL.add_edits(os.path.dirname(tp), saved)  # the journal first: a retry after a failed write must not see the line as "unchanged" and skip it
                if not suggest: PL.save(tp, tr)
        return 200, {'saved': saved, 'conflicts': conflicts, 'problems': bad}

    def save_row(self, body):
        """-> (http_code, payload). 409 = the line changed on disk meanwhile; 422 = checks failed (send force=true)."""
        d = self.app.load_project(body['id'])['dir']; key = str(body['k'])
        code, r = self.app.save_lines(d, [body])
        return save_result(code, r, key, lambda: self.app.unbuilt_edits(d))

    def replace_find(self, body):
        """Find and replace, the preview: [{id, en, old, new, bad}] — bad = problems the replacement would add to the line."""
        pd = self.app.project_data(self.app.load_project(body['id'])['dir']); find, repl, same_case = body.get('find') or '', body.get('repl') or '', bool(body.get('case'))
        if not find: raise ValueError('Що шукати?')
        rx = re.escape(find)
        if body.get('word'): rx = r"(?<![\w'’ʼ])" + rx + r"(?![\w'’ʼ])"
        rx = re.compile(rx, 0 if same_case else re.I)
        def sub(m):
            t = m.group(0); letters = [c for c in t if c.isalpha()]
            if same_case or not repl or not letters: return repl
            if len(letters) > 1 and all(c.isupper() for c in letters): return repl.upper()
            return repl[0].upper() + repl[1:] if letters[0].isupper() and find[0].islower() else repl
        out, total = [], 0
        for r in pd['rows']:
            new = rx.sub(sub, r['uk'])
            if new == r['uk']: continue
            total += 1
            if len(out) < self.app.REPLACE_MAX:
                was = self.app.problems(r['en'], r['uk'])
                out.append({'id': r['id'], 'en': r['en'][:300], 'old': r['uk'], 'new': new, 'bad': [x for x in self.app.problems(r['en'], new) if x not in was]
                            + ([] if new.strip() else ['Рядок стане порожнім'])})
        return {'items': out, 'total': total}

    def replace_apply(self, body):
        """items: [{k, base, uk}] — exactly what the user saw and ticked in the preview."""
        d = self.app.load_project(body['id'])['dir']
        code, r = self.app.save_lines(d, [{'k': x['k'], 'uk': str(x['uk']), 'base': str(x['base']), 'force': True} for x in body['items'][:self.app.REPLACE_MAX]])
        if code != 200: raise ValueError(r['error'])
        return {'saved': r['saved'], 'conflicts': len(r['conflicts']), 'unbuilt': self.app.unbuilt_edits(d)}
