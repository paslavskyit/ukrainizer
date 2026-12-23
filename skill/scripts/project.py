"""The passport of a project (project.json) and the one format every NEW game uses ("format": 1).

  python -I project.py init  <WORK> --title "<game>" --game "<folder>" [--store steam] [--appid N] [--engine "..."]
  python -I project.py set   <WORK> <field> <value>      # e.g. mod_dir "Game/Content/Paks/~mods", build tools/build.py
  python -I project.py check <WORK>                      # what is wrong with the project's files; exit code 1 if anything is

Format 1 — all files in the project's root, one shape each:
  project.json         {"format": 1, "uid", "name", "title", "game_path", "store", "appid", "engine", "created",
                        "uid": this translation's own id ("7KQ2-M9XA", new_uid()): made once, never changed; a copy, a received
                        archive, a shared or backed-up folder keep it, so «the same translation» is told from «another translation
                        of the same game» (game_key: store + appid),
                        "mod_dir": where the mod is installed — relative to game_path, or %LOCALAPPDATA%/...,
                        "translator": "claude" | "mixed" | "local", "llm_provider" (providers.py; none = ollama) and "llm_model" — who translates, the user's choice in ЇҐЄ Studio,
                        "spoken": regex of key / cat / ctx / file — which lines are dialogue (for "mixed"),
                        "build": the script that builds and installs the mod, e.g. "tools/build.py", with arguments if it needs any.
                        ЇҐЄ Studio runs it itself (command()), so it takes two more: --install — copy the result into the game,
                        --test — «[ЇҐЄ] » before every original line instead of the translation; exit code 0 only when all went well}
  local.json           {"game_path", "translator", "llm_provider", "llm_model"} — this computer's part of the passport (LOCAL_KEYS):
                        wins over project.json, `set` writes these fields here, it is never handed to anyone else
  units.json           [{"key": "...", "en": "...", "pl"|"cs"|"ru": reference, ...context}]  — the original, in game order
  translation_uk.json  {"key": "українською"}      overrides.json  {"key": "українською"}  (older manual fixes, read only)
  edits/<member>.jsonl {"t", "ts", "id", "new", "old", "why", "by", "src"} per line — manual fixes, one file per person
  out/ review_out/ proof_out/ gender_out/ *.json   [{"id": key, "uk": "...", "why": "..."}]

Scripts of a game never contain paths of this computer. tools/*.py of a project in <repo>/games/<Name>_UA/ begin with:
  import os, sys
  W = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
  sys.path.insert(0, os.path.expanduser('~/.claude/skills/ukrainizer/scripts'))
  import project; P = project.load(W)      # P['game_path'], P['mod_dir'] are ready absolute paths

Projects without "format" are older: they work as they are and are neither checked nor converted.
"""
import glob, json, os, re, shlex, sys

if (_here := os.path.dirname(os.path.abspath(__file__))) not in sys.path: sys.path.insert(0, _here)
import pipeline as PL  # noqa: E402  (the same folder: python -I does not add it)

FORMAT = 1
ROWS = ('out', 'review_out', 'proof_out', 'gender_out')
ABS_PATH = re.compile(r'''["'](?:[A-Za-z]:[\\/]|\\\\\\\\)[^"'\n]*["']''')  # a quoted path of one computer in a script


def read(p):
    with open(p, encoding='utf-8-sig') as f: return json.load(f)


def write(p, data):
    tmp = f'{p}.{os.getpid()}.tmp'
    with open(tmp, 'w', encoding='utf-8') as f: json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, p)


def new_uid():
    import secrets
    s = ''.join(secrets.choice('ABCDEFGHJKLMNPQRSTUVWXYZ23456789') for _ in range(8)); return s[:4] + '-' + s[4:]


def game_key(p):
    """Which game a passport is about: 'steam:1234' / 'gog:...', else 'name:<letters of the name>'."""
    if str(p.get('appid') or '').strip(): return f'{str(p.get("store") or "").lower() or "store"}:{str(p["appid"]).strip()}'
    return 'name:' + re.sub(r'[^a-z0-9]', '', str(p.get('name') or p.get('title') or '').lower())


