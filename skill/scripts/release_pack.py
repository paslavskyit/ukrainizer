"""The archive of the next version without an agent: the previous release is the pattern, the files come from the installed mod.

  python -I release_pack.py plan <WORK> <version>                      # what goes in and what stands in the way (JSON)
  python -I release_pack.py pack <WORK> <version> --uk uk.txt --en en.txt [--build <game build>]
                                                                       # uk.txt / en.txt: «Що нового» / "What's new", one change a line

pack writes release/<Name>_Ukrainian_v<version>.zip with the same paths as the last archive (mod files as they stand in the game,
other files from the last archive), README_UA_EN.txt with the new version, game build and «ЩО НОВОГО» / "WHAT'S NEW", puts the
changes on top of release/nexus_changelog.txt, corrects the version in nexus_description.txt and saves the snapshot of the release.
Nothing is written when something is wrong: a file is missing, the mod in the game is the one already released, the README is unusual.
"""
import glob, json, os, re, sys, textwrap, time, zipfile, zlib

if (_here := os.path.dirname(os.path.abspath(__file__))) not in sys.path: sys.path.insert(0, _here)
import project as PROJ  # noqa: E402
import release_snapshot as R  # noqa: E402

ZIP = re.compile(r'^(.*_v)(\d+(?:\.\d+)*)\.zip$')
VERSION = re.compile(r'^(.*Версія / Version: *)(\S+)( *)', re.M)
GAME = re.compile(r'^.*Гра / Game(?: version)?:.*$', re.M)
SIDES = (('uk', 'ЩО НОВОГО', 'Версія', 'ВСТАНОВЛЕННЯ', 'Перший випуск.'), ('en', "WHAT'S NEW", 'Version', 'INSTALL', 'First release.'))
DOCS = {'.txt', '.md', '.pdf'}


def archives(d):
    """[(version, path)] of the releases, the oldest first."""
    out = [(m[2], f) for f in glob.glob(os.path.join(d, 'release', '*.zip')) if (m := ZIP.match(os.path.basename(f)))]
    return sorted(out, key=lambda x: R.vkey(x[0]))


def roots(p):
    """Where the paths of an archive may start: the game folder, then the folders above mod_dir (mods that live outside the game)."""
    out = [p['game_path']] if p.get('game_path') else []; m = str(p.get('mod_dir') or '')
    if m and os.path.isabs(m) and not os.path.normcase(m).startswith(os.path.normcase(p.get('game_path') or '\0')):
        while os.path.dirname(m) != m and len(out) < 8: out.append(m); m = os.path.dirname(m)
    return out + ([os.environ['LOCALAPPDATA']] if os.environ.get('LOCALAPPDATA') else [])


def ours(p, path):
    """Only files of the game and of the mod may go into an archive: its list of files and mod_dir may have come from another person."""
    g = p.get('game_path') or ''; la = os.environ.get('LOCALAPPDATA'); f = os.path.normcase(os.path.realpath(path))
    own = [g, str(p.get('mod_dir') or '')] + ([os.path.join(la, os.path.basename(os.path.normpath(g)))] if la and g else [])
    inside = lambda x, o: x.startswith(os.path.normcase(os.path.realpath(o)).rstrip(os.sep) + os.sep)
    if la and inside(f, os.path.join(la, 'YiGeYe')): return False  # Studio's own settings and API keys, whatever mod_dir says
    return any(os.path.isabs(o) and inside(f, o) and not (la and inside(os.path.normcase(os.path.realpath(la)) + os.sep, o)) for o in own)  # nor a folder that holds everybody's settings


def crc(path):
    c = 0
    with open(path, 'rb') as f:
        while b := f.read(1 << 20): c = zlib.crc32(b, c)
    return c


def lines(text): return [x for x in (re.sub(r'^\s*[-–—•*]\s*', '', l).strip() for l in str(text or '').splitlines()) if x]


