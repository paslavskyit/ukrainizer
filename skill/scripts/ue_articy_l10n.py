"""Nobody Wants to Die: English -> Ukrainian text replacement for legacy (retoc to-legacy) assets.

units <asset.uasset> <units.json>                    - every English line with its Polish and Russian (units.py: never joined by
                                                       the English text alone, "Green" is both a colour and a surname)
apply <asset.uasset> <uk.json {key: uk}> <outdir>    - write patched .uasset/.uexp, each place by its own key
test  <asset.uasset> <outdir>                        - the [ЇҐЄ] marker
"""
import json, os, re, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # python -I does not add it
import units as UN

sys.stdout.reconfigure(encoding="utf-8")
CYR = re.compile('[А-Яа-яЁё]')
LAT = re.compile('^[\x20-\x7e ’‘“”…–—]+$')


def read_fstr(b, p):
    if p + 4 > len(b):
        return None
    L = struct.unpack_from('<i', b, p)[0]
    if 0 < L < 100000:
        e = p + 4 + L
        if e > len(b) or b[e - 1] != 0:
            return None
        try:
            t = b[p + 4:e - 1].decode('utf-8')
        except UnicodeDecodeError:
            return None
    elif -100000 < L < -1:
        e = p + 4 - 2 * L
        if e > len(b) or b[e - 2:e] != b'\0\0':
            return None
        try:
            t = b[p + 4:e - 2].decode('utf-16-le')
        except UnicodeDecodeError:
            return None
    else:
        return None
    if '\0' in t or any(ord(c) < 32 and c not in '\r\n\t' for c in t):
        return None
    return t, e


def runs(b):
    """Yield lists of consecutive FStrings: [(pos, end, text), ...]."""
    p, N = 0, len(b)
    while p < N - 4:
        r = read_fstr(b, p)
        if r is None:
            p += 1
            continue
        run = [(p, r[1], r[0])]
        q = r[1]
        while True:
            r2 = read_fstr(b, q)
            if r2 is None:
                break
            run.append((q, r2[1], r2[0]))
            q = r2[1]
        if len(run) >= 2:
            yield run
            p = q
        else:
            p += 1


# English slot positions per run layout: (run length, Cyrillic indices) -> English indices.
# Empty languages are omitted from the data, so layouts with missing English map to ().
EN_LAYOUT = {
    (12, (9,)): (0,), (13, (9,)): (0,), (13, (10,)): (0,), (11, (8,)): (0,),
    (24, (18, 19)): (0, 9), (24, (18,)): (0, 9), (24, (19,)): (0, 9), (23, (17, 18)): (0, 9),
    (21, (15, 16)): (0,),
    (11, (7,)): (), (10, (7,)): (), (9, (6,)): (), (7, (4,)): (),
}
# Polish slots for the same layouts (the line's main reference)
PL_LAYOUT = {
    (12, (9,)): (8,), (13, (9,)): (8,), (13, (10,)): (8,), (11, (8,)): (7,), (24, (18, 19)): (8, 14), (24, (18,)): (8, 14),
    (24, (19,)): (8, 14), (23, (17, 18)): (8,), (21, (15, 16)): (8,),
}
# (22, (16, 17)) differs per record: decide by checking that slot 8 isn't German
GERMAN_MARK = re.compile('[äöüßÄÖÜ]|^\\[(Schie|Ign)')


def en_targets(b):
    """English strings of every multi-language record: [(pos, end, en, pl, ru)]."""
    out, unknown = [], []
    for run in runs(b):
        if len(run) < 7:
            continue
        cy = tuple(i for i, x in enumerate(run) if CYR.search(x[2]))
        if not cy:
            continue
        key = (len(run), cy)
        if key == (22, (16, 17)):
            idx = (0, 8) if not GERMAN_MARK.search(run[9][2]) and run[8][2].isascii() else (0,)
        elif key in EN_LAYOUT:
            idx = EN_LAYOUT[key]
        else:
            unknown.append(key)
            continue
        rus = [run[i][2] for i in cy]; pls = PL_LAYOUT.get(key, ())
        for f, i in enumerate(idx):
            ru = rus[f] if f < len(rus) else ''
            pl = run[pls[f]][2] if f < len(pls) else ''
            out.append((run[i][0], run[i][1], run[i][2], pl, ru))
    if unknown:
        print('WARNING unknown layouts:', sorted(set(unknown)))
    return out


