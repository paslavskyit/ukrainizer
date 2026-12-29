"""Offline deterministic performance checks for Studio search and memory bounds."""
import gc
import sys
from pathlib import Path
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_profile
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'studio'))
import studio as app
from services.search import MAX_BYTES
from services.cache import Cache


def bench(size):
    rows = [dict(id=str(n), en=f"Press the button near room {n}",
                 uk=f"Натисни кнопку в кімнаті {n}", unit={}) for n in range(size)]
    rows[-1]['uk'] = "Знайти п’єсу біля озера"
    pd = dict(rows=rows, has_en=True)

    def find(text):
        return app.editor.select_rows(pd, text, 'all', '', 0, 10, '', '', None, {},
            app.FILTERS, app.has_letters, app.row_group,
            lambda r, notes: dict.fromkeys(('todo', 'rev', 'ov', 'mine', 'warn', 'imp', 'clash', 'sugg'), False))

    start = perf_counter()
    result = find("ОЗЕРА пʼєсу")
    built = perf_counter()
    assert result[1] == 1 and result[0][0]['id'] == str(size-1)
    for word in ("озера", "П’ЄСУ", "nonexistent", str(size-1)):
        result = find(word)
        assert result[1] == int(word != "nonexistent")
    elapsed = (perf_counter()-built)/4
    index = pd['search_index']
    print(f"{size} rows: first {built-start:.3f}s, warm {elapsed:.4f}s/query, index text {index.size/1048576:.2f} MiB")
    assert built-start < 30 and elapsed < 1.5 and index.size <= MAX_BYTES
    cache = Cache(8)
    for n in range(10): cache['pdata:'+str(n)] = n
    assert list(cache.values()) == [8,9]


if __name__ == '__main__':
    for size in (100000, 500000):
        bench(size)
        gc.collect()
