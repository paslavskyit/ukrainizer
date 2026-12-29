"""Read a UTF-8 file, then request changes against a version still in YOUR context.

  python -I agent_read.py FILE [--since VERSION | --full] [--rows FIRST LAST] [--stats]

Without --since this always returns FULL, even inside Studio. JSON arrays of
objects and top-level JSON mappings are displayed as compact objects per row.
Ranges are 1-based, inclusive; DELTA offsets refer to the previous view.
The local cache stores fingerprints, numeric metadata and offsets, never text.
"""
import argparse
from collections import Counter
import difflib
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import sys
import tempfile
import time


HASH_SIZE = 12
MAX_SNAPSHOT_BYTES = 4 * 1024 * 1024
MAX_INDEX_BYTES = 4 * 1024 * 1024
MAX_VERSIONS = 8
TTL = 1800
MAX_MATCH_PAIRS = 200_000
MAX_DIFF_ROWS = 100_000
CACHE_NAME = 'YiGeYe-agent-read-v3'
VERSION_RE = re.compile(r'[a-f0-9]{24}\Z')
WS = re.compile(r'[ \t\r\n]*')
DECODER = json.JSONDecoder()
INDEX_HEADER = struct.Struct('!12scI')
PAIR = struct.Struct('!II')
META = struct.Struct('!12s12sQ')


def digest(data):
    return hashlib.blake2b(data, digest_size=HASH_SIZE).digest()


def compact(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(',', ':')).replace('\u0085','\\u0085').replace('\u2028','\\u2028').replace('\u2029','\\u2029') + '\n'


def verified_read(path, limit):
    try:
        with path.open('rb') as stream:
            data = stream.read(limit + HASH_SIZE + 1)
        if HASH_SIZE <= len(data) <= limit + HASH_SIZE and digest(data[:-HASH_SIZE]) == data[-HASH_SIZE:]:
            return data[:-HASH_SIZE]
    except OSError:
        pass
    return None


def atomic_write(path, data):
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
            tmp = Path(f.name)
            try:
                f.write(data)
            except BaseException:
                f.close()
                tmp.unlink(missing_ok=True)
                raise
        try:
            os.replace(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)
    except OSError:
        pass


def checked_write(path, data):
    atomic_write(path, data + digest(data))


def path_key(path):
    return digest(os.fsencode(os.path.normcase(str(path.resolve()))))


def slice_bounds(rows, n):
    return (max(0, rows[0]-1), min(n, rows[1])) if rows else (0, n)


def build_json_index(text):
    """Validate top-level containers by decoding each element once; index text offsets.
    Duplicate mapping keys use json.loads semantics, so decline indexing them.
    """
    at = WS.match(text, 0).end()
    if at == len(text) or text[at] not in '[{':
        return None
    kind = text[at]
    close = ']' if kind == '[' else '}'
    at = WS.match(text, at+1).end()
    spans = []
    seen = set()
    if at < len(text) and text[at] == close:
        if WS.match(text, at+1).end() != len(text):
            raise ValueError('unexpected trailing JSON data')
        return kind, spans
    while at < len(text):
        start = at
        value, end = DECODER.raw_decode(text, at)
        if kind == '[':
            if not isinstance(value, dict):
                return None  # original physical-line view for non-object arrays
        else:
            if not isinstance(value, str):
                raise ValueError('JSON object key is not a string')
            if value in seen:
                return None
            seen.add(value)
            colon = WS.match(text, end).end()
            if colon == len(text) or text[colon] != ':':
                raise ValueError('missing JSON colon')
            at = WS.match(text, colon+1).end()
            _, end = DECODER.raw_decode(text, at)
        spans.append((start, end))
        at = WS.match(text, end).end()
        if at == len(text):
            raise ValueError('unterminated JSON container')
        if text[at] == close:
            if WS.match(text, at+1).end() != len(text):
                raise ValueError('unexpected trailing JSON data')
            return kind, spans
        if text[at] != ',':
            raise ValueError('missing JSON comma')
        at = WS.match(text, at+1).end()
    raise ValueError('unterminated JSON container')