def fstr_bytes(t):
    if all(ord(c) < 128 for c in t):
        raw = t.encode('ascii') + b'\0'
        return struct.pack('<i', len(raw)) + raw
    raw = t.encode('utf-16-le') + b'\0\0'
    return struct.pack('<i', -(len(raw) // 2)) + raw


def lines(asset):
    b = open(asset[:-6] + 'uexp', 'rb').read()
    return UN.group({'en': en, 'pl': pl, 'ru': ru, 'place': s} for s, _, en, pl, ru in en_targets(b))


def cmd_units(asset, out):
    units, places = lines(asset)
    json.dump(units, open(out, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    print('lines', len(units), 'places', sum(map(len, places.values())))


# --- legacy package header (UE5.3, unversioned, written by retoc) ---
def header_info(h):
    p = 4 + 4 + 16  # tag, legacy ver, ue4/ue5/licensee ver + custom versions count (all zero)
    p += 4  # custom version count
    total_header = struct.unpack_from('<i', h, 0x1c)[0]
    L = struct.unpack_from('<i', h, 0x20)[0]
    p = 0x24 + L
    flags = struct.unpack_from('<I', h, p)[0]
    vals = struct.unpack_from('<9i', h, p + 4)
    name_cnt, name_off, sop_cnt, sop_off, gt_cnt, gt_off, exp_cnt, exp_off, imp_cnt = vals
    return dict(total_header=total_header, exp_cnt=exp_cnt, exp_off=exp_off)


def cmd_apply(asset, ukjson, outdir):
    tr = json.load(open(ukjson, encoding='utf-8'))
    at = {pos: tr[k] for k, ps in lines(asset)[1].items() for pos in ps if tr.get(k)}
    write_patched(asset, outdir, lambda en, pos: at.get(pos))


def cmd_test(asset, outdir):
    write_patched(asset, outdir, lambda en, pos: '[ЇҐЄ] ' + en)


def write_patched(asset, outdir, translate):
    h = bytearray(open(asset, 'rb').read())
    b = open(asset[:-6] + 'uexp', 'rb').read()
    edits = []
    for s, e, en, _, _ in en_targets(b):
        uk = translate(en, s)
        if uk:
            edits.append((s, e, fstr_bytes(uk)))
    edits.sort()
    # build new uexp + offset map
    out, last, deltas = [], 0, []  # deltas: (orig_pos, cumulative delta after this pos)
    d = 0
    for s, e, nb in edits:
        out.append(b[last:s]); out.append(nb); last = e
        d += len(nb) - (e - s)
        deltas.append((e, d))
    out.append(b[last:])
    nu = b''.join(out)
    import bisect
    ends = [x[0] for x in deltas]

    def shift(pos):  # new position of original uexp-relative pos (pos not inside an edited string)
        i = bisect.bisect_right(ends, pos)
        return pos + (deltas[i - 1][1] if i else 0)

    hi = header_info(h)
    hdr = hi['total_header']
    ES = 96
    for k in range(hi['exp_cnt']):
        o = hi['exp_off'] + k * ES
        size, off = struct.unpack_from('<qq', h, o + 28)
        ns = shift(off - hdr)
        ne = shift(off - hdr + size)
        struct.pack_into('<qq', h, o + 28, ne - ns, ns + hdr)
    # BulkDataStartOffset = end of export data (old total minus trailing 4-byte tag)
    old_bulk = hdr + len(b) - 4
    i = h.find(struct.pack('<q', old_bulk))
    assert i > 0, 'BulkDataStartOffset not found'
    struct.pack_into('<q', h, i, hdr + len(nu) - 4)
    os.makedirs(outdir, exist_ok=True)
    name = os.path.basename(asset)
    open(os.path.join(outdir, name), 'wb').write(h)
    open(os.path.join(outdir, name[:-6] + 'uexp'), 'wb').write(nu)
    print('replaced', len(edits), 'strings; uexp', len(b), '->', len(nu))


if __name__ == '__main__':
    c = sys.argv[1]
    if c == 'units':
        cmd_units(sys.argv[2], sys.argv[3])
    elif c == 'apply':
        cmd_apply(sys.argv[2], sys.argv[3], sys.argv[4])
    elif c == 'test':
        cmd_test(sys.argv[2], sys.argv[3])
