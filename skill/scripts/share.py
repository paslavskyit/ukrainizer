"""A game several people translate together: a shared cloud folder (Google Drive, OneDrive, Dropbox — any folder the cloud
program keeps in step) holds the project; everyone works in their own project folder, and sync() carries files between the
two — every file only by its author, so two people never overwrite each other.

  python -I share.py sync   <PROJECT>      # take what the others did, send yours (ЇҐЄ Studio does it every minute)
  python -I share.py status <PROJECT>      # where the shared folder is, who coordinates, what would move

Who writes what (owner()):
  edits/<id>.jsonl, usage/<id>.jsonl, proposals/<id>.jsonl, members/<id>.json — that person (pipeline.py me);
  claims/<part>.json — anyone who takes the part (the newer file wins);
  a part's output (out/b03.json, review_out/review2.json, ...) — whoever holds the part's claim, else the coordinator;
  everything else (project.json, units.json, glossary.md, batches/, tools/, translation_uk.json ...) — the coordinator
  (members.json in the shared folder). A file you changed that is not yours stays on your computer and is reported («kept»).
A journal two computers wrote (two people with one name, or your laptop and desktop) keeps the lines of both. What is gone from
the shared folder is not lost here: your own files go back there, a part that was taken away moves to studio_backup/removed/.
translation_uk.json is rebuilt by everybody: after a pull that brought new parts or edits, run `pipeline.py merge` (needs_merge).
local.json of the project says where its shared folder is: {"share": "<cloud folder>/<Name>_UA"}; share_state.json (local,
never shared) remembers both sides after the last sync, so a change is known to be yours or theirs.
"""
import hashlib, os, re, shutil, sys, time

if (_here := os.path.dirname(os.path.abspath(__file__))) not in sys.path: sys.path.insert(0, _here)
import pipeline as PL  # noqa: E402

# ---- what may leave a project at all: «Передати проєкт» (ЇҐЄ Studio) and the shared folder use the same filter
EXPORT_MARK = 'studio_export.json'
CODE_NEW = 'code_new.json'  # scripts that came changed from the shared folder and nobody has looked at yet: Studio does not run them
MERGE_WAIT = 'share_merge.json'  # parts or edits came from the shared folder and translation_uk.json is not rebuilt yet
BUILT, BUILD_LOG = 'built.json', 'build_log.txt'  # when the mod in the game of this computer was built, and what the script said
NOTES = 'hotfix_notes.json'  # «Що нового» of the next version while it is being written in ЇҐЄ Studio
RECEIVED = 'received.json'  # in a received / joined project until Claude has looked it over
STATE = 'share_state.json'
MEMBERS = 'members.json'
PROPOSALS = 'proposals'  # proposals/<id>.jsonl — glossary changes a member suggests; proposals/decisions.json — the coordinator's answers
EXPORT_EXT = {'.json', '.jsonl', '.md', '.txt', '.csv', '.tsv', '.po', '.xml', '.ini', '.yml', '.yaml', '.html', '.py',
              '.png', '.jpg', '.jpeg', '.webp', '.avif', '.svg', '.ttf', '.otf', '.ufont', '.fnt', '.locres'}
EXPORT_SKIP = {'extract', 'venv', 'bin', 'dl', 'build', 'legacy', 'dec', 'verify', 'verify2', 'studio_backup', '__pycache__',
               'node_modules', 'fonts_stage', 'import'}  # game files, programs, copies: the other side makes them anew
EXPORT_LOCAL = {PL.LOCAL, 'llm_log.txt', 'studio_brief.md', 'studio_hooks.json', 'claude_status.json', 'claude.md', 'claude.local.md', RECEIVED, CODE_NEW, MERGE_WAIT, BUILT, BUILD_LOG, EXPORT_MARK}
SHARE_LOCAL = EXPORT_LOCAL | {STATE, NOTES, 'session.json', 'status.json', 'llm_usage.jsonl', 'qa.json'}  # one person's session, progress, old spending
OUTPUTS = {'out', 'review_out', 'proof_out', 'gender_out'}
PARTS = OUTPUTS | {'batches', 'review', 'proof', 'gender'}  # files that come and go: a new division takes the old parts away
MERGE_IN = OUTPUTS | {PL.EDITS}  # folders whose news make translation_uk.json worth rebuilding
MERGE_FILES = {'translation_uk.json', 'overrides.json', 'imported_uk.json', 'auto.json', 'mem.json', 'rules.py'}
CONFLICT = re.compile(r' \(\d+\)(\.[^.]+)?$|conflicted copy|\.tmp$', re.I)  # copies a cloud program makes when two sides wrote at once