def indexed_rows(text, source, index_path, rows):
    """A content-verified offset index avoids re-decoding out-of-range JSON rows."""
    payload = verified_read(index_path, MAX_INDEX_BYTES)
    if payload and len(payload) >= INDEX_HEADER.size:
        stamp, kind, count = INDEX_HEADER.unpack_from(payload)
        if (stamp == source and kind in (b'[', b'{') and
                len(payload) == INDEX_HEADER.size + count * PAIR.size):
            lo, hi = slice_bounds(rows, count)
            spans = [PAIR.unpack_from(payload, INDEX_HEADER.size+i*PAIR.size) for i in range(lo, hi)]
            if all(0 <= a < b <= len(text) for a, b in spans):
                try:
                    selected = [json.loads(text[a:b] if kind == b'[' else '{'+text[a:b]+'}') for a,b in spans]
                    if all(isinstance(x, dict) for x in selected):
                        return [compact(x) for x in selected]
                except ValueError:
                    pass
    index = build_json_index(text)
    if index is None:
        return None
    kind, spans = index
    if INDEX_HEADER.size + len(spans)*PAIR.size <= MAX_INDEX_BYTES and len(text) < 2**32:
        payload = INDEX_HEADER.pack(source, kind.encode('ascii'), len(spans))
        payload += b''.join(PAIR.pack(a,b) for a,b in spans)
        checked_write(index_path, payload)
    lo, hi = slice_bounds(rows, len(spans))
    return [compact(json.loads(text[a:b] if kind=='[' else '{'+text[a:b]+'}')) for a,b in spans[lo:hi]]


def read_rows(path, rows=None, raw=None, index_path=None, source=None):
    raw = path.read_bytes() if raw is None else raw
    text = raw.decode('utf-8-sig').replace('\r\n','\n').replace('\r','\n')
    if path.suffix.lower() == '.json':
        if rows and index_path is not None:
            selected = indexed_rows(text, source, index_path, rows)
            if selected is not None:
                return selected
        data = json.loads(text)
        if isinstance(data, dict):
            lo, hi = slice_bounds(rows, len(data))
            from itertools import islice
            return [compact({k:v}) for k,v in islice(data.items(),lo,hi)]
        if isinstance(data, list) and all(isinstance(x, dict) for x in data):
            lo, hi = slice_bounds(rows,len(data))
            return [compact(x) for x in data[lo:hi]]
    lines = text.splitlines(keepends=True)
    lo, hi = slice_bounds(rows,len(lines))
    return lines[lo:hi]


def changes(old, new, lines):
    """Trim equal edges and bound SequenceMatcher's candidate-pair work.
    A linear positional diff or single middle replacement is always correct.
    """
    left = 0
    while left < min(len(old),len(new)) and old[left] == new[left]:
        left += 1
    right = 0
    while right < min(len(old),len(new))-left and old[len(old)-right-1] == new[len(new)-right-1]:
        right += 1
    a = old[left:len(old)-right]
    b = new[left:len(new)-right]
    if not a and not b:
        return ''
    if len(a)+len(b) <= MAX_DIFF_ROWS:
        counts = Counter(b)
        pairs = sum(n * counts.get(k,0) for k,n in Counter(a).items())
    else:
        pairs = MAX_MATCH_PAIRS+1
    if pairs <= MAX_MATCH_PAIRS:
        ops = difflib.SequenceMatcher(None,a,b,autojunk=False).get_opcodes()
    elif len(a)==len(b):
        ops = []
        i = 0
        while i < len(a):
            if a[i]==b[i]:
                i += 1
                continue
            j = i+1
            while j < len(a) and a[j]!=b[j]:
                j += 1
            ops.append(('replace',i,j,i,j))
            i = j
    else:
        ops = [('replace',0,len(a),0,len(b))]
    out = []
    for op,i,j,k,l in ops:
        if op != 'equal':
            out.append(f'@@ old offset {i+left}, remove {j-i}, insert {l-k} @@\n')
            out.extend(lines[k+left:l+left])
    return ''.join(out)


def snapshot(view, key, version):
    if not version or not VERSION_RE.fullmatch(version):
        return None
    data = verified_read(view/(version+'.bin'),MAX_SNAPSHOT_BYTES)
    if data is not None and len(data)%HASH_SIZE == 0 and digest(key+b'rows'+data).hex()==version:
        return data
    return None


