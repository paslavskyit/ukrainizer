"""GameMaker locale JSON tool (plain or base64-wrapped JSON, e.g. CONSCRIPT: UTF-8 BOM + base64, no '=' padding).

Values are replaced in place (layout, escapes and key order of the original stay byte-identical),
so `roundtrip` must print OK before anything else.

  python -I gm_locale.py roundtrip <locale.json>...                  # decode→encode byte-exact?
  python -I gm_locale.py decode <locale.json> <out.txt>              # plain JSON text (to read/grep)
  python -I gm_locale.py units <src_locale> <units.json> pl=<pl_locale> [cs=<cs_locale>] [ru=<ru_locale>]
                                                                     # [{key,en,pl,…}] in file order; Polish = main reference
  python -I gm_locale.py test <src_locale> <out_locale> [--marker "[ЇҐЄ] "] [--lang-key lang_en --lang-name Українська] [--keep k1,k2]
  python -I gm_locale.py build <src_locale> <translation.json> <out_locale> [--keep k1,k2]
  python -I gm_locale.py install <out_locale> <save_dir>/<same relative path>   # plain copy + verify

Keys: flat objects use the key itself; nested objects use "a/b/c" paths.
Save-area override: GameMaker reads %LOCALAPPDATA%\\<game_save_id>\\<relative path> before the game folder,
so installing there leaves game files untouched (confirm with a marker test).
"""
import base64, json, os, re, shutil, sys

sys.stdout.reconfigure(encoding='utf-8')
BOM = b'\xef\xbb\xbf'
TOK = re.compile(r'"(?:[^"\\]|\\.)*"|[{}\[\]:,]|[^\s{}\[\]:,"]+|\s+')


class Locale:
    def __init__(self, path):
        raw = open(path, 'rb').read()
        self.bom = raw.startswith(BOM)
        body = raw[3:] if self.bom else raw
        try:
            self.text = body.decode('utf-8')
            json.loads(self.text)
            self.b64 = False
        except (UnicodeDecodeError, ValueError):
            s = body.decode('ascii').strip()
            self.pad = s.endswith('=')
            self.tail = body[len(body.rstrip()):]            # trailing whitespace after base64
            self.text = base64.b64decode(s + '=' * (-len(s) % 4)).decode('utf-8')
            json.loads(self.text)
            self.b64 = True

    def encode(self, text):
        if not self.b64:
            data = text.encode('utf-8')
        else:
            data = base64.b64encode(text.encode('utf-8'))
            if not self.pad:
                data = data.rstrip(b'=')
            data += self.tail
        return (BOM if self.bom else b'') + data


def pairs(text):
    """Yield (path, start, end, raw_token) for every string VALUE in the JSON text."""
    stack, key, expect_value = [], None, False
    pos = 0
    for m in TOK.finditer(text):
        t = m.group(0)
        if t.isspace():
            continue
        if t in '{[':
            stack.append([t, key if expect_value else None, 0])
            expect_value = False; key = None
        elif t in '}]':
            stack.pop(); expect_value = False
        elif t == ':':
            expect_value = True
        elif t == ',':
            expect_value = False
            if stack and stack[-1][0] == '[':
                stack[-1][2] += 1
        else:
            in_array = stack and stack[-1][0] == '['
            if t.startswith('"') and not expect_value and not in_array:
                key = json.loads(t)
                continue
            if t.startswith('"'):
                parts = [s[1] for s in stack[1:] if s[1] is not None]
                leaf = str(stack[-1][2]) if in_array else key
                yield '/'.join(parts + [leaf]), m.start(), m.end(), t
            expect_value = False


def values(text):
    return {p: json.loads(t) for p, _, _, t in pairs(text)}


def replace(text, new):
    """new: {path: str}. Only changed values are re-escaped; everything else is kept byte-for-byte."""
    out, last = [], 0
    for p, s, e, t in pairs(text):
        if p in new and new[p] != json.loads(t):
            out.append(text[last:s]); out.append(json.dumps(new[p], ensure_ascii=False)); last = e
    out.append(text[last:])
    res = ''.join(out)
    json.loads(res)
    return res


def arg(name, default=None):
    if name in sys.argv:
        i = sys.argv.index(name); v = sys.argv[i + 1]; del sys.argv[i:i + 2]; return v
    return default


def main():
    marker = arg('--marker', '[ЇҐЄ] ')
    lang_key = arg('--lang-key'); lang_name = arg('--lang-name', 'Українська')
    keep = set(filter(None, (arg('--keep', '') or '').split(',')))
    cmd, a = sys.argv[1], sys.argv[2:]
    if cmd == 'roundtrip':
        ok = True
        for p in a:
            L = Locale(p)
            same = L.encode(L.text) == open(p, 'rb').read() and replace(L.text, values(L.text)) == L.text
            ok &= same
            print(os.path.basename(p), 'base64' if L.b64 else 'plain', 'BOM' if L.bom else '', len(values(L.text)), 'strings', 'OK' if same else 'MISMATCH')
        sys.exit(0 if ok else 1)
    if cmd == 'decode':
        open(a[1], 'w', encoding='utf-8', newline='').write(Locale(a[0]).text)
    elif cmd == 'units':
        src = values(Locale(a[0]).text)
        refs = {}
        for spec in a[2:]:
            lang, _, path = spec.partition('=')
            if not path: sys.exit(f'reference must be lang=path (e.g. pl=locale_pl.json), got {spec!r}')
            refs[lang] = values(Locale(path).text)
        json.dump([{'key': k, 'en': v, **{l: r.get(k, '') for l, r in refs.items()}} for k, v in src.items()],
                  open(a[1], 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        print('units', len(src), '|', ' | '.join(f'{l}: missing {sum(k not in r for k in src)}' for l, r in refs.items()) or 'no references')
    elif cmd in ('test', 'build'):
        L = Locale(a[0]); v = values(L.text)
        if cmd == 'test':
            new = {k: (marker + s if s.strip() and k not in keep else s) for k, s in v.items()}
            if lang_key: new[lang_key] = marker + lang_name
            out = a[1]
        else:
            tr = json.load(open(a[1], encoding='utf-8'))
            new = {k: tr[k] for k in v if k in tr and k not in keep and tr[k] is not None}
            miss = [k for k, s in v.items() if k not in new and s.strip() and k not in keep]
            print('translated', len(new), 'missing', len(miss), miss[:10])
            out = a[2]
        data = L.encode(replace(L.text, new))
        os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
        open(out, 'wb').write(data)
        assert values(Locale(out).text) == {**v, **new}
        print('built', out, len(data), 'bytes')
    elif cmd == 'install':
        os.makedirs(os.path.dirname(os.path.abspath(a[1])), exist_ok=True)
        shutil.copyfile(a[0], a[1])
        assert open(a[0], 'rb').read() == open(a[1], 'rb').read()
        print('installed', a[1])
    else:
        print(__doc__)


if __name__ == '__main__':
    main()