def is_new(work):
    """Does this folder hold a project of format 1 (or later)?"""
    try: p = read(os.path.join(work, 'project.json'))
    except (OSError, ValueError): return False
    return isinstance(p, dict) and isinstance(p.get('format'), int) and p['format'] >= FORMAT


def load(work):
    """The passport (local.json over project.json) with paths ready to use."""
    p = PL.with_local(read(os.path.join(work, 'project.json')), work); m = os.path.expandvars(str(p.get('mod_dir') or ''))
    p['dir'] = os.path.abspath(work)
    if m: p['mod_dir'] = os.path.normpath(m if os.path.isabs(m) else os.path.join(p['game_path'], m))
    return p


def command(work, p, test=False):
    """How to build the mod: [script, argument, ...] of the field «build»; --install and --test are added when the script knows them.
    Only a script of this project; ValueError says why there is nothing to run."""
    try: a = shlex.split(str(p.get('build') or '').replace('\\', '/'))
    except ValueError: a = [str(p.get('build'))]
    if not a: raise ValueError('у project.json не записано, чим збирати мод')
    f, root = os.path.realpath(os.path.join(work, a[0])), os.path.realpath(work)
    if os.path.isabs(a[0]) or not a[0].lower().endswith('.py') or not os.path.normcase(f).startswith(os.path.normcase(root) + os.sep) or not os.path.isfile(f):
        raise ValueError(f'скрипту збірки «{a[0]}» у проєкті немає')
    with open(f, encoding='utf-8-sig', errors='replace') as h: knows = set(re.findall(r'''["'](--install|--test)["']''', h.read()))
    if test and '--test' not in knows: raise ValueError('скрипт збірки не вміє робити тестовий мод')
    return [f] + a[1:] + [x for x in ('--install', '--test')[:2 if test else 1] if x in knows and x not in a]


