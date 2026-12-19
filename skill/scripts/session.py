"""One stage — one Claude session: what the session does, when it is over and what the next one starts with.

  python -I session.py status <WORK>                 # which session is it now / next
  python -I session.py start  <WORK> <stage>         # first thing in a session; prints the instruction file to read
  python -I session.py end    <WORK> <stage> --done "що зроблено" [--open "що лишилося вирішити"] [--next <stage>]
        # last thing in a session: checks that nothing would be lost, then writes session.json — ЇҐЄ Studio shows the button
        # «Почати сесію …», and the new session gets this text in its first message.
        # --next: another order; the same stage = "go on in a fresh session" (context over ~200k tokens)
        # --force: the check is wrong, end anyway (say why in --open)

Stages: analysis -> translate -> review -> release;  hotfix — after a release;  import — somebody else's translation instead of translate.
session.json = {"now": {"stage", "t"} | null, "next": {"stage", "t", "done", "open"} | null}.  Decisions live in coord_notes.md, not here.
"""
import glob, json, os, sys, time

STAGES = {  # id: (name of the session, instruction file, what comes after)
    'analysis':  ('Аналіз і тестовий мод', 'stages/1-analysis.md', 'translate'),
    'translate': ('Глосарій і переклад', 'stages/2-translate.md', 'review'),
    'review':    ('Редактура, коректура, рід', 'stages/3-review.md', 'release'),
    'release':   ('Збірка й публікація', 'stages/4-release.md', None),
    'hotfix':    ('Хотфікс', 'stages/5-hotfix.md', None),
    'import':    ('Чужа готова локалізація', 'stages/import.md', 'review'),
}


def find(work, *names):
    """The first of these files in the project root or in work/ (older projects)."""
    return next((p for n in names for p in (os.path.join(work, n), os.path.join(work, 'work', n)) if os.path.exists(p)), None)


def read(p, default=None):
    try:
        with open(p, encoding='utf-8-sig') as f: return json.load(f)
    except (OSError, ValueError, TypeError): return default


def state(work):
    s = read(os.path.join(work, 'session.json'), {})
    return s if isinstance(s, dict) else {}


def write(work, s):
    p = os.path.join(work, 'session.json'); tmp = f'{p}.{os.getpid()}.tmp'
    with open(tmp, 'w', encoding='utf-8') as f: json.dump(s, f, ensure_ascii=False, indent=1)
    for _ in range(30):
        try: os.replace(tmp, p); return
        except PermissionError: time.sleep(0.1)  # ЇҐЄ Studio is reading it
    os.remove(tmp); sys.exit('session.json зайнятий іншою програмою — спробуйте ще раз')


def following(work):
    """The next session if one is waiting to be started: {"stage", "name", "file", "done", "open"}, else None."""
    n = state(work).get('next')
    if not isinstance(n, dict) or n.get('stage') not in STAGES: return None
    name, file, _ = STAGES[n['stage']]
    return {'stage': n['stage'], 'name': name, 'file': file, 'done': str(n.get('done') or ''), 'open': str(n.get('open') or '')}


def untranslated(work):
    """How many lines have no Ukrainian text, or None when there is no translation yet."""
    tr = read(find(work, 'translation_uk.json'))
    if tr is None: return None
    if isinstance(tr, list): tr = {str(x.get('id', x.get('key'))): x.get('uk') for x in tr if isinstance(x, dict)}
    units = read(find(work, 'units.json'), [])
    keys = [(str(u.get('key', u.get('id'))), u.get('en', '')) for u in units if isinstance(u, dict)] if isinstance(units, list) else []
    return sum(1 for k, en in keys if str(en).strip() and not str(tr.get(k) or '').strip()) if keys else sum(1 for v in tr.values() if not v)


def local_left(work):
    """Lines given to the local model (batches/bl*.json, translate_llm.py): (translated, all)."""
    ip, op = find(work, 'batches'), find(work, 'out'); done = total = 0
    for f in glob.glob(os.path.join(ip, 'bl*.json')) if ip else []:
        ids = {str(x.get('id')) for x in read(f, [])}; total += len(ids)
        if op: done += len(ids & {str(x.get('id')) for x in read(os.path.join(op, os.path.basename(f)), []) if str(x.get('uk') or '').strip()})
    return done, total


def guess(work):
    """The session a project without session.json needs."""
    if glob.glob(os.path.join(work, 'release_history', 'v*.json')): return 'hotfix'
    left = untranslated(work)
    if left == 0: return 'review'
    if find(work, 'import', 'imported_uk.json') and left is None: return 'import'
    return 'translate' if find(work, 'units.json') or left else 'analysis'


