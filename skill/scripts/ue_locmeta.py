"""Unreal Engine .locmeta: the list of languages of a localization target — add Ukrainian as a SEPARATE language.

Next to <culture>/<Target>.locres lies <Target>.locmeta: NativeCulture (the source language), NativeLocRes (its file) and
CompiledCultures (the languages that exist). Many games build the language menu from it; others keep the list in code or in an
asset, then nothing changes in the menu. Hikaro tried 32 games, 11 worked — so test with a marker before translating.

  python -I ue_locmeta.py info      <file.locmeta>
  python -I ue_locmeta.py add       <in.locmeta> <out.locmeta> [--culture uk] [--native]
  python -I ue_locmeta.py roundtrip <file.locmeta>          # read + write gives the same bytes?

add            puts the culture first in CompiledCultures; the source language stays as it was. Try this one first.
add --native   Hikaro's way (The Thaumaturge): the culture becomes NativeCulture, "uk/<Target>.locres" the native file, the old
               native language stays in CompiledCultures. Only if the plain way does not show the language.
Then: uk/<Target>.locres for EVERY target that has a .locmeta (copy of the en one, texts replaced: ue_locres.py), all in one pak.
Steps, fonts, culture data and what may go wrong: references/engines.md, "Українська окремою мовою (Unreal)".
"""
import os, struct, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ue_locres import R, fsb  # noqa: E402

MAGIC = bytes.fromhex('4fee4ca1684855836c4c46bd70da507c')


def read(path):
    """-> {'version', 'native', 'native_locres', 'cultures', 'rest'}; rest = bytes after the list (v2: bIsUGC)."""
    with open(path, 'rb') as f: b = f.read()
    if b[:16] != MAGIC: raise ValueError('це не .locmeta')
    ver = b[16]; r = R(b, 17)
    if ver > 2: raise ValueError(f'невідома версія locmeta: {ver}')
    native, locres = r.fs(), r.fs()
    cultures = [r.fs() for _ in range(r.i32())] if ver >= 1 else []
    return {'version': ver, 'native': native, 'native_locres': locres, 'cultures': cultures, 'rest': b[r.p:]}


def dump(m):
    b = MAGIC + bytes([m['version']]) + fsb(m['native']) + fsb(m['native_locres'])
    if m['version'] >= 1: b += struct.pack('<i', len(m['cultures'])) + b''.join(map(fsb, m['cultures']))
    return b + m['rest']


def add(m, culture='uk', native=False):
    """A copy of m with one more language."""
    if m['version'] < 1: raise ValueError('у locmeta версії 0 немає списку мов: гра бере їх з іншого місця')
    m = dict(m, cultures=[culture] + [c for c in m['cultures'] if c != culture])
    if native:
        if m['native'] not in m['cultures']: m['cultures'].append(m['native'])
        m['native_locres'] = culture + '/' + m['native_locres'].replace('\\', '/').rsplit('/', 1)[-1]; m['native'] = culture
    return m


def main():
    sys.stdout.reconfigure(encoding='utf-8'); a = sys.argv[1:]
    native = '--native' in a
    if native: a.remove('--native')
    culture = 'uk'
    if '--culture' in a: i = a.index('--culture'); culture = a[i + 1]; del a[i:i + 2]
    if len(a) < 2 or a[0] not in ('info', 'add', 'roundtrip') or (a[0] == 'add' and len(a) < 3): print(__doc__); return
    m = read(a[1])
    if a[0] == 'roundtrip':
        with open(a[1], 'rb') as f: print('OK: байт-у-байт' if dump(m) == f.read() else 'УВАГА: файли відрізняються'); return
    if a[0] == 'add':
        m = add(m, culture, native)
        with open(a[2], 'wb') as f: f.write(dump(m))
    print(f"версія {m['version']}, мова оригіналу {m['native']} ({m['native_locres']}), мови: {', '.join(m['cultures']) or '—'}")


if __name__ == '__main__': main()