def readme(text, ver, notes, build='', first=False):
    """README_UA_EN.txt of the next version. Raises ValueError when it is not laid out as our READMEs are."""
    t = text.replace('\r\n', '\n'); m = VERSION.search(t)
    if not m: raise ValueError('у README немає рядка «Версія / Version: …»')
    old = m[2]; t = t[:m.start()] + m[1] + ver + ' ' * max(1 if m[3] else 0, len(m[3]) + len(old) - len(ver)) + t[m.end():]
    if build and (g := GAME.search(t)) and (b := re.search(r'(build |збірка )(\d+)', g[0])) and b[2] != str(build): t = re.sub(rf'(build |збірка ){b[2]}\b', rf'\g<1>{build}', t)
    for k, head, word, before, was in SIDES:
        L = t.split('\n'); at = {x.strip(): i for i, x in reversed(list(enumerate(L)))}
        new = [f'  {word} {ver}'] + [w for x in notes[k] for w in textwrap.wrap(x, 72, initial_indent='  - ', subsequent_indent='    ', break_long_words=False, break_on_hyphens=False)] + ['']
        if head in at: L[at[head] + 1:at[head] + 1] = new
        elif before in at: L[at[before]:at[before]] = [head] + new + ([f'  {word} {old}', f'  - {was}', ''] if first else [])
        else: raise ValueError(f'у README немає ні розділу «{head}», ні «{before}»')
        t = '\n'.join(L)
    return t


def plan(d, ver, rebuild=False):
    """rebuild: the mod will be built anew first, so the one in the game may still be the released one.
    {version, old, name, files: [(path in the archive, source file | 'old' | 'readme')], problems, notes}"""
    p = PROJ.load(d); have = archives(d); out = {'version': ver, 'old': '', 'name': '', 'files': [], 'problems': [], 'notes': []}; bad = out['problems'].append
    if not have: bad('ще немає жодного релізу: перший готує ШІ'); return out
    old, last = have[-1]; name = ZIP.match(os.path.basename(last))[1] + ver + '.zip'; out.update(old=old, name=name, last=last)
    if R.vkey(ver) <= R.vkey(old): bad(f'версія {ver} не новіша за {old}')
    if os.path.exists(os.path.join(d, 'release', name)): bad(f'архів {name} уже є')
    if not p.get('game_path') or not os.path.isdir(p['game_path']): bad('теки гри немає на цьому комп\'ютері'); return out
    lost, same, mods = [], not rebuild, set()
    try: z = zipfile.ZipFile(last)
    except (zipfile.BadZipFile, OSError): bad(f'архів {os.path.basename(last)} не відкривається: він пошкоджений або його зараз записують'); return out
    with z:
        infos = [i for i in z.infolist() if not i.is_dir()]; rs = roots(p)
        for i in infos:
            rel = i.filename; base = os.path.basename(rel).lower()
            if '..' in rel.split('/'): bad(f'в архіві v{old} неприпустимий шлях: {rel}'); continue
            if base.startswith('readme') and base.endswith('.txt'): out['files'].append((rel, 'readme')); continue
            src = next((f for r in rs if os.path.isfile(f := os.path.join(r, *rel.split('/'))) and ours(p, f)), None)
            if src:
                out['files'].append((rel, src)); mods.add(os.path.dirname(src))
                if same and (os.path.getsize(src) != i.file_size or crc(src) != i.CRC): same = False
            elif os.path.splitext(base)[1] in DOCS: out['files'].append((rel, 'old'))
            else: lost.append(rel)
        rd = [f for f, s in out['files'] if s == 'readme']
        if len(rd) != 1: bad('в архіві немає README_UA_EN.txt' if not rd else 'в архіві кілька README')
        else:
            try: readme(z.read(rd[0]).decode('utf-8-sig'), ver, {'uk': ['x'], 'en': ['x']})
            except (ValueError, zipfile.BadZipFile, zlib.error) as e: bad(str(e))
    if lost: bad(f'у теці гри немає файлів мода ({len(lost)}): {", ".join(lost[:3])}{"…" if len(lost) > 3 else ""}')
    elif same: bad(f'у грі стоїть той самий мод, що й в архіві v{old}: спершу перезберіть його')
    known = {os.path.normcase(s) for _, s in out['files'] if os.path.isabs(s)}; md = os.path.normcase(str(p.get('mod_dir') or ''))
    extra = sorted(e.name for m in mods if md and os.path.normcase(m).startswith(md) for e in os.scandir(m) if e.is_file() and os.path.normcase(e.path) not in known)
    if extra: out['notes'].append(f'Поруч із модом є файли, яких не було в архіві v{old}: {", ".join(extra[:4])}. До нового архіву вони не потраплять')
    return out


def changelog(old, ver, notes):
    new = f'=== Version {ver} ===\nУКРАЇНСЬКОЮ\n' + ''.join(f'- {x}\n' for x in notes['uk']) + '\nENGLISH\n' + ''.join(f'- {x}\n' for x in notes['en'])
    return new + ('\n' + old.lstrip('\ufeff') if old.strip() else '')


