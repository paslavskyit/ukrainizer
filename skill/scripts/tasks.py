"""The task board of a project: stage + part. What is done, who has taken which part, what is free, what waits.

  python -I tasks.py board <WORK>                          # every stage: its parts, who works on them, what is free
  python -I tasks.py take  <WORK> <part>... [--force]      # take parts for yourself (pipeline.py me); --force: someone else's
  python -I tasks.py take  <WORK> --next <stage> [N]       # the next N free parts of a stage (all when N is left out)
  python -I tasks.py drop  <WORK> <part>... [--force]      # give your parts back; --force: someone else's (they left)
  python -I tasks.py mine  <WORK>                          # your parts that are not done yet
  python -I tasks.py credits <WORK>                        # who did what, for the mod's README («Автори перекладу»)

A part is an input file: batches/b03.json (translate), review/review2.json, proof/proof1.json, gender/gender1.json; batches/bl*.json
are the model's (ЇҐЄ Studio runs them, nobody takes them). Done = the output with the same name in out/ review_out/ proof_out/
gender_out/ (a translator's output must have every line). A claim is claims/<part>.json {"who", "by", "t"}: one file per part,
so two people never write the same file. A claim that has seen no change of its output for STALE hours is free again.
In a shared game a translator (pipeline.py role) takes only translation parts; editing, proofreading and gender are for
editors and the coordinator.
WORK = the folder with units.json. Studio reads board() for «Прогрес» → «Частини».
"""
import glob, os, re, sys, time

if (_here := os.path.dirname(os.path.abspath(__file__))) not in sys.path: sys.path.insert(0, _here)
import pipeline as PL  # noqa: E402

STAGES = (  # key, title, input folder, output folder, part names, the stage it waits for
    ('translate', 'Переклад', 'batches', 'out', r'b\d+', None),
    ('local', 'Переклад моделлю', 'batches', 'out', r'bl\d+', None),
    ('review', 'Редактура', 'review', 'review_out', r'review\d+', 'translate'),
    ('proof', 'Коректура', 'proof', 'proof_out', r'proof\d+', 'review'),
    ('gender', 'Рід', 'gender', 'gender_out', r'gender\d+', 'proof'),
)
TAKE = ('translate', 'review', 'proof', 'gender')  # the model's parts are not taken by people
CHECKED = ('review', 'proof', 'gender')  # their outputs hold only the lines they corrected
CLAIMS = 'claims'
STALE = 12 * 3600


def part_rows(work, pid):
    """The input lines of one part; [] for a name that is not a part."""
    inp = next((s[2] for s in STAGES if re.fullmatch(s[4], pid)), None)
    return rows(os.path.join(work, inp, pid + '.json')) if inp else []


def rows(p):
    x = PL.soft_list(p)
    return [r for r in x if isinstance(r, dict) and r.get('id', r.get('key')) is not None]


def board(work, now=None):
    """[{key, title, wait, parts: [{id, stage, lines, words, state, who, by, t, mine, fixed, at}]}] — state: done | taken | partial | free | model.
    taken = someone's fresh claim (mine says whose); partial = an output without every line and nobody holds it;
    fixed = lines corrected: by this part of a check, or in a translation part by all the checks; at = when its output last changed."""
    now = now or time.time(); me = PL.me()['id']; out = []; ids_of, changed = {}, set()
    for key, title, inp, outp, pat, after in STAGES:
        parts = []
        for f in sorted(glob.glob(os.path.join(work, inp, '*.json')), key=PL.nat):
            pid = os.path.basename(f)[:-5]
            if not re.fullmatch(pat, pid): continue
            src, o = rows(f), os.path.join(work, outp, pid + '.json')
            ids = {str(r.get('id', r.get('key'))) for r in src}
            done_ids = {str(r.get('id')) for r in rows(o) if str(r.get('uk') or '').strip()} if os.path.exists(o) else set()
            done = os.path.exists(o) and (key not in ('translate', 'local') or ids <= done_ids)  # reviewers hand in only what they changed
            ids_of[pid] = ids
            c = PL.soft(os.path.join(work, CLAIMS, pid + '.json')); t = float(c['t']) if isinstance(c.get('t'), (int, float)) else 0.0
            beat = max(t, os.path.getmtime(o) if os.path.exists(o) else 0)
            held = bool(c.get('who')) and now - beat < STALE
            state = 'done' if done else 'model' if key == 'local' else 'taken' if held else 'partial' if os.path.exists(o) else 'free'
            parts.append({'id': pid, 'stage': key, 'lines': len(src), 'words': sum(len(str(r.get('en') or '').split()) for r in src),
                          'done_lines': len(ids & done_ids), 'state': state, 'who': str(c.get('who') or ''), 'by': str(c.get('by') or c.get('who') or ''),
                          't': t, 'mine': held and c.get('who') == me, 'stale': bool(c.get('who')) and not held and not done,
                          'fixed': len(ids & done_ids) if key in CHECKED else 0, 'at': os.path.getmtime(o) if os.path.exists(o) else 0})
        if key in CHECKED:  # every output, also the coordinator's own (review9_coord.json) that is nobody's part
            for f in glob.glob(os.path.join(work, outp, '*.json')): changed |= {str(r.get('id', r.get('key'))) for r in rows(f) if str(r.get('uk') or '').strip()}
        out.append({'key': key, 'title': title, 'parts': parts, 'after': after})
    for p in (p for s in out if s['key'] not in CHECKED for p in s['parts']): p['fixed'] = len(ids_of[p['id']] & changed)
    for s in out:  # a stage waits while the one before it has unfinished parts (or none yet, when it has no parts itself)
        prev = next((x for x in out if x['key'] == s['after']), None)
        s['wait'] = prev['title'] if prev and not s['parts'] and (not prev['parts'] or any(p['state'] != 'done' for p in prev['parts'])) else ''
    return out


