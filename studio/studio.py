"""Українізатор Studio — local project manager for game localizations (ukrainizer skill).

Run:  pythonw studio.py      (or start_studio.bat) -> opens an app window (Edge --app) on http://127.0.0.1:8765
Only stdlib. Listens on 127.0.0.1 only; every API call needs the per-run token embedded in the page.
Projects = folders ROOT/*_UA (ROOT = parent of this folder) with an optional project.json.
"""
import glob, html, json, os, re, secrets, subprocess, sys, threading, time, webbrowser, zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SKILL = os.path.join(ROOT, 'skill')  # skill folder of the repo (setup links ~/.claude/skills/ukrainizer here)
if not os.path.isfile(os.path.join(SKILL, 'SKILL.md')):
    SKILL = os.path.expanduser('~/.claude/skills/ukrainizer')
PORT = 8765
TOKEN = secrets.token_urlsafe(18)
STEAM = r'C:\Program Files (x86)\Steam'
LIBCACHE = os.path.join(STEAM, 'appcache', 'librarycache')
EPIC_MANIFESTS = r'C:\ProgramData\Epic\EpicGamesLauncher\Data\Manifests'
EDGE = [r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe', r'C:\Program Files\Microsoft\Edge\Application\msedge.exe']
FORBIDDEN = {'.bat', '.cmd', '.exe', '.ps1', '.vbs', '.msi', '.scr', '.zip', '.7z', '.rar'}
RELEASE_TEXTS = [('nexus_description.txt', 'Nexus'), ('steam_guide.txt', 'Посібник Steam'),
                 ('telegram_post.txt', 'Telegram'), ('discord_post.md', 'Discord')]
LANGS = {'en', 'pl', 'ru', 'uk', 'de', 'fr', 'es', 'it', 'cs', 'pt', 'br-pt', 'pt-br', 'ja', 'jp', 'zh', 'zh-chs', 'zh-cht',
         'ko', 'tr', 'hu', 'nl', 'sv', 'es-latam', 'english', 'polish', 'russian', 'ukrainian', 'german', 'french', 'spanish',
         'italian', 'czech', 'japanese', 'chinese', 'korean', 'turkish'}
LANG_NORM = {'english': 'en', 'polish': 'pl', 'russian': 'ru', 'ukrainian': 'uk', 'german': 'de', 'french': 'fr', 'spanish': 'es',
             'italian': 'it', 'czech': 'cs', 'japanese': 'ja', 'jp': 'ja', 'chinese': 'zh', 'korean': 'ko', 'turkish': 'tr',
             'pt-br': 'br-pt'}

if sys.stdout is None: sys.stdout = open(os.devnull, 'w')
if sys.stderr is None: sys.stderr = open(os.path.join(HERE, 'studio.log'), 'a', encoding='utf-8')
_cache, _last_ping = {}, [time.time(), False]


# ---------------------------------------------------------------- helpers
def jload(p, default=None):
    try:
        return json.load(open(p, encoding='utf-8-sig'))
    except Exception:
        return default


def jsave(p, d):
    json.dump(d, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)


def cached(key, mt, fn):
    hit = _cache.get(key)
    if hit and hit[0] == mt: return hit[1]
    val = fn(); _cache[key] = (mt, val); return val


def mtime(*paths):
    return tuple(os.path.getmtime(p) if p and os.path.exists(p) else 0 for p in paths)


def words(s): return len(str(s).split())


def has_letters(s): return bool(re.search(r'[A-Za-zÀ-ÿ]{2,}', str(s)))


def vdf_pairs(text): return re.findall(r'"([^"]+)"\s+"([^"]*)"', text)


# ---------------------------------------------------------------- installed games
def steam_games():
    libs = [STEAM]
    vdf = os.path.join(STEAM, 'steamapps', 'libraryfolders.vdf')
    if os.path.exists(vdf):
        libs += [v.replace('\\\\', '\\') for k, v in vdf_pairs(open(vdf, encoding='utf-8', errors='replace').read()) if k == 'path']
    out, seen = [], set()
    for lib in dict.fromkeys(libs):
        for acf in glob.glob(os.path.join(lib, 'steamapps', 'appmanifest_*.acf')):
            d = dict(vdf_pairs(open(acf, encoding='utf-8', errors='replace').read()))
            appid = d.get('appid')
            if not appid or appid in seen or appid == '228980': continue
            seen.add(appid)
            path = os.path.join(lib, 'steamapps', 'common', d.get('installdir', ''))
            if os.path.isdir(path):
                out.append({'store': 'steam', 'appid': appid, 'title': d.get('name', appid), 'path': path, 'build': d.get('buildid', '')})
    return out


def epic_games():
    out = []
    for f in glob.glob(os.path.join(EPIC_MANIFESTS, '*.item')):
        d = jload(f, {})
        if d.get('InstallLocation') and os.path.isdir(d['InstallLocation']):
            out.append({'store': 'epic', 'appid': d.get('CatalogItemId', ''), 'title': d.get('DisplayName', ''),
                        'path': d['InstallLocation'], 'build': d.get('AppVersionString', '')})
    return out


def installed_games():
    return cached('games', int(time.time() // 60), lambda: steam_games() + epic_games())


def steam_art(appid):
    """Paths of Steam library images for an app (new cache layout keeps them in hashed sub-folders)."""
    base = os.path.join(LIBCACHE, str(appid))
    found = {}
    if os.path.isdir(base):
        for dp, _, fs in os.walk(base):
            for f in fs: found.setdefault(f.lower(), os.path.join(dp, f))
    pick = lambda *names: next((found[n] for n in names if n in found), None)
    return {'portrait': pick('library_600x900_2x.jpg', 'library_600x900.jpg', 'library_capsule.jpg'),
            'hero': pick('library_hero.jpg'), 'logo': pick('logo.png'),
            'header': pick('library_header.jpg', 'header.jpg')}


def current_build(p):
    for g in installed_games():
        if os.path.normcase(os.path.normpath(g['path'])) == os.path.normcase(os.path.normpath(p.get('game_path', ''))):
            return g['build']
    return ''


# ---------------------------------------------------------------- game scan
def walk_limited(root, depth=5, limit=40000):
    n = 0; root = os.path.normpath(root); base = root.count(os.sep)
    for dp, dns, fns in os.walk(root):
        if dp.count(os.sep) - base >= depth: dns[:] = []
        dns[:] = [d for d in dns if not d.startswith('.') and d.lower() not in ('__pycache__', 'redist', '_commonredist', 'directx')]
        for f in fns:
            n += 1
            if n > limit: return
            yield dp, f


def detect_engine(path):
    ev = []
    def g(*pats): return [x for pat in pats for x in glob.glob(os.path.join(path, pat))]
    if g('data.win', '*/data.win'):
        return 'GameMaker', ['data.win']
    paks = g('*/Content/Paks/*.pak', '*/Content/Paks/*.utoc', 'Content/Paks/*.pak')
    if paks or g('Engine/Binaries'):
        io = any(p.endswith('.utoc') for p in paks)
        ev.append(f'{len(paks)} архівів у Content/Paks' + (' (IoStore .utoc)' if io else ''))
        if g('*/Content/Paks/*Articy*', '*/Content/Articy*'): ev.append('Articy')
        return ('Unreal Engine 5 / 4.26+' if io else 'Unreal Engine 4'), ev
    if g('UnityPlayer.dll', '*_Data/globalgamemanagers', '*_Data/data.unity3d'):
        ver = ''
        for f in g('*_Data/globalgamemanagers', '*_Data/data.unity3d', '*_Data/mainData'):
            try:
                m = re.search(rb'(20\d\d|6000)\.\d+\.\d+[abfp]\d+', open(f, 'rb').read(4096))
                if m: ver = m.group(0).decode(); break
            except OSError: pass
        ev.append('IL2CPP' if g('GameAssembly.dll') else 'Mono')
        return ('Unity ' + ver).strip(), ev
    if g('*.pck'): return 'Godot', ['.pck']
    if g('renpy', 'game/*.rpa'): return "Ren'Py", ['renpy']
    if g('www/js/rpg_core.js', 'js/rmmz_core.js'): return 'RPG Maker MV/MZ', ['js/rpg_core']
    if g('Game.rgss3a'): return 'RPG Maker VX Ace', ['Game.rgss3a']
    return 'Невідомо', ['потрібна розвідка']


def scan_game(path):
    def run():
        engine, ev = detect_engine(path)
        langs, fonts, loc_files = set(), 0, []
        for dp, f in walk_limited(path):
            low = f.lower(); ext = os.path.splitext(low)[1]
            if ext in ('.ttf', '.otf', '.ufont', '.fnt'): fonts += 1
            rel = os.path.relpath(os.path.join(dp, f), path).lower().replace('\\', '/')
            if re.search(r'locali[sz]|/lang|locale|i18n|/text/|strings', '/' + rel):
                stem = os.path.splitext(low)[0]
                whole = [t for t in (stem, stem.replace('locale_', ''), stem.split('_')[-1]) if t in LANGS]
                toks = whole or [t for t in re.split(r'[_. ]', stem) + rel.split('/')[:-1] if t in LANGS]
                for tok in toks: langs.add(LANG_NORM.get(tok, tok))
                if ext in ('.json', '.csv', '.txt', '.xml', '.po', '.loc', '.locres', '.tsv'): loc_files.append(rel)
        return {'engine': engine, 'evidence': ev, 'langs': sorted(langs), 'fonts': fonts, 'loc_files': loc_files[:30]}
    return cached('scan:' + path, int(time.time() // 300), run)


def quick_source_words(path):
    """English word count when the game keeps texts in plain locale files (e.g. GameMaker locale_en.json)."""
    sys.path.insert(0, os.path.join(SKILL, 'scripts'))
    for f in glob.glob(os.path.join(path, '*', 'locale_en.json')) + glob.glob(os.path.join(path, 'Localization', '*en*.json')):
        try:
            import gm_locale
            vals = gm_locale.values(gm_locale.Locale(f).text)
            return sum(words(v) for v in vals.values() if has_letters(v)), len(vals), os.path.relpath(f, path)
        except Exception:
            continue
    return None


# ---------------------------------------------------------------- projects
def project_dirs():
    return sorted(d for d in glob.glob(os.path.join(ROOT, '*_UA')) if os.path.isdir(d))


def first(d, *names):
    for n in names:
        p = os.path.join(d, n)
        if os.path.exists(p): return p
    return None


def load_project(pid):
    d = os.path.join(ROOT, pid)
    if not os.path.isdir(d) or os.path.dirname(os.path.abspath(d)) != os.path.abspath(ROOT): raise KeyError(pid)
    p = jload(os.path.join(d, 'project.json'), {}) or {}
    p.setdefault('name', pid[:-3]); p.setdefault('title', p['name']); p['id'] = pid; p['dir'] = d
    if not p.get('game_path'):  # infer from installed games by name
        key = re.sub(r'[^a-z0-9]', '', p['name'].lower())
        for gm in installed_games():
            if key and key in re.sub(r'[^a-z0-9]', '', (gm['title'] + gm['path']).lower()):
                p.update({'game_path': gm['path'], 'store': gm['store'], 'appid': gm['appid'], 'title': gm['title']}); break
    return p


def load_strings(d):
    tr_p = first(d, 'translation_uk.json', 'work/translation_uk.json')
    un_p = first(d, 'work/units.json', 'units.json', 'units_en.json')
    def run():
        tr = jload(tr_p) if tr_p else None; un = jload(un_p) if un_p else None
        rows = []
        if isinstance(tr, list) and tr and isinstance(tr[0], dict) and 'en' in tr[0]:
            rows = [{'id': str(x.get('id', x.get('key'))), 'en': x.get('en', ''), 'uk': x.get('uk', '') or ''} for x in tr]
        elif isinstance(un, list):
            m = tr if isinstance(tr, dict) else {}
            rows = [{'id': str(x.get('key', x.get('id'))), 'en': x.get('en', ''), 'uk': m.get(str(x.get('key', x.get('id'))), '') or ''} for x in un]
        elif isinstance(tr, dict):
            rows = [{'id': str(k), 'en': '', 'uk': v or ''} for k, v in tr.items()]
        return rows
    return cached('strings:' + d, mtime(tr_p, un_p), run)


def stage_ids(d, folder):
    p = first(d, folder, 'work/' + folder)
    if not p: return None
    files = glob.glob(os.path.join(p, '*.json'))
    def run():
        ids = set()
        for f in files:
            for x in jload(f, []) or []:
                if isinstance(x, dict) and 'id' in x: ids.add(str(x['id']))
        return ids
    return cached('stage:' + p, mtime(*files) if files else (0,), run) if files else None


def group_of(k):
    if k.isdigit(): return 'Усі рядки'
    head = re.split(r'[|/.:]', k)[0]
    return (re.sub(r'[\d_\-]+[A-Za-z]?$', '', head) or head)[:28]


def stats(p):
    d = p['dir']; rows = load_strings(d)
    src = [r for r in rows if has_letters(r['en'])] if any(r['en'] for r in rows) else rows
    tot_w = sum(words(r['en']) for r in src) if any(r['en'] for r in rows) else 0
    tr_w = sum(words(r['en']) for r in src if r['uk'].strip())
    stages = {}
    for key, folder in (('edit', 'review_out'), ('proof', 'proof_out'), ('gender', 'gender_out')):
        ids = stage_ids(d, folder)
        stages[key] = None if ids is None else len(ids)
    groups = {}
    for r in src:
        g = groups.setdefault(group_of(r['id']), {'name': group_of(r['id']), 'lines': 0, 'words': 0, 'tr_words': 0})
        w = words(r['en']); g['lines'] += 1; g['words'] += w; g['tr_words'] += w if r['uk'].strip() else 0
    gl = sorted(groups.values(), key=lambda g: -g['words'])
    if len(gl) > 40:
        rest = {'name': 'Інше', 'lines': 0, 'words': 0, 'tr_words': 0}
        for g in gl[39:]:
            for k in ('lines', 'words', 'tr_words'): rest[k] += g[k]
        gl = gl[:39] + [rest]
    return {'lines': len(src), 'words': tot_w, 'tr_lines': sum(1 for r in src if r['uk'].strip()), 'tr_words': tr_w,
            'uk_words': sum(words(r['uk']) for r in rows), 'stages': stages, 'groups': gl, 'has_source': bool(tot_w)}


PARTS = [('translate', 'batches', 'out'), ('edit', 'review', 'review_out'), ('proof', 'proof', 'proof_out'), ('gender', 'gender', 'gender_out')]
STAGES = [('recon', 'Розвідка'), ('test_mod', 'Тестовий мод'), ('glossary', 'Глосарій'), ('translate', 'Переклад'),
          ('edit', 'Редактура'), ('proof', 'Коректура'), ('gender', 'Чоловічі й жіночі форми'), ('release', 'Реліз')]
STAGE_LABEL = dict(STAGES) | {'audit': 'Аудит глосарія', 'build': 'Збірка мода', 'fonts': 'Шрифти', 'idle': 'Очікування'}
LIVE_SEC = 150


def parts(d):
    """Per pipeline stage: input part files (batches/, review/ ...) vs finished outputs with the same name."""
    res = {}
    for key, inp, out in PARTS:
        ip = first(d, inp, 'work/' + inp); op = first(d, out, 'work/' + out)
        ins = glob.glob(os.path.join(ip, '*.json')) if ip else []
        outs = glob.glob(os.path.join(op, '*.json')) if op else []
        names = {os.path.basename(x) for x in ins}
        done = sum(1 for o in outs if os.path.basename(o) in names) if names else len(outs)
        res[key] = {'done': done, 'total': len(ins), 'last': max((os.path.getmtime(x) for x in ins + outs), default=0)}
    return res


def dir_mtime(d, *names):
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


def pipeline(p, st, pr=None, act=None):
    d = p['dir']; rel = release_info(p); pr = pr or parts(d)
    def has(*names): return any(first(d, n) for n in names)
    tr_pct = st['tr_words'] / st['words'] if st['words'] else (1.0 if st['tr_lines'] else 0)
    order = [k for k, _ in STAGES]; later_started = {}
    started = {'recon': bool(p.get('game_path')), 'test_mod': has('mod_test', 'build', 'test_legacy'),
               'glossary': has('glossary.md', 'work/glossary.md'), 'release': bool(rel['packages']),
               'translate': pr['translate']['total'] > 0 or st['tr_lines'] > 0}
    for k in ('edit', 'proof', 'gender'): started[k] = pr[k]['total'] > 0
    for i, k in enumerate(order): later_started[k] = any(started.get(x) for x in order[i + 1:])
    live_stage = act['stage'] if act and act.get('live') else None
    out = []
    for k, name in STAGES:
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
        if live_stage == k: item['state'] = 'active'
        out.append(item)
    if live_stage and live_stage not in order:  # e.g. build / audit / fonts: mark the next unfinished step as active
        nxt = next((x for x in out if x['state'] != 'done'), None)
        if nxt: nxt['state'] = 'active'
    return out


# ---------------------------------------------------------------- live activity (Claude Code sessions + files + status.json)
_prompt_cache = {}


def first_prompt(f):
    """First real user prompt of a Claude Code transcript (system reminders / memory stripped)."""
    if f in _prompt_cache: return _prompt_cache[f]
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
    if t: _prompt_cache[f] = t.lower()
    return t.lower()


def project_sessions(p):
    keys = [p['dir'].lower(), p['id'].lower()]
    gp = p.get('game_path') or ''
    if gp: keys += [gp.lower().rstrip('\\/'), os.path.basename(gp.rstrip('\\/')).lower()]
    out = []
    for f in glob.glob(os.path.expanduser('~/.claude/projects/*/*.jsonl')):
        fp = first_prompt(f)
        if fp and any(k and len(k) > 3 and k in fp for k in keys): out.append(f)
    return out


def claude_activity(p):
    ss = project_sessions(p)
    if not ss: return None
    f = max(ss, key=os.path.getmtime); now = time.time()
    subs = glob.glob(os.path.join(os.path.splitext(f)[0], 'subagents', '*.jsonl'))
    return {'session': os.path.basename(f)[:8], 'age': now - os.path.getmtime(f),
            'agents_active': sum(1 for s in subs if now - os.path.getmtime(s) < 90), 'agents_total': len(subs)}


def activity(pid):
    p = load_project(pid); d = p['dir']; now = time.time(); pr = parts(d)
    stj = jload(os.path.join(d, 'status.json'), None); st_age = None
    if isinstance(stj, dict):
        try: st_age = now - os.path.getmtime(os.path.join(d, 'status.json'))
        except OSError: pass
    ca = claude_activity(p)
    file_last = max([v['last'] for v in pr.values()] + [dir_mtime(d, 'build', 'mod_test', 'fonts', 'extract', 'translation_uk.json',
                                                                  'work', 'glossary.md', 'release')])
    ages = [a for a in (ca and ca['age'], st_age, now - file_last if file_last else None) if a is not None]
    age = min(ages) if ages else None
    live = bool(age is not None and age < LIVE_SEC)
    a = {'live': live, 'age': age, 'agents_active': ca['agents_active'] if ca else 0, 'agents_total': ca['agents_total'] if ca else 0,
         'session': ca['session'] if ca else None, 'stage': None, 'label': '', 'done': None, 'total': None, 'note': ''}
    if isinstance(stj, dict) and st_age is not None and st_age < 1800 and stj.get('stage') not in (None, 'idle', 'done'):
        a.update(stage=stj['stage'], label=stj.get('label') or STAGE_LABEL.get(stj['stage'], stj['stage']),
                 done=stj.get('done'), total=stj.get('total'), note=stj.get('note') or '')
    else:
        open_parts = [(v['last'], k) for k, v in pr.items() if v['total'] and v['done'] < v['total']]
        if open_parts:
            k = max(open_parts)[1]; a.update(stage=k, label=STAGE_LABEL[k], done=pr[k]['done'], total=pr[k]['total'])
        elif live:
            translated = pr['translate']['total'] > 0 or first(d, 'translation_uk.json', 'work/translation_uk.json')
            cands = [(dir_mtime(d, 'build', 'mod_test'), 'build' if translated else 'test_mod'),
                     (dir_mtime(d, 'fonts'), 'build' if translated else 'test_mod'),
                     (dir_mtime(d, 'extract', 'tools', 'bin', 'dl', 'legacy', 'project.json'), 'recon'),
                     (dir_mtime(d, 'release'), 'release'), (dir_mtime(d, 'glossary.md', 'characters.md'), 'glossary')]
            cands = [c for c in cands if c[0] > 0]
            key = max(cands)[1] if cands else 'recon'
            a.update(stage=key, label=STAGE_LABEL[key])
    return a, pr, p


def activity_full(pid):
    a, pr, p = activity(pid)
    return {'activity': a, 'pipeline': pipeline(p, stats(p), pr, a)}


def activity_all():
    def run():
        res = {}
        for d in project_dirs():
            try:
                a, _, _ = activity(os.path.basename(d))
                res[os.path.basename(d)] = {k: a[k] for k in ('live', 'label', 'done', 'total', 'agents_active', 'age', 'stage')}
            except Exception:
                pass
        return res
    return cached('act_all', int(time.time() // 3), run)


def images(p):
    d = p['dir']; art = steam_art(p['appid']) if p.get('store') == 'steam' and p.get('appid') else {}
    def best(*pats):
        for pat in pats:
            hits = sorted(glob.glob(os.path.join(d, pat)))
            if hits: return hits[0]
    ua = best('release/cover_1920x1080.jpg', 'release/cover_1920x1080.png', 'cover/cover_1920x1080.jpg', 'cover/cover_uk.png')
    return {'portrait': art.get('portrait') or best('release/cover_616x353.jpg', 'cover/*.jpg'),
            'hero': art.get('hero') or best('cover/library_hero.jpg', 'prev_bg.jpg', 'release/cover_1920x1080.jpg', 'cover/*.jpg'),
            'logo': art.get('logo') or best('cover/logo.png'), 'ua_cover': ua,
            'ua_small': best('release/cover_616x353.jpg', 'cover/cover_616x353.jpg')}


def release_info(p):
    d = os.path.join(p['dir'], 'release')
    if not os.path.isdir(d): return {'dir': None, 'packages': [], 'texts': [], 'covers': []}
    return cached('rel:' + d, tuple(sorted((e.name, e.stat().st_mtime) for e in os.scandir(d))), lambda: _release_info(d))


def _release_info(d):
    out = {'dir': d, 'packages': [], 'texts': [], 'covers': []}
    for z in sorted(glob.glob(os.path.join(d, '*.zip')), key=os.path.getmtime, reverse=True):
        pk = {'name': os.path.basename(z), 'size': os.path.getsize(z), 'mtime': os.path.getmtime(z), 'ok': False,
              'forbidden': [], 'readme': False, 'files': 0, 'version': '', 'game_version': '', 'build': ''}
        try:
            with zipfile.ZipFile(z) as zf:
                pk['ok'] = zf.testzip() is None; names = zf.namelist(); pk['files'] = len(names)
                pk['forbidden'] = [n for n in names if os.path.splitext(n.lower())[1] in FORBIDDEN]
                rd = [n for n in names if n.lower().endswith('readme_ua_en.txt')]
                if rd:
                    pk['readme'] = True; t = zf.read(rd[0]).decode('utf-8-sig', 'replace')
                    m = re.search(r'Version:\s*([\w.]+)', t); pk['version'] = m.group(1) if m else ''
                    m = re.search(r'Game version:\s*([^\r\n]+)', t); pk['game_version'] = m.group(1).strip() if m else ''
                    m = re.search(r'build\s+(\d+)', t); pk['build'] = m.group(1) if m else ''
        except (zipfile.BadZipFile, OSError):
            pass
        out['packages'].append(pk)
    for f, label in RELEASE_TEXTS:
        fp = os.path.join(d, f); t = open(fp, encoding='utf-8-sig').read() if os.path.exists(fp) else ''
        out['texts'].append({'file': f, 'label': label, 'exists': bool(t), 'links': 'twitch.tv/tarasavg' in t and 'send.monobank.ua' in t})
    out['covers'] = [os.path.join(d, f) for f in ('cover_1920x1080.jpg', 'cover_616x353.jpg') if os.path.exists(os.path.join(d, f))]
    return out


def summary(pid):
    p = load_project(pid); st = stats(p); rel = release_info(p)
    pct = st['tr_words'] / st['words'] if st['words'] else (1.0 if st['tr_lines'] else 0)
    status = (f"Реліз {rel['packages'][0]['version'] or ''}".strip() if rel['packages'] else
              f'Переклад {pct:.0%}' if st['tr_lines'] else 'Новий')
    return {'id': pid, 'name': p['name'], 'title': p['title'], 'status': status, 'img': images(p)['portrait'],
            'engine': p.get('engine') or ''}


def details(pid):
    p = load_project(pid); st = stats(p); scan = scan_game(p['game_path']) if p.get('game_path') and os.path.isdir(p['game_path']) else None
    if scan and not p.get('engine'): p['engine'] = scan['engine']
    rel = release_info(p); build = current_build(p); act, pr, _ = activity(pid)
    for pk in rel['packages']:
        pk['outdated'] = bool(pk['build'] and build and pk['build'] != build)
    src_words = st['words']
    we = p.get('words_en')  # written by the skill after reconnaissance: int, or a dict per text file
    if not src_words and we:
        src_words = we if isinstance(we, int) else we.get('total') or sum(
            v for k, v in we.items() if isinstance(v, int) and 'unique' not in k.lower() and k.lower() != 'legal')
        st['quick'] = {'words': src_words, 'lines': 0, 'file': 'project.json (розвідка)'}
    if not src_words and p.get('game_path'):
        q = quick_source_words(p['game_path'])
        if q: src_words = q[0]; st['quick'] = {'words': q[0], 'lines': q[1], 'file': q[2]}
    return {'project': {k: v for k, v in p.items()}, 'stats': st, 'scan': scan, 'pipeline': pipeline(p, st, pr, act), 'images': images(p),
            'release': rel, 'build': build, 'source_words': src_words, 'activity': act,
            'claude': f'Використай скіл ukrainizer для гри «{p["title"]}» ({p.get("game_path", "шлях не вказано")}). '
                      f'Робоча тека проєкту: {p["dir"]}.'}


def search(pid, q, limit=150):
    p = load_project(pid); rows = load_strings(p['dir']); q = q.strip().lower(); out = []
    for r in rows:
        if not q or q in r['en'].lower() or q in r['uk'].lower() or q in r['id'].lower():
            out.append(r)
            if len(out) >= limit: break
    return out


def create(body):
    gp = body.get('game_path', '').strip().strip('"')
    if not gp or not os.path.isdir(gp): raise ValueError('Тека гри не існує')
    name = re.sub(r'[^A-Za-z0-9]', '', body.get('name') or os.path.basename(gp)) or 'Game'
    name = name[0].upper() + name[1:]
    pid = name + '_UA'; n = 2
    while os.path.exists(os.path.join(ROOT, pid)): pid = f'{name}{n}_UA'; n += 1
    d = os.path.join(ROOT, pid); os.makedirs(d)
    eng, _ = detect_engine(gp)
    jsave(os.path.join(d, 'project.json'), {'name': name, 'title': body.get('title') or name, 'game_path': gp,
          'store': body.get('store', ''), 'appid': body.get('appid', ''), 'engine': eng,
          'created': time.strftime('%Y-%m-%d')})
    return pid


def pick_folder():
    ps = ("Add-Type -AssemblyName System.Windows.Forms;"
          "$o=New-Object System.Windows.Forms.Form -Property @{TopMost=$true};"
          "$f=New-Object System.Windows.Forms.FolderBrowserDialog;$f.Description='Оберіть теку з грою';"
          "[Console]::OutputEncoding=[Text.Encoding]::UTF8;if($f.ShowDialog($o) -eq 'OK'){$f.SelectedPath}")
    r = subprocess.run(['powershell', '-NoProfile', '-STA', '-Command', ps], capture_output=True, timeout=600,
                       creationflags=0x08000000)
    return r.stdout.decode('utf-8', 'replace').strip()


def run_script(args, timeout=600):
    r = subprocess.run([sys.executable, '-I'] + args, capture_output=True, timeout=timeout, creationflags=0x08000000,
                       env={**os.environ, 'PYTHONIOENCODING': 'utf-8'})
    return (r.stdout or b'').decode('utf-8', 'replace') + (r.stderr or b'').decode('utf-8', 'replace')


def estimate(pid, cx):
    p = load_project(pid); d = details(pid); w = d['source_words']
    if not w: return 'Обсяг тексту ще невідомий — Claude порахує його на етапі розвідки.'
    return run_script([os.path.join(SKILL, 'scripts', 'cost_estimate.py'), 'estimate', str(w), '--complexity', cx])


def actual_sessions(pid):
    p = load_project(pid); out = []
    for f in project_sessions(p):
        txt = cached('actual:' + f, mtime(f), lambda: run_script([os.path.join(SKILL, 'scripts', 'cost_estimate.py'), 'actual', f]))
        m = re.search(r'РАЗОМ.*?\$\s*([\d.]+)', txt)
        out.append({'session': os.path.basename(f)[:8], 'date': time.strftime('%Y-%m-%d', time.localtime(os.path.getmtime(f))),
                    'usd': float(m.group(1)) if m else None, 'report': txt})
    return out


def allowed_path(path):
    path = os.path.normcase(os.path.abspath(path))
    roots = [ROOT, LIBCACHE] + [load_project(os.path.basename(d)).get('game_path', '') for d in project_dirs()]
    return any(r and path.startswith(os.path.normcase(os.path.abspath(r)) + os.sep) for r in roots)


# ---------------------------------------------------------------- HTTP
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def send(self, code, body, ctype='application/json; charset=utf-8', cache=False):
        if not isinstance(body, (bytes, bytearray)):
            body = json.dumps(body, ensure_ascii=False).encode('utf-8') if ctype.startswith('application/json') else str(body).encode()
        self.send_response(code); self.send_header('Content-Type', ctype); self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'max-age=3600' if cache else 'no-store'); self.end_headers(); self.wfile.write(body)

    def guard(self, q):
        host = (self.headers.get('Host') or '').split(':')[0]
        if host not in ('127.0.0.1', 'localhost'): self.send(403, {'error': 'host'}); return False
        if q.get('t', [''])[0] != TOKEN and self.headers.get('X-Token') != TOKEN: self.send(403, {'error': 'token'}); return False
        return True

    def do_GET(self):
        u = urlparse(self.path); q = parse_qs(u.query); a = lambda k, dflt='': q.get(k, [dflt])[0]
        if u.path in ('/', '/index.html'):
            page = open(os.path.join(HERE, 'index.html'), encoding='utf-8').read().replace('__TOKEN__', TOKEN)
            return self.send(200, page.encode('utf-8'), 'text/html; charset=utf-8')
        if not self.guard(q): return
        try:
            if u.path == '/img':
                p = a('p')
                if os.path.splitext(p.lower())[1] not in ('.jpg', '.jpeg', '.png', '.webp') or not allowed_path(p) or not os.path.exists(p):
                    return self.send(404, {'error': 'no image'})
                return self.send(200, open(p, 'rb').read(), 'image/png' if p.lower().endswith('.png') else 'image/jpeg', cache=True)
            if u.path == '/api/projects': return self.send(200, [summary(os.path.basename(d)) for d in project_dirs()])
            if u.path == '/api/project': return self.send(200, details(a('id')))
            if u.path == '/api/strings': return self.send(200, search(a('id'), a('q')))
            if u.path == '/api/games':
                have = {os.path.normcase(load_project(os.path.basename(d)).get('game_path', '')) for d in project_dirs()}
                gs = []
                for g_ in installed_games():
                    art = steam_art(g_['appid']) if g_['store'] == 'steam' else {}
                    gs.append({**g_, 'img': art.get('portrait') or art.get('header'), 'has_project': os.path.normcase(g_['path']) in have})
                return self.send(200, sorted(gs, key=lambda x: x['title'].lower()))
            if u.path == '/api/activity': return self.send(200, activity_full(a('id')))
            if u.path == '/api/activity_all': return self.send(200, activity_all())
            if u.path == '/api/estimate': return self.send(200, {'text': estimate(a('id'), a('cx', 'medium'))})
            if u.path == '/api/actual': return self.send(200, actual_sessions(a('id')))
            if u.path == '/api/quota':
                return self.send(200, {'text': run_script([os.path.join(SKILL, 'scripts', 'cost_estimate.py'), 'quota'])})
            if u.path == '/api/text':
                p = load_project(a('id')); f = a('file')
                if f not in dict(RELEASE_TEXTS): return self.send(404, {'error': 'file'})
                fp = os.path.join(p['dir'], 'release', f)
                return self.send(200, {'text': open(fp, encoding='utf-8-sig').read() if os.path.exists(fp) else ''})
            if u.path == '/api/ping': _last_ping[:] = [time.time(), True]; return self.send(200, {'ok': True})
            self.send(404, {'error': 'not found'})
        except KeyError as e: self.send(404, {'error': f'проєкт {e} не знайдено'})
        except Exception as e: self.send(500, {'error': f'{type(e).__name__}: {e}'})

    def do_POST(self):
        u = urlparse(self.path); q = parse_qs(u.query)
        if not self.guard(q): return
        n = int(self.headers.get('Content-Length') or 0); body = json.loads(self.rfile.read(n) or b'{}')
        try:
            if u.path == '/api/create': return self.send(200, {'id': create(body)})
            if u.path == '/api/pick_folder': return self.send(200, {'path': pick_folder()})
            if u.path == '/api/open':
                p = load_project(body['id']); target = {'game': p.get('game_path'), 'project': p['dir'],
                                                        'release': os.path.join(p['dir'], 'release')}.get(body.get('what'))
                if target and os.path.isdir(target): os.startfile(target); return self.send(200, {'ok': True})
                return self.send(404, {'error': 'Теки немає'})
            if u.path == '/api/quit':
                self.send(200, {'ok': True}); threading.Thread(target=lambda: (time.sleep(0.3), os._exit(0))).start(); return
            self.send(404, {'error': 'not found'})
        except Exception as e: self.send(400, {'error': str(e)})


def watchdog():
    while True:
        time.sleep(15)
        if _last_ping[1] and time.time() - _last_ping[0] > 120: os._exit(0)


def open_window(url):
    edge = next((e for e in EDGE if os.path.exists(e)), None)
    if edge: subprocess.Popen([edge, f'--app={url}', '--window-size=1440,920'], creationflags=0x08000000)
    else: webbrowser.open(url)


def main():
    port = int(sys.argv[sys.argv.index('--port') + 1]) if '--port' in sys.argv else PORT
    window = '--no-window' not in sys.argv
    try:
        srv = ThreadingHTTPServer(('127.0.0.1', port), H)
    except OSError:  # already running -> just show it (never for service starts)
        if window: open_window(f'http://127.0.0.1:{port}/')
        return
    threading.Thread(target=watchdog, daemon=True).start()
    if window: open_window(f'http://127.0.0.1:{port}/')
    srv.serve_forever()


if __name__ == '__main__':
    main()
