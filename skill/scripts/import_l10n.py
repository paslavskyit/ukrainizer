"""Імпорт чужої готової української локалізації в конвеєр: зіставити її рядки з units.json гри і записати базу для перевірок.

  python -I import_l10n.py <WORK> <uk.json> [<uk2.json> ...] [--name "Назва"] [--author "Автор"] [--by key|en] [--replace]

<WORK> — тека з units.json ([{key, en, <pl/cs/ru>}], ключі гри). <uk.json> — рядки чужого перекладу, витягнуті з його мода:
  {"ключ": "український текст"}  (наприклад, ue_locres.py dump)  або  {"English text": "український текст"}
  або список [{key|id, uk}] / [{en, uk}] / [{key, en, uk}]. Кілька файлів зливаються (пізніший сильніший).
Зіставлення: за ключем гри або, якщо так збігається більше рядків, за англійським текстом (--by — примусово).

Пише в <WORK>:
  imported_uk.json   {key: uk} — чужий переклад як він є. Його не правлять: це точка відліку «що змінили ми»
                     (ЇҐЄ Studio показує фільтр «Змінені після імпорту» та історію рядка), а pipeline.py merge бере
                     його за основу, поверх — out/ перекладачів і overrides.json.
  import_report.json скільки зіставлено; missing — рядки гри без перекладу (нові в грі чи пропущені автором),
                     extra — рядки чужого перекладу, яких у грі немає (стара версія гри?), same_as_en — лишилися англійською,
                     problems — розбіжні змінні/теги, переноси, пробіли, російські літери.
  translation_uk.json — лише якщо його ще немає (або --replace: старий іде в translation_uk.before_import.json):
                     імпортовані рядки + рядки без літер як в оригіналі + overrides.json зверху.
Далі: pipeline.py batches <WORK> N --missing (перекласти лише відсутнє) → merge → QA, словник, русизми → редактура…
"""
import json, os, re, shutil, sys, time

sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pipeline as PL  # noqa: E402  same atomic writer and checks as the pipeline

LETTERS = re.compile(r'[A-Za-zÀ-ÿ]{2,}')


def norm(s): return re.sub(r'\s+', ' ', str(s or '')).strip()


def triples(data):
    """-> [(key or None, en or None, uk)] from a dict or a list of records."""
    if isinstance(data, dict): return [(str(k), str(k), v) for k, v in data.items() if isinstance(v, str)]
    out = []
    for x in data if isinstance(data, list) else []:
        if not isinstance(x, dict) or not isinstance(x.get('uk'), str): continue
        k = x.get('key', x.get('id'))
        out.append((None if k is None else str(k), x.get('en'), x['uk']))
    return out


def match(units, items, by=None):
    """-> ({key: uk}, mode, extra[source ids that matched nothing])."""
    keys = {u['key'] for u in units}
    by_en = {}
    for u in units: by_en.setdefault(norm(u['en']), []).append(u['key'])
    hits_key = sum(1 for k, _, _ in items if k in keys)
    hits_en = sum(1 for _, e, _ in items if e is not None and norm(e) in by_en)
    mode = by or ('key' if hits_key >= hits_en else 'en')
    out, extra = {}, []
    for k, e, uk in items:
        if mode == 'key' and k in keys: out[k] = uk
        elif mode == 'en' and e is not None and norm(e) in by_en:
            for kk in by_en[norm(e)]: out[kk] = uk
        else: extra.append(k if k is not None else e)
    return out, mode, extra


def main():
    name, author, by = PL.opt('--name', ''), PL.opt('--author', ''), PL.opt('--by'); replace = PL.flag('--replace')
    a = sys.argv[1:]  # opt/flag took the options out
    if len(a) < 2 or by not in (None, 'key', 'en'): print(__doc__); sys.exit(1)
    work, sources = a[0], a[1:]
    units = PL.load(os.path.join(work, 'units.json'))
    if not units: sys.exit(f'Немає {os.path.join(work, "units.json")} — спершу витягніть англійські рядки гри (крок 1 скіла).')
    items = []
    for s in sources: items += triples(json.load(open(s, encoding='utf-8-sig')))
    got, mode, extra = match(units, items, by)
    imported = {u['key']: got[u['key']] for u in units if got.get(u['key'], '').strip()}
    en = {u['key']: u['en'] for u in units}
    text = [u for u in units if LETTERS.search(u['en'])]
    missing = [u['key'] for u in text if u['key'] not in imported]
    same = [k for k, v in imported.items() if LETTERS.search(en[k]) and norm(v) == norm(en[k])]
    probs = [{'id': k, 'problems': p} for k, v in imported.items() for p in [PL.problems(en[k], v)] if p]
    PL.save(os.path.join(work, 'imported_uk.json'), imported)
    report = {'name': name, 'author': author, 'date': time.strftime('%Y-%m-%d %H:%M'), 'sources': [os.path.basename(s) for s in sources],
              'mode': mode, 'units': len(units), 'text_units': len(text), 'matched': len(imported),
              'missing': missing, 'extra': extra, 'same_as_en': same, 'problems': probs}
    PL.save(os.path.join(work, 'import_report.json'), report)
    tp = os.path.join(work, 'translation_uk.json'); wrote = False
    if replace or not os.path.exists(tp):
        if os.path.exists(tp): shutil.copyfile(tp, tp.replace('.json', '.before_import.json'))
        tr = {}
        for u in units:
            k = u['key']
            if k in imported: tr[k] = imported[k]
            elif not LETTERS.search(u['en']): tr[k] = u['en']
        tr.update({k: v for k, v in PL.overrides(work).items() if k in en})
        PL.save(tp, tr); PL.write_qa(work, units, tr); wrote = True
    print(f'зіставлено за {"ключем" if mode == "key" else "англійським текстом"}: {len(imported)} з {len(text)} рядків з текстом'
          f' | без перекладу: {len(missing)} | зайвих у чужому: {len(extra)} | лишилися англійською: {len(same)}'
          f' | з проблемами (змінні, переноси…): {len(probs)}')
    print('translation_uk.json', 'записано' if wrote else 'вже є — не чіпав (--replace, щоб замінити)')


if __name__ == '__main__':
    main()
