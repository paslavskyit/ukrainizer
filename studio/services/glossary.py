"""GlossaryService operations for Studio."""
import ast, bisect, collections, fnmatch, itertools, os, re
import terms as GTERMS


class GlossaryService:
    def __init__(self, app):
        self.app = app

    def rusisms(self, text):
        """Regexes from skill/scripts/rusisms.py (list P) — read from the script, so there is one list to maintain."""
        if not self.app._rus:
            try:
                for node in ast.parse(open(os.path.join(self.app.SKILL, 'scripts', 'rusisms.py'), encoding='utf-8').read()).body:
                    if isinstance(node, ast.Assign) and any(getattr(t, 'id', None) == 'P' for t in node.targets):
                        self.app._rus.extend((n, re.compile(rx, re.I)) for n, rx in ast.literal_eval(node.value))
            except Exception:
                self.app._rus.append(('', re.compile(r'(?!x)x')))
        out = []
        for name, rx in self.app._rus:
            for m in rx.finditer(text or ''):
                if name: out.append({'name': name, 'match': m.group(0)})
        return out[:12]

    def md_tables(self, path):
        """Rows of every markdown table: [(header_cells, cells)]."""
        out, lines = [], open(path, encoding='utf-8-sig').read().splitlines()
        i = 0
        while i < len(lines):
            if lines[i].lstrip().startswith('|') and i + 1 < len(lines) and re.match(r'^\s*\|\s*:?-{2,}', lines[i + 1]):
                head = self.app.md_cells(lines[i]); i += 2
                while i < len(lines) and lines[i].lstrip().startswith('|'):
                    c = self.app.md_cells(lines[i])
                    if len(c) >= 2 and any(c): out.append((head, c))
                    i += 1
                continue
            i += 1
        return out

    def row_matchers(self, cell, chars):
        """From the first cell of a glossary/characters row: key patterns, English terms, Ukrainian name stems."""
        keys = re.findall(r'`([^`]+)`', cell)
        text = re.sub(r'`[^`]*`', ' ', cell)
        keys += self.app.IDENT.findall(text); text = self.app.IDENT.sub(' ', text)
        text = re.sub(r'\([^)]*\)', ' ', text).split(' — ')[0]
        keys = [k.strip().lower() for k in keys if len(k.strip()) >= 4]
        en, uk = [], []
        for part in re.split(r'\s*/\s*|[,;:→]', text):
            part = part.strip(' .*"«»\'')
            if len(part) < 3: continue
            if re.search(r'[A-Za-z]', part):
                en.append(part)
                if chars: en += [w for w in re.findall(r"\b[A-ZÀ-Þ][\w'’-]{3,}", part) if w != part]
            elif chars:  # Ukrainian names (Norse lists characters in Ukrainian): match the stem in the translation
                uk += [w[:max(4, len(w) - 2)].lower() for w in re.findall(r"[А-ЯІЇЄҐ][а-яіїєґ'’ʼ-]{3,}", part)]
        en_rx = [re.compile(r'(?<![A-Za-z])' + re.escape(t) + r'(?:s|es)?(?![A-Za-z])', re.I) for t in dict.fromkeys(en)]
        uk_rx = [re.compile(r'(?<![А-Яа-яІіЇїЄєҐґ])' + re.escape(s), re.I) for s in dict.fromkeys(uk)]
        return keys, en_rx, uk_rx, [t.lower() for t in dict.fromkeys(en)]

    def hint_index(self, d):
        files = [(p, os.path.basename(p) == 'characters.md') for p in
                 (self.app.first(d, 'glossary.md', 'work/glossary.md'), self.app.first(d, 'characters.md', 'work/characters.md')) if p]
        def run():
            out = []
            for path, chars in files:
                for head, c in self.app.md_tables(path):
                    keys, en_rx, uk_rx, _ = self.app.row_matchers(c[0], chars)
                    if not (keys or en_rx or uk_rx): continue
                    text = ' · '.join(x for x in c if x)
                    if not chars and len(c) >= 2: text = c[0] + ' → ' + ' · '.join(x for x in c[1:] if x)
                    out.append({'kind': 'char' if chars else 'term', 'text': text[:400], 'keys': keys, 'en': en_rx, 'uk': uk_rx})
            return out
        return self.app.cached('hints:' + d, self.app.mtime(*[f for f, _ in files]) if files else (0,), run)

    def hints(self, d, key, en, uk):
        lk, out = key.lower(), []
        for h in self.app.hint_index(d):
            hit = any(fnmatch.fnmatchcase(lk, k) if '*' in k else lk == k or lk.startswith(k) for k in h['keys'])
            hit = hit or any(rx.search(en or '') for rx in h['en']) or any(rx.search(uk or '') for rx in h['uk'])
            if hit: out.append({'kind': h['kind'], 'text': h['text']})
        out.sort(key=lambda h: h['kind'] != 'char')
        return out[:14] + [{'kind': 'dict', 'text': GTERMS.line(e)} for e in GTERMS.find(en)[:6]]  # the project's own terms go first

    def gloss_path(self, d, kind, make=False):
        name = self.app.GLOSS[kind]; p = self.app.first(d, name, 'work/' + name)
        return p or (os.path.join(os.path.dirname(self.app.overrides_path(d)), name) if make else None)

    def gloss_parse(self, text):
        """-> [{title, level, line, text, tables: [{line, head, rows: [{line, cells}]}]}]; section 0 is what comes before the first heading."""
        lines = text.split('\n'); secs = [{'title': '', 'level': 0, 'line': -1, 'text': [], 'tables': []}]; i = 0
        while i < len(lines):
            l = lines[i]; m = re.match(r'^(#{1,6})\s+(.*)', l)
            if m: secs.append({'title': m.group(2).strip(), 'level': len(m.group(1)), 'line': i, 'text': [], 'tables': []}); i += 1; continue
            if l.lstrip().startswith('|') and i + 1 < len(lines) and self.app.TABLE_SEP.match(lines[i + 1]):
                t = {'line': i, 'head': self.app.md_cells(l), 'rows': []}; i += 2
                while i < len(lines) and lines[i].lstrip().startswith('|'): t['rows'].append({'line': i, 'cells': self.app.md_cells(lines[i])}); i += 1
                secs[-1]['tables'].append(t); secs[-1]['text'].append('\x00'); continue  # where the table stood among the notes
            secs[-1]['text'].append(l); i += 1
        for x in secs: x['text'] = '\n'.join(x['text']).replace('\x00', '').strip()
        return [x for x in secs if x['title'] or x['text'] or x['tables']]

    def one_text(self, rows):
        """All the English of a game as one lowercase text + where each line starts: a plain search in it is many times faster than a regex a line."""
        parts_ = [(r['en'] or '').lower() + '\n' for r in rows]; return ''.join(parts_), [0, *itertools.accumulate(map(len, parts_))]

    def term_use(self, rows, text, at, cells, chars):
        """How many lines of the game have the term, and how many of the translated ones do not have its Ukrainian form."""
        _, en_rx, uk_rx, words_ = self.app.row_matchers(cells[0], chars); near = set()
        if not en_rx: return None
        stems = uk_rx or [re.compile(r'(?<![А-Яа-яІіЇїЄєҐґ])' + re.escape(w[:max(4, len(w) - 2)].lower()), re.I)
                          for v in re.split(r'[/,;]', re.sub(r'\([^)]*\)|\*', ' ', cells[1] if len(cells) > 1 else '')) for w in re.findall(r"[А-Яа-яІіЇїЄєҐґ'’ʼ-]{3,}", v)[:1]]
        n = miss = 0
        for w in words_:
            i = text.find(w)
            while i >= 0: k = bisect.bisect_right(at, i) - 1; near.add(k); i = text.find(w, at[k + 1])
        for r in (rows[k] for k in near):
            if any(rx.search(r['en']) for rx in en_rx):
                n += 1
                if stems and r['uk'].strip() and not any(rx.search(r['uk']) for rx in stems): miss += 1
        return {'n': n, 'miss': miss if stems else None}

    def gloss_info(self, pid, kind):
        p = self.app.load_project(pid); d = p['dir']; f = self.app.gloss_path(d, kind); chars = kind == 'characters'
        if not f: return {'kind': kind, 'exists': False, 'sections': [], 'coord': self.app.is_coord(p), 'file': self.app.GLOSS[kind], 'proposals': self.app.proposals(d)}
        def run():
            text = open(f, encoding='utf-8-sig').read(); secs = self.app.gloss_parse(text); rows = self.app.project_data(d)['rows']; en, at = self.app.one_text(rows)
            for x in secs:
                for t in x['tables']:
                    for r in t['rows']: r['use'] = self.app.term_use(rows, en, at, r['cells'], chars) if r['cells'] and r['cells'][0] else None
            return {'kind': kind, 'exists': True, 'sections': secs, 'file': os.path.relpath(f, d).replace(os.sep, '/'), 'text': text, 'mtime': os.path.getmtime(f)}
        return {**self.app.cached('gloss:' + f, self.app.mtime(f) + self.app.pdata_src(d)[3], run), 'coord': self.app.is_coord(p), 'proposals': self.app.proposals(d)}

    def gloss_set(self, body):
        """One change of glossary.md / characters.md: a row (line + its text as the page saw it), a new row at the end of a table,
        a row removed, a new table, or the whole file as text. The coordinator's file in a shared game."""
        p = self.app.load_project(body.get('id', '')); d = p['dir']; kind = body.get('kind')
        if kind not in self.app.GLOSS: raise ValueError('Невідомий файл')
        if not self.app.is_coord(p): raise ValueError('Глосарій спільної гри змінює координатор — запропонуйте термін, і він його прийме')
        f = self.app.gloss_path(d, kind, make=True); op = body.get('op')
        text = open(f, encoding='utf-8-sig').read() if os.path.exists(f) else ''
        cell = lambda v: re.sub(r'\s+', ' ', str(v)).replace('|', '/').strip()
        row = lambda cs, n: '|' + '|'.join(f' {c} ' if c else ' ' for c in (list(map(cell, cs)) + [''] * n)[:max(n, len(cs))]) + '|'
        if op == 'text':
            if body.get('mtime') and os.path.exists(f) and abs(os.path.getmtime(f) - float(body['mtime'])) > 1e-3: return 409, {'error': f'{self.app.GLOSS[kind]} змінився, поки ви редагували (мабуть, ШІ). Перечитайте й повторіть.'}
            new = str(body.get('text') or '')
        else:
            ls = text.split('\n'); i = body.get('line'); cs = [cell(x) for x in body.get('cells') or []]
            if op in ('row', 'del', 'add') and (not isinstance(i, int) or not 0 <= i < len(ls) or ls[i] != body.get('base')):
                return 409, {'error': f'{self.app.GLOSS[kind]} змінився, поки ви редагували (мабуть, ШІ). Ось як він виглядає тепер — повторіть.'}
            if op in ('row', 'add', 'new') and not (cs and cs[0]): raise ValueError('Перша колонка не може бути порожньою')
            if op == 'row': ls[i] = row(cs, len(self.app.md_cells(ls[i])))
            elif op == 'del': del ls[i]
            elif op == 'add':  # i = the table's header line
                n, j = len(self.app.md_cells(ls[i])), i + 2
                while j < len(ls) and ls[j].lstrip().startswith('|'): j += 1
                ls.insert(j, row(cs, n))
            elif op == 'new':  # a new table at the end
                title = cell(body.get('title') or ('Персонажі' if kind == 'characters' else 'Терміни'))
                head = ['Персонаж', 'Українською', 'Рід', 'Примітка'] if kind == 'characters' else ['EN', 'UK', 'Примітка']
                ls = (text.rstrip('\n') + f'\n\n## {title}\n{row(head, 0)}\n|' + '---|' * len(head) + f'\n{row(cs, len(head))}\n').lstrip('\n').split('\n')
                if not text.strip(): ls = [f'# {"Персонажі" if kind == "characters" else "Глосарій"}: {p["title"]}', ''] + ls
            else: raise ValueError('Невідома дія')
            new = '\n'.join(ls)
        tmp = f + '.tmp'
        with open(tmp, 'w', encoding='utf-8', newline='\n') as fh: fh.write(new)
        os.replace(tmp, f); self.app.MERGED[f] = os.path.getmtime(f)  # Studio's own write: not the AI at work
        return 200, self.app.gloss_info(p['id'], kind)

    def dict_first(self, en):
        c = en.lstrip('"\'«(.-+ ')[:1].upper(); return c if 'A' <= c <= 'Z' else '#'

    def dict_find(self, q, off=0, n=100, own=False, letter='', section=''):
        """The video-game terms dictionary (terms.py) with own additions: entries whose English or Ukrainian has the words,
        or (no words) those of one letter (# — digits and signs) and/or one section; letters: how many terms each has."""
        ws = q.lower().split(); es = GTERMS.entries()
        hit = [e for e in es if (not own or e.get('own')) and (not section or e['section'] == section)
               and all(w in (e['en'] + ' ' + ' '.join(e['uk'])).lower() for w in ws) and (ws or not letter or self.app.dict_first(e['en']) == letter)]
        hit.sort(key=lambda e: (not e['en'].lower().startswith(ws[0]) if ws else 0, e['en'].lower()))
        return {'rows': hit[off:off + n], 'total': len(hit), 'off': off, 'all': len(es), 'own': sum(1 for e in es if e.get('own')),
                'sections': sorted({e['section'] for e in es if e['section']}),
                'letters': dict(collections.Counter(self.app.dict_first(e['en']) for e in es if not section or e['section'] == section))}

    def dict_set(self, body):
        """Add or correct a term in extra.csv; remove=True drops the own row (a corrected term returns to the dictionary's own)."""
        en = re.sub(r'\s+', ' ', str(body.get('en') or '')).strip(); orig = str(body.get('orig') or en).strip().lower()
        own = [e for e in GTERMS.read(GTERMS.EXTRA) if e['en'].lower() != orig]
        if not body.get('remove'):
            uk = [re.sub(r'\s+', ' ', str(x)).strip() for x in body.get('uk') or [] if str(x).strip()][:4]
            if not en or not uk: raise ValueError('Потрібні англійський термін і хоча б один переклад')
            if any(e['en'].lower() == en.lower() for e in own): raise ValueError(f'«{en}» у ваших доповненнях уже є')
            own.append({'en': en, 'uk': uk, 'section': str(body.get('section') or 'Мої доповнення').strip()[:80], 'about': str(body.get('about') or '').strip()[:2000]})
        GTERMS.save_own(sorted(own, key=lambda e: e['en'].lower())); return self.app.dict_find(en if not body.get('remove') else '')
