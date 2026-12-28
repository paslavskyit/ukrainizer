"""One stage — one Claude session: what the session does, when it is over and what the next one starts with.

  python -I session.py status <WORK>                 # which session is it now / next
  python -I session.py start  <WORK> <stage>         # first thing in a session; prints the instruction file to read
  python -I session.py step   <WORK> <number> [--note "чекаю 3 перекладачів"]
        # at the beginning of every step of the stage (start prints the list): the user follows the steps in ЇҐЄ Studio
  python -I session.py end    <WORK> <stage> --done "що зроблено" [--open "що лишилося вирішити"] [--next <stage>]
        # last thing in a session: checks that nothing would be lost, then writes session.json — ЇҐЄ Studio shows the button
        # «Почати сесію …», and the new session gets this text in its first message.
        # --next: another order; the same stage = "go on in a fresh session" (context over ~200k tokens)
        # --force: the check is wrong, end anyway (say why in --open)

Stages: analysis -> translate -> review -> release;  hotfix — after a release;  import — somebody else's translation instead of translate.
session.json = {"now": {"stage", "t", "step", "note"} | null, "next": {"stage", "t", "done", "open"[, "step"]} | null}.  Decisions live in coord_notes.md, not here.
"""
import glob, json, os, sys, time
if (_here := os.path.dirname(os.path.abspath(__file__))) not in sys.path: sys.path.insert(0, _here)
import where  # noqa: E402

STAGES = {  # id: (name of the session, instruction file, what comes after)
    'analysis':  ('Аналіз і тестовий мод', 'stages/1-analysis.md', 'translate'),
    'translate': ('Глосарій і переклад', 'stages/2-translate.md', 'review'),
    'review':    ('Редактура, коректура, рід', 'stages/3-review.md', 'release'),
    'release':   ('Збірка й публікація', 'stages/4-release.md', None),
    'hotfix':    ('Хотфікс', 'stages/5-hotfix.md', None),
    'import':    ('Чужа готова локалізація', 'stages/import.md', 'review'),
}
STEPS = {  # what the user sees in ЇҐЄ Studio while the session goes on; the instruction files say how each is done
    'analysis':  ('Знайти тексти гри', 'Обсяг і вартість', 'Мови, рід, шрифти', 'Тестовий мод', 'Перевірка в грі'),
    'translate': ('Глосарій і персонажі', 'Аудит глосарія', 'Поділ на частини', 'Переклад', 'Збирання й перевірка рядків', 'Мод у грі'),
    'review':    ('Гумор і жанр', 'Русизми й граматика', 'Рід персонажів', 'Мод у грі'),
    'release':   ('Остання перевірка', 'Збірка й установлення', 'Архів і README', 'Обкладинка й тексти', 'Знімок версії'),
    'hotfix':    ('Що змінилося', 'Правки й перевірка', 'Збірка й установлення', 'Архів, тексти, знімок'),
    'import':    ('Витягнути чужі рядки', 'Зіставити з грою', 'Перевірити переклад', 'Перекласти відсутнє', 'Мод у грі'),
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


def current(work):
    """The session under way: {"stage", "name", "file", "t", "step": 1…, "note", "steps": [names]}, else None. step 0: an older session.json."""
    n = state(work).get('now')
    if not isinstance(n, dict) or n.get('stage') not in STAGES: return None
    name, file, _ = STAGES[n['stage']]; steps = STEPS[n['stage']]; k = n.get('step')
    return {'stage': n['stage'], 'name': name, 'file': file, 't': n.get('t') or 0, 'step': min(max(k, 1), len(steps)) if isinstance(k, int) else 0, 'note': str(n.get('note') or ''), 'steps': list(steps)}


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
    if stage in ('translate', 'import') and (n := local_left(work))[0] < n[1]: bad.append(f'локальна модель переклала {n[0]} з {n[1]} рядків (кнопка в ЇҐЄ Studio, вкладка «ШІ»); решту — pipeline.py batches --missing --by claude')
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
    if len(a) < 2 or a[0] not in ('status', 'start', 'step', 'end'): print(__doc__); return
    cmd, work = a[:2]
    if not os.path.isdir(work): sys.exit(f'Теки немає: {work}')
    s = state(work)
    if cmd == 'status':
        n, now = following(work), (s.get('now') or {}).get('stage')
        if now in STAGES: print(f'Зараз: сесія «{STAGES[now][0]}» ({now}) — {STAGES[now][1]}')
        if n: print(f'Наступна: сесія «{n["name"]}» ({n["stage"]}) — {n["file"]}\nЗроблено: {n["done"]}\nЛишилося вирішити: {n["open"] or "—"}')
        if now not in STAGES and not n: g = guess(work); print(f'session.json ще немає; за файлами проєкту потрібна сесія «{STAGES[g][0]}» ({g}) — {STAGES[g][1]}')
        return
    if cmd == 'step':
        c = current(work); k = a[2] if len(a) > 2 else ''
        if not c: sys.exit('Сесію етапу не розпочато: session.py start <WORK> <stage>')
        if not k.isdigit() or not 1 <= int(k) <= len(c['steps']): sys.exit('Кроки етапу: ' + '; '.join(f'{i}. {x}' for i, x in enumerate(c['steps'], 1)))
        write(work, {**s, 'now': {**s['now'], 'step': int(k), 'note': opt('--note')}}); print(f'Крок {k} з {len(c["steps"])}: {c["steps"][int(k) - 1]}'); return
    stage = a[2] if len(a) > 2 else ''
    if stage not in STAGES: sys.exit(f'Невідомий етап «{stage}». Є: {", ".join(STAGES)}')
    if cmd == 'start':
        k = next((x['step'] for x in (s.get('now'), s.get('next')) if isinstance(x, dict) and x.get('stage') == stage and x.get('step')), 1)  # the same stage goes on in a fresh session
        write(work, {'now': {'stage': stage, 't': time.time(), 'step': k, 'note': ''}, 'next': None})
        if n := where.note(): print(n)
        print(f'Сесія «{STAGES[stage][0]}». Прочитай зараз: {os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", STAGES[stage][1]))}')
        print('Кроки етапу бачить користувач у ЇҐЄ Studio. На початку кожного: session.py step <WORK> <номер> [--note "коротко, що саме зараз"]\n' + '\n'.join(f'  {i}. {x}{" ← звідси" if i == k > 1 else ""}' for i, x in enumerate(STEPS[stage], 1))); return
    nxt = opt('--next') or STAGES[stage][2]
    if nxt and nxt not in STAGES: sys.exit(f'Невідомий етап «{nxt}»')
    if not opt('--done'): sys.exit('Потрібно --done "що зроблено в цій сесії"')
    bad = [x for x in missing(work, stage) if nxt != stage or 'coord_notes' in x]  # going on with the same stage: unfinished parts are normal
    if bad and '--force' not in a: sys.exit('Сесію ще не можна завершити:\n' + '\n'.join('  - ' + x for x in bad))
    write(work, {'now': None, 'next': {'stage': nxt, 't': time.time(), 'done': opt('--done'), 'open': opt('--open'), **({'step': s['now']['step']} if nxt == stage and (s.get('now') or {}).get('step') else {})} if nxt else None})
    if nxt: print(f'Далі — сесія «{STAGES[nxt][0]}». Скажи користувачу: у ЇҐЄ Studio натиснути «Почати сесію «{STAGES[nxt][0]}»» («Огляд» або вкладка «ШІ»); без Studio — /clear і «продовжуй українізацію».')
    else: print('Це була остання сесія. Далі — лише хотфікси.')


if __name__ == '__main__': main()