def description(t, old, ver, was, name):
    """nexus_description.txt: the version field and the name of the file; the rest is the author's text."""
    t = re.sub(rf'(=== Mod version ===\r?\n){re.escape(old)}(?!\.?\d)', rf'\g<1>{ver}', t)
    return '\n'.join(re.sub(rf'(?<![\d.]){re.escape(old)}(?!\.?\d)', ver, l.replace(was, name)) if was in l else l for l in t.split('\n'))


def pack(d, ver, uk, en, build='', strings=None):
    """strings: what the mod was built from, when the translation may have changed since."""
    notes = {'uk': lines(uk), 'en': lines(en)}
    if not notes['uk'] or not notes['en']: raise ValueError('напишіть, що нового: українською й англійською')
    x = plan(d, ver); rel = os.path.join(d, 'release')
    if x['problems']: raise ValueError('; '.join(x['problems']))
    strings = strings or R.current_strings(d)
    if not strings: raise ValueError('немає translation_uk.json')
    texts = []  # read before anything is written: a file that cannot be read must not leave half a release
    for f, fn in (('nexus_changelog.txt', lambda t: changelog(t, ver, notes)), ('nexus_description.txt', lambda t: description(t, x['old'], ver, os.path.basename(x['last']), x['name']) if t else '')):
        q = os.path.join(rel, f)
        try: raw = open(q, encoding='utf-8', newline='').read() if os.path.exists(q) else ''
        except UnicodeDecodeError: raise ValueError(f'{f} не в кодуванні UTF-8: збережіть його в UTF-8') from None
        was = raw.replace('\r\n', '\n'); t = fn(was)
        if t and t != was: texts.append((q, t.replace('\n', '\r\n') if '\r\n' in raw else t))
    dst = os.path.join(rel, x['name']); tmp = f'{dst}.{os.getpid()}.tmp'
    try:
        with zipfile.ZipFile(x['last']) as z, zipfile.ZipFile(tmp, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as o:
            for arc, src in x['files']:
                if src == 'readme': o.writestr(arc, b'\xef\xbb\xbf' + readme(z.read(arc).decode('utf-8-sig'), ver, notes, build, len(archives(d)) == 1).replace('\n', '\r\n').encode('utf-8'))
                elif src == 'old': o.writestr(z.getinfo(arc), z.read(arc))
                else: o.write(src, arc)
        with zipfile.ZipFile(tmp) as o:
            if o.testzip() or len(o.namelist()) != len(x['files']): raise ValueError('архів вийшов пошкодженим')
        os.replace(tmp, dst)
    finally:
        if os.path.exists(tmp): os.remove(tmp)
    prev = R.snapshots(d)
    try: R.save_snapshot(d, ver, strings, zip=x['name'], game_build=str(build or ''), source='translation_uk.json під час пакування', ts=os.path.getmtime(dst))
    except OSError: os.remove(dst); raise  # without the snapshot this version could be neither repeated nor followed
    if prev: texts.append((os.path.join(d, R.HIST, f'changes_v{prev[-1][0]}_to_v{ver}.md'), f'## Що нового у v{ver}\n\n' + ''.join(f'- {l}\n' for l in notes['uk']) + f"\n## What's new in v{ver}\n\n" + ''.join(f'- {l}\n' for l in notes['en'])))
    for q, t in texts:
        try:
            with open(q, 'w', encoding='utf-8', newline='') as h: h.write(t)
        except OSError as e: x['notes'].append(f'Архів готовий, але {os.path.basename(q)} не оновлено: {e.strerror or e}')
    return {'zip': dst, 'files': len(x['files']), 'notes': x['notes']}


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    if len(sys.argv) < 4 or sys.argv[1] not in ('plan', 'pack'): print(__doc__); return
    cmd, d, ver = sys.argv[1:4]
    if cmd == 'plan': x = plan(d, ver); print(json.dumps(x, ensure_ascii=False, indent=1)); sys.exit(1 if x['problems'] else 0)
    read = lambda k: open(R.opt(k), encoding='utf-8-sig').read() if R.opt(k) else ''
    try: x = pack(d, ver, read('--uk'), read('--en'), R.opt('--build', ''))
    except ValueError as e: sys.exit(f'Архіву не зроблено: {e}')
    print(f'{x["zip"]}: файлів {x["files"]}; знімок v{ver} збережено', *x['notes'], sep='\n')


if __name__ == '__main__': main()