def part_map(work): return {p['id']: p for s in board(work) for p in s['parts']}


def take(work, ids, force=False):
    """-> (taken, refused {id: why}). Your own claims are renewed."""
    m = PL.me(); ps = part_map(work); got, bad = [], {}; r = PL.role(work)
    for i in ids:
        i = os.path.basename(str(i)).removesuffix('.json'); p = ps.get(i)
        if not p: bad[i] = 'такої частини немає'; continue
        if p['stage'] not in TAKE: bad[i] = 'цю частину перекладає модель у ЇҐЄ Studio'; continue
        if p['state'] == 'done': bad[i] = 'уже готова'; continue
        if r == 'translator' and p['stage'] != 'translate': bad[i] = 'редактуру, коректуру й рід роблять редактори — ви перекладач'; continue
        if p['state'] == 'taken' and not p['mine'] and not force: bad[i] = f'її взяв(-ла) {p["by"]}'; continue
        PL.save(os.path.join(work, CLAIMS, i + '.json'), {'who': m['id'], 'by': m['name'], 't': time.time()}); got.append(i)
    return got, bad


def take_next(work, stage, n=None):
    s = next((x for x in board(work) if x['key'] == stage), None)
    if not s or stage not in TAKE: raise ValueError(f'Невідомий етап «{stage}». Є: {", ".join(TAKE)}')
    free = [p['id'] for p in s['parts'] if p['mine'] or p['state'] in ('free', 'partial')]
    return take(work, free[:n] if n else free)


def drop(work, ids, force=False):
    me = PL.me()['id']; gone, bad = [], {}
    for i in ids:
        i = os.path.basename(str(i)).removesuffix('.json'); f = os.path.join(work, CLAIMS, i + '.json'); c = PL.soft(f)
        if not c: bad[i] = 'її ніхто не брав'; continue
        if c.get('who') != me and not force: bad[i] = f'це частина {c.get("by") or c.get("who")}'; continue
        os.remove(f); gone.append(i)
    return gone, bad


def mine(work): return [p for s in board(work) for p in s['parts'] if p['mine'] and p['state'] != 'done']


def names(work):
    """member id -> name: members/<id>.json of a shared game, the journals' «by», and you."""
    out = {PL.me()['id']: PL.me()['name']}
    for d in (work, os.path.dirname(os.path.abspath(work))):
        for f in glob.glob(os.path.join(d, 'members', '*.json')): out[os.path.basename(f)[:-5]] = str(PL.soft(f).get('name') or os.path.basename(f)[:-5])
    for x in PL.journal(work, every=True): out.setdefault(x['who'], str(x.get('by') or x['who']))
    return out


def lead(work):
    """The coordinator's id (a game that is not shared: you)."""
    for d in (work, os.path.dirname(os.path.abspath(work))):
        if s := PL.soft(os.path.join(d, PL.LOCAL)).get('share'): return str(PL.soft(os.path.join(s, 'members.json')).get('coordinator') or PL.me()['id'])
    return PL.me()['id']