def prune(view, keep):
    try:
        files = sorted(view.glob('*.bin'),key=lambda p:p.stat().st_mtime,reverse=True)
        for i,p in enumerate(files):
            if p.name != keep and (i >= MAX_VERSIONS or time.time()-p.stat().st_mtime > TTL):
                p.unlink(missing_ok=True)
    except OSError:
        pass


def render(path, since=None, rows=None, cache=None, stats=None):
    path = Path(path)
    rows = tuple(rows) if rows else None
    folder = Path(cache) if cache is not None else Path(tempfile.gettempdir())/CACHE_NAME
    pkey = path_key(path)
    key = digest(pkey+repr(rows).encode())
    view = folder/'views'/key.hex()
    raw = path.read_bytes()
    source = digest(raw)
    def finish(output, full_bytes):
        if stats is not None:
            output_bytes = len(output.encode('utf-8'))+1
            stats.update(mode=output.split(' ',1)[0],stdout_bytes=output_bytes,
                         full_stdout_bytes=full_bytes,saved_bytes=full_bytes-output_bytes,
                         estimated_stdout_tokens=(output_bytes+3)//4,estimated_full_tokens=(full_bytes+3)//4,
                         estimated_saved_tokens=(full_bytes+3)//4-(output_bytes+3)//4)
        return output
    # Content hash, not timestamps: an unchanged file can skip decoding and row hashing.
    meta = verified_read(view/'latest.meta',META.size) if since else None
    if meta is not None and len(meta)==META.size:
        stamp, version_bytes, full_bytes = META.unpack(meta)
        if stamp==source and version_bytes.hex()==since:
            return finish(f'UNCHANGED {since}',full_bytes)
    lines=read_rows(path,rows,raw,folder/'indices'/pkey.hex(),source)
    full=''.join(lines)
    if len(lines)*HASH_SIZE <= MAX_SNAPSHOT_BYTES:
        hashes=[digest(line.encode()) for line in lines]
        blob=b''.join(hashes)
        version=digest(key+b'rows'+blob).hex()
    else:
        hashes=None
        blob=None
        version=digest(key+b'full'+full.encode()).hex()
    result=f'FULL {version} ({len(lines)} rows)\n'+full
    full_bytes=len(result.encode('utf-8'))+1
    if since==version:
        result=f'UNCHANGED {version}'
    elif hashes is not None and since:
        old=snapshot(view,key,since)
        if old is not None:
            patch=changes([old[i:i+HASH_SIZE] for i in range(0,len(old),HASH_SIZE)],hashes,lines)
            delta=f'DELTA {version} (zero-based offsets in previous view)\n'+patch
            # A nearly full diff offers little benefit; prefer simple, self-contained FULL.
            if (len(delta.encode('utf-8'))+1)*100 <= full_bytes*95:
                result=delta
    if blob is not None:
        name=version+'.bin'
        checked_write(view/name,blob)
        prune(view,name)
    checked_write(view/'latest.meta',META.pack(source,bytes.fromhex(version),full_bytes))
    return finish(result,full_bytes)


def session_read(path, since=None, rows=None, full=False, show_stats=False):
    """A launch ID is NOT a context ID. No implicit cursor is ever trusted."""
    stats={} if show_stats else None
    output=render(path,None if full else since,rows,stats=stats)
    print(output,flush=True)
    if show_stats:
        print(json.dumps(stats,separators=(',',':')),file=sys.stderr,flush=True)


if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf-8',newline='\n')
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('file',type=Path)
    parser.add_argument('--since',help='Version of the complete previous view still in your context')
    parser.add_argument('--full',action='store_true',help='Ignore any previous view after context loss')
    parser.add_argument('--rows',type=int,nargs=2)
    parser.add_argument('--stats',action='store_true',help='Emit per-read byte/token estimates to stderr')
    args=parser.parse_args()
    if args.rows and not 1 <= args.rows[0] <= args.rows[1]:
        parser.error('expected 1 <= FIRST <= LAST')
    try:
        session_read(args.file,args.since,args.rows,args.full,args.stats)
    except (OSError,ValueError) as e:
        parser.error(str(e))