def portable(rel):
    """May this file of a project (relative path with /) leave it? No programs, game files, local settings, hidden folders
    (.claude, .git) or paths that lead outside the project."""
    parts = rel.split('/'); low = [x.lower() for x in parts]; name = low[-1]; ext = os.path.splitext(name)[1]
    for x in low:
        if not x or x[0] == '.' or x[-1] in '. ' or re.search(r'[<>:"|?*\\\x00-\x1f]', x): return False
        if re.fullmatch(r'(con|prn|aux|nul|com\d|lpt\d)(\..*)?', x): return False
    if any(x in EXPORT_SKIP or x.startswith(('mod_', 'orig', 'backup')) or x.endswith('_legacy') for x in low[:-1]): return False
    if name in EXPORT_LOCAL or re.fullmatch(r'(translation_uk|overrides)\.(v\w+|before_merge)\.json', name): return False
    return ext in EXPORT_EXT or (ext == '.zip' and len(low) == 2 and low[0] == 'release')


def shared(rel): return portable(rel) and rel.split('/')[-1].lower() not in SHARE_LOCAL and not CONFLICT.search(rel)


def walk(root, limit=60 << 20, keep=None):
    """{rel: (size, mtime_ns)} of the files that travel (keep: another filter, e.g. portable for a backup); [cloud conflict copies]."""
    keep = keep or shared
    out, odd = {}, []
    def stop(e): raise e  # a folder that cannot be read must not look like deleted files
    for base, dirs, names in os.walk(root, onerror=stop):
        rel = os.path.relpath(base, root).replace('\\', '/'); rel = '' if rel == '.' else rel + '/'
        dirs[:] = [x for x in dirs if portable(f'{rel}{x}/x.json')]
        for x in names:
            f = os.path.join(base, x)
            if CONFLICT.search(x) and not x.endswith('.tmp') and portable(rel + x): odd.append(rel + x)
            if not keep(rel + x) or os.path.islink(f): continue
            try: s = os.stat(f)
            except FileNotFoundError: continue
            if s.st_size <= limit: out[rel + x] = (s.st_size, s.st_mtime_ns)
    return out, odd


def digest(p):
    h = hashlib.sha1()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''): h.update(b)
    return h.hexdigest()


def copy(src, dst):
    """Whole file or nothing: a reader (ЇҐЄ Studio, the cloud program) never sees half of it."""
    os.makedirs(os.path.dirname(dst), exist_ok=True); tmp = os.path.join(os.path.dirname(dst), f'.~sync.{os.getpid()}.tmp')
    shutil.copy2(src, tmp)
    for _ in range(30):
        try: os.replace(tmp, dst); return
        except PermissionError: time.sleep(0.1)
    os.remove(tmp); raise OSError(f'{dst} зайнятий іншою програмою')


def union(src, dst):
    """Append to a journal the lines only the other copy of it has. -> were there any"""
    with open(dst, 'rb') as f: b = f.read()
    with open(src, 'rb') as f: new = f.read().splitlines()
    have = set(b.splitlines()); new = [x for x in new if x.strip() and x not in have]
    if new:
        with open(dst, 'ab') as f: f.write((b'' if not b or b.endswith(b'\n') else b'\n') + b'\n'.join(new) + b'\n')
    return bool(new)


def inner(rel):
    """Folders and name of a file; older projects keep the pipeline in work/."""
    x = rel.split('/'); return x[1:] if x[0] == 'work' and len(x) > 1 else x


def merges(rel): return rel.split('/')[-1] in MERGE_FILES or any(x in MERGE_IN for x in rel.split('/')[:-1])


def folder(d):
    """The shared folder of a project, or ''."""
    return str(PL.soft(os.path.join(d, PL.LOCAL)).get('share') or '')


def team(s):
    """members.json of the shared folder + members/<id>.json: {'coordinator': id, 'names': {id: name}}."""
    m = PL.soft(os.path.join(s, MEMBERS)); names = {}; roles = m.get('roles') or {}
    for f in sorted(os.listdir(os.path.join(s, 'members'))) if os.path.isdir(os.path.join(s, 'members')) else []:
        if f.endswith('.json'): names[f[:-5]] = str(PL.soft(os.path.join(s, 'members', f)).get('name') or f[:-5])
    c = str(m.get('coordinator') or '')
    if c and c not in names: names[c] = str(m.get('coordinator_name') or c)
    return {'coordinator': c, 'names': names, 'roles': {k: 'coordinator' if k == c else roles.get(k) if roles.get(k) in ('editor', 'translator') else 'translator' for k in names}}


