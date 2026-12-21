"""Release snapshots and hotfix diffs for a localization project (used by Claude and by ЇҐЄ Studio).

A snapshot records exactly which Ukrainian strings went into a released version, so the next hotfix can list
every line changed since then — user edits from ЇҐЄ Studio, coordinator fixes, rule changes, anything.

Layout (in the project folder, e.g. D:\\UKRAINIZER\\games\\<Game>_UA):
  release_history/v<version>.json   {"version", "date", "ts", "zip", "game_build", "source", "strings": {key: uk}}
  release_history/changes_v<old>_to_v<new>.json / .md   — written by `diff --write` (list + "What's new" draft)

  python -I release_snapshot.py snapshot <project_dir> <version> [--zip <release zip>] [--build <game build>] [--source <note>]
        # RIGHT AFTER packaging a release: store the strings that went into it (from translation_uk.json).
        # With --zip the release time is the zip's modification time.
  python -I release_snapshot.py diff <project_dir> [--since <version>] [--to <version>] [--write]
        # lines changed since the latest (or given) snapshot; --write saves changes_*.json + a "Що нового" draft (.md)
  python -I release_snapshot.py list <project_dir>

Versions: a hotfix bumps the last number (1.0 -> 1.1 -> 1.2 ... 1.9 -> 1.10); a big rework is the next major, 2.0
(next_major; ask the user, or ЇҐЄ Studio asks it with the «велика версія» button).
"""
import json, os, re, sys, time

HIST = 'release_history'
EDITS_LOG = 'studio_edits.jsonl'


def first(d, *names):
    for n in names:
        p = os.path.join(d, n)
        if os.path.exists(p): return p
    return None


def load(p, default=None):
    try:
        return json.load(open(p, encoding='utf-8-sig'))
    except (OSError, ValueError):
        return default


def kid(x):
    v = x.get('key', x.get('id')) if isinstance(x, dict) else None
    return None if v is None else str(v)


def tr_path(d): return first(d, 'translation_uk.json', 'work/translation_uk.json')


def current_strings(d):
    """{key: uk} from translation_uk.json, whatever its format (dict, or list of {id|key, uk})."""
    tr = load(tr_path(d) or '', None)
    if isinstance(tr, dict): return {str(k): v or '' for k, v in tr.items()}
    if isinstance(tr, list): return {kid(x): x.get('uk') or '' for x in tr if kid(x) is not None}
    return {}


def source_en(d):
    out = {}
    for x in load(first(d, 'work/units.json', 'units.json', 'units_en.json') or '', []) or []:
        if kid(x) is not None: out.setdefault(kid(x), x.get('en', ''))
    tr = load(tr_path(d) or '', None)
    if isinstance(tr, list):
        for x in tr:
            if kid(x) is not None and x.get('en'): out.setdefault(kid(x), x['en'])
    return out


def vkey(v): return tuple(int(x) for x in re.findall(r'\d+', str(v))) or (0,)


def next_version(v):
    parts = str(v or '1.0').split('.')
    if parts[-1].isdigit(): parts[-1] = str(int(parts[-1]) + 1)
    else: parts.append('1')
    return '.'.join(parts)


def next_major(v): return f'{vkey(v)[0] + 1}.0'


def snapshots(d):
    """[(version, path)] sorted from oldest to newest."""
    h = os.path.join(d, HIST)
    out = []
    for f in os.listdir(h) if os.path.isdir(h) else []:
        m = re.fullmatch(r'v([\w.]+)\.json', f)
        if m: out.append((m.group(1), os.path.join(h, f)))
    return sorted(out, key=lambda x: vkey(x[0]))