def missing(work, stage):
    """Why the session must not end yet (in plain Ukrainian)."""
    bad, s = [], state(work)
    notes = find(work, 'coord_notes.md'); began = (s.get('now') or {}).get('t', 0)
    if not notes or os.path.getmtime(notes) < began: bad.append('рішення цієї сесії не записано в work/coord_notes.md — наступна сесія про них не дізнається')
    for inp, out in {'translate': (('batches', 'out'),), 'import': (('batches', 'out'),),
                     'review': (('review', 'review_out'), ('proof', 'proof_out'), ('gender', 'gender_out'))}.get(stage, ()):
        ip, op = find(work, inp), find(work, out)
        todo = [os.path.basename(x) for x in glob.glob(os.path.join(ip, '*.json')) if not (op and os.path.exists(os.path.join(op, os.path.basename(x)))) and not os.path.basename(x).startswith('bl')] if ip else []
        if todo: bad.append(f'{inp}: не готові частини {", ".join(sorted(todo)[:6])}')
    if stage in ('translate', 'import') and (n := local_left(work))[0] < n[1]: bad.append(f'локальна модель переклала {n[0]} з {n[1]} рядків (кнопка в ЇҐЄ Studio, «Огляд»); решту — pipeline.py batches --missing --by claude')
    if stage == 'analysis' and not find(work, 'units.json', 'units_en.json'): bad.append('немає units.json — рядки гри не витягнуто')
    if stage in ('translate', 'import', 'review'):
        left = untranslated(work)
        if left is None: bad.append('немає translation_uk.json')
        elif left: bad.append(f'не перекладено рядків: {left}')
    if stage in ('release', 'hotfix') and not glob.glob(os.path.join(work, 'release_history', 'v*.json')): bad.append('немає знімка релізу (release_snapshot.py snapshot)')
    return bad


def main():
    sys.stdout.reconfigure(encoding='utf-8'); sys.stderr.reconfigure(encoding='utf-8'); a = sys.argv[1:]
    opt = lambda n: a[a.index(n) + 1] if n in a and a.index(n) + 1 < len(a) else ''
    if len(a) < 2 or a[0] not in ('status', 'start', 'end'): print(__doc__); return
    cmd, work = a[:2]
    if not os.path.isdir(work): sys.exit(f'Теки немає: {work}')
    s = state(work)
    if cmd == 'status':
        n, now = following(work), (s.get('now') or {}).get('stage')
        if now in STAGES: print(f'Зараз: сесія «{STAGES[now][0]}» ({now}) — {STAGES[now][1]}')
        if n: print(f'Наступна: сесія «{n["name"]}» ({n["stage"]}) — {n["file"]}\nЗроблено: {n["done"]}\nЛишилося вирішити: {n["open"] or "—"}')
        if now not in STAGES and not n: g = guess(work); print(f'session.json ще немає; за файлами проєкту потрібна сесія «{STAGES[g][0]}» ({g}) — {STAGES[g][1]}')
        return
    stage = a[2] if len(a) > 2 else ''
    if stage not in STAGES: sys.exit(f'Невідомий етап «{stage}». Є: {", ".join(STAGES)}')
    if cmd == 'start':
        write(work, {'now': {'stage': stage, 't': time.time()}, 'next': None})
        root = os.path.normpath(os.path.join(os.path.dirname(os.path.realpath(__file__)), '..', '..'))
        if os.path.normcase(root) != os.path.normcase(r'D:\UKRAINIZER'): print(f'На цьому комп\'ютері інструменти лежать у {root}: усюди, де в інструкціях стоїть D:\\UKRAINIZER, бери цей шлях.')
        print(f'Сесія «{STAGES[stage][0]}». Прочитай зараз: {os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", STAGES[stage][1]))}'); return
    nxt = opt('--next') or STAGES[stage][2]
    if nxt and nxt not in STAGES: sys.exit(f'Невідомий етап «{nxt}»')
    if not opt('--done'): sys.exit('Потрібно --done "що зроблено в цій сесії"')
    bad = [x for x in missing(work, stage) if nxt != stage or 'coord_notes' in x]  # going on with the same stage: unfinished parts are normal
    if bad and '--force' not in a: sys.exit('Сесію ще не можна завершити:\n' + '\n'.join('  - ' + x for x in bad))
    write(work, {'now': None, 'next': {'stage': nxt, 't': time.time(), 'done': opt('--done'), 'open': opt('--open')} if nxt else None})
    if nxt: print(f'Далі — сесія «{STAGES[nxt][0]}». Скажи користувачу: у ЇҐЄ Studio натиснути «Почати сесію «{STAGES[nxt][0]}»» («Огляд» або вкладка «Claude»); без Studio — /clear і «продовжуй українізацію».')
    else: print('Це була остання сесія. Далі — лише хотфікси.')


if __name__ == '__main__': main()
