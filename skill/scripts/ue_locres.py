"""Unreal Engine .locres (рядки локалізації): читання всіх версій і запис назад. Лише стандартна бібліотека.

Ключ рядка — "<namespace>|<key>" (так само, як у units.json проєктів The Mound і Norse).

  python -I ue_locres.py info      <file.locres>                 # версія, простори імен, кількість рядків
  python -I ue_locres.py dump      <file.locres> <out.json>      # {"ns|key": "текст"} — для units.json чи імпорту чужого перекладу
  python -I ue_locres.py roundtrip <in.locres> <out.locres>      # прочитати й записати; файли мають збігтися байт-у-байт

Версії: 0 Legacy (без magic), 1 Compact, 2 Optimized_CRC32, 3 Optimized_CityHash64_UTF16 (UE 4.24+ і UE5).
Записувати вміє 2 і 3 — хеші ключів і оригіналів беруться з прочитаного файлу, тож перераховувати їх не треба:
  ns, strs, ver = read(p); strs[ns[0][2][0][3]][0] = 'Новий текст'; write(out, ns, strs, ver)
Мод кладуть у Content/Paks/~mods/zzz_<Name>_P.pak (repak pack --version V11) або IoStore (retoc) — див. references/engines.md.
"""
import json, struct, sys

sys.stdout.reconfigure(encoding='utf-8')
MAGIC = bytes.fromhex('0e147475674a03fc4a15909dc3377f1b')


class R:
    def __init__(s, b, p=0): s.b = b; s.p = p
    def u32(s): v = struct.unpack_from('<I', s.b, s.p)[0]; s.p += 4; return v
    def i32(s): v = struct.unpack_from('<i', s.b, s.p)[0]; s.p += 4; return v
    def i64(s): v = struct.unpack_from('<q', s.b, s.p)[0]; s.p += 8; return v

    def fs(s):
        """FString: int32 length; > 0 — ANSI with \\0, < 0 — UTF-16LE characters with \\0\\0, 0 — empty."""
        n = s.i32()
        if n == 0: return ''
        if n < 0: v = s.b[s.p:s.p - 2 * n].decode('utf-16-le')[:-1]; s.p += -2 * n
        else: v = s.b[s.p:s.p + n].decode('latin-1')[:-1]; s.p += n
        return v


def read(path):
    """-> (namespaces, strings, version).
    namespaces = [[ns_hash, ns_name, [[key_hash, key, source_hash, string_index], ...]], ...] (hashes 0 before v2)
    strings    = [[text, ref_count], ...] (ref_count -1 before v2). Legacy (v0) keeps strings inline: index into the same list."""
    b = open(path, 'rb').read(); r = R(b)
    if b[:16] == MAGIC:
        ver = b[16]; r.p = 17
        if ver > 3: raise ValueError(f'невідома версія locres: {ver}')
        soff = r.i64()
    else:
        ver, soff = 0, None
    if ver >= 2: r.u32()  # entries count
    ns, strs = [], []
    for _ in range(r.u32()):
        h = r.u32() if ver >= 2 else 0
        name = r.fs(); keys = []
        for _ in range(r.u32()):
            kh = r.u32() if ver >= 2 else 0
            k = r.fs(); sh = r.u32()
            if ver >= 1: si = r.i32()
            else: si = len(strs); strs.append([r.fs(), -1])
            keys.append([kh, k, sh, si])
        ns.append([h, name, keys])
    if ver >= 1:
        r.p = soff
        for _ in range(r.i32()): strs.append([r.fs(), r.i32() if ver >= 2 else -1])
    return ns, strs, ver


def fsb(s):
    if s == '': return struct.pack('<i', 1) + b'\0'
    try:
        e = (s + '\0').encode('ascii'); return struct.pack('<i', len(e)) + e
    except UnicodeEncodeError:
        e = (s + '\0').encode('utf-16-le'); return struct.pack('<i', -(len(e) // 2)) + e


def write(path, ns, strs, ver=3):
    if ver not in (2, 3): raise ValueError('записувати вміємо лише locres версій 2 і 3')
    body = struct.pack('<II', sum(len(k) for _, _, k in ns), len(ns))
    for h, name, keys in ns:
        body += struct.pack('<I', h) + fsb(name) + struct.pack('<I', len(keys))
        for kh, k, sh, si in keys: body += struct.pack('<I', kh) + fsb(k) + struct.pack('<Ii', sh, si)
    soff = 16 + 1 + 8 + len(body)
    tail = struct.pack('<i', len(strs)) + b''.join(fsb(s) + struct.pack('<i', rc) for s, rc in strs)
    open(path, 'wb').write(MAGIC + bytes([ver]) + struct.pack('<q', soff) + body + tail)


def entries(path):
    """{"ns|key": text} in file order."""
    ns, strs, _ = read(path); out = {}
    for _, name, keys in ns:
        for _, k, _, si in keys: out[name + '|' + k] = strs[si][0]
    return out


def main():
    a = sys.argv[1:]
    if not a or a[0] not in ('info', 'dump', 'roundtrip') or len(a) < (3 if a[0] != 'info' else 2):
        print(__doc__); return
    if a[0] == 'info':
        ns, strs, ver = read(a[1])
        print(f'версія {ver}, просторів імен {len(ns)}, ключів {sum(len(k) for _, _, k in ns)}, унікальних рядків {len(strs)}')
        for _, name, keys in sorted(ns, key=lambda x: -len(x[2]))[:15]: print(f'  {name or "(без назви)"}: {len(keys)}')
    elif a[0] == 'dump':
        e = entries(a[1]); json.dump(e, open(a[2], 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
        print(len(e), 'рядків ->', a[2])
    else:
        ns, strs, ver = read(a[1]); write(a[2], ns, strs, ver)
        same = open(a[1], 'rb').read() == open(a[2], 'rb').read()
        print('OK: байт-у-байт' if same else 'УВАГА: файли відрізняються (порожні рядки чи ANSI/UTF-16 записані інакше)')


if __name__ == '__main__':
    main()
