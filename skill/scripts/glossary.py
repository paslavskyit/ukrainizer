"""Excerpt of the project's glossary.md for one translator's batch: every rule and note whole, and of the term tables only
the rows whose English term occurs in the batch. glossary.md stays the one file people edit; excerpts are made from it.

  python -I glossary.py <WORK>      # batches/bNN.json -> batches/bNN.glossary.md (pipeline.py batches does it too);
                                    # run again after every change of glossary.md

A row is left out only when its term is surely elsewhere. It always stays when its first cell has no English words (a rule),
has `code`, or when the term is found in no line of the whole game (then it is the search that misses it, not the batch).
Only translators get excerpts: editors, proofreaders and gender checkers read the whole glossary.md.
"""
import glob, json, os, re, sys

WORD = re.compile(r"[A-Za-zÀ-ɏ0-9]+(?:['’.-][A-Za-zÀ-ɏ0-9]+)*")
STOP = {'the', 'a', 'an', 'of', 'to', 'and', 'or', 'in', 'on', 'at', 'for', 'with', 'by', 'is', 'be', 'it', 'your', 'you'}


def stem(w):
    """Rough and generous: Raiders = raider, carried = carry, Jarl's = jarl. Very short words stay as they are."""
    w = re.sub(r"['’]s?$", '', w.lower().replace('’', "'"))
    if len(w) <= 3: return w
    for end, new in (('ies', 'y'), ('ied', 'y'), ('ing', ''), ('ed', ''), ('es', ''), ('s', '')):
        if w.endswith(end) and len(w) - len(end) >= 3: w = w[:-len(end)] + new; break
    if len(w) > 3 and w[-1] == w[-2]: w = w[:-1]  # running -> runn -> run
    return w[:-1] if len(w) > 3 and w[-1] == 'e' else w  # trade, traded, trades


def words(s):
    """Stems of a text; a hyphenated word counts whole and by its parts. Names of variables count too: the sentence around {Health} depends on the term."""
    out = set()
    for w in WORD.findall(re.sub(r'<[^>]*>|\\n', ' ', s or '')): out |= {stem(x) for x in [w, *re.split(r'[-.]', w)] if x}
    return out


def text(x): return ' '.join(str(x[k]) for k in ('en', 'ctx', 'cat') if x.get(k))


def lowercase(lines): return {stem(w) for s in lines for w in WORD.findall(s) if w[0].islower()}


def terms(cell):
    """First cell of a row -> [(stems of one variant, capitalised ones)] or None: not a term, the row stays."""
    if '`' in cell: return None
    out = []
    for part in re.split(r'[/,;:→()…«»"]|\s—\s', cell):
        ws = [w for w in WORD.findall(part) if re.search(r'[A-Za-z]', w) and w.lower() not in STOP]
        if ws: out.append(({stem(w) for w in ws}, {stem(w) for w in ws if w[0].isupper() and len(w) > 3}))
    return out or None


class Lines:
    """Lines of a text by the words they have: {stem: {numbers of lines}}."""
    def __init__(self, texts):
        self.at = {}
        for i, s in enumerate(texts):
            for w in words(s): self.at.setdefault(w, set()).add(i)

    def has(self, variants, low):
        """Does a variant occur: all its words in one line, or one word of a name ("Dani Rojas" — "Dani") — a word the game never writes in lower case."""
        return any(set.intersection(*(self.at.get(w, set()) for w in need)) or any(n in self.at and n not in low for n in names) for need, names in variants)


def tables(md):
    """[text line | (head lines, [(row, its terms)])] in the order of the file."""
    src, out, i = md.splitlines(), [], 0
    while i < len(src):
        if not (src[i].lstrip().startswith('|') and i + 1 < len(src) and re.match(r'^\s*\|\s*:?-{2,}', src[i + 1])): out.append(src[i]); i += 1; continue
        head = src[i:i + 2]; rows = []; i += 2
        while i < len(src) and src[i].lstrip().startswith('|'):
            rows.append((src[i], terms(re.split(r'(?<!\\)\|', src[i].strip().strip('|'))[0]))); i += 1
        out.append((head, rows))
    return out


def excerpts(md, batches, game):
    """(glossary.md text, texts of each batch's lines, texts of the whole game) -> for each batch (excerpt, rows left out, rows in all)."""
    low, G = lowercase(game), Lines(game)
    parts = [x if isinstance(x, str) else (x[0], [(row, t if t and G.has(t, low) else None) for row, t in x[1]]) for x in tables(md)]  # None: the row always stays
    for texts in batches:
        B = Lines(texts); out = []; cut = total = 0
        for x in parts:
            if isinstance(x, str): out.append(x); continue
            rows = [row for row, t in x[1] if t is None or B.has(t, low)]; total += len(x[1]); cut += len(x[1]) - len(rows)
            out += x[0] + rows if rows else ['(термінів цієї таблиці у вашій частині немає)']
        yield '\n'.join(out) + '\n', cut, total


def path(work):
    up = os.path.dirname(os.path.abspath(work))  # old projects: the glossary may lie above work/
    return next((p for p in (os.path.join(work, 'glossary.md'), *([os.path.join(up, 'glossary.md')] if os.path.basename(os.path.abspath(work)) == 'work' else [])) if os.path.isfile(p)), None)


def write(work):
    """-> one line for the report. Old excerpts are always removed first: a stale one is worse than none."""
    for f in glob.glob(os.path.join(work, 'batches', 'b*.glossary.md')): os.remove(f)
    g = path(work); load = lambda p: json.load(open(p, encoding='utf-8-sig'))
    if not g: return 'glossary.md ще немає: коли буде, запустіть glossary.py <WORK>'
    with open(g, encoding='utf-8-sig') as f: md = f.read()
    game = [text(x) for x in load(os.path.join(work, 'units.json'))]; was = now = 0
    files = sorted(glob.glob(os.path.join(work, 'batches', 'b*.json')))
    for b, (s, cut, total) in zip(files, excerpts(md, [[text(x) for x in load(b)] for b in files], game)):
        note = (f'> Витяг із glossary.md для {os.path.basename(b)}: усі правила й лише ті терміни, що є у ваших рядках '
                f'(пропущено {cut} з {total}). Бракує терміна — шукайте його в {g.replace(os.sep, "/")}, а не вигадуйте.\n\n')
        with open(b[:-5] + '.glossary.md', 'w', encoding='utf-8') as f: f.write(note + s)
        was += len(md); now += len(note + s)
    return f'glossary excerpts: {now:,} characters instead of {was:,} ({100 * now // was}%)' if was else 'no batches'


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    if len(sys.argv) != 2 or not os.path.isdir(sys.argv[1]): print(__doc__); return
    print(write(sys.argv[1]))


if __name__ == '__main__': main()