def owner(rel, coord, claim_of):
    """Whose file this is: a member id, '*' (anyone), or the coordinator."""
    parts = inner(rel)
    top, name = parts[0], parts[-1]
    if len(parts) == 2 and top in (PL.EDITS, 'usage', PROPOSALS) and name.endswith('.jsonl') and rel != 'proposals/ai.jsonl': return name[:-6]  # ai.jsonl: what the coordinator's agent asks (ask.py)
    if len(parts) == 2 and top == 'members' and name.endswith('.json'): return name[:-5]
    if len(parts) == 2 and top == 'claims': return '*'
    if len(parts) == 2 and top in OUTPUTS and name.endswith('.json'): return claim_of(name[:-5]) or coord
    return coord


def sync(d, dry=False):
    """One pass both ways -> {pulled, pushed, removed, kept, conflicts, errors, needs_merge, code, coordinator}."""
    s = folder(d)
    if not s: raise ValueError('Проєкт не спільний: у local.json немає «share»')
    if not os.path.isfile(os.path.join(s, MEMBERS)): raise ValueError(f'Спільної теки немає або вона ще не синхронізувалася: {s}')
    me = PL.me(); t = team(s); coord = t['coordinator']
    mine = os.path.join(d, 'members', me['id'] + '.json')
    if PL.soft(mine).get('name') != me['name'] and not dry: PL.save(mine, {'name': me['name'], 'joined': PL.soft(mine).get('joined') or time.strftime('%Y-%m-%d')})
    stp = os.path.join(d, STATE); st = PL.soft(stp); L, lodd = walk(d); R, rodd = walk(s)
    rep = {'pulled': [], 'pushed': [], 'removed': [], 'kept': [], 'conflicts': sorted(set(lodd + rodd)), 'errors': [], 'code': [], 'coordinator': coord}

    def claim_of(part):  # the newer of the two claim files of a part
        for wk in ('', 'work/'):
            cs = [x for x in (PL.soft(os.path.join(root, *(wk + 'claims/' + part + '.json').split('/'))) for root in (d, s)) if x.get('who')]
            if cs: return str(max(cs, key=lambda c: c.get('t') or 0)['who'])
        return ''

    def now(cur, old, path):  # (changed since the last sync, hash)
        if cur is None: return old is not None, None
        if old and list(cur) == old[:2]: return False, old[2]
        h = digest(path); return (not old or h != old[2]), h

    def coming(rel, lp, rp):  # noted before the file is here: stopped half-way, it still waits for a look and for the merge
        how = lambda p: [PL.soft(p).get(k) or '' for k in ('build', 'mod_dir')]
        if rp and (rel.lower().endswith('.py') or rel == 'project.json' and how(rp) != how(lp)):  # any script may be the one that builds, and project.json says which
            f = os.path.join(d, CODE_NEW); rep['code'].append(rel); PL.save(f, sorted({*PL.soft_list(f), rel}))
        if merges(rel): PL.save(os.path.join(d, MERGE_WAIT), {})

    for rel in sorted(set(L) | set(R) | set(st)):
        lp, rp = os.path.join(d, *rel.split('/')), os.path.join(s, *rel.split('/'))
        try:
            o = st.get(rel) or {}; lch, lh = now(L.get(rel), o.get('l'), lp); rch, rh = now(R.get(rel), o.get('s'), rp)
            if lh is None and rh is None: st.pop(rel, None); continue
            who = owner(rel, coord, claim_of); writer = who in (me['id'], '*')
            if lch and rch and lh and rh and lh != rh and who == me['id'] and rel.endswith('.jsonl') and not dry:
                coming(rel, lp, None)
                if union(rp, lp): rep['pulled'].append(rel); x = os.stat(lp); L[rel] = (x.st_size, x.st_mtime_ns); lh = digest(lp)
            if lh is not None and lh == rh: act = None
            elif lch and rch: act = ('push' if L.get(rel, (0, 0))[1] >= R.get(rel, (0, 0))[1] else 'pull') if who == '*' else 'push' if writer else 'pull'
            elif lch: act = 'push' if writer else 'pull' if lh is None else 'keep'
            elif rch: act = 'push' if rh is None and who == me['id'] and inner(rel)[0] not in PARTS else 'pull'  # changed only there: by its author (the role may have just moved to you with members.json)
            else: act = None
            if act == 'keep':
                if rel.split('/')[-1] not in MERGE_FILES: rep['kept'].append(rel)
                continue
            if act and not dry:
                src, dst, h = (lp, rp, lh) if act == 'push' else (rp, lp, rh)
                if act == 'pull': coming(rel, lp, rp if h else None)
                if h is None:  # the author deleted it
                    if act == 'pull' and inner(rel)[0] != 'claims':
                        b = os.path.join(d, 'studio_backup', 'removed', *rel.split('/')); os.makedirs(os.path.dirname(b), exist_ok=True); os.replace(dst, b)
                    else: os.remove(dst)
                    rep['removed'].append(rel)
                else: copy(src, dst); rep['pushed' if act == 'push' else 'pulled'].append(rel)
            elif act: rep['pushed' if act == 'push' else 'pulled'].append(rel)
            if not dry:
                h = lh if act == 'push' or act is None else rh
                if act and h: x = os.stat(dst); (R if act == 'push' else L)[rel] = (x.st_size, x.st_mtime_ns)
                if h is None or rel not in L or rel not in R: st.pop(rel, None)  # else the sizes and times of before the copy: what was saved meanwhile is still to go
                else: st[rel] = {'l': [*L[rel], h], 's': [*R[rel], h]}
        except OSError as e:
            rep['errors'].append(f'{rel}: {e.strerror or e}')
    if not dry: PL.save(stp, st)
    rep['needs_merge'] = any(map(merges, rep['pulled'] + rep['removed']))
    return rep