def credits(work):
    """Who did what: {member id: {name, translated (lines of the translation parts they held), edited (lines changed in their
    review / proof / gender parts), fixes (their edits in the editor), suggested (their suggestions an editor accepted)}}.
    A part nobody claimed is the coordinator's."""
    nm, boss, out, outdir = names(work), lead(work), {}, {x[0]: x[3] for x in STAGES}
    def add(who, k, n): out.setdefault(who, {'name': nm.get(who, who), 'translated': 0, 'edited': 0, 'fixes': 0, 'suggested': 0})[k] += n
    for s in board(work):
        for p in s['parts']:
            if p['state'] != 'done' or s['key'] == 'local': continue
            who = p['who'] or boss
            if s['key'] == 'translate': add(who, 'translated', p['lines'])
            else: add(who, 'edited', len(PL.soft_list(os.path.join(work, outdir[s['key']], p['id'] + '.json'))))
    rows = PL.journal(work, every=True); sugg = {PL.ref(x): x for x in rows if x.get('kind') == 'suggest'}
    for x in rows:
        if x.get('kind'): continue
        if x.get('accepted') in sugg: add(sugg[x['accepted']]['who'], 'suggested', 1)
        else: add(x['who'], 'fixes', 1)
    return {k: v for k, v in out.items() if any(v[x] for x in ('translated', 'edited', 'fixes', 'suggested'))}


def credits_md(work):
    """«## Автори перекладу» for the mod's README; '' while nothing is done."""
    c = list(credits(work).values()); n = lambda v: f'{v:,}'.replace(',', ' ')
    def line(title, key, unit):
        xs = sorted((v for v in c if v[key]), key=lambda v: -v[key])
        return f'- {title}: ' + ', '.join(f'{v["name"]} ({n(v[key])} {unit})' for v in xs) if xs else ''
    ls = [line('Переклад', 'translated', 'рядків'), line('Редактура, коректура, рід', 'edited', 'правок'),
          line('Виправлення в редакторі', 'fixes', 'рядків'), line('Прийняті пропозиції', 'suggested', 'рядків')]
    return '## Автори перекладу\n' + '\n'.join(x for x in ls if x) if any(ls) else ''


STATE = {'done': 'готово', 'taken': 'у роботі', 'partial': 'почато, вільна', 'free': 'вільна', 'model': 'модель'}


def show(work):
    for s in board(work):
        if not s['parts']:
            if s['wait']: print(f'{s["title"]}: чекає на «{s["wait"]}»')
            continue
        done = sum(p['state'] == 'done' for p in s['parts'])
        print(f'{s["title"]}: готово {done} з {len(s["parts"])}')
        for p in s['parts']:
            if p['state'] == 'done': continue
            who = f' — {p["by"]}' + (' (ви)' if p['mine'] else '') if p['state'] == 'taken' else f' (покинув(-ла) {p["by"]})' if p['stale'] else ''
            print(f'  {p["id"]:10} {p["lines"]:5} рядків {p["words"]:6} слів  {STATE[p["state"]]}{who}')


def main():
    sys.stdout.reconfigure(encoding='utf-8'); a = sys.argv[1:]
    if len(a) < 2 or a[0] not in ('board', 'take', 'drop', 'mine', 'credits'): print(__doc__); return
    cmd, work = a[0], a[1]; force = '--force' in a; rest = [x for x in a[2:] if x != '--force']
    if not os.path.isfile(os.path.join(work, 'units.json')): sys.exit(f'{work}: немає units.json — WORK має бути текою з ним')
    if cmd == 'board': return show(work)
    if cmd == 'credits': print(credits_md(work) or 'Ще нічого не зроблено'); return
    if cmd == 'mine':
        ps = mine(work); print('\n'.join(f'{p["id"]} ({p["stage"]}, {p["lines"]} рядків)' for p in ps) or 'Незавершених частин у вас немає'); return
    if cmd == 'take' and rest[:1] == ['--next']:
        if len(rest) < 2: sys.exit('Який етап? --next translate|review|proof|gender [N]')
        try: got, bad = take_next(work, rest[1], int(rest[2]) if len(rest) > 2 else None)
        except ValueError as e: sys.exit(str(e))
    else: got, bad = (take if cmd == 'take' else drop)(work, rest, force)
    if got: print(('Ваші частини: ' if cmd == 'take' else 'Звільнено: ') + ', '.join(got))
    elif cmd == 'take' and not bad: print('Вільних частин немає')
    for i, why in bad.items(): print(f'  {i}: {why}')
    sys.exit(1 if bad else 0)


if __name__ == '__main__': main()
