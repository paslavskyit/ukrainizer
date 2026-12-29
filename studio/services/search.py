"""Bounded block index for substring search. Exact matching stays in editor.select_rows."""
from threading import Lock
import zlib

BUILD = Lock()
BLOCK = 128
MAX_BYTES = 48 << 20


def norm(s):
    return s.lower().replace('’', "'").replace('ʼ', "'")


class SearchIndex:
    def __init__(self, rows, has_en, letters, group):
        self.blocks = []
        self.groups = {}
        self.size = 0
        for start in range(0, len(rows), BLOCK):
            fields = []
            for row in rows[start:start + BLOCK]:
                if has_en and not letters(row['en']): continue
                g = group(row)
                self.groups[g] = self.groups.get(g, 0) + 1
                fields.extend((norm(row['en']), norm(row['uk']), row['id'].lower()))
            text = chr(0).join(fields).encode('utf8', 'surrogatepass')
            # Preserve space for long games without decompressing the common prefix.
            if self.size >= MAX_BYTES * 2 // 3:
                text = b'Z' + zlib.compress(text, 1)
            else:
                text = b'U' + text
            if self.size + text.__sizeof__() <= MAX_BYTES:
                self.size += text.__sizeof__()
                self.blocks.append(text)
            else:
                self.blocks.append(None)  # never omit a row because of the memory ceiling

    def candidates(self, rows, words):
        words = sorted((w.encode('utf8', 'surrogatepass') for w in words), key=len, reverse=True)
        for i, text in enumerate(self.blocks):
            if text is not None and text.startswith(b'Z'): text = zlib.decompress(text[1:])
            if text is None or all(w in text for w in words):
                yield from rows[i * BLOCK:(i + 1) * BLOCK]


def index_for(pd, letters, group):
    if 'search_index' not in pd:
        with BUILD:
            if 'search_index' not in pd:
                pd['search_index'] = SearchIndex(pd['rows'], pd['has_en'], letters, group)
    return pd['search_index']