def set_role(d, who, r):
    """The coordinator gives a member a role (pipeline.py ROLES: editor / translator); members.json goes out with the next sync."""
    s = folder(d); t = team(s)
    if t['coordinator'] != PL.me()['id']: raise ValueError('Ролі призначає координатор')
    if who not in t['names'] or who == t['coordinator'] or r not in ('editor', 'translator'): raise ValueError('Такого учасника чи ролі немає')
    m = PL.soft(os.path.join(s, MEMBERS)); m['roles'] = {**(m.get('roles') or {}), who: r}; PL.save(os.path.join(d, MEMBERS), m); return m


def hand_over(d, to):
    """The coordinator gives the role to another member: members.json changes here and goes out with the next sync."""
    s = folder(d); t = team(s); me = PL.me()
    if t['coordinator'] != me['id']: raise ValueError('Передати координацію може лише координатор')
    if to not in t['names'] or to == me['id']: raise ValueError('Такого учасника немає')
    m = PL.soft(os.path.join(s, MEMBERS)); m.update(coordinator=to, coordinator_name=t['names'][to])
    PL.save(os.path.join(d, MEMBERS), m); return m


def uid_of(s):
    """The translation's id a shared or backup folder holds (members.json / backup.json, else its project.json)."""
    return str(PL.soft(os.path.join(s, MEMBERS)).get('uid') or PL.soft(os.path.join(s, 'backup.json')).get('uid') or PL.soft(os.path.join(s, 'project.json')).get('uid') or '')


def create(d, root, uid=''):
    """Make the project shared: <root>/<project folder name>/ with members.json; you are the coordinator. Another translation of
    the same game already there gets its own folder (<name>-<first letters of uid>)."""
    base = os.path.join(root, os.path.basename(os.path.abspath(d)))
    for s in (base, base + '-' + (uid[:4] if uid else time.strftime('%H%M%S'))):
        if not os.path.isfile(os.path.join(s, MEMBERS)): break
        if uid and uid_of(s) == uid: raise ValueError(f'Цей переклад уже лежить у {s} — приєднайте його: «Новий проєкт» → «Приєднатися до спільного…»')
    else: raise ValueError(f'У {s} уже є спільний проєкт')
    me = PL.me(); os.makedirs(s, exist_ok=True)
    PL.save(os.path.join(s, MEMBERS), {'coordinator': me['id'], 'coordinator_name': me['name'], 'uid': uid, 'created': time.strftime('%Y-%m-%d %H:%M')})
    f = os.path.join(d, PL.LOCAL); PL.save(f, {**PL.soft(f), 'share': s})
    if os.path.exists(os.path.join(d, STATE)): os.remove(os.path.join(d, STATE))
    return s


def main():
    sys.stdout.reconfigure(encoding='utf-8'); a = sys.argv[1:]
    if len(a) != 2 or a[0] not in ('sync', 'status'): print(__doc__); return
    try: r = sync(a[1], dry=a[0] == 'status')
    except (ValueError, OSError) as e: sys.exit(str(e))
    t = team(folder(a[1]))
    print(f'Спільна тека: {folder(a[1])}\nКоординатор: {t["names"].get(t["coordinator"], t["coordinator"])}; учасники: {", ".join(t["names"].values())}')
    for k, title in (('pulled', 'Отримати' if a[0] == 'status' else 'Отримано'), ('pushed', 'Надіслати' if a[0] == 'status' else 'Надіслано'),
                     ('removed', 'Видалено'), ('kept', 'Змінено у вас, але автор — інший (не надсилається)'), ('conflicts', 'Копії-конфлікти хмари'), ('errors', 'Помилки')):
        if r[k]: print(f'{title} ({len(r[k])}): ' + ', '.join(r[k][:30]) + (' …' if len(r[k]) > 30 else ''))
    if r['needs_merge'] and a[0] == 'sync': print('Прийшли нові частини чи правки: виконай pipeline.py merge')


if __name__ == '__main__': main()
