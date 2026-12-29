"""Read a UTF-8 file once, then request changes against a version still in context.

  python -I agent_read.py FILE [--since VERSION] [--rows FIRST LAST]

JSON arrays of objects are displayed one compact object per row. Ranges are
1-based, inclusive. A version refers only to this path and range. The local
cache holds line fingerprints, never text or an assumption about who read it.
"""
import argparse
import difflib
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import re
import time


HASH_SIZE = 12
MAX_ROWS = 5000


def digest(data):
    return hashlib.blake2b(data, digest_size=HASH_SIZE).digest()


def read_rows(path):
    text = path.read_text(encoding='utf-8-sig')
    if path.suffix.lower() == '.json':
        data = json.loads(text)
        if isinstance(data, list) and all(isinstance(x, dict) for x in data):
            return [json.dumps(x, ensure_ascii=False, separators=(',', ':')) + '\n' for x in data]
    return text.splitlines(keepends=True)


def changes(old, new, lines):
    # All coordinates refer to the original snapshot, even after insertions.
    out = []
    for op, i, j, a, b in difflib.SequenceMatcher(None, old, new, autojunk=False).get_opcodes():
        if op == 'equal':
            continue
        out.append(f'@@ old offset {i}, remove {j-i}, insert {b-a} @@\n')
        out.extend(lines[a:b])
    return ''.join(out)


def render(path, since=None, rows=None, cache=None):
    lines = read_rows(path)
    if rows:
        lines = lines[rows[0]-1:rows[1]]
    full = ''.join(lines)
    key = digest(os.fsencode(os.path.normcase(str(path.resolve()))) + repr(rows).encode())
    hashes = [digest(line.encode()) for line in lines] if len(lines) <= MAX_ROWS else None
    blob = b''.join(hashes) if hashes is not None else full.encode()
    key += b'rows' if hashes is not None else b'full'
    version = digest(key + blob).hex()
    if since == version:
        return f'UNCHANGED {version}'
    result = f'FULL {version} ({len(lines)} rows)\n' + full
    folder = cache or Path(tempfile.gettempdir()) / 'YiGeYe-agent-read-v1'
    target = folder / key.hex()
    if hashes is None:
        return result
    if since:
        try:
            old = target.read_bytes()
        except OSError:
            old = None
        if old is not None and len(old) <= MAX_ROWS * HASH_SIZE and digest(key + old).hex() == since:
            patch = changes([old[i:i+HASH_SIZE] for i in range(0, len(old), HASH_SIZE)], hashes, lines)
            delta = f'DELTA {version} (zero-based offsets in previous view)\n' + patch
            if len(delta) < len(result):
                result = delta
    # One snapshot per view. A concurrent writer can only cause a full read.
    try:
        folder.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=folder, delete=False) as f:
            tmp = Path(f.name)
        try:
            tmp.write_bytes(blob)
            os.replace(tmp, target)
        finally:
            tmp.unlink(missing_ok=True)
    except OSError:
        pass
    return result


def session_read(path, since=None, rows=None, full=False):
    """Use a per-launch cursor. Only acknowledge an output after stdout flushes."""
    scope = os.environ.get('YIGEYE_READ_SESSION', '')
    cursor = folder = None
    if re.fullmatch('[a-f0-9]{32}', scope):
        root = Path(tempfile.gettempdir()) / 'YiGeYe-agent-read-v2'
        folder = root / scope
        cursor = folder / (digest(os.fsencode(str(path.resolve())) + repr(rows).encode()).hex()+'.cursor')
        if not since and not full:
            try:
                if time.time() - cursor.stat().st_mtime < 1800:
                    since = cursor.read_text(encoding='ascii')
            except (OSError, ValueError): pass
    output = render(path, None if full else since, rows, folder)
    print(output, flush=True)
    if cursor:
        try:
            folder.mkdir(parents=True, exist_ok=True)
            cursor.write_text(output.split(' ', 2)[1], encoding='ascii')
        except OSError: pass


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('file', type=Path)
    parser.add_argument('--since')
    parser.add_argument('--full', action='store_true', help='Ignore any previous view after context loss')
    parser.add_argument('--rows', type=int, nargs=2)
    args = parser.parse_args()
    if args.rows and not 1 <= args.rows[0] <= args.rows[1]:
        parser.error('expected 1 <= FIRST <= LAST')
    try:
        session_read(args.file, args.since, args.rows, args.full)
    except (OSError, ValueError) as e:
        parser.error(str(e))