def check(work):
    """-> [problem in plain Ukrainian]; [] for an older project or when everything is in order."""
    pj = os.path.join(work, 'project.json'); bad = []
    if not os.path.exists(pj): return []
    try: p = read(pj)
    except (OSError, ValueError): return ['project.json пошкоджений — його не вдається прочитати']
    if not isinstance(p, dict): return ['project.json має неправильний вигляд']
    if 'format' not in p: return []
    p = PL.with_local(p, work)
    if p['format'] != FORMAT: return [f'project.json: невідомий формат {p["format"]!r} — оновіть ЇҐЄ Studio']

    def get(name, kind, what):
        f = os.path.join(work, name)
        if not os.path.exists(f): return None
        try: x = read(f)
        except (OSError, ValueError): bad.append(f'{name} пошкоджений — його не вдається прочитати'); return None
        if not isinstance(x, kind): bad.append(f'{name}: має бути {what}'); return None
        return x

    # --- the passport
    for k in ('title', 'game_path'):
        if not isinstance(p.get(k), str) or not p[k].strip(): bad.append(f'project.json: не вказано «{k}»')
    if isinstance(p.get('game_path'), str) and p['game_path'].strip() and not os.path.isdir(p['game_path']):
        bad.append(f'Теки гри немає: {p["game_path"]} — вкажіть свою: project.py set <WORK> game_path "<тека>" (піде в local.json)')
    m, b = str(p.get('mod_dir') or ''), str(p.get('build') or '')
    if m and (re.match(r'[A-Za-z]:|[\\/]', m) or '..' in re.split(r'[\\/]', m)):
        bad.append('project.json: «mod_dir» має бути відносно теки гри або починатися з %LOCALAPPDATA%')
    if b:
        try: command(work, p)
        except ValueError as e: bad.append(f'project.json: {e}')

    # --- the lines
    units = get('units.json', list, 'список рядків'); keys = None
    if units is not None:
        if not all(isinstance(u, dict) and isinstance(u.get('key'), str) and isinstance(u.get('en'), str) for u in units):
            bad.append('units.json: у кожного рядка мають бути «key» та «en» (текст)')
        else:
            keys = {u['key'] for u in units}
            if len(keys) < len(units): bad.append(f'units.json: ключі повторюються ({len(units) - len(keys)})')
    get(PL.LOCAL, dict, 'таблиця полів цього комп\'ютера')
    for name in ('translation_uk.json', 'overrides.json'):
        t = get(name, dict, 'таблиця «ключ → текст»')
        if t is None: continue
        if not all(isinstance(v, str) for v in t.values()): bad.append(f'{name}: кожен переклад має бути текстом')
        if units is None and name[0] == 't' and not any(x.startswith('units.json') for x in bad): bad.append('Переклад є, а units.json з оригіналом немає')
        extra = [k for k in t if keys is not None and k not in keys]
        if extra: bad.append(f'{name}: ключів, яких немає в units.json: {len(extra)} (наприклад, {extra[0]})')
    for d in ROWS:
        for f in sorted(glob.glob(os.path.join(work, d, '*.json'))):
            name = f'{d}/{os.path.basename(f)}'; x = get(name, list, 'список рядків')
            if x is not None and not all(isinstance(r, dict) and isinstance(r.get('id'), str) and isinstance(r.get('uk'), str) for r in x):
                bad.append(f'{name}: у кожного рядка мають бути «id» та «uk» (текст)')

    # --- everything in its place, nothing tied to one computer
    for name in ('work/units.json', 'work/translation_uk.json', 'work/overrides.json', 'units_en.json'):
        if os.path.exists(os.path.join(work, name)): bad.append(f'{name}: має лежати в корені проєкту й зватися {"units.json" if "units" in name else os.path.basename(name)}')
    for f in sorted(glob.glob(os.path.join(work, 'tools', '*.py')) + glob.glob(os.path.join(work, 'rules.py'))):
        try:
            with open(f, encoding='utf-8-sig', errors='replace') as fh: hit = ABS_PATH.search('\n'.join(l for l in fh.read().splitlines() if not l.lstrip().startswith('#')))
        except OSError: continue
        if hit: bad.append(f'{os.path.relpath(f, work).replace(os.sep, "/")}: шлях цього комп\'ютера {hit.group(0)[:60]} — брати з project.json')
    return bad


def opt(a, name, default=''):
    return a[a.index(name) + 1] if name in a and a.index(name) + 1 < len(a) else default


def main():
    sys.stdout.reconfigure(encoding='utf-8'); a = sys.argv[1:]
    if len(a) < 2 or a[0] not in ('init', 'set', 'check'): print(__doc__); return
    cmd, work = a[:2]; pj = os.path.join(work, 'project.json')
    if cmd == 'init':
        if os.path.exists(pj): sys.exit('project.json уже є — доповніть його через set')
        os.makedirs(work, exist_ok=True); name = re.sub(r'_UA$', '', os.path.basename(os.path.abspath(work)))
        import time
        write(pj, {'format': FORMAT, 'uid': new_uid(), 'name': name, 'title': opt(a, '--title', name), 'game_path': opt(a, '--game'), 'store': opt(a, '--store'),
                   'appid': opt(a, '--appid'), 'engine': opt(a, '--engine'), 'created': time.strftime('%Y-%m-%d'), 'mod_dir': '', 'build': ''})
    elif cmd == 'set':
        if len(a) != 4: print(__doc__); return
        f = os.path.join(work, PL.LOCAL) if a[2] in PL.LOCAL_KEYS else pj  # this computer's fields go to local.json
        p = (read(f) if os.path.exists(f) else {}) if f != pj else read(pj); p[a[2]] = int(a[3]) if a[2] in ('words_en', 'format') else a[3]; write(f, p)
    if not os.path.exists(pj): sys.exit('project.json немає')
    bad = check(work); print('\n'.join('XX ' + x for x in bad) if bad else 'OK' if is_new(work) else 'OK (старий проєкт: формат не перевіряється)')
    sys.exit(1 if bad and cmd == 'check' else 0)


if __name__ == '__main__': main()
