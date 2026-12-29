"""Session-only response reuse and explicit, local cross-project suggestions."""
import hashlib
import json
import os
import threading
import time
from services.cache import Cache

answers = Cache(256)
stats = Cache(256)
matches = Cache(128)
scan = threading.Lock()


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode()).digest()


def request_key(directory, client, messages, scope):
    return directory, fingerprint([type(client).__name__, getattr(client, 'by', ''),
        getattr(client, 'preferred', ''), getattr(client, 'model', ''), scope, messages])


def reuse(key):
    entry = answers.get(key)
    if not entry or time.monotonic() - entry[0] > 1800: return None
    _, text, count = entry
    with stats.lock:
        hits, tokens = stats.get(key[0], (0, 0))
        stats[key[0]] = hits + 1, tokens + count
    return text


def remember(key, text, client):
    if text and len(text) <= 32768:
        answers[key] = time.monotonic(), text, getattr(client, 'tin', 0) or 0


def report(directory):
    hits, tokens = stats.get(directory, (0, 0))
    return dict(hits=hits, estimated=tokens)


def context(row):
    unit = row.get('unit') or {}
    return {k: str(unit[k]).strip().casefold() for k in
            ('speaker', 'character', 'gender', 'ctx', 'context', 'category', 'group', 'scene', 'type')
            if unit.get(k)}


def suggest(app, pid, key):
    """Never send memory to an agent. Only exact source text with compatible context."""
    d = app.load_project(pid)['dir']
    pd = app.project_data(d)
    row = pd['rows'][pd['index'][key]]
    en, ctx = row['en'], context(row)
    if not en.strip() or len(en) > 8192: return []
    results = {}
    with scan:
        for other in app.project_dirs():
            if os.path.normcase(other) == os.path.normcase(d): continue
            tp, up, _, _ = app.pdata_src(other)
            if not tp: continue
            try:
                stamp = tuple((p, os.stat(p).st_mtime_ns, os.path.getsize(p)) for p in (tp, up) if p)
                def lookup():
                    out = []
                    for item in app.project_data(other)['rows']:
                        if item['en'] != en or not item['uk'].strip() or len(item['uk']) > 16384: continue
                        alt = context(item)
                        common = ctx.keys() & alt.keys()
                        if any(ctx[k] != alt[k] for k in common): continue
                        if app.problems(en, item['uk']): continue
                        out.append(dict(uk=item['uk'], project=os.path.basename(other), score=len(common)))
                        if len(out) >= 12: break
                    return out
                for hit in matches.resolve((other, fingerprint([en, ctx])), stamp, lookup):
                    if hit['uk'] != row['uk'] and hit['score'] > results.get(hit['uk'], {}).get('score', -1):
                        results[hit['uk']] = hit
            except (OSError, ValueError, TypeError, KeyError): continue
    return sorted(results.values(), key=lambda x: -x['score'])[:5]