def save_snapshot(d, version, strings, **meta):
    os.makedirs(os.path.join(d, HIST), exist_ok=True)
    p = os.path.join(d, HIST, f'v{version}.json')
    ts = meta.pop('ts', None) or time.time()
    data = {'version': version, 'date': time.strftime('%Y-%m-%d %H:%M', time.localtime(ts)), 'ts': ts, **meta, 'strings': strings}
    json.dump(data, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    return p


def diff(old, new):
    """[{id, old, new}] in the order of the new text; old=None = added line, new=None = removed line."""
    out = [{'id': k, 'old': old.get(k), 'new': v} for k, v in new.items() if old.get(k) != v]
    out += [{'id': k, 'old': v, 'new': None} for k, v in old.items() if k not in new]
    return out


def user_edits_since(d, ts):
    """Lines people changed in ЇҐЄ Studio after ts: the old studio_edits.jsonl and everyone's journal edits/*.jsonl
    (Claude's fixes through pipeline.py fix are not people's edits)."""
    keys = set()
    p = os.path.join(d, EDITS_LOG)
    if os.path.exists(p):
        for line in open(p, encoding='utf-8'):
            try: e = json.loads(line)
            except ValueError: continue
            if e.get('ts', 0) > ts: keys.add(str(e.get('id')))
    here = os.path.dirname(os.path.abspath(__file__))
    if here not in sys.path: sys.path.insert(0, here)
    import pipeline as PL
    tp = tr_path(d)
    keys |= {e['id'] for e in PL.journal(os.path.dirname(tp) if tp else d) if e['ts'] > ts and e.get('src') != 'claude'}
    return keys


def changes(d, since=None, to=None):
    """(snapshot meta without strings, [{id, en, old, new, by}]) — from a snapshot to another snapshot or to now."""
    snaps = dict(snapshots(d))
    if not snaps: return None, []
    since = since or list(snaps)[-1]
    base = load(snaps[since])
    cur = load(snaps[to])['strings'] if to else current_strings(d)
    mine, en = user_edits_since(d, base.get('ts', 0)), source_en(d)
    rows = [{**c, 'en': en.get(c['id'], ''), 'by': 'user' if c['id'] in mine else 'other'} for c in diff(base['strings'], cur)]
    return {k: v for k, v in base.items() if k != 'strings'}, rows


def short(s, n=90):
    s = ' '.join(str(s).split())
    return s if len(s) <= n else s[:n - 1] + '…'


def changelog_md(old_v, new_v, rows, examples=8):
    """Draft of "What's new" for README / Nexus changelog — Claude rewrites it into human words."""
    fixed = [r for r in rows if r['old'] and r['new']]
    added = [r for r in rows if not r['old'] and r['new']]
    lines = [f'## Що нового у v{new_v} (порівняно з v{old_v})', '',
             f'- Виправлено рядків перекладу: {len(fixed)}.' + (f' Нових перекладених рядків: {len(added)}.' if added else '')]
    for r in fixed[:examples]:
        lines.append(f'  - «{short(r["old"])}» → «{short(r["new"])}»')
    if len(fixed) > examples: lines.append(f'  - … і ще {len(fixed) - examples}')
    lines += ['', f"## What's new in v{new_v}", '', f'- Translation fixes: {len(fixed)} lines.' + (f' Newly translated lines: {len(added)}.' if added else '')]
    return '\n'.join(lines) + '\n'


def write_changes(d, since=None, new_v=None):
    meta, rows = changes(d, since)
    if meta is None: raise SystemExit('no snapshot yet — run `snapshot` for the last released version first')
    new_v = new_v or next_version(meta['version'])
    base = os.path.join(d, HIST, f'changes_v{meta["version"]}_to_v{new_v}')
    json.dump(rows, open(base + '.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    open(base + '.md', 'w', encoding='utf-8').write(changelog_md(meta['version'], new_v, rows))
    return meta, rows, base + '.json', base + '.md'


def opt(name, default=None):
    if name in sys.argv:
        i = sys.argv.index(name); v = sys.argv[i + 1]; del sys.argv[i:i + 2]; return v
    return default


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    if len(sys.argv) < 3 or sys.argv[1] not in ('snapshot', 'diff', 'list'):
        print(__doc__); return
    cmd, d = sys.argv[1], sys.argv[2]
    if cmd == 'snapshot':
        zp, build, src = opt('--zip'), opt('--build', ''), opt('--source', 'translation_uk.json під час пакування')
        version = sys.argv[3]
        strings = current_strings(d)
        if not strings: raise SystemExit('translation_uk.json not found or empty')
        p = save_snapshot(d, version, strings, zip=os.path.basename(zp) if zp else '', game_build=build, source=src,
                          ts=os.path.getmtime(zp) if zp else None)
        print('snapshot', p, '|', len(strings), 'strings')
    elif cmd == 'list':
        for v, p in snapshots(d):
            m = load(p); print(f'v{v}\t{m.get("date")}\t{len(m.get("strings", {}))} strings\t{m.get("zip", "")}\t{m.get("source", "")}')
    elif cmd == 'diff':
        since, to, write = opt('--since'), opt('--to'), '--write' in sys.argv
        if write:
            meta, rows, pj, pm = write_changes(d, since)
            print('written', pj, pm)
        else:
            meta, rows = changes(d, since, to)
            if meta is None: raise SystemExit('no snapshot yet')
        print(f'since v{meta["version"]} ({meta["date"]}): {len(rows)} changed lines, '
              f'{sum(r["by"] == "user" for r in rows)} of them edited by the user in ЇҐЄ Studio')
        for r in rows[:40]:
            print(f'  [{r["by"]}] {r["id"]}: {short(r["old"] or "—", 60)!r} -> {short(r["new"] or "—", 60)!r}')


if __name__ == '__main__':
    main()
