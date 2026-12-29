"""Самоперевірка запису правок: ЇҐЄ Studio (save_row) і конвеєр скіла (merge / apply / split). Лише стандартна бібліотека.

Запуск:  python -I tools\\selftest.py      Код виходу 0 і «OK» — усе гаразд; інакше AssertionError з назвою випадку.
"""
import shutil, json, os, subprocess, sys, tempfile, threading, time
sys.dont_write_bytecode = True
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import test_profile  # noqa: E402, F401
sys.path.insert(0, os.path.join(ROOT, 'studio'))
import studio as S  # noqa: E402
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import release_snapshot as R  # noqa: E402  (studio put skill/scripts on sys.path)

# Large portable files, stale data, legacy snapshots and overlapping store identifiers.
with tempfile.TemporaryDirectory() as temp:
    from pathlib import Path
    root = Path(temp)
    src = root / 'Test_UA'; src.mkdir()
    large = src / 'large.json'
    with large.open('wb') as stream: stream.truncate((60 << 20) + 1)
    p = dict(dir=str(src), id='Test_UA', uid='uid', title='Test', name='Test', store='gog', appid='42')
    old = src / 'old.json'; old.write_text('{}')
    assert S.backup_one(p, temp) == 2
    old.unlink()
    assert S.backup_one(p, temp) == 0
    backup = root / 'Test_UA.uid'; meta = json.loads((backup / 'backup.json').read_text(encoding='utf8'))
    games = [dict(store=k, appid='42', path=k) for k in ('steam', 'gog')]
    dest = root / 'restored'
    assert S.backups.restore(backup, dest, meta, games)['store'] == 'gog'
    assert not (dest / old.name).exists() and (dest / large.name).stat().st_size == large.stat().st_size
    with (backup / large.name).open('r+b') as fp: fp.write(b'X')
    try: S.backups.restore(backup, root / 'corrupt', meta, games); raise AssertionError('checksum')
    except ValueError as e: assert 'SHA-256' in str(e)
    assert not (root / 'corrupt').exists()
    (backup / large.name).unlink()
    try: S.backups.restore(backup, root / 'broken', meta, games); raise AssertionError('missing file')
    except ValueError: pass
    del meta['manifest'], meta['sha256'], meta['version']
    assert not S.backups.restore(backup, root / 'legacy', meta, games[:1])
    assert (root / 'legacy' / old.name).exists()

# Two concurrent operations share a single remaining allowance.
from concurrent.futures import ThreadPoolExecutor
ledger = {'tokens': 0}
def charge(_):
    with S.billing.reserve('test', True, lambda: False):
        if S.billing.remaining(dict(budget_usd=None, budget_tokens=1), ledger)[1]:
            time.sleep(.02)
            ledger['tokens'] += 1
with ThreadPoolExecutor(2) as pool: list(pool.map(charge, range(2)))
assert ledger['tokens'] == 1
from unittest.mock import patch, MagicMock
# Single-line requests, reviews and notes must respect a batch paid by the same API key.
proc = MagicMock()
proc.poll.return_value = None
with patch.dict(S.RUNS, {'game': dict(provider='anthropic', proc=proc)}), \
     patch.object(S, 'agent_info', return_value={'auth': 'key'}), \
     patch.object(S, 'prov_cfg', return_value={'budget_tokens': 10}):
    for provider in ('anthropic', 'claude'):
        try:
            with S.allowance(provider): raise AssertionError('active batch did not reserve the budget')
        except ValueError: pass
    proc.poll.return_value = 0
    with S.allowance('claude'): pass
try:
    with S.billing.reserve('test', True, lambda: True): raise AssertionError('batch still running')
except ValueError: pass

PIPE = os.path.join(ROOT, 'skill', 'scripts', 'pipeline.py')


def put(p, data): json.dump(data, open(p, 'w', encoding='utf-8'), ensure_ascii=False)
def get(p): return json.load(open(p, encoding='utf-8'))
def pipe(*args):
    r = subprocess.run([sys.executable, '-I', PIPE, *args], capture_output=True, encoding='utf-8', errors='replace')
    assert r.returncode == 0, f'pipeline.py {args[0]} впав:\n{r.stderr}'


with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
    import agent_read as AR
    from pathlib import Path
    source = Path(tmp) / 'notes.md'
    cache = Path(tmp) / 'cache'
    source.write_text('гра\n' * 60 + 'кінець\n', encoding='utf-8')
    initial = AR.render(source, cache=cache)
    token = initial.split()[1]
    assert AR.render(source, token, cache=cache) == 'UNCHANGED ' + token
    assert AR.render(source, cache=cache) == initial  # a new agent
    assert AR.render(source, token, [1, 2], cache).startswith('FULL ')
    stamp = source.stat().st_mtime_ns
    source.write_text('гра\n' * 60 + 'гравці\n', encoding='utf-8')
    os.utime(source, ns=(stamp, stamp))
    delta = AR.render(source, token, cache=cache)
    assert delta.startswith('DELTA ') and 'offset 60, remove 1, insert 1' in delta and 'гравці' in delta
    assert AR.render(source, token, cache=cache).startswith('FULL ')  # stale snapshot
    assert AR.changes([1, 2], [2], ['b']) == '@@ old offset 0, remove 1, insert 0 @@\n'
    batch = Path(tmp) / 'rows.json'
    put(batch, [{'id': 1}, {'id': 2, 'ctx': 'меню'}])
    assert AR.render(batch, rows=[2, 2], cache=cache).endswith('{"id":2,"ctx":"меню"}\n')
    S.HOME = tmp  # Studio looks for projects (<Name>_UA) here
    d = os.path.join(tmp, 'T_UA'); os.makedirs(os.path.join(d, 'out'))
    tr, ov = os.path.join(d, 'translation_uk.json'), os.path.join(d, 'overrides.json')
    put(os.path.join(d, 'project.json'), {'game_path': tmp})
    put(os.path.join(d, 'units.json'), [{'key': 'a', 'en': 'Open {0}'}, {'key': 'b', 'en': 'Close'}, {'key': 'c', 'en': 'Wait'}])
    put(os.path.join(d, 'out', 'b01.json'), [{'id': 'a', 'uk': 'Відкрити {0}'}, {'id': 'b', 'uk': 'Закрити'}])  # 'c' пропущено
    pipe('merge', d)

    me = S.PL.me()['id']; jd = os.path.join(d, S.PL.EDITS)
    code, _ = S.save_row({'id': 'T_UA', 'k': 'b', 'uk': 'Зачинити'})
    assert code == 200 and get(tr)['b'] == 'Зачинити' and not os.path.exists(ov), 'правка Studio (dict) — не в overrides.json'
    assert [(x['id'], x['new'], x['old'], x['src'], x['who']) for x in S.PL.journal(d)] == [('b', 'Зачинити', 'Закрити', 'studio', me)], 'правка Studio — у журнал учасника'
    assert os.listdir(jd) == [me + '.jsonl'] and S.edits_log(d)['b'][0]['new'] == 'Зачинити', 'журнал edits/<учасник>.jsonl'

    broken = '{"b": "Зачинити",}'
    open(ov, 'w', encoding='utf-8').write(broken)
    code, _ = S.save_row({'id': 'T_UA', 'k': 'a', 'uk': 'Відчинити {0}'})
    assert code == 200 and open(ov, encoding='utf-8').read() == broken and get(tr)['a'] == 'Відчинити {0}', 'пошкоджений overrides.json Studio не чіпає'
    os.remove(ov)

    pipe('merge', d)
    assert (get(tr)['a'], get(tr)['b']) == ('Відчинити {0}', 'Зачинити'), 'merge накладає журнал правок'
    open(os.path.join(d, 'rules.py'), 'w', encoding='utf-8').write("import re\nRULES = [(re.compile('Зачинити'), 'Закрити')]\n")
    pipe('apply', d)
    assert get(tr)['b'] == 'Зачинити', 'ручна правка сильніша за rules.py'
    put(ov, [{'id': 'b', 'uk': 'Причинити', 'why': ''}, {'id': 'c', 'uk': 'Чекати', 'why': ''}])
    pipe('apply', d)
    assert (get(tr)['b'], get(tr)['c']) == ('Зачинити', 'Чекати'), 'apply читає overrides.json у вигляді списку, журнал сильніший'
    # two people, one game: each writes only their own journal; the latest edit of a line wins, whoever made it
    t0 = S.PL.journal(d)[-1]['ts']
    with open(os.path.join(jd, 'olena.jsonl'), 'w', encoding='utf-8') as f:
        f.write(json.dumps({'ts': t0 + 0.01, 'id': 'b', 'new': 'Причинити', 'old': 'Зачинити', 'by': 'Олена', 'src': 'studio'}, ensure_ascii=False) + '\n{"ts": 1, "id": "a", "new": "Давнє"}\n{"обрізано')
    pipe('merge', d)
    assert (get(tr)['a'], get(tr)['b']) == ('Відчинити {0}', 'Причинити'), 'остання правка рядка перемагає, давня чужа — ні'
    assert S.row_details('T_UA', 'b')['history'][-1]['stage'] == 'Правка: Олена', 'в історії рядка видно, чия правка'
    fx = os.path.join(tmp, 'fix.json'); put(fx, [{'id': 'c', 'uk': 'Зачекати'}, {'id': 'a', 'uk': 'Без змінної'}, {'id': 'zz', 'uk': 'x'}])
    r = subprocess.run([sys.executable, '-I', PIPE, 'fix', d, fx, '--why', 'глосарій'], capture_output=True, encoding='utf-8', errors='replace')
    assert r.returncode == 1 and 'REFUSED 2' in r.stdout and get(tr)['c'] == 'Зачекати', ('fix: зламане відкинуто, решта — у журнал і переклад', r.stdout, r.stderr)
    assert S.PL.journal(d)[-1]['src'] == 'claude' and 'c' not in S.edits_log(d) and S.overrides_map(d)['c']['uk'] == 'Зачекати', 'виправлення ШІ — не «ваша правка»'
    p0 = get(os.path.join(d, 'project.json')); S.local_set({'id': 'T_UA', 'mode': 'local', 'provider': 'groq'})
    assert get(os.path.join(d, 'project.json')) == p0 and get(os.path.join(d, S.PL.LOCAL))['llm_provider'] == 'groq' and S.load_project('T_UA')['translator'] == 'local', 'вибір перекладача — у local.json'
    assert not S.portable(S.PL.LOCAL) and S.portable('edits/olena.jsonl') and S.portable('usage/olena.jsonl'), 'local.json не передається, журнали — так'
    shutil.rmtree(jd); os.remove(os.path.join(d, S.PL.LOCAL)); os.remove(ov); pipe('merge', d)
    # reviewer edits (editors -> proofreaders -> gender) survive a re-merge, in stage and natural file order
    put(ov, {})
    for sub in ('review_out', 'proof_out'): os.makedirs(os.path.join(d, sub), exist_ok=True)
    put(os.path.join(d, 'review_out', 'review1.json'), [{'id': 'a', 'uk': 'Відчинити {0}', 'why': ''}])
    put(os.path.join(d, 'proof_out', 'proof2.json'), [{'id': 'a', 'uk': 'Відчини {0}', 'why': ''}])
    put(os.path.join(d, 'proof_out', 'proof10.json'), [{'id': 'a', 'uk': 'Відчиніть {0}', 'why': ''}, {'id': 'b', 'uk': 'Зламано', 'why': ''}])
    pipe('apply', d, '--reviews', 'review_out/*.json')
    assert get(tr)['a'] == 'Відчинити {0}', 'apply застосовує правку редактора'
    pipe('merge', d)
    assert get(tr)['a'] == 'Відчиніть {0}', 'merge не губить правки рецензентів (і proof10 після proof2)'
    put(os.path.join(d, 'proof_out', 'proof10.json'), [{'id': 'a', 'uk': 'Відчиніть', 'why': ''}])  # lost {0}
    pipe('merge', d)
    assert get(tr)['a'] == 'Відчини {0}', 'merge відкидає правку, що ламає змінні'
    put(ov, {'a': 'Моя правка {0}'})
    pipe('merge', d)
    assert get(tr)['a'] == 'Моя правка {0}', 'ручна правка сильніша за правки рецензентів'
    for sub in ('review_out', 'proof_out'): shutil.rmtree(os.path.join(d, sub))
    put(ov, [{'id': 'b', 'uk': 'Причинити', 'why': ''}])
    pipe('merge', d)
    # shared UI memory: labels are filled without a translator, a translator's own text still wins; compact files; self-check
    md = os.path.join(tmp, 'M_UA')
    os.makedirs(md); put(os.path.join(md, 'units.json'), [{'key': 's', 'en': 'SETTINGS:', 'ru': 'x'}, {'key': 'o', 'en': 'Medium', 'pl': 'P', 'ru': 'R'},
                                                          {'key': 'h', 'en': 'Hello {0}', 'ru': 'R'}])
    pipe('batches', md, '1')
    assert get(os.path.join(md, 'mem.json')) == {'s': 'НАЛАШТУВАННЯ:'}, "пам'ять заповнює відомий напис у регістрі оригіналу"
    b = get(os.path.join(md, 'batches', 'b01.json'))
    assert [x['id'] for x in b] == ['o', 'h'] and b[0]['mem'] and 'ru' not in b[0] and b[1]['ru'] == 'R', 'перекладач: варіанти й одна довідка'
    put(os.path.join(md, 'out', 'b01.json'), [{'id': 'o', 'uk': 'Середній'}, {'id': 'h', 'uk': 'Привіт'}])
    r = subprocess.run([sys.executable, '-I', PIPE, 'check', md, os.path.join(md, 'out', 'b01.json')], capture_output=True, encoding='utf-8', errors='replace')
    assert r.returncode == 1 and 'BAD h' in r.stdout, 'check знаходить втрачену змінну'
    pipe('merge', md)
    assert get(os.path.join(md, 'translation_uk.json'))['s'] == 'НАЛАШТУВАННЯ:', "merge бере напис із пам'яті"
    put(os.path.join(md, 'units.json'), get(os.path.join(md, 'units.json')) + [{'key': 'q', 'en': 'New text'}])
    pipe('batches', md, '1', '--missing')
    assert 's' in get(os.path.join(md, 'mem.json')), "--missing не губить заповненого з пам'яті"
    assert [e['uk'][0] for e in S.GTERMS.find('Last Checkpoints and <b>AI</b>')][:1] == ['контрольна точка'], 'словник знаходить термін у множині'
    put(os.path.join(md, 'translation_uk.json'), {'h': 'Превіт {0}', 'q': 'Хибнеслово тут'})
    put(os.path.join(md, 'check_ok.json'), {'spell|хибнеслово': ''}); pipe('split', md, 'proof', '1', '--fields', 'id,en,uk')
    assert os.path.exists(os.path.join(md, 'proof', 'proof1.report.txt')), 'звіт для коректора'
    q = S.rows_query('M_UA', 'тут хибнеслово')
    assert [x['id'] for x in q['rows']] == ['q'], 'пошук знаходить слова в будь-якому порядку'
    # the same English, another meaning: the translator is told, the memory keeps out, one translation for both is noticed
    import units as UN
    ul, places = UN.group([{'en': 'Green', 'pl': 'Green', 'place': 1}, {'en': 'Green', 'pl': 'Zielony', 'place': 2}, {'en': 'Green', 'pl': 'zielony.', 'place': 3},
                           {'en': 'Back', 'pl': 'Wstecz', 'place': 4}, {'en': 'Back', 'pl': 'Plecy', 'ctx': 'Body', 'place': 5}])
    assert len(ul) == 4 and sorted(map(len, places.values())) == [1, 1, 1, 2], 'однаковий англійський текст із різною довідкою — різні рядки'
    for f in ('mem.json', 'translation_uk.json'): os.remove(os.path.join(md, f))
    put(os.path.join(md, 'units.json'), ul); pipe('batches', md, '1'); b = get(os.path.join(md, 'batches', 'b01.json'))
    assert len(b) == 4 and [x['not'] for x in b[:2]] == [['Zielony'], ['Green']] and b[3]['ctx'] == 'Body', ("перекладач бачить контекст, пам'ять не заповнює", b)
    assert len(UN.suspects(ul, {u['key']: 'Грін' for u in ul[:2]})) == 1 and not UN.suspects(ul, {ul[0]['key']: 'Грін', ul[1]['key']: 'Зелений'}), 'один переклад на різний зміст'
    long = 'Перше речення. ' * 40 + 'Тут стоїть саме слово-шукане поруч. ' + 'Останнє речення. ' * 40
    en, uk = S.around('First one. ' * 40 + 'Here is the word. ' + 'Last one. ' * 40, long, 'Слово-шукане')
    assert 'Тут стоїть саме слово-шукане поруч.' in uk and 'Here is the word.' in en and len(uk) < 320 and S.around('a', 'б', 'х') == ('a', 'б'), ('речення зі словом із довгого тексту', en, uk)
    # Russianisms: calques are caught, ordinary words that only look like them are not
    for s in ('Це самий великий меч', 'самого сильного ворога', 'сама красива зброя', 'існуючі правила', 'лякаючий звук', 'командуючий загоном', 'оточуюче середовище', 'минувший рік',
              'бувший солдат', 'Я рахую, що це він', 'прийняти міри', 'вжити міри', 'являється ворогом', 'ведучий інженер', 'говорячий меч', 'співпадає',
              'нам прийдеться тікати', 'наносить ворогу {0} шкоди', 'наніс удар', 'при умові', 'в якості нагороди', 'у відповідності до угоди', 'в залежності від рівня', 'не дивлячись на біль',
              'тим не менш', 'точно такий же меч', 'більш сильніший', 'більш кращий', 'по наказу короля', 'виключи світло', 'включити субтитри'):
        assert S.rusisms(s), 'русизм не знайдено: ' + s
    for s in ('добряче, боляче, тисяча, віддача', 'користувача й глядачі', 'дитячий, гарячий, колючий, терплячих, летюча, блискуче', 'довше й дешевше, найдовший', 'саме це, саме тому, саме місце',
              'такий самий моторний', 'у тому самому чорному плащі', 'такі самі розкішні', 'дух самого Великого Тулу', 'самі охоронці', 'у самому серці', 'Рахую до трьох', 'Дай знати', 'хитрий без міри',
              'Ведучий шоу', 'З’являється предмет', 'вірно служив', 'самого себе', 'самим собою', 'самому твоєму', 'бувши дитиною',
              'завдає шкоди', 'прийде час', 'висока якість', 'у якості й кількості', 'більш інші', 'удар по наказаних', 'нанести фарбу', 'виключити з гільдії', 'більше сильніших', 'залежно від рівня'):
        assert not S.rusisms(s), ('хибний русизм', s, S.rusisms(s))
    # Unreal's plural / gender forms: may be dropped or extended, but not broken
    en = '{N} {N}|plural(one=Turn, other= Turns) <b>x</b>'
    for uk in ('Ходів: {N} <b>x</b>', '{N} {N}|plural(one=хід,few=ходи,many=ходів,other=ходу) <b>x</b>', '{N} {N}|plural(one=ходу,other="ходів (усього)") <b>x</b>'):
        assert not S.PL.problems(en, uk) and not S.problems(en, uk), ('форми множини', uk, S.PL.problems(en, uk))
    for uk in ('{N} {N}|plural(one=хід,few=ходи) <b>x</b>', '{N} {N}|plural(one=хід,other=ходів <b>x</b>', '{N} {N}|plural(один=хід,other=ходів) <b>x</b>', '{N} {M}|plural(one=хід,other=ходів) <b>x</b>',
               '{N} {N}|plural(one=хід,one=ходи,other=ходів) <b>x</b>', '{N} {N}|plural(one=хід,other={N} ходів) <b>x</b>', 'Ходів <b>x</b>'):
        assert S.PL.problems(en, uk) and S.problems(en, uk), ('зламані форми множини', uk)
    en = '{A} {A.Gender}|gender(his, her) turn'
    assert not S.PL.problems(en, '{A}: {A.Gender}|gender(утомлений,утомлена,утомлене)') and not S.PL.problems(en, 'Хід: {A}') and S.PL.problems(en, '{A} {A.Gender}|gender(втомлений)'), 'форми роду'
    assert not S.PL.problems('{A}|(x) %s', '{A}|(х) %s') and S.PL.problems('{A} b', 'б'), 'звичайні змінні'
    en = 'Press $Input{Run} [br] %n1'
    assert not S.PL.problems(en, '$Input{Run} — біг [br] %n1') and all(S.PL.problems(en, t) for t in ('{Run} [br] %n1', '$Input{Run} %n1', '$Input{Run} [br]')), 'мітки HPL3'
    put(os.path.join(md, 'qa.json'), [{'id': str(i), 'en': 'A line of text', 'uk': t} for i, t in enumerate(('Це Принсеса тут', 'Де Прінсеса є', 'Бачу Клари дім', 'Дай Кларі хліб', 'Наш Ґреґ там', 'Наш Грег там'))])
    r = subprocess.run([sys.executable, '-I', os.path.join(os.path.dirname(PIPE), 'qa_check.py'), os.path.join(md, 'qa.json')], capture_output=True, encoding='utf-8')
    assert 'NAME-VARIANTS (2)' in r.stdout and 'Клари' not in r.stdout.split('NAME-VARIANTS')[1], ("одне ім'я — два написання", r.stdout, r.stderr)
    # a translator's excerpt of the glossary: all rules, only the terms of the batch; what cannot be searched for stays
    put(os.path.join(md, 'units.json'), [{'key': 'a', 'en': 'Two Raiders took {Health}'}, {'key': 'b', 'en': 'Dani waits here'}, {'key': 'c', 'en': 'Old Axe, bread and Bandage'}])
    with open(os.path.join(md, 'glossary.md'), 'w', encoding='utf-8') as f:
        f.write('# Тон\nНа «ти».\n\n| EN | UK |\n|---|---|\n' + ''.join(f'| {a} | x |\n' for a in
                ('raider', 'Health', 'Dani Rojas', 'Bandage / Dressing', 'Nowhere Term', '`tag`', 'лайка')) + '\n## Їжа\n| EN | UK |\n|---|---|\n| Bread | хліб |\n')
    pipe('batches', md, '1'); ex = lambda n: open(os.path.join(md, 'batches', n), encoding='utf-8').read()
    assert all(x in ex('b01.glossary.md') for x in ('| raider', '| Dani Rojas', '| Bandage', '| Bread')), 'терміни всіх рядків частини'
    put(os.path.join(md, 'batches', 'b01.json'), [{'id': 'a', 'en': 'Two Raiders took {Health}'}])
    r = subprocess.run([sys.executable, '-I', os.path.join(os.path.dirname(PIPE), 'glossary.py'), md], capture_output=True, encoding='utf-8'); t = ex('b01.glossary.md')
    assert r.returncode == 0 and all(x in t for x in ('На «ти».', '| raider', '| Health', '| Nowhere Term', '| `tag`', '| лайка', 'цієї таблиці у вашій частині немає')), (r.stderr, t)
    assert not any(x in t for x in ('| Dani Rojas', '| Bandage', '| Bread')), 'чужих термінів у витязі немає'
    shutil.rmtree(md)
    pipe('split', d, 'review', '1')  # рядок 'c' без перекладу не валить split

    put(tr, [{'id': 'a', 'en': 'Open {0}', 'uk': 'Відкрити {0}'}, {'id': 'b', 'en': 'Close', 'uk': 'Причинити'}])
    code, _ = S.save_row({'id': 'T_UA', 'k': 'b', 'uk': 'Зачинити'})
    assert code == 200 and get(tr)[1]['uk'] == 'Зачинити' and S.PL.journal(d)[-1]['new'] == 'Зачинити', 'правка Studio (list)'

    # games outside Steam: GOG from the registry, a name for a folder chosen by hand, a cover only if the user wants one
    import after_install as AI
    gog = os.path.join(tmp, 'GOG Games', 'Gwent'); os.makedirs(gog)
    registry = MagicMock()
    entries = {'77': {'gameID': '77', 'gameName': 'Гвинт', 'path': gog, 'BUILDID': '5'},
               '78': {'gameName': 'Add-on', 'path': gog, 'dependsOn': '77'}, '79': {'path': gog + 'x'}}
    root = MagicMock()
    registry.OpenKey.side_effect = lambda parent, key, *a: MagicMock(__enter__=lambda _: entries[key]) if parent is root else root
    registry.QueryInfoKey.side_effect = lambda k: (len(entries), 0) if k is root else (0, len(k))
    registry.EnumKey.side_effect = lambda k, i: list(entries)[i]
    registry.EnumValue.side_effect = lambda k, j: (*list(k.items())[j], 1)
    assert S.gog_games(registry) == [{'store': 'gog', 'appid': '77', 'title': 'Гвинт', 'path': gog, 'build': '5'}]
    put(os.path.join(gog, 'goggame-77.info'), {'gameId': '77', 'rootGameId': '77', 'name': 'Gwent'}); put(os.path.join(gog, 'goggame-78.info'), {'gameId': '78', 'rootGameId': '77', 'name': 'Add-on'})
    g = S.folder_game(gog); assert (g['store'], g['appid'], g['title']) == ('gog', '77', 'Gwent'), g
    odd = os.path.join(tmp, 'My_game [x] v1.2'); os.makedirs(os.path.join(odd, 'G_Data')); assert S.folder_game(odd)['title'] == 'My game [x]', S.folder_game(odd)
    with open(os.path.join(odd, 'G_Data', 'app.info'), 'w', encoding='utf-8') as f: f.write('Maker\nReal Name\n')
    assert S.folder_game(odd)['title'] == 'Real Name' and S.folder_game(os.path.join(tmp, 'Half-Life 2'))['title'] == 'Half-Life 2', 'назва гри з теки'
    cid = S.create({'game_path': odd, 'name': 'Cov', 'title': '  Моя   гра '}); cd = os.path.join(tmp, S.GAMES, cid); assert S.load_project(cid)['title'] == 'Моя гра' and S.images(S.load_project(cid))['portrait'] is None, 'без обкладинки'
    pic = os.path.join(tmp, 'pic.dat'); jpg = b'\xff\xd8\xff\xe0one'
    def cover(b, chosen=True):
        with open(pic, 'wb') as f: f.write(b)
        (S._picked.add if chosen else S._picked.discard)(os.path.normcase(pic))
        try: S.game_set({'id': cid, 'cover': pic, 'title': 'Інша'})
        except ValueError as e: return str(e)
        return [x for x in os.listdir(cd) if x.startswith(S.COVER)]
    assert 'через кнопку' in cover(jpg, False) and 'не картинка' in cover(b'MZ program') and S.load_project(cid)['title'] == 'Моя гра', 'чужий шлях і не картинка: нічого не змінено'
    a = cover(jpg); b = cover(jpg + b'2'); assert len(a) == len(b) == 1 and a != b and a[0].endswith('.jpg') and S.images(S.load_project(cid))['own'].endswith(b[0]) and S.SH.shared(b[0]), (a, b)
    S.game_set({'id': cid, 'cover': ''}); assert S.images(S.load_project(cid))['own'] is None and S.load_project(cid)['title'] == 'Інша' and S.PROJ.check(cd) == [], 'обкладинку прибрано, назву змінено'
    shutil.rmtree(cd)
    # the uninstaller: «видалити налаштування» leaves the user's words and whatever else lies there
    base = os.path.join(tmp, 'Local', 'YiGeYe'); real = AI.where.APPDATA; AI.where.APPDATA = base; os.makedirs(os.path.join(base, 'games')); os.makedirs(os.path.join(base, 'updates'))
    try:
        for x in (*AI.SETTINGS, 'extra.csv', 'ui_memory.json'): open(os.path.join(base, x), 'w').close()
        AI.forget(); assert sorted(os.listdir(base)) == ['extra.csv', 'games', 'ui_memory.json'], os.listdir(base)
    finally: AI.where.APPDATA = real

    # the format of new games: a good project passes, every kind of mistake is named, an older project is left alone
    import project as PJ
    gid = S.create({'game_path': tmp, 'name': 'Fresh', 'title': 'Нова'}); gd = os.path.join(tmp, S.GAMES, gid)
    assert get(os.path.join(gd, 'project.json'))['format'] == 1 and S.PROJ.check(gd) == [], 'новий проєкт — формат 1'
    assert 'game_path' not in get(os.path.join(gd, 'project.json')) and PJ.load(gd)['game_path'] == tmp and S.load_project(gid)['game_path'] == tmp, 'тека гри — у local.json'
    put(os.path.join(gd, 'units.json'), [{'key': 'a', 'en': 'Open {0}'}, {'key': 'b', 'en': 'Close'}]); os.makedirs(os.path.join(gd, 'out'))
    pipe('batches', gd, '1'); put(os.path.join(gd, 'out', 'b01.json'), [{'id': 'a', 'uk': 'Відкрити {0}'}, {'id': 'b', 'uk': 'Закрити'}]); pipe('merge', gd)
    assert S.save_row({'id': gid, 'k': 'b', 'uk': 'Зачинити'})[0] == 200 and S.PROJ.check(gd) == [], 'конвеєр і Studio лишають формат 1'
    os.makedirs(os.path.join(gd, 'tools')); os.makedirs(os.path.join(gd, 'work'))
    with open(os.path.join(gd, 'tools', 'build.py'), 'w') as f: f.write("# 'D:/ok in a comment'\nM = 'D:/Steam/Game'\n")
    put(os.path.join(gd, 'overrides.json'), [{'id': 'b', 'uk': 'x'}]); put(os.path.join(gd, 'translation_uk.json'), {'a': 'x', 'zzz': 'y'})
    put(os.path.join(gd, 'work', 'units.json'), []); open(os.path.join(gd, 'out', 'b02.json'), 'w').write('[{')
    bad = ' | '.join(S.health(gd))
    for part in ('overrides.json: має бути таблиця', 'zzz', 'work/units.json', 'out/b02.json пошкоджений', 'D:/Steam/Game'): assert part in bad, (part, bad)
    r = subprocess.run([sys.executable, '-I', PIPE, 'merge', gd], capture_output=True, encoding='utf-8', errors='replace')
    assert r.returncode and 'Traceback' not in r.stderr, 'пошкоджений файл зупиняє merge зрозумілим повідомленням'
    p_ = get(os.path.join(gd, 'project.json')); p_.update(game_path='D:/Other', mod_dir='Mods/ua'); put(os.path.join(gd, 'project.json'), p_)
    subprocess.run([sys.executable, '-I', os.path.join(os.path.dirname(PIPE), 'project.py'), 'set', gd, 'game_path', 'C:/G'], capture_output=True)
    assert get(os.path.join(gd, 'project.json'))['game_path'] == 'D:/Other' and get(os.path.join(gd, S.PL.LOCAL))['game_path'] == 'C:/G', 'project.py set game_path -> local.json'
    assert PJ.load(gd)['mod_dir'] == os.path.normpath('C:/G/Mods/ua'), 'повний шлях мода'
    assert PJ.check(d) == [], 'старий проєкт не перевіряється'
    shutil.rmtree(gd)

    # one stage — one session: it does not end while something would be lost, then the next one is handed over to Studio
    import session as SE
    sd = os.path.join(tmp, 'S_UA'); os.makedirs(os.path.join(sd, 'proof')); os.makedirs(os.path.join(sd, 'proof_out'))
    put(os.path.join(sd, 'project.json'), {'title': 'Гра', 'game_path': tmp}); put(os.path.join(sd, 'units.json'), [{'key': 'a', 'en': 'Yes'}])
    ses = lambda *a: subprocess.run([sys.executable, '-I', SE.__file__, *a], capture_output=True, encoding='utf-8', errors='replace')
    assert SE.guess(sd) == 'translate' and ses('start', sd, 'review').returncode == 0 and SE.following(sd) is None, 'початок сесії'
    put(os.path.join(sd, 'proof', 'proof1.json'), []); put(os.path.join(sd, 'translation_uk.json'), {'a': ''})
    r = ses('end', sd, 'review', '--done', 'x')
    assert r.returncode and all(x in r.stderr for x in ('coord_notes', 'proof1.json', 'не перекладено рядків: 1')), ('незавершену сесію не закрити', r.stderr)
    open(os.path.join(sd, 'coord_notes.md'), 'w').write('x'); put(os.path.join(sd, 'proof_out', 'proof1.json'), []); put(os.path.join(sd, 'translation_uk.json'), {'a': 'Так'})
    r = ses('end', sd, 'review', '--done', 'Вичитано.', '--open', 'ти чи ви'); n = S.next_session(S.load_project('S_UA'))
    assert r.returncode == 0 and n['stage'] == 'release' and 'stages/4-release.md' in n['prompt'] and 'ти чи ви' in S.brief('S_UA'), (r.stderr, n)
    assert all(os.path.isfile(os.path.join(ROOT, 'skill', f)) for _, f, _ in SE.STAGES.values()), 'інструкції всіх етапів'
    ses('start', sd, 'release'); assert S.next_session(S.load_project('S_UA')) is None, 'кнопка зникає'
    shutil.rmtree(sd)

    # a project handed over: the archive has the translation but no programs, game files or local settings; unpacking never
    # trusts the archive and never touches a project that is already there
    import zipfile
    pd_ = os.path.join(tmp, 'P_UA')
    for sub in ('extract', '.claude', 'tools', 'release'): os.makedirs(os.path.join(pd_, sub))
    put(os.path.join(pd_, 'project.json'), {'title': 'Гра', 'game_path': 'Z:/чужий/шлях'}); put(os.path.join(pd_, 'translation_uk.json'), {'a': 'Так'})
    for f in ('extract/game.json', '.claude/settings.json', 'tools/x.exe', 'tools/build.py', 'studio_hooks.json', 'release/m.zip', 'CLAUDE.md'):
        open(os.path.join(pd_, f), 'w').write('x')
    ex = S.export_project({'id': 'P_UA', 'show': False})['path']
    names = {n.split('/', 1)[1] for n in zipfile.ZipFile(ex).namelist()}
    assert names == {'studio_export.json', 'project.json', 'translation_uk.json', 'tools/build.py', 'release/m.zip'}, names
    with zipfile.ZipFile(ex, 'a') as z:
        for n in ('P_UA/../../evil.json', 'P_UA/.claude/settings.json', 'P_UA/run.bat', 'P_UA/CLAUDE.md', 'P_UA/a/C:/x.json', 'P_UA/nul.json'): z.writestr(n, 'x')
    try: S.receive_project({'path': ex}); raise AssertionError('архів, якого не обирали')
    except ValueError: pass
    S._picked.add(os.path.normcase(os.path.abspath(ex)))
    r = S.receive_project({'path': ex}); rd = os.path.join(tmp, S.GAMES, r['id'])
    assert r['id'] == 'P2_UA' and r['renamed'] and get(os.path.join(rd, 'translation_uk.json')) == {'a': 'Так'}, 'отриманий проєкт поруч із наявним'
    assert 'game_path' not in get(os.path.join(rd, 'project.json')), 'чужий шлях до гри прибрано'
    got = {os.path.relpath(os.path.join(b, f), rd).replace(os.sep, '/') for b, _, fs in os.walk(rd) for f in fs}
    assert got == {'received.json', 'project.json', 'translation_uk.json', 'tools/build.py', 'release/m.zip'}, got
    assert not [x for x in os.listdir(os.path.join(tmp, S.GAMES)) if x.startswith('.receive')] and not os.path.exists(os.path.join(os.path.dirname(tmp), 'evil.json')), 'нічого зайвого'
    assert S.project_zip(os.path.join(tmp, 'нема.zip')) is None
    assert {'P_UA', 'P2_UA'} <= {os.path.basename(x) for x in S.project_dirs()}, 'видно проєкти і в games, і в корені'
    for bad in ('../P_UA', 'games/P2_UA', 'C:P_UA', 'нема_UA'):
        try: S.load_project(bad); raise AssertionError('чужий шлях замість назви проєкту: ' + bad)
        except KeyError: pass

    # Claude: the hook hands Claude the project state and tells Studio what the session does
    hd = os.path.join(tmp, 'H_UA'); os.makedirs(hd)
    open(os.path.join(hd, 'studio_brief.md'), 'w', encoding='utf-8').write('стан проєкту')
    r = subprocess.run([sys.executable, '-I', os.path.join(ROOT, 'tools', 'claude_hook.py'), hd], capture_output=True, encoding='utf-8',
                       input=json.dumps({'hook_event_name': 'SessionStart', 'session_id': 's1'}))
    assert json.loads(r.stdout)['hookSpecificOutput']['additionalContext'] == 'стан проєкту', 'хук: стан проєкту для Claude'
    assert get(os.path.join(hd, 'claude_status.json'))['event'] == 'SessionStart', 'хук: статус для Studio'
    try: S.claude_argv(S.load_project('T_UA'), '--dangerously-skip-permissions'); raise AssertionError('сесія з тексту сторінки')
    except ValueError as e: assert 'сесія' in str(e), 'текст зі сторінки не стає параметром claude'
    try: S.claude_argv(S.load_project('T_UA'), None, '--dangerously-skip-permissions'); raise AssertionError('запит-прапорець')
    except ValueError: pass
    import conpty
    t, pos, out = conpty.Pty(['cmd.exe', '/c', 'echo', 'ukr-ok'], cwd=tmp, cols=80, rows=10), 0, b''
    for _ in range(50):
        pos, b = t.read_from(pos, 2); out += b
        if not b and not t.alive: break
    assert b'ukr-ok' in out and not t.alive, 'вбудований термінал'

    ms = [{'value': 'default', 'auto': True}, {'value': 'old', 'auto': False}]
    for s, want in (({}, 'auto'), ({'ai_models': ms}, 'auto'), ({'ai_models': ms, 'ai_model': 'old'}, 'acceptEdits'), ({'ai_mode': ''}, ''), ({'ai_models': ms, 'ai_mode': 'default'}, 'default')): assert S.ai_mode(s) == want, ('дозволи без вибору — «Авто», якщо модель його має', s)

    # the same session as a talk (studio/agent.py) with a Claude Code that is not real (fake_claude.py)
    import agent as AG
    FAKE = [sys.executable, '-I', os.path.join(ROOT, 'tools', 'fake_claude.py')]; env = {**os.environ, 'FAKE_CLAUDE_HOME': tmp, 'FAKE_CLAUDE_HELPER': '0.6'}
    def until(f, what, sec=15):
        end = time.time() + sec
        while not f():
            assert time.time() < end, ('не дочекалися: ' + what, a.info()['state'], a.items[-3:]); time.sleep(.01)
    told = {}; a = AG.Agent(FAKE, tmp, env, tell=lambda k, v: told.update({k: v})); last = lambda k='text': [x for x in a.items if x['kind'] == k][-1]
    def ask(t, what='відповідь', **kw): a.say(t, **kw); until(lambda: a.state != 'working', what)
    ask('привіт'); assert last()['text'] == 'Модель default, режим default, знімків 0.' and last()['done'] and a.model == 'default' and a.ctx == 21000, ('відповідь частинами складається в одне повідомлення', last(), a.info())
    until(lambda: 'models' in told, 'моделі'); assert told['limits']['week']['used'] == .64 and [m['value'] for m in a.models] == ['default', 'haiku'], 'ліміти й моделі від Claude Code'
    a.set_model('haiku'); a.set_mode('acceptEdits'); ask('ще', images=[{'type': 'image/png', 'data': 'AA=='}, {'type': 'text/html', 'data': 'AA=='}]); assert last()['text'] == 'Модель haiku, режим acceptEdits, знімків 1.' and last('user')['images'] == 1, ('модель, режим, знімок', last())
    for bad in (lambda: a.set_model('--x'), lambda: a.set_mode('bypassPermissions'), lambda: a.say('  ')):
        try: bad(); raise AssertionError('прийнято хибне')
        except ValueError: pass
    ask('питання'); c = a.open()[0]; assert a.state == 'waiting' and a.text() == 'ШІ чекає на вашу відповідь' and c['questions'][0]['options'][1]['label'] == '24.12', 'картка запитання'
    try: a.answer(c['rid'], {'answers': {}}); raise AssertionError('порожня відповідь')
    except ValueError: assert a.open(), 'без відповіді картка лишається'
    a.answer(c['rid'], {'answers': {'Як писати дати?': 'своя відповідь'}}); until(lambda: a.state == 'idle', 'після відповіді'); assert last()['text'] == 'Пишу так: **своя відповідь**.' and last('ask')['state'] == 'done', 'відповідь дійшла'
    try: a.answer(c['rid'], {'answers': {'Як писати дати?': 'x'}}); raise AssertionError('друга відповідь')
    except ValueError: pass
    for do, want in (({'do': 'yes'}, 'Мод зібрано.'), ({'do': 'always'}, 'Назавжди.'), ({'do': 'no', 'text': 'спершу тест'}, 'Гаразд: The user refused. They said: спершу тест')):
        ask('дозвіл'); c = a.open()[0]; assert c['title'] == 'Збирає й установлює мод' and 'tools/build.py --install' in c['detail'] and c['always'].startswith('Завжди дозволяти: Bash('), c
        a.answer(c['rid'], do); until(lambda: a.state == 'idle', 'після дозволу'); assert last()['text'] == want, (do, last()['text'])
    assert [s['state'] for s in last('work')['steps']] == ['ok', 'bad'] and last('work')['steps'][0]['text'] == 'Читає units.json', 'дії складено разом'
    ask('план'); c = a.open()[0]; assert c['plan'] and '1. Глосарій' in c['detail'] and not c['always']; a.answer(c['rid'], {'do': 'yes'}); until(lambda: a.state == 'idle', 'план')
    a.say('помічник'); until(lambda: a.text() == 'Працюють помічники' and a.info()['tasks'][0]['uses'] == 3, 'помічник'); assert a.state == 'working' and len(a.tasks) == 1, 'поки працює помічник, ШІ не «відповів»; чужі завдання не рахуються'
    until(lambda: a.state == 'idle', 'помічник закінчив'); assert last()['text'] == 'Помічник закінчив.', 'сесія прокинулася сама'
    w = a.write; a.write = lambda o: (w(o), time.sleep(.5)); a.say('довго'); a.write = w  # the answer begins before say() is over
    until(lambda: last()['text'].startswith('0 1 2'), 'потік'); v = a.v; a.interrupt(); until(lambda: a.state == 'idle', 'зупинка'); assert last('note')['text'] == 'Зупинено' and last()['done'], 'зупинено посеред речення'
    e = a.events(v); assert e['items'] and all(x['v'] > v for x in e['items']) and a.events(e['v'], hold=0)['items'] == [], 'сторінка отримує лише зміни'
    ask('ліміт'); assert last('note')['why'] == 'rate_limit' and not any('hit your limit' in x['text'] for x in a.items if x['kind'] == 'text'), 'помилка — один раз і з причиною'
    ask('впади', 'падіння'); assert a.state == 'ended' and 'Щось зламалося' in last('note')['text'], 'падіння показано'
    try: a.say('є хто?'); raise AssertionError('повідомлення мертвій сесії')
    except ValueError: assert last('user')['text'] != 'є хто?' and a.state == 'ended', 'ненадіслане в розмові не лишається'
    f = os.path.join(tmp, '.claude', 'projects', 'fake', a.session + '.jsonl'); h = AG.history(f, strip='при')
    assert [x['kind'] for x in h[:2]] == ['user', 'text'] and h[0]['text'] == 'віт' and any(x['kind'] == 'work' for x in h) and {'kind': 'note', 'text': 'Зупинено'} in h, 'розмова закритої сесії з її файлу'
    a = AG.Agent(FAKE, tmp, env, a.session, h); assert len(a.items) == len(h); a.say('дозвіл'); until(lambda: a.open(), 'картка'); sid = a.session; a.stop(); until(lambda: a.state == 'ended', 'закриття'); assert last('allow')['state'] == 'gone' and not any(x['kind'] == 'note' and x.get('bad') for x in a.items), 'закриття знімає картку й не є помилкою'
    code = f'import sys; sys.path.insert(0, {os.path.join(ROOT, "studio")!r}); import agent, os, time; a = agent.Agent({FAKE!r}, {tmp!r}); a.say("довго"); time.sleep(.5); print(a.p.pid, flush=True); os._exit(1)'
    pid = subprocess.run([sys.executable, '-c', code], capture_output=True, encoding='utf-8', env=env).stdout.strip(); time.sleep(.3)
    assert pid and pid not in subprocess.run(['tasklist', '/FI', f'PID eq {pid}'], capture_output=True, encoding='utf-8', errors='replace').stdout, 'Studio впала — сесія ШІ не працює далі сама'
    AG.HELLO, was = .5, AG.HELLO; a = AG.Agent(FAKE, tmp, {**env, 'FAKE_CLAUDE_SILENT': '1'}); until(lambda: any(x.get('why') == 'silent' for x in a.items), 'мовчання'); a.stop(); AG.HELLO = was
    def full(*x): raise OSError('диск повний')
    a = AG.Agent(FAKE, tmp, env, tell=full); ask('привіт'); assert a.state == 'idle' and last()['done'], 'не записалися ліміти — розмова триває'
    keep, S.claude_env, S.to_bin = (S.claude_env, S.to_bin), lambda account=False: {'ANTHROPIC_API_KEY': 'новий'}, lambda d: binned.append((d, a.alive)); binned = []
    try:
        a.key = None; S.TERMS['T_UA'] = a
        try: S.chat_say({'id': 'T_UA', 'text': 'ще'}); raise AssertionError('повідомлення пішло через старий ключ')
        except ValueError as e: assert 'завершено' in str(e), 'за цим словом сторінка продовжує сесію новим процесом'
        a.key = 'новий'; S.chat_say({'id': 'T_UA', 'text': 'ще'}); until(lambda: a.state == 'idle' and not a.turn, 'той самий ключ')
        S.BUILDS['T_UA'] = {'on': True, 't': 0}
        try: S.trash_project({'id': 'T_UA'}); raise AssertionError('видалено під час збірки')
        except ValueError as e: assert 'збирається' in str(e), e
        S.BUILDS.clear(); S.trash_project({'id': 'T_UA'}); assert binned == [(d, False)], ('сесія ШІ тримала б теку', binned)
    finally: S.claude_env, S.to_bin = keep; S.TERMS.clear(); S.BUILDS.clear()
    errs = []
    def save(n):
        try: [S.PL.save(os.path.join(tmp, 'same.json'), {'n': n}) for _ in range(40)]
        except OSError as e: errs.append(e)
    ts = [threading.Thread(target=save, args=(n,)) for n in range(4)]; [t.start() for t in ts]; [t.join() for t in ts]; assert not errs, ('один файл з кількох потоків', errs)

    # someone else's finished localization: import_l10n.py -> imported_uk.json; merge keeps it; Studio copies and compares
    IMP = os.path.join(ROOT, 'skill', 'scripts', 'import_l10n.py')
    def imp(*args):
        r = subprocess.run([sys.executable, '-I', IMP, *args], capture_output=True, encoding='utf-8', errors='replace')
        assert r.returncode == 0, f'import_l10n.py впав:\n{r.stderr}'
    w = os.path.join(tmp, 'I_UA'); os.makedirs(w)
    put(os.path.join(w, 'project.json'), {'game_path': tmp})
    put(os.path.join(w, 'units.json'), [{'key': 'a', 'en': 'Open {0}'}, {'key': 'b', 'en': 'Close'}, {'key': 'c', 'en': 'Wait'},
                                        {'key': 'n', 'en': '42'}])
    src = os.path.join(tmp, 'foreign.json')
    put(src, {'a': 'Відкрити {0}', 'b': 'Close', 'zz': 'Зайвий'})
    imp(w, src)
    rep = get(os.path.join(w, 'import_report.json'))
    assert get(os.path.join(w, 'imported_uk.json')) == {'a': 'Відкрити {0}', 'b': 'Close'}, 'імпорт: база чужого перекладу'
    assert rep['mode'] == 'key' and rep['missing'] == ['c'] and rep['extra'] == ['zz'] and rep['same_as_en'] == ['b'], 'імпорт: звіт'
    assert get(os.path.join(w, 'translation_uk.json')) == {'a': 'Відкрити {0}', 'b': 'Close', 'n': '42'}, 'імпорт: translation_uk.json'
    put(src, [{'en': 'Wait', 'uk': 'Чекати'}, {'en': 'Close', 'uk': 'Закрити'}])
    imp(w, src)
    assert get(os.path.join(w, 'imported_uk.json')) == {'b': 'Закрити', 'c': 'Чекати'}, 'імпорт за англійським текстом'
    assert get(os.path.join(w, 'translation_uk.json'))['b'] == 'Close', 'імпорт не переписує наявний переклад без --replace'
    imp(w, src, '--replace')
    pipe('batches', w, '1', '--missing')
    assert [x['id'] for x in get(os.path.join(w, 'batches', 'b01.json'))] == ['a'], 'batches --missing: лише відсутні рядки'
    put(os.path.join(w, 'out', 'b01.json'), [{'id': 'a', 'uk': 'Відкрити {0}'}])
    pipe('merge', w)
    assert get(os.path.join(w, 'translation_uk.json')) == {'a': 'Відкрити {0}', 'b': 'Закрити', 'c': 'Чекати', 'n': '42'}, 'merge: імпорт + перекладачі'
    S.save_row({'id': 'I_UA', 'k': 'c', 'uk': 'Зачекати'})
    rows = S.rows_query('I_UA', flt='imp')
    assert rows['imported'] and [x['id'] for x in rows['rows']] == ['c'], 'Studio: фільтр «Змінені після імпорту»'
    assert S.row_details('I_UA', 'c')['history'][0]['uk'] == 'Чекати', 'Studio: чужий переклад в історії рядка'
    dl = os.path.join(tmp, 'dl'); os.makedirs(dl)
    for n in ('mod_P.pak', 'mod_P.utoc'): open(os.path.join(dl, n), 'wb').write(b'x')
    try: S.add_import({'id': 'I_UA', 'paths': [os.path.join(dl, 'mod_P.pak')]}); raise AssertionError('імпорт без вибору у вікні')
    except ValueError as e: assert 'Обрати' in str(e), 'Studio копіює лише файли, обрані у своєму вікні'
    S._picked.update(os.path.normcase(os.path.abspath(os.path.join(dl, n))) for n in ('mod_P.pak', 'mod_P.utoc'))
    r = S.add_import({'id': 'I_UA', 'paths': [os.path.join(dl, 'mod_P.pak'), os.path.join(dl, 'mod_P.utoc')], 'author': 'Автор'})
    info = S.import_info(S.load_project('I_UA'))
    assert os.path.isfile(os.path.join(w, 'import', 'mod_P', 'mod_P.utoc')) and info['sources'][0]['author'] == 'Автор', 'Studio: копія мода'
    assert info['lines'] == 2 and info['changed'] == 1 and 'вже імпортовано' in r['prompt'], 'Studio: картка чужої локалізації'

# .locres: write -> read gives the same, Legacy (v0) is read too
sys.path.insert(0, os.path.join(ROOT, 'skill', 'scripts'))
import struct, ue_locres as L  # noqa: E402
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
    f = os.path.join(tmp, 'Game.locres')
    L.write(f, [[1, 'UI', [[2, 'Ok', 3, 0], [4, 'Back', 5, 1]]], [6, '', [[7, 'T', 8, 0]]]], [['OK', 2], ['Назад', 1]], 3)
    assert L.entries(f) == {'UI|Ok': 'OK', 'UI|Back': 'Назад', '|T': 'OK'} and L.read(f)[2] == 3, 'locres v3'
    fs = lambda t: struct.pack('<i', -(len(t) + 1)) + (t + '\0').encode('utf-16-le')
    open(f, 'wb').write(struct.pack('<I', 1) + fs('UI') + struct.pack('<I', 1) + fs('Ok') + struct.pack('<I', 9) + fs('Гаразд'))
    assert L.entries(f) == {'UI|Ok': 'Гаразд'} and L.read(f)[2] == 0, 'locres Legacy'

# online dictionaries: pages are read right (no network here)
import lookup as K  # noqa: E402
pair = lambda a, b, ai='': f'<li class="advice-pair ling"><span class="before">{a}</span><span class="arrow" aria-label="x">→</span><div class="advice-variant"><strong class="advice-target"><b>{b}</b></strong><details {ai}>ⓘ</details></div></li>'
page = '<span class="definition-text">Брати́ щось</span><section class="module" id="advisor">' + pair('приймати участь', 'брати участь') + pair('приймати рішення', 'ухвалювати рішення', 'data-trust-author="ШІ"') + '<section class="module" id="x">' + pair('чуже', 'зайве')
assert K.slovnyk('приймати', page) == ['1. Брати щось', 'НЕ «приймати участь» → брати участь', 'НЕ «приймати рішення» → ухвалювати рішення  [?]'], K.slovnyk('приймати', page)
assert K.slovnyk('приймати', page, 'приймати участь') == ['НЕ «приймати участь» → брати участь'] and K.slovnyk('x', '') == [], 'slovnyk.ua: зворот'
assert K.goroh('x', 'Слововживання', '<div class="list"><p>прийшлося</p><p>Правильніше: довелося</p>') == ['«прийшлося» → краще довелося'], 'goroh.pp.ua'
assert K.urban('a b', '{"list":[{"word":"A B","definition":"[x] y","example":""},{"word":"c","definition":"z","example":""}]}') == ['x y'] and K.urban('a', '') == [], 'Urban Dictionary'

# .locmeta: Ukrainian as a separate language
import ue_locmeta as M  # noqa: E402
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
    f = os.path.join(tmp, 'Game.locmeta'); b = M.MAGIC + b'\x02' + L.fsb('pl') + L.fsb('pl/Game.locres') + struct.pack('<i', 2) + L.fsb('en') + L.fsb('pl') + b'\0\0\0\0'
    open(f, 'wb').write(b); m = M.read(f)
    assert M.dump(m) == b and m['cultures'] == ['en', 'pl'], 'locmeta: байт-у-байт'
    assert M.add(m)['cultures'] == ['uk', 'en', 'pl'] and M.add(m)['native'] == 'pl', 'locmeta: нова мова'
    n = M.add(dict(m, cultures=['en']), native=True); assert (n['native'], n['native_locres'], n['cultures']) == ('uk', 'uk/Game.locres', ['uk', 'en', 'pl']), 'locmeta: нова мова оригіналу'

# translate_llm.py: a local model / free cloud instead of a translator helper (a made-up server, no network)
import threading, translate_llm as TL  # noqa: E402
from http.server import BaseHTTPRequestHandler, HTTPServer, ThreadingHTTPServer  # noqa: E402
class FakeLLM(BaseHTTPRequestHandler):
    asked, quota = [], False
    def log_message(self, *a): pass
    def do_POST(self):
        q = json.loads(self.rfile.read(int(self.headers['Content-Length']))); text = q['messages'][-1]['content']; FakeLLM.asked.append(text)
        if FakeLLM.quota: self.send_response(429); self.send_header('Retry-After', '9999'); self.end_headers(); return
        rows = [json.loads(x) for x in text.split('# Перекласти\n')[1].split('\n\n# Увага')[0].splitlines()]
        uk = {'Open {0}': 'Відкрити {0}' if 'Минула спроба' in text else 'Відкрити', 'One\nTwo': 'Раз\nДва', 'Bad <b>': 'Погано', 'Last': 'Останній'}
        b = json.dumps({'message': {'content': '```json\n' + json.dumps({str(r['n']): {'en': r['en'][:9], 'uk': uk[r['en']]} for r in rows}) + '\n```'}, 'eval_count': 5}).encode()
        self.send_response(200); self.send_header('Content-Length', str(len(b))); self.end_headers(); self.wfile.write(b)
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
    srv = HTTPServer(('127.0.0.1', 0), FakeLLM); threading.Thread(target=srv.serve_forever, daemon=True).start()
    out = os.path.join(tmp, 'out', 'b01.json'); md = os.path.join(tmp, 'glossary.md')
    open(md, 'w', encoding='utf-8').write('# Тон\nпохмурий\n\n| en | uk |\n|---|---|\n| Open | Відкрити |\n| Sword | Меч |\n')
    rows = [{'id': 'a', 'en': 'Open {0}', 'ru': 'Открыть'}, {'id': 'b', 'en': ' One\r\nTwo ', 'pl': 'Raz'}, {'id': 'c', 'en': 'Bad <b>'}]
    cl = TL.Client('ollama', 'x', url=f'http://127.0.0.1:{srv.server_port}'); gl = TL.Glossary(md, rows, 2500)
    bad = TL.translate(cl, rows, out, gl, work=tmp)
    x = [json.loads(l) for l in open(TL.usage_path(tmp), encoding='utf-8')]
    assert len(x) == 1 and (x[0]['by'], x[0]['lines'], x[0]['words'], x[0]['out']) == ('local', 2, 4, 5 * len(FakeLLM.asked)) and x[0]['sec'] >= 0, ('журнал витрат', x)
    assert get(out) == [{'id': 'a', 'uk': 'Відкрити {0}'}, {'id': 'b', 'uk': ' Раз\r\nДва '}] and [k for k, _ in bad] == ['c'], 'translate_llm: повтор, краї, зламаний рядок не записано'
    assert 'похмурий' in FakeLLM.asked[0] and '| Open |' in FakeLLM.asked[0] and 'Sword' not in FakeLLM.asked[0] and '"ref": "Raz"' in FakeLLM.asked[0] and 'Открыть' not in FakeLLM.asked[0], 'translate_llm: глосарій і довідка'
    put(out, [{'id': 'a', 'uk': 'Моє {0}'}, {'id': 'b', 'uk': 'x'}]); rows[2] = {'id': 'c', 'en': 'Last'}
    assert TL.translate(cl, rows, out, gl) == [] and [x['uk'] for x in get(out)] == ['Моє {0}', 'x', 'Останній'], 'translate_llm: готове не чіпає'
    os.environ['GROQ_API_KEY'] = 'x'; cl = TL.Client('groq', 'x', url=f'http://127.0.0.1:{srv.server_port}'); FakeLLM.quota = True; rows.append({'id': 'd', 'en': 'Last'})
    try: TL.translate(cl, rows, out, gl); assert False, 'translate_llm: квота'
    except TL.Quota: assert len(get(out)) == 3, 'translate_llm: після квоти готове лишилося'
    srv.shutdown(); srv.server_close()

# a cloud API with a key (OpenAI-compatible): dollars, the run's budget, rate limits, an empty balance, a model without temperature
class FakeAPI(BaseHTTPRequestHandler):
    mode, bodies = '', []
    def log_message(self, *a): pass
    def out(self, code, x, h=()):
        b = json.dumps(x).encode(); self.send_response(code); self.send_header('Content-Length', str(len(b)))
        for k, v in h: self.send_header(k, v)
        self.end_headers(); self.wfile.write(b)
    def do_POST(self):
        q = json.loads(self.rfile.read(int(self.headers['Content-Length']))); FakeAPI.bodies.append(q)
        if FakeAPI.mode == 'broke' or FakeAPI.mode == 'half' and q['messages'][-1]['content'].count('"n": ') == 1: return self.out(402, {'error': 'Insufficient credits'})
        if FakeAPI.mode == 'reasoning' and 'temperature' in q: return self.out(400, {'error': "Unsupported value: 'temperature'"})
        rows = [json.loads(x) for x in q['messages'][-1]['content'].split('# Перекласти\n')[1].split('\n\n# Увага')[0].splitlines()]
        ans = {str(r['n']): {'en': r['en'][:9], 'uk': 'Слово ' + r['en'][-1]} for r in rows} if len(rows) > 1 else {'1': 'Слово ' + rows[0]['en'][-1]}
        if FakeAPI.mode == 'half': ans.pop('2')
        u = {'prompt_tokens': 1000, 'completion_tokens': 100, **({'cost': 0.25} if FakeAPI.mode == 'cost' else {})}
        self.out(200, {'choices': [{'message': {'content': json.dumps(ans)}}], 'usage': u}, [('x-ratelimit-remaining-tokens', '5000'), ('x-ratelimit-reset-requests', '2s')])
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
    srv = HTTPServer(('127.0.0.1', 0), FakeAPI); threading.Thread(target=srv.serve_forever, daemon=True).start(); url = f'http://127.0.0.1:{srv.server_port}'
    rows = [{'id': f'r{i}', 'en': f'Word {i}'} for i in range(6)]; gl = TL.Glossary(None, rows, 0); out = os.path.join(tmp, 'out', 'b.json')
    cl = TL.Client('custom', 'm', url=url, key='', price=(1.0, 10.0), budget_usd=0.0035)
    try: TL.translate(cl, rows, out, gl, size=2, work=tmp); assert False, 'бюджет'
    except TL.Budget as e: assert '$0.00' in str(e) or 'ліміту витрат' in str(e), e
    assert len(get(out)) == 2 and abs(cl.usd - 0.002) < 1e-9, ('бюджет: запит понад залишок не пішов', cl.usd, get(out))
    x = [json.loads(l) for l in open(TL.usage_path(tmp), encoding='utf-8')]
    assert x[-1]['by'] == 'custom' and x[-1]['usd'] == 0.002 and x[-1]['rl'] == {'remaining-tokens': '5000', 'reset-requests': '2s'}, ('журнал: ціна й ліміти', x[-1])
    assert 0 < FakeAPI.bodies[-1]['max_tokens'] < 350
    os.remove(out)
    cl = TL.Client('openrouter', 'm', url=url, key='k'); FakeAPI.mode = 'cost'; FakeAPI.bodies.clear(); TL.translate(cl, rows[:4], out, gl, size=2)
    assert cl.usd == 0.5 and len(FakeAPI.bodies) == 2 and FakeAPI.bodies[0]['usage'] == {'include': True}, 'OpenRouter: ціну каже сам'
    cl = TL.Client('custom', 'm', url=url, key='', budget_tokens=2500); os.remove(out); FakeAPI.mode = ''
    try: TL.translate(cl, rows, out, gl, size=2); assert False, 'ліміт токенів'
    except TL.Budget as e: assert 'токенів' in str(e) and len(get(out)) == 2, e
    FakeAPI.mode = 'reasoning'; os.remove(out); FakeAPI.bodies.clear(); TL.translate(TL.Client('custom', 'm', url=url, key=''), rows[:2], out, gl)
    assert len(get(out)) == 2 and 'temperature' not in FakeAPI.bodies[-1], 'модель без temperature'
    FakeAPI.mode = 'broke'; os.remove(out)
    try: TL.translate(TL.Client('custom', 'm', url=url, key=''), rows, out, gl); assert False, '402'
    except TL.Budget as e: assert 'закінчилися гроші' in str(e), e
    assert TL.Client('custom', 'm', url=url, key='').price is None and TL.Client('anthropic', 'claude-haiku-5-5', key='k').price == (0.1, 0.5), 'ціни'
    assert TL.Client('anthropic', 'claude-opus-5-6', key='k').price == (4, 20) and TL.PV.price('anthropic', 'claude-haiku-4-5-20251001') == (1, 5), 'ціни нових моделей і назв із датою'
    try: TL.Client('custom', 'm', url=url, key='', budget_usd=1); assert False, 'ліміт у доларах без ціни'
    except SystemExit as e: assert 'невідома' in str(e), e
    FakeAPI.mode = 'half'; os.remove(TL.usage_path(tmp))  # the portion is paid for, then the money ends on a line that is asked again
    try: TL.translate(TL.Client('custom', 'm', url=url, key='', price=(1.0, 10.0)), rows[:3], out, gl, work=tmp); assert False, '402 посеред порції'
    except TL.Budget: pass
    x = [json.loads(l) for l in open(TL.usage_path(tmp), encoding='utf-8')]; assert [r['id'] for r in get(out)] == ['r0'] and sum(r['usd'] for r in x) == 0.002, ('оплачене збережено й пораховано', get(out), x)
    try: TL.Client('openai', 'm', key=''); assert False, 'без ключа'
    except SystemExit as e: assert 'Немає ключа OpenAI' in str(e), e
    srv.shutdown(); srv.server_close()

# Anthropic through the official SDK, against a made-up /v1/messages: dollars from the price list, effort, limits, an empty balance
class FakeClaude(BaseHTTPRequestHandler):
    mode, bodies = '', []
    def log_message(self, *a): pass
    def out(self, code, x, h=()):
        b = json.dumps(x).encode(); self.send_response(code); self.send_header('Content-Type', 'application/json'); self.send_header('Content-Length', str(len(b)))
        for k, v in h: self.send_header(k, v)
        self.end_headers(); self.wfile.write(b)
    def do_POST(self):
        q = json.loads(self.rfile.read(int(self.headers['Content-Length']))); FakeClaude.bodies.append(q)
        if FakeClaude.mode == 'broke': return self.out(400, {'type': 'error', 'error': {'type': 'invalid_request_error', 'message': 'Your credit balance is too low to access the Anthropic API.'}})
        rows = [json.loads(x) for x in q['messages'][-1]['content'].split('# Перекласти\n')[1].split('\n\n# Увага')[0].splitlines()]
        ans = {str(r['n']): {'en': r['en'][:9], 'uk': 'Слово ' + r['en'][-1]} for r in rows}
        self.out(200, {'id': 'msg_1', 'type': 'message', 'role': 'assistant', 'model': q['model'], 'stop_reason': 'end_turn', 'stop_sequence': None,
                       'content': [{'type': 'thinking', 'thinking': '', 'signature': 's'}, {'type': 'text', 'text': json.dumps(ans)}],
                       'usage': {'input_tokens': 2000, 'output_tokens': 200, 'cache_creation_input_tokens': 0, 'cache_read_input_tokens': 0}},
                 [('anthropic-ratelimit-tokens-remaining', '79000')])
try: import anthropic as _sdk  # noqa: F401  (venv_uk; Studio itself runs without it)
except ImportError: _sdk = None
if _sdk:
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        srv = HTTPServer(('127.0.0.1', 0), FakeClaude); threading.Thread(target=srv.serve_forever, daemon=True).start(); url = f'http://127.0.0.1:{srv.server_port}'
        rows = [{'id': f'r{i}', 'en': f'Word {i}'} for i in range(4)]; gl = TL.Glossary(None, rows, 0); out = os.path.join(tmp, 'b.json')
        cl = TL.Client('anthropic', 'claude-sonnet-5-5', url=url, key='sk-ant-test'); assert TL.translate(cl, rows, out, gl, work=tmp) == [] and len(get(out)) == 4, 'Anthropic: переклад'
        q = FakeClaude.bodies[-1]; x = [json.loads(l) for l in open(TL.usage_path(tmp), encoding='utf-8')][-1]
        assert q['output_config'] == {'effort': 'low'} and 'temperature' not in q and q['system'].startswith('Ти —'), ('Anthropic: запит', q)
        assert abs(cl.usd - (2000 * 2 + 200 * 10) / 1e6) < 1e-12 and x['by'] == 'anthropic' and x['rl'] == {'tokens-remaining': '79000'}, ('Anthropic: ціна й ліміти', cl.usd, x)
        FakeClaude.mode = 'broke'; os.remove(out)
        try: TL.translate(TL.Client('anthropic', 'claude-haiku-5-5', url=url, key='sk-ant-test'), rows, out, gl); assert False, 'Anthropic: баланс'
        except TL.Budget as e: assert 'Billing' in str(e), e
        srv.shutdown(); srv.server_close()
else: print('! пакета anthropic немає у venv_uk: Anthropic API не перевірено (setup.bat)')
two =[{'en': 'We have <b>staked</b> it'}, {'en': 'No'}]
assert TL.parse('{"1": {"en": "I know what", "uk": "чуже"}, "2": {"en": "No", "uk": "Ні"}}', two) == {2: 'Ні'}, 'translate_llm: зсув рядка'
assert TL.parse('{"1": "Ні"}', two[1:]) == {1: 'Ні'} == TL.parse('{"1": {"en": "Ні", "uk": "Ні"}}', two[1:]), 'translate_llm: один рядок'
assert TL.rewrap('aa bb\ncc dd', 'раз два три чотири') == 'раз два\nтри чотири' and TL.rewrap('aa', 'а\nб') == 'а\nб', 'translate_llm: переноси субтитрів'
assert TL.checked({'en': 'Bodil'}, 'Бодиль.') == ('Бодиль', []) and TL.checked({'en': 'One more word. ' * 9}, 'Ще слово.')[1] == ['too short'], 'translate_llm: крапка й обрізаний текст'

# Ollama: the model is downloaded with progress, a cut download is an error for the user, OLLAMA_HOST is understood
import ollama_setup as OL  # noqa: E402
class FakeOllama(BaseHTTPRequestHandler):
    have, cut = [], True
    def log_message(self, *a): pass
    def out(self, b): self.send_response(200); self.end_headers(); self.wfile.write(b)
    def do_GET(self): self.out(json.dumps({'models': [{'name': x} for x in self.have]}).encode())
    def do_POST(self):
        self.rfile.read(int(self.headers['Content-Length'])); rows = [{'status': 'pulling', 'total': 4000000000, 'completed': 1000000000}]
        if not FakeOllama.cut: FakeOllama.have = [OL.MODEL]; rows.append({'status': 'success'})
        self.out('\n'.join(map(json.dumps, rows)).encode())
srv = HTTPServer(('127.0.0.1', 0), FakeOllama); threading.Thread(target=srv.serve_forever, daemon=True).start(); url = f'http://127.0.0.1:{srv.server_port}'; said = []
assert OL.models(url) == [], 'Ollama без моделей'
try: OL.install(lambda t, s: said.append((t, s)), url); assert False, 'обірване завантаження'
except RuntimeError as e: assert 'того самого місця' in str(e), e
FakeOllama.cut = False; OL.install(lambda t, s: said.append((t, s)), url)
assert OL.models(url) == [OL.MODEL] and ('Завантажую модель: 1.0 з 4.0 ГБ', 0.25) in said, said
srv.shutdown(); srv.server_close(); assert OL.models(url) is None, 'Ollama не відповідає'
was = os.environ.get('OLLAMA_HOST')
for h, want in (('', 'http://127.0.0.1:11434'), ('0.0.0.0', 'http://127.0.0.1:11434'), ('0.0.0.0:5000', 'http://127.0.0.1:5000'), ('http://pc:1234/', 'http://pc:1234'), (':7000', 'http://127.0.0.1:7000')):
    os.environ['OLLAMA_HOST'] = h; assert OL.address() == want, (h, OL.address())
os.environ.pop('OLLAMA_HOST')
if was is not None: os.environ['OLLAMA_HOST'] = was

# grammar: only what is surely wrong (the dictionary part needs venv_uk)
import grammar_uk as GR  # noqa: E402
assert [w for w, _ in GR.mechanics('Do not move', 'Не не рухайся')] == ['слово двічі'] and [w for w, _ in GR.mechanics('It has 10 hp', 'Має 12 ОЗ, канcул')] == ['латинська літера в слові', 'інше число'], 'grammar: механіка'
assert GR.mechanics('Up to 25 miles', 'До 40 км') == [] == GR.mechanics('Well, well', 'Так так') and GR.mechanics('You are here', 'You are here')[0][0] == 'лишилося англійською', 'grammar: без хибних збігів'
if os.path.exists(S.VENV_PY):
    rows = ['Він схопив рибальську спису.', 'Гарний дівчина прийшов.', 'Ідемо до лісом.', 'Вона пішов геть.', 'Просякнутий кров\'ю плащ, оповита тінню долина, гідний престолу муж.',
            'Вкрадені порох і матеріали, лівий і правий боки, до макс. здоров\'я, ти бачиш, вони пішли.']
    g = S.SPELL.check(rows=rows)['gram']; assert [(i, x) for i, _, x in g] == [(0, 'рибальську спису'), (1, 'Гарний дівчина'), (2, 'до лісом'), (3, 'Вона пішов')], g

# the computer or the model gives up: a pause when it is hot, a second chance, then a clear end — and the card is always freed
class SickOllama(BaseHTTPRequestHandler):
    mode, asked, freed = '', 0, 0
    def log_message(self, *a): pass
    def out(self, code, x): b = json.dumps(x).encode(); self.send_response(code); self.send_header('Content-Length', str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_GET(self): self.out(200, {'models': [{'name': 'x', 'size': 10e9, 'size_vram': 4e9}]})
    def do_POST(self):
        q = json.loads(self.rfile.read(int(self.headers['Content-Length']))); c = SickOllama
        if self.path == '/api/generate': c.freed += q['keep_alive'] == 0; return self.out(200, {})
        c.asked += 1
        if c.mode == 'oom' or c.mode == 'once' and c.asked == 1: return self.out(500, {'error': 'CUDA out of memory'})
        n = q['messages'][-1]['content'].count('"n":'); one = {'1': 'Так'} if n == 1 else {str(i): {'en': 'Line', 'uk': 'Так'} for i in range(1, n + 1)}
        self.out(200, {'message': {'content': '' if c.mode == 'rubbish' else json.dumps(one)}, 'eval_count': 1})
srv = ThreadingHTTPServer(('127.0.0.1', 0), SickOllama); threading.Thread(target=srv.serve_forever, daemon=True).start(); url = f'http://127.0.0.1:{srv.server_port}'
real = TL.OS_.load, TL.OS_.free_ram, TL.nap; heat = []; TL.nap = lambda s: None; TL.OS_.free_ram = lambda: 16
TL.OS_.load = lambda: {'name': 'GPU', 'temp': heat.pop(0) if heat else 60, 'use': 1, 'mem': 1, 'total': 12, 'watt': 0}
def sick(mode, n=1):
    SickOllama.mode, SickOllama.asked, SickOllama.freed = mode, 0, 0
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        f = os.path.join(tmp, 'o.json'); rs = [{'id': str(i), 'en': 'Line'} for i in range(n)]
        try: TL.translate(TL.Client('ollama', 'x', url=url), rs, f, TL.Glossary(None, rs, 0)); return ''
        except TL.Trouble as e: return str(e)
assert sick('once') == '' and SickOllama.freed == 1, 'аварія один раз: модель перезапущено'
assert 'Не вистачає пам' in sick('oom') and (SickOllama.asked, SickOllama.freed) == (2, 2), 'пам\'ять скінчилася: зупинка, карту звільнено'
assert 'жодного придатного' in sick('rubbish', 60) and SickOllama.asked < 40, f'сміття: швидка зупинка ({SickOllama.asked})'
heat[:] = [90, 84, 80, 75]; assert sick('') == '' and not heat, 'перегрів: чекає до COOL'
TL.PATIENCE = -1; heat[:] = [90] * 5; assert 'охолодження' in sick('') and SickOllama.asked == 0, 'не охолоджується: зупинка'; TL.PATIENCE = 600
heat.clear(); TL.OS_.free_ram = lambda: 0.5; TL.PATIENCE = -1; assert 'зайві програми' in sick(''), 'оперативна пам\'ять'; TL.PATIENCE = 600
TL.OS_.free_ram = lambda: 16; TL.OS_.load = lambda: {'name': 'GPU', 'temp': 84, 'use': 99, 'mem': 11, 'total': 12, 'watt': 0}
bad = TL.OS_.obstacles('y', url); assert len(bad) == 1 and '84 °C' in bad[0], bad
TL.OS_.size = lambda m, u=None: 8; assert any('закрийте гру' in x for x in TL.OS_.obstacles('y', url)), 'карту зайнято'
TL.OS_.load, TL.OS_.free_ram, TL.nap = real; srv.shutdown(); srv.server_close()

# who translates: dialogue -> Claude (bNN), the rest -> a local model (blNN); finished parts keep their numbers
import units as UN  # noqa: E402
assert [UN.spoken({'key': k, 'en': 'x'}) for k in ('Subtitle.01|L1', 'dlg_chr_1', 'ST_DLG_Captain|C1', 'note_text_2', 'Options.Subtitles|Size', 'SubtitleSpeakers|All', 'itm_desc_3', 'Notepad|x')] \
    == [True, True, True, True, False, False, False, False], 'units.spoken'
assert UN.spoken({'key': 'Options|x', 'en': 'x'}, '^options') and not UN.spoken({'key': 'dlg_1', 'en': 'x'}, '^options'), 'units.spoken: свій regex'
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
    w = os.path.join(tmp, 'L_UA'); os.makedirs(os.path.join(w, 'out')); P_ = lambda n: os.path.join(w, *n.split('/')); ids = lambda n: [x['id'] for x in get(P_(n))]
    put(P_('project.json'), {'title': 'L', 'translator': 'mixed'})
    put(P_('units.json'), [{'key': 'dlg_1', 'en': 'Who goes there tonight?'}, {'key': 'itm_1', 'en': 'Rusty sword blade'}, {'key': 'itm_2', 'en': 'Old wooden shield'}])
    pipe('batches', w, '1', '--no-memory'); assert (ids('batches/b01.json'), ids('batches/bl01.json')) == (['dlg_1'], ['itm_1', 'itm_2']), 'batches: змішано'
    put(P_('out/b01.json'), [{'id': 'dlg_1', 'uk': 'Хто там уночі?'}]); put(P_('out/bl01.json'), [{'id': 'itm_1', 'uk': 'Іржавий меч'}])
    assert S.SESS.local_left(w) == (1, 2) and any('1 з 2' in x for x in S.SESS.missing(w, 'translate')) and S.parts(w)['translate']['total'] == 1, 'локальна частина рахується рядками'
    pipe('batches', w, '1', '--missing', '--no-memory', '--by', 'claude')
    assert sorted(x for x in os.listdir(P_('batches')) if x.count('.') == 1) == ['b02.json'] and ids('batches/b02.json') == ['itm_2'], '--missing: нова частина не затирає готової'
    put(P_('out/b02.json'), [{'id': 'itm_2', 'uk': 'Старий щит'}]); pipe('merge', w); assert list(get(P_('translation_uk.json')).values()) == ['Хто там уночі?', 'Іржавий меч', 'Старий щит'], 'merge: обидва перекладачі'
    os.remove(P_('out/b02.json')); pipe('merge', w); assert get(P_('translation_uk.json'))['itm_2'] == 'Старий щит', 'merge не губить рядка, якого немає в частинах'

# the task board: a translator's part is done only with every line; someone's fresh claim is not taken; an old one is free again
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as w:
    TK = S.TK; me = S.PL.me()['id']
    for f in ('batches', 'out', 'review', TK.CLAIMS): os.makedirs(os.path.join(w, f))
    put(os.path.join(w, 'units.json'), [{'key': 'a', 'en': 'A'}])
    for n in (1, 2, 3, 4): put(os.path.join(w, 'batches', f'b0{n}.json'), [{'id': f'k{n}', 'en': 'Two words'}, {'id': f'x{n}', 'en': 'One'}])
    put(os.path.join(w, 'batches', 'bl01.json'), [{'id': 'm', 'en': 'M'}])
    put(os.path.join(w, 'out', 'b01.json'), [{'id': 'k1', 'uk': 'Два слова'}, {'id': 'x1', 'uk': 'Одне'}]); put(os.path.join(w, 'out', 'b02.json'), [{'id': 'k2', 'uk': 'Два'}])
    put(os.path.join(w, TK.CLAIMS, 'b03.json'), {'who': 'olena', 'by': 'Олена', 't': time.time()})
    put(os.path.join(w, TK.CLAIMS, 'b04.json'), {'who': 'olena', 'by': 'Олена', 't': time.time() - TK.STALE - 60})
    st = {p['id']: p['state'] for p in TK.part_map(w).values()}
    assert st == {'b01': 'done', 'b02': 'partial', 'b03': 'taken', 'b04': 'free', 'bl01': 'model'}, st
    assert next(s_ for s_ in TK.board(w) if s_['key'] == 'review')['wait'] == 'Переклад', 'редактура чекає на переклад'
    got, bad = TK.take(w, ['b03', 'bl01', 'b01']); assert not got and set(bad) == {'b03', 'bl01', 'b01'}, bad
    got, _ = TK.take_next(w, 'translate'); assert got == ['b02', 'b04'] and TK.part_map(w)['b04']['mine'], got
    assert [p['id'] for p in TK.mine(w)] == ['b02', 'b04'] and TK.drop(w, ['b03'])[1] and TK.drop(w, ['b02'])[0] == ['b02'], 'віддати можна лише своє'
    assert TK.take(w, ['b03'], force=True)[0] == ['b03'] and S.PL.soft(os.path.join(w, TK.CLAIMS, 'b03.json'))['who'] == me, '--force забирає чуже'
    # how much of a part the checks corrected; the editor shows the lines of one part, «Перевірка» reads one part again
    put(os.path.join(w, 'units.json'), [{'key': f'{x}{n}', 'en': 'Two words'} for n in (1, 2) for x in 'kx'])
    put(os.path.join(w, 'translation_uk.json'), {'k1': 'Два слова', 'x1': 'Одне', 'k2': 'Два', 'x2': 'Одне'}); put(os.path.join(w, 'project.json'), {'title': 'Г'})
    os.makedirs(os.path.join(w, 'review_out')); put(os.path.join(w, 'review', 'review1.json'), [{'id': k, 'en': 'E'} for k in ('k1', 'x1', 'k2')]); put(os.path.join(w, 'review_out', 'review1.json'), [{'id': 'k1', 'uk': 'Два слова', 'why': ''}])
    m = TK.part_map(w); assert (m['b01']['fixed'], m['b02']['fixed'], m['review1']['fixed'], m['review1']['state']) == (1, 0, 1, 'done'), m
    extra = os.path.join(w, 'review_out', 'review9_coord.json'); put(extra, [{'id': 'x2', 'uk': 'Один'}]); assert TK.part_map(w)['b02']['fixed'] == 1, 'правка координатора поза частинами теж рахується'; os.remove(extra)
    keep_lp = S.load_project; S.load_project = lambda pid: {'dir': w, 'id': 'G', 'title': 'Г'}
    try:
        q = lambda **k: [x['id'] for x in S.rows_query('G', **k)['rows']]
        assert (q(part='b01'), q(part='b01', flt='reviewed'), q(part='review1'), q(part='review', flt='reviewed'), q(part='proof', flt='reviewed'), q(part='../units')) == (['k1', 'x1'], ['k1'], ['k1', 'x1', 'k2'], ['k1'], [], []), 'рядки частини'
        assert S.review_info(S.load_project('G'), 'b01')['part'] == [2, 4] and S.review_info(S.load_project('G'))['part'] is None, 'ШІ перечитує одну частину'
    finally: S.load_project = keep_lp

# a project just created: nothing is done yet, the analysis is what comes next
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as w:
    put(os.path.join(w, 'project.json'), {'title': 'Г', 'game_path': w}); p_ = {'dir': w, 'id': 'N', 'title': 'Г', 'game_path': w}
    states = lambda: [x['state'] for x in S.pipeline(p_, S.stats(p_))]
    assert states() == ['todo'] * 8, states()
    put(os.path.join(w, 'units.json'), [{'key': 'a', 'en': 'Text'}]); assert states() == ['done'] + ['todo'] * 7, states()

# a shared cloud folder: each file travels only by its author; the coordinator's files are not overwritten by a member
import share as SH  # noqa: E402
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as w:
    cloud, A, B = (os.path.join(w, x) for x in ('cloud', 'A/G_UA', 'B/G_UA'))
    for x in (cloud, os.path.join(A, 'batches'), os.path.join(A, 'tools'), os.path.join(A, 'extract'), B): os.makedirs(x)
    def who(name): S.PL.APPDATA = os.path.join(w, 'app_' + name); os.makedirs(S.PL.APPDATA, exist_ok=True); put(os.path.join(S.PL.APPDATA, 'me.json'), {'name': name})
    put(os.path.join(A, 'project.json'), {'format': 1, 'title': 'G'}); put(os.path.join(A, 'units.json'), [{'key': 'a', 'en': 'A'}, {'key': 'b', 'en': 'B'}])
    put(os.path.join(A, 'batches', 'b01.json'), [{'id': 'a', 'en': 'A'}]); put(os.path.join(A, 'batches', 'b02.json'), [{'id': 'b', 'en': 'B'}])
    for f, x in (('glossary.md', '# Г\n'), ('tools/build.py', 'print(1)\n'), ('session.json', '{}'), ('extract/big.json', '[]')): open(os.path.join(A, f), 'w', encoding='utf-8').write(x)
    put(os.path.join(A, 'translation_uk.json'), {}); put(os.path.join(A, S.PL.LOCAL), {'game_path': 'C:/G'})
    who('Тарас'); SH.create(A, cloud); r = SH.sync(A); sc = os.path.join(cloud, 'G_UA')
    assert {'project.json', 'units.json', 'glossary.md', 'batches/b01.json', 'tools/build.py', 'members/тарас.json'} <= set(r['pushed']) and not {'local.json', 'session.json', 'extract/big.json'} & set(r['pushed']), r
    put(os.path.join(B, S.PL.LOCAL), {'share': sc}); who('Олена'); r = SH.sync(B)
    assert 'glossary.md' in r['pulled'] and 'tools/build.py' in r['code'] and r['needs_merge'] and 'members/олена.json' in r['pushed'], r
    os.makedirs(os.path.join(B, 'out')); assert S.TK.take(B, ['b02'])[0] == ['b02']; put(os.path.join(B, 'out', 'b02.json'), [{'id': 'b', 'uk': 'Б'}]); S.PL.add_edits(B, [{'id': 'a', 'new': 'А!'}])
    open(os.path.join(B, 'glossary.md'), 'a', encoding='utf-8').write('моє\n'); put(os.path.join(B, 'out', 'b01.json'), [{'id': 'a', 'uk': 'не моє'}])
    r = SH.sync(B)
    assert {'claims/b02.json', 'out/b02.json', 'edits/олена.jsonl'} <= set(r['pushed']) and set(r['kept']) == {'glossary.md', 'out/b01.json'}, ('учасник надсилає лише своє', r)
    who('Тарас'); r = SH.sync(A)
    assert {'claims/b02.json', 'out/b02.json', 'edits/олена.jsonl', 'members/олена.json'} <= set(r['pulled']) and r['needs_merge'] and 'glossary.md' not in r['pulled'], r
    assert S.TK.part_map(A)['b02']['by'] == 'Олена' and not os.path.exists(os.path.join(A, 'out', 'b01.json')), 'координатор бачить чужу частину; чужа правка його файлу не прийшла'
    open(os.path.join(A, 'glossary.md'), 'a', encoding='utf-8').write('координатор\n'); open(os.path.join(sc, 'glossary (1).md'), 'w').write('x')
    assert 'glossary.md' in SH.sync(A)['pushed']
    who('Олена'); r = SH.sync(B)
    assert 'glossary.md' in r['pulled'] and 'координатор' in open(os.path.join(B, 'glossary.md'), encoding='utf-8').read() and r['conflicts'] == ['glossary (1).md'], ('координатор — автор глосарія', r)
    assert S.TK.drop(B, ['b02'])[0] and 'claims/b02.json' in SH.sync(B)['removed']; who('Тарас'); assert 'claims/b02.json' in SH.sync(A)['removed'], 'віддана частина звільняється в усіх'
    r = SH.sync(A); assert not any(r[k] for k in ('pulled', 'pushed', 'removed', 'errors')), ('друга синхронізація — тиша', r)
    # roles: a member proposes a term, only the coordinator accepts it into glossary.md; the coordinator may hand the role over
    S.HOME = os.path.join(w, 'B'); who('Олена'); S.propose({'id': 'G_UA', 'en': 'Checkpoint', 'uk': 'контрольна точка', 'why': 'як у словнику'})
    try: S.decide({'id': 'G_UA', 'pid': S.proposals(B)[0]['pid'], 'accept': True}); assert False, 'учасник прийняв свою пропозицію'
    except ValueError as e: assert 'координатор' in str(e), e
    SH.sync(B); S.HOME = os.path.join(w, 'A'); who('Тарас'); SH.sync(A)
    pr = S.proposals(A); assert [(x['en'], x['by'], x['state']) for x in pr] == [('Checkpoint', 'Олена', 'open')], pr
    S.decide({'id': 'G_UA', 'pid': pr[0]['pid'], 'accept': True}); S.propose({'id': 'G_UA', 'en': 'Perk', 'uk': 'перк'})
    S.decide({'id': 'G_UA', 'pid': next(x['pid'] for x in S.proposals(A) if x['en'] == 'Perk'), 'accept': False})
    g = open(os.path.join(A, 'glossary.md'), encoding='utf-8').read()
    assert '| Checkpoint | контрольна точка | як у словнику — запропонував(-ла) Олена |' in g and 'Perk' not in g and any(c[0] == 'Checkpoint' for _, c in S.md_tables(os.path.join(A, 'glossary.md'))), g
    assert {x['en']: x['state'] for x in S.proposals(A)} == {'Checkpoint': 'accepted', 'Perk': 'rejected'}, 'рішення координатора'
    # two people edit one line from the same text: a clash until someone keeps one version
    put(os.path.join(A, 'translation_uk.json'), {'a': 'A1'}); S.PL.add_edits(A, [{'id': 'a', 'old': 'А!', 'new': 'A1'}]); SH.sync(A)
    who('Олена'); S.PL.add_edits(B, [{'id': 'a', 'old': 'А!', 'new': 'A2'}]); SH.sync(B); who('Тарас'); SH.sync(A)
    cl = S.clashes(A); assert [v['uk'] for v in cl.get('a', [])] == ['A1', 'A2'], ('конфлікт правок', cl)
    put(os.path.join(A, 'translation_uk.json'), {'a': 'A2'}); assert S.save_row({'id': 'G_UA', 'k': 'a', 'uk': 'A2', 'settle': True})[0] == 200 and not S.clashes(A), '«Лишити цю» вирішує конфлікт'
    SH.hand_over(A, 'олена'); SH.sync(A); who('Олена'); SH.sync(B)
    assert SH.team(SH.folder(B))['coordinator'] == 'олена', ('координацію передано', SH.team(SH.folder(B)), S.PL.soft(os.path.join(A, 'members.json')))
    S.HOME = os.path.join(w, 'B'); assert S.is_coord(S.load_project('G_UA')), 'нова координаторка приймає пропозиції'
    # roles: a translator suggests and takes only translation parts; the coordinator decides and makes him an editor
    who('Тарас'); SH.sync(A); S.HOME = os.path.join(w, 'A'); assert S.PL.role(A) == 'translator', S.PL.role(A)
    os.makedirs(os.path.join(A, 'review'), exist_ok=True); put(os.path.join(A, 'review', 'review1.json'), [{'id': 'a', 'en': 'A'}])
    got, bad = S.TK.take(A, ['review1']); assert not got and 'перекладач' in bad['review1'], bad
    put(os.path.join(A, 'translation_uk.json'), {'a': 'A2'}); r = S.save_row({'id': 'G_UA', 'k': 'a', 'uk': 'A3'})
    assert r == (200, {'ok': True, 'suggested': True}) and get(os.path.join(A, 'translation_uk.json'))['a'] == 'A2' and S.suggestions(A)['a'][0]['new'] == 'A3', ('перекладач пропонує', r)
    assert S.PL.overrides(A).get('a') != 'A3', 'пропозиція не потрапляє в переклад'
    SH.sync(A); who('Олена'); S.HOME = os.path.join(w, 'B'); SH.sync(B); put(os.path.join(B, 'translation_uk.json'), {'a': 'A2'})
    ref = S.suggestions(B)['a'][0]['ref']; S.sugg_decide({'id': 'G_UA', 'k': 'a', 'ref': ref, 'accept': True})
    assert get(os.path.join(B, 'translation_uk.json'))['a'] == 'A3' and not S.suggestions(B) and S.PL.overrides(B)['a'] == 'A3', 'координаторка прийняла'
    assert S.TK.credits(B)['тарас']['suggested'] == 1 and 'Прийняті пропозиції: Тарас (1 рядків)' in S.TK.credits_md(B), S.TK.credits_md(B)
    SH.set_role(B, 'тарас', 'editor'); SH.sync(B); who('Тарас'); S.HOME = os.path.join(w, 'A'); SH.sync(A)
    assert S.PL.role(A) == 'editor' and S.save_row({'id': 'G_UA', 'k': 'a', 'uk': 'A4'})[1].get('suggested') is None and get(os.path.join(A, 'translation_uk.json'))['a'] == 'A4', 'редактор править одразу'
    # the translation's id: one per translation, kept by copies, shared and backup folders; another translation of the game is told apart
    import re as re_
    assert re_.fullmatch(r'[A-Z2-9]{4}-[A-Z2-9]{4}', S.PROJ.new_uid()) and S.PROJ.game_key({'store': 'steam', 'appid': '42'}) == 'steam:42', 'формат ідентифікатора'
    who('Тарас'); S.HOME = os.path.join(w, 'A'); uid = S.load_project('G_UA')['uid']; assert uid and get(os.path.join(A, 'project.json'))['uid'] == uid, 'старий проєкт отримав ідентифікатор'
    assert S.load_project('G_UA')['uid'] == uid, 'ідентифікатор не змінюється'
    cloud2 = os.path.join(w, 'cloud2'); os.makedirs(cloud2); S._picked.update({os.path.normcase(os.path.abspath(x)) for x in (cloud2, cloud)})
    os.makedirs(os.path.join(cloud2, 'G_UA')); put(os.path.join(cloud2, 'G_UA', 'members.json'), {'coordinator': 'x', 'uid': 'ZZZZ-ZZZZ'})
    S.share_leave({'id': 'G_UA'}); S.share_create({'id': 'G_UA', 'path': cloud2}); assert S.SH.folder(A).endswith('G_UA-' + uid[:4]), ('інший переклад тієї самої гри — своя тека', S.SH.folder(A))
    try: S.SH.create(A, cloud2, uid); assert False, 'двічі в ту саму теку'
    except ValueError as e: assert 'приєднайте' in str(e), e
    S.share_leave({'id': 'G_UA'}); sc2 = S.SH.folder(A) or os.path.join(cloud2, 'G_UA-' + uid[:4]); S._picked.add(os.path.normcase(os.path.abspath(sc2)))
    j = S.share_join({'path': sc2}); assert (j['id'], j['attached']) == ('G_UA', True) and S.SH.folder(A) == sc2, ('той самий переклад приєднано, а не скопійовано', j)
    assert any(f.startswith('G_UA_') for f in os.listdir(os.path.join(S.HOME, S.EXPORT_DIR))), 'перед приєднанням — архів колишнього стану'
    # the cloud folders of this computer: OneDrive and Dropbox say where they are, Google Drive has a disk with a hidden folder of what others opened
    disk, app, one = (os.path.join(w, x) for x in ('disk', 'appdata', 'one')); gd = os.path.join(disk, '.shortcut-targets-by-id', '1aB', 'Norse_UA')
    for x in (gd, os.path.join(disk, 'Мій диск', 'Ігри', 'Far_UA'), os.path.join(disk, 'Мій диск', 'Порожня_UA'), os.path.join(app, 'Dropbox'), os.path.join(one, 'Dead_UA-7KQ2')): os.makedirs(x)
    put(os.path.join(app, 'Dropbox', 'info.json'), {'personal': {'path': one}, 'broken': 1}); put(os.path.join(gd, 'project.json'), {'title': 'NORSE'})
    for x in (gd, os.path.join(disk, 'Мій диск', 'Ігри', 'Far_UA'), os.path.join(one, 'Dead_UA-7KQ2')): put(os.path.join(x, 'members.json'), {'coordinator': 'o', 'coordinator_name': 'Олена'})
    env_was = {k: os.environ.get(k) for k in ('LOCALAPPDATA', 'APPDATA', 'OneDrive', 'OneDriveConsumer', 'OneDriveCommercial')}; ld = os.listdrives
    try:
        for k in env_was: os.environ.pop(k, None)
        os.environ['LOCALAPPDATA'] = app; os.listdrives = lambda: [disk]; S._picked.clear(); found = S.share_found()
        assert [(x['title'], x['coordinator']) for x in found if x['path'].startswith((disk, one))] == [('Dead_UA-7KQ2', 'Олена'), ('Far_UA', 'Олена'), ('NORSE', 'Олена')], found
        assert os.path.normcase(gd) in S._picked, 'знайдену теку можна приєднати'
    finally: os.listdrives = ld; [os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v) for k, v in env_was.items()]
    # a backup in a cloud folder and a project made of it again: the same id, a copy next to the original
    bk = os.path.join(w, 'bk'); os.makedirs(bk); S._picked.add(os.path.normcase(os.path.abspath(bk))); S.PL.save(os.path.join(S.PL.APPDATA, 'backup.json'), {'root': bk})
    S.backup_run(); bd = os.path.join(bk, f'G_UA.{uid}')
    assert get(os.path.join(bd, 'backup.json'))['uid'] == uid and os.path.isfile(os.path.join(bd, 'glossary.md')) and not os.path.exists(os.path.join(bd, S.PL.LOCAL)), 'резервна копія'
    assert S.backup_run()['copied'] == 0, 'без змін — нічого не копіюється'
    S._picked.add(os.path.normcase(os.path.abspath(bd))); r = S.backup_restore({'path': bd})
    assert r['id'] == 'G2_UA' and r['same'] == ['G_UA'] and S.load_project('G2_UA')['uid'] == uid and S.kin(S.load_project('G_UA'))['twins'][0]['id'] == 'G2_UA', ('відновлено копією', r)
    z = S.export_project({'id': 'G_UA', 'show': False})['path']; assert S.project_zip(z)['same'] == ['G2_UA', 'G_UA'] or sorted(S.project_zip(z)['same']) == ['G2_UA', 'G_UA'], 'архів знає, що це той самий переклад'
    # scripts from the shared folder: every changed one waits to be looked at, and rules.py is not executed by the merge
    A2 = os.path.join(w, 'C', 'G_UA'); os.makedirs(A2); who('Гість'); S.HOME = os.path.join(w, 'C'); put(os.path.join(A2, S.PL.LOCAL), {'share': sc}); SH.sync(A2); assert get(os.path.join(A2, SH.CODE_NEW)) == ['tools/build.py']; S.code_trust({'id': 'G_UA'}); S.SHARE.clear(); ran = os.path.join(w, 'ran')
    open(os.path.join(sc, 'build.py'), 'w').write('print(2)'); open(os.path.join(sc, 'rules.py'), 'w').write(f'open({ran!r}, "w").close(); RULES = []'); put(os.path.join(sc, 'project.json'), {**get(os.path.join(sc, 'project.json')), 'build': 'build.py'})
    s = S.share_run('G_UA'); assert get(os.path.join(A2, SH.CODE_NEW)) == ['build.py', 'project.json', 'rules.py'] and s['merge'] and 'rules.py' in s['merge_error'] and not os.path.exists(ran), ('чужий код не запускається', s)
    S.code_trust({'id': 'G_UA'}); s = S.share_run('G_UA'); assert os.path.exists(ran) and not s['merge'] and not s['merge_error'], ('після перегляду переклад перебудовано', s)

# updates of an installed copy: GitHub's releases -> the newest installer with a checksum; a damaged download is thrown away
def rel(v, **kw):
    return {'body': f'## {v}', 'assets': [{'name': f'YiGeYe-Studio-Setup-{v}.exe', 'digest': 'sha256:' + 'a' * 64, 'size': 5, 'browser_download_url': f'https://github.com/x/y/{v}.exe'}], **kw}
nr = S.newer_releases([rel('0.9.0'), rel('0.10.0'), rel('0.8.0'), rel('2.0.0', prerelease=True), rel('3.0.0', draft=True)], '0.8.0')
assert nr['version'] == '0.10.0' and nr['notes'] == '## 0.10.0\n\n## 0.9.0', nr
assert not S.newer_releases([rel('0.8.0')], '0.8.0') and not S.newer_releases({'message': 'x'}, '0'), 'нічого новішого'
x = rel('9.0'); x['assets'][0]['digest'] = None; assert not S.newer_releases([x], '0.1'), 'без контрольної суми не оновлюємо'
x = rel('9.0'); x['assets'][0]['browser_download_url'] = 'https://evil.example/a.exe'; assert not S.newer_releases([x], '0.1'), 'лише з github.com'
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as w:
    import hashlib, io
    u = {'version': '9.0', 'url': 'https://github.com/x', 'size': 5, 'sha256': hashlib.sha256(b'hello').hexdigest()}; op = lambda b: lambda req, timeout=0: io.BytesIO(b)
    f = S.download_update(u, w, lambda s: None, op(b'hello')); assert open(f, 'rb').read() == b'hello'
    try: S.download_update(u, w, lambda s: None, op(b'hellO')); assert False, 'пошкоджений файл прийнято'
    except ValueError as e: assert 'контрольна сума' in str(e), e
    assert not os.listdir(w), 'пошкоджений файл не лишається'

# «Цей комп'ютер»: sign-in state, the skill link (in a made-up user folder), where games of an installed copy lie
PC, WH = S.PC, S.WHERE
# the agent and the provider share one key; the old file of the agent's own key moves over; through the key the monthly limit holds
keep = S.PROV_FILE, S.PAY_FILE, S.spent; env_key = os.environ.pop('ANTHROPIC_API_KEY', None); S._cache.pop('spent', None)
try:
    a = tempfile.mkdtemp(); S.PROV_FILE, S.PAY_FILE = os.path.join(a, 'providers.json'), os.path.join(a, 'claude_pay.json'); k1, k2 = 'sk-ant-' + 'a' * 30, 'sk-ant-' + 'b' * 30; enc = lambda k: S._dpapi(k.encode(), True).hex()
    S.agent_migrate(); assert not os.path.exists(S.PROV_FILE), 'нема чого переносити'
    put(S.PAY_FILE, {'mode': 'api', 'key': enc(k1)}); S.agent_migrate(); assert S.claude_env()['ANTHROPIC_API_KEY'] == S.prov_key('anthropic') == k1 and os.listdir(a) == ['providers.json'], 'ключ агента перенесено'
    put(S.PAY_FILE, {'mode': 'sub', 'key': enc(k2)}); S.agent_migrate(); assert S.prov_key('anthropic') == k1 and os.path.exists(S.PAY_FILE + '.old'), 'інший ключ не затирає ключа провайдера й не губиться'
    S.agent_set({'auth': 'key'}); S.providers_set({'name': 'anthropic', 'budget_usd': '1'}); S.spent = lambda: {'anthropic': {'month': {'usd': 2}}}; assert S.agent_info()['auth'] == 'key', 'ліміт не скидає вибору'
    exe_was = S.claude_exe; S.claude_exe = lambda: ['must-not-run']
    try: S.ClaudeOnce().ask([{'content': 'x'}]); assert False, 'ліміт'
    except ValueError as e: assert str(e).startswith('ШІ') and 'ліміт' in str(e), e
    finally: S.claude_exe = exe_was
    os.environ['ANTHROPIC_API_KEY'] = k2; S.providers_set({'name': 'anthropic', 'forget': True}); assert 'ANTHROPIC_API_KEY' not in S.claude_env(), 'після «Забути» агент не бере ключа зі змінної Windows'
finally:
    S.PROV_FILE, S.PAY_FILE, S.spent = keep; os.environ.pop('ANTHROPIC_API_KEY', None)
    if env_key: os.environ['ANTHROPIC_API_KEY'] = env_key
assert PC.parse_auth('{"loggedIn": true, "authMethod": "claude.ai", "subscriptionType": "max"}') == (True, 'підписка Max'), 'вхід з підпискою'
assert PC.parse_auth('{"loggedIn": false}') == (False, '') and PC.parse_auth('error: unknown command') == (None, ''), 'без входу / стара версія'
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as w:
    was, lp = os.environ['USERPROFILE'], None; os.environ['USERPROFILE'] = w
    try:
        one, two = os.path.join(w, 'one', 'skill'), os.path.join(w, 'two', 'skill')
        for k in (one, two): os.makedirs(k); open(os.path.join(k, 'SKILL.md'), 'w').close()
        def check_links():
            lp = PC.link_path(); assert lp.startswith(w) and PC.skill_state(one)['state'] == 'none'
            assert PC.skill_link(one)['state'] == 'ok' and PC.skill_link(two)['state'] == 'other', 'чужої копії без дозволу не чіпаємо'
            PC.skill_unlink(two); assert PC.skill_state(one)['state'] == 'ok', 'видалення іншої копії посилання не прибирає'
            assert PC.skill_link(two, force=True)['state'] == 'ok' and os.path.isfile(os.path.join(one, 'SKILL.md')), 'перемикання прибирає лише посилання'
            PC.skill_unlink(two); assert not os.path.lexists(lp) and os.path.isfile(os.path.join(two, 'SKILL.md')), 'прибрано лише посилання'
            os.makedirs(lp); open(os.path.join(lp, 'SKILL.md'), 'w').close(); assert PC.skill_link(one)['state'] == 'copy', 'окрема копія лишається'
            assert PC.skill_link(one, force=True)['state'] == 'ok' and any(x.startswith('ukrainizer-skill-backup-') for x in os.listdir(os.path.join(w, '.claude'))), 'копію перенесено, не стерто'
            shutil.rmtree(os.path.dirname(one)); assert PC.skill_state(one)['state'] in ('ok', 'broken'); assert PC.skill_link(two)['state'] == 'ok', 'посилання в нікуди замінено'
            PC.skill_unlink(two)
        import _winapi
        try:
            probe = os.path.join(w, 'probe')
            _winapi.CreateJunction(one, probe)
        except PermissionError:
            if os.environ.get('GITHUB_ACTIONS') == 'true': raise
            print('Junction: Windows заборонила створення, перевіряю логіку на імітації')
            links = {}
            fake_os = MagicMock(wraps=os)
            fake_os.path = MagicMock(wraps=os.path)
            fake_os.path.realpath.side_effect = lambda path: links.get(path, os.path.realpath(path))
            def link(target, path):
                os.mkdir(path)
                links[path] = target
            def unlink(path):
                os.rmdir(path)
                links.pop(path)
            fake_os.rmdir.side_effect = unlink
            with patch.object(PC, 'os', fake_os), patch.object(PC, 'is_link', lambda path: path in links), patch.object(_winapi, 'CreateJunction', link):
                check_links()
        else:
            os.rmdir(probe)
            check_links()
    finally: os.environ['USERPROFILE'] = was
    saved = WH.INSTALLED, WH.APPDATA
    try:
        WH.INSTALLED, WH.APPDATA = True, w; assert WH.home().endswith('YiGeYe') and WH.own('extra.csv', 'x') == os.path.join(w, 'extra.csv')
        S.studio_set(home=os.path.join(w, 'Ігри')); assert WH.home() == os.path.join(w, 'Ігри') and 'games' in WH.note() and WH.PYTHON in WH.note(), WH.note()
    finally: WH.INSTALLED, WH.APPDATA = saved
    assert S.home_check(os.path.join(w, 'P', 'games')) == os.path.join(w, 'P'), 'обрали саму теку games'
    try: S.home_check(os.path.join(S.ROOT, 'x')); assert False, 'тека програми не годиться'
    except ValueError: pass

# Studio's settings: only known values of the right kind; notifications: once, when the AI stops working, and not for Claude's own reminder
assert S.pref_clean({'zoom': 999, 'glass': 'x', 'term_font': 3, 'n_ai': False, 'bogus': 1, 'awake': 1}) == {'zoom': 150, 'term_font': 10, 'n_ai': False}
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as w:
    keep = WH.APPDATA, S.HOME, S.hook_state, S.NOTICES
    try:
        WH.APPDATA, S.HOME = w, w; os.makedirs(os.path.join(w, 'N_UA')); put(os.path.join(w, 'N_UA', 'project.json'), {'title': 'Гра N', 'game_path': w}); S.NOTICES = {'seq': 0, 'items': [], 'last': {}}
        S.studio_set(home='H'); S.settings_set({'prefs': {'updates': False}}); assert S.prefs()['updates'] is False and WH.settings()['home'] == 'H', 'інші налаштування на місці'
        try: S.settings_set({'prefs': {'bogus': 1}}); assert False, 'невідоме налаштування прийнято'
        except ValueError: pass
        with S.ThreadPoolExecutor(6) as ex: list(ex.map(lambda k: S.settings_set({'prefs': {k: False}}), ('glass', 'motion', 'flash', 'n_ai', 'n_local', 'awake')))
        assert not any(S.prefs()[k] for k in ('glass', 'motion', 'flash', 'n_ai', 'n_local', 'awake', 'updates')), 'одночасні зміни не губляться'
        S.settings_set({'reset': True}); assert S.prefs() == S.PREFS and WH.settings()['home'] == 'H', 'скидання — лише перемикачі'
        st = ['working']; S.hook_state = lambda p: {'state': st[0], 'text': 'ШІ ' + st[0]}
        assert S.notices(-1, 0) == {'seq': 0, 'items': []} and S.ai_working() == ['N_UA'] and S.long_work()
        st[0] = 'idle'; got = S.notices(0, 0); assert [(x['title'], x['kind']) for x in got['items']] == [('Гра N', 'ai')] and got['seq'] == 1, got
        st[0] = 'waiting'; assert S.notices(1, 0)['items'] == [] and not S.long_work(), 'нагадування не дублює сповіщення'
    finally: WH.APPDATA, S.HOME, S.hook_state, S.NOTICES = keep

# the steps of a stage: session.py step -> Studio; the same stage in a fresh session goes on from the same step
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as w:
    run = lambda *a: subprocess.run([sys.executable, '-I', os.path.join(ROOT, 'skill', 'scripts', 'session.py'), a[0], w, *a[1:]], capture_output=True, text=True, encoding='utf-8')
    assert S.SESS.current(w) is None and run('step', '2').returncode and set(S.SESS.STEPS) == set(S.SESS.STAGES), 'без сесії кроків немає'
    r = run('start', 'translate'); assert '4. Переклад' in r.stdout and S.SESS.current(w)['step'] == 1, r.stdout + r.stderr
    assert run('step', '9').returncode and run('step', '4', '--note', 'чекаю 3 перекладачів').returncode == 0; c = S.SESS.current(w); assert (c['step'], c['note'], c['steps'][3]) == (4, 'чекаю 3 перекладачів', 'Переклад'), c
    open(os.path.join(w, 'coord_notes.md'), 'w').close(); r = run('end', 'translate', '--next', 'translate', '--done', 'половину'); assert r.returncode == 0 and S.SESS.current(w) is None, r.stderr
    r = run('start', 'translate'); assert S.SESS.current(w)['step'] == 4 and '← звідси' in r.stdout; put(os.path.join(w, 'session.json'), {'now': {'stage': 'release', 't': 1}}); assert S.SESS.current(w)['step'] == 0, 'давній session.json'

# long lists for the user: terms and doubtful lines go from the agent (ask.py) to their tabs; labels all games share; texts of a release
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as w:
    keep = WH.APPDATA, S.HOME, S.MEM.FILE; WH.APPDATA = S.HOME = w; S.MEM.FILE = os.path.join(w, 'ui_memory.json')
    try:
        import make_game as MG
        d, g = MG.make(w); MG.put(d, 'glossary.md', '# Г\n\n## Терміни\n| EN | UK | Примітка |\n|---|---|---|\n| **Perk** | перк | з рос. |\n')
        ask = lambda *a: subprocess.run([sys.executable, '-I', os.path.join(ROOT, 'skill', 'scripts', 'ask.py'), a[0], d, *a[1:]], capture_output=True, text=True, encoding='utf-8')
        MG.put(w, 't.json', [{'en': 'Perk', 'uk': 'перк', 'alt': ['уміння', 'перк'], 'why': 'звичне слово'}, {'en': 'Boss', 'uk': 'бос'}, {'en': 'Loot', 'uk': 'здобич'}]); f = os.path.join(w, 't.json')
        r = ask('terms', f); assert '+3' in r.stdout and '+0' in ask('terms', f).stdout, r.stdout + r.stderr  # what waits is not asked twice
        P = {x['en']: x for x in S.proposals(d)}; assert P['Perk']['ai'] and P['Perk']['alt'] == ['уміння'] and P['Perk']['state'] == 'open', P
        S.decide({'id': 'B_UA', 'pid': P['Perk']['pid'], 'accept': True, 'uk': 'уміння'}); S.decide({'id': 'B_UA', 'pid': P['Loot']['pid'], 'accept': False}); t = open(os.path.join(d, 'glossary.md'), encoding='utf-8').read()
        assert '| **Perk** | уміння | з рос. |' in t and t.count('Perk') == 1 and 'Loot' not in t, ('вибраний варіант — у рядку терміна', t)
        MG.put(d, 'glossary.md', t + '| Jarl | ярл (і для жінок: «ярл Астрід») |  |\n'); jarl = lambda: next(l for l in open(os.path.join(d, 'glossary.md'), encoding='utf-8') if 'Jarl' in l)
        assert S.gloss_term(d, 'Jarl', 'ярл', 'ярл') and '| ярл (і для жінок: «ярл Астрід») |' in jarl() and S.gloss_term(d, 'Jarl', 'вождь', 'ярл') and '| вождь (і для жінок: «вождь Астрід») |' in jarl(), ('примітки в клітинці лишаються', jarl())
        r = ask('answers'); assert 'Вирішено: 2, ще чекають: 1' in r.stdout and 'Perk → уміння' in r.stdout and 'Loot: користувач не вибрав' in r.stdout, r.stdout
        assert not any(x['state'] == 'open' for x in S.decide_all({'id': 'B_UA'})['proposals']) and '| Boss | бос |  |' in open(os.path.join(d, 'glossary.md'), encoding='utf-8').read()
        MG.put(w, 't.json', [{'en': 'Gear', 'uk': 'спорядження'}]); ask('terms', f); assert 'Прийнято: 1' in ask('accept').stdout and S.SH.owner('proposals/ai.jsonl', 'kk', lambda c: '') == 'kk'
        MG.put(w, 't.json', [{'id': 'b', 'type': 'зміст', 'why': 'тут напис на дверях', 'fix': 'Вихід'}, {'id': 'zz', 'why': 'x'}]); r = ask('lines', f); assert '+1' in r.stdout and 'zz' in r.stdout, r.stdout + r.stderr
        assert [(x['key'], x['fix'], x['note']) for x in S.ai_items(d)] == [('b', 'Вихід', 'зміст')]; S.save_row({'id': 'B_UA', 'k': 'b', 'uk': 'Вихід'}); assert not S.ai_items(d), 'рядок змінено — зауваження зникло'
        old = os.path.join(w, 'O_UA'); os.makedirs(os.path.join(old, 'work')); MG.put(old, 'work/translation_uk.json', [{'id': 'b', 'uk': 'Вийти'}])
        for x in (old, os.path.join(old, 'work')):
            r = subprocess.run([sys.executable, '-I', os.path.join(ROOT, 'skill', 'scripts', 'ask.py'), 'lines', x, f], capture_output=True, text=True, encoding='utf-8'); assert '+1' in r.stdout and os.path.exists(os.path.join(old, 'ai_check.json')) and not os.path.exists(os.path.join(old, 'work', 'ai_check.json')), ('старий проєкт', r.stdout + r.stderr)

        c = S.MEM.candidates({'g1': [{'en': 'Zqx mode:', 'uk': 'РЕЖИМ ЗКХ:'}, {'en': 'Settings', 'uk': 'Інше'}], 'g2': [{'en': 'ZQX MODE', 'uk': 'режим зкх'}], 'g3': [{'en': 'zqx mode', 'uk': 'Зкх'}]}); assert c == [('zqx mode', ['Режим зкх', 'Зкх'], 3)], c
        m = S.memory_add({'items': [{'en': 'zqx mode', 'uk': 'Режим зкх'}]}); assert S.MEM.auto(S.MEM.load(), 'ZQX MODE:') == 'РЕЖИМ ЗКХ:' and m['known'] > 50 and not S.MEM.candidates({'a': [{'en': 'zqx mode', 'uk': 'x'}], 'b': [{'en': 'zqx mode', 'uk': 'x'}]})

        fp = os.path.join(d, 'release', 'telegram_post.txt'); open(fp, 'wb').write('\ufeffа\r\nб'.encode('utf-8')); x = S.rel_text('B_UA', 'telegram_post.txt'); assert x['text'] == 'а\nб', x
        S.rel_text_set({'id': 'B_UA', 'file': 'telegram_post.txt', 'text': 'в\nг', 'mtime': x['mtime']}); assert open(fp, 'rb').read() == '\ufeffв\r\nг'.encode('utf-8') and not S.activity('B_UA')[0]['live'], 'кодування й кінці рядків ті самі; своя правка — не робота ШІ'
        for kw in ({'file': 'telegram_post.txt', 'mtime': 5}, {'file': '../project.json'}):
            try: S.rel_text_set({'id': 'B_UA', 'text': 'x', **kw}); assert False, kw
            except ValueError: pass
    finally: WH.APPDATA, S.HOME, S.MEM.FILE = keep

# the mod without an agent: only a script of the project is run, --install / --test when it knows them; then the archive of the next version from the last one
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as w:
    keep = WH.APPDATA, S.HOME, S.claude_busy, S.ClaudeOnce; WH.APPDATA = S.HOME = w
    try:
        import make_game as MG
        d, g = MG.make(w); p = S.load_project('B_UA'); mod = os.path.join(g, 'Mods', 'ua.txt'); read = lambda f: open(f, encoding='utf-8').read()
        def run(kind='build', **kw):
            S.build_start({'id': 'B_UA', 'kind': kind, **kw}); b = S.BUILDS['B_UA']
            for _ in range(300):
                if not b['on']: return b
                time.sleep(.05)
            raise AssertionError('збірка не закінчилася')
        for bad in ('../x.py', 'C:/Windows/x.py', 'tools/none.py', 'tools/build.py; calc', 'cmd.exe /c dir', '"tools'):
            try: S.PROJ.command(d, {'build': bad}); assert False, 'чужа команда: ' + bad
            except ValueError: pass
        assert S.PROJ.command(d, {'build': 'tools\\build.py --x "а б"'})[1:] == ['--x', 'а б', '--install'] and S.mod_info(p)['test'], 'аргументи й тестовий мод'
        assert S.save_row({'id': 'B_UA', 'k': 'b', 'uk': 'Вихід'})[0] == 200 and S.unbuilt_edits(d) == 1
        b = run('test'); assert not b.get('error') and read(mod) == '[ЇҐЄ] Play\n[ЇҐЄ] Exit' and S.unbuilt_edits(d) == 1 and S.mod_info(p)['marked'], ('тестовий мод не вважається зібраним перекладом', b)
        b = run(); assert not b.get('error') and read(mod) == 'Грати\nВихід' and S.unbuilt_edits(d) == 0 and not S.mod_info(p)['marked'], b
        assert not S.activity('B_UA')[0]['live'], 'збірка Studio — не робота ШІ'
        MG.put(d, 'fail', 'PermissionError: [WinError 32]'); assert 'Закрийте гру' in run()['error']
        MG.put(d, 'fail', 'Немає шрифту'); assert run()['error'] == 'Немає шрифту'; os.remove(os.path.join(d, 'fail'))
        open(os.path.join(d, 'slow'), 'w').close(); S.build_start({'id': 'B_UA'}); b = S.BUILDS['B_UA']; time.sleep(.8); S.build_stop({'id': 'B_UA'})
        for _ in range(100):
            if not b['on']: break
            time.sleep(.05)
        assert not b['on'] and b['stopped'] and not b.get('error') and b['proc'].poll() is not None, 'зупинка'; os.remove(os.path.join(d, 'slow'))
        for f, need in ((S.RECEIVED, 'received'), (S.SH.CODE_NEW, 'code')):
            put(os.path.join(d, f), ['tools/build.py']); assert S.mod_info(p)['need'] == need and not S.SH.shared(f)
            try: S.build_start({'id': 'B_UA'}); assert False, 'чужий скрипт запущено без перегляду'
            except ValueError: os.remove(os.path.join(d, f))

        class Notes:  # the one request to Claude for «Що нового»
            by, model, via, usd, tin, tokens, seconds, wh = 'claude', 'Claude', '', .01, 9, 9, 1, 0
            def ask(self, m): assert 'Вийти' in m[1]['content'] and 'Вихід' in m[1]['content'], m; return 'Ось: {"uk": ["- Виправлено напис «Вихід»."], "en": ["Fixed the Exit label."]}'
        S.ClaudeOnce = Notes; n = S.hotfix_notes({'id': 'B_UA'}); assert n == {'uk': 'Виправлено напис «Вихід».', 'en': 'Fixed the Exit label.'} and get(os.path.join(d, S.NOTES_FILE))['version'] == '1.1', n
        assert S.hotfix_check('B_UA')['n'] == 1 and S.details('B_UA')['hotfix']['notes']['uk'] == n['uk'] and not S.details('B_UA')['hotfix']['pack']
        for kw in ({'version': '1.5', **n}, {'version': '1.1', 'uk': 'x', 'en': ' '}):
            try: S.build_start({'id': 'B_UA', 'kind': 'hotfix', **kw}); assert False, kw
            except ValueError: pass
        b = run('hotfix', version='1.1', **n); assert not b.get('error'), b
        import zipfile
        with zipfile.ZipFile(os.path.join(d, 'release', 'Game_Ukrainian_v1.1.zip')) as z:
            assert sorted(z.namelist()) == ['LICENSE.txt', 'Mods/ua.txt', 'README_UA_EN.txt'] and z.read('Mods/ua.txt').decode() == 'Грати\nВихід' and z.read('LICENSE.txt') == b'OFL'
            t = z.read('README_UA_EN.txt').decode('utf-8-sig'); assert 'Version: 1.1 ' in t and t.count('\r\n') == t.count('\n') and t.index('Версія 1.1') < t.index('Виправлено напис') < t.index('Версія 1.0') < t.index('ВСТАНОВЛЕННЯ') < t.index("WHAT'S NEW") < t.index('Fixed the Exit label.') < t.index('INSTALL'), t
        rel = lambda f: read(os.path.join(d, 'release', f)); assert rel('nexus_changelog.txt').startswith('=== Version 1.1 ===\nУКРАЇНСЬКОЮ\n- Виправлено') and '=== Mod version ===\n1.1\n' in rel('nexus_description.txt') and 'Game_Ukrainian_v1.1.zip, 1.1' in rel('nexus_description.txt') and 'гри 1.0' in rel('nexus_description.txt'), rel('nexus_description.txt')
        x = S.details('B_UA'); assert x['hotfix']['count'] == 0 and x['hotfix']['next'] == '1.2' and x['release']['packages'][0]['version'] == '1.1' and not os.path.exists(os.path.join(d, S.NOTES_FILE)), 'знімок і новий реліз'
        assert 'той самий мод' in S.PK.plan(d, '1.2')['problems'][0], 'без перезбірки архіву не зробити'
        assert '- Виправлено напис «Вихід».' in S.version_history(p)[0]['notes'], '«Що нового» — в історії версій'
        V = lambda n: os.path.join(d, 'release', f'Game_Ukrainian_v{n}.zip'); snap = lambda n: os.path.join(d, 'release_history', f'v{n}.json')
        S.save_row({'id': 'B_UA', 'k': 'a', 'uk': 'Гра'}); MG.put(d, 'tools/idle.py', 'print("готово")'); pj = get(os.path.join(d, 'project.json')); put(os.path.join(d, 'project.json'), {**pj, 'build': 'tools/idle.py'}); os.utime(mod, (time.time() - 60,) * 2)
        assert 'не змінилися' in run('hotfix', version='1.2', **n).get('error', '') and not os.path.exists(V('1.2')), 'старий мод не стає новою версією'
        put(os.path.join(d, 'project.json'), pj); cl = os.path.join(d, 'release', 'nexus_changelog.txt'); txt = open(cl, 'rb').read(); open(cl, 'wb').write('Опис'.encode('cp1251'))
        run()
        try: S.PK.pack(d, '1.2', **n); assert False, 'не UTF-8'
        except ValueError as e: assert 'UTF-8' in str(e), e
        assert not os.path.exists(V('1.2')) and not os.path.exists(snap('1.2')), 'помилка не лишає пів релізу'; open(cl, 'wb').write(txt)
        cb = S.current_build; S.current_build = lambda p: S.save_row({'id': 'B_UA', 'k': 'b', 'uk': 'Геть'}) and ''  # an edit after the script has read the translation
        try: b = run('hotfix', version='1.2', **n)
        finally: S.current_build = cb
        assert not b.get('error') and get(snap('1.2'))['strings'] == {'a': 'Гра', 'b': 'Вихід'} and S.details('B_UA')['hotfix']['count'] == 1, ('правка під час збірки — уже для наступної версії', b)
        t = S.PK.readme(MG.README.replace('Game version: Steam, build', 'Game: Steam, збірка / build'), '1.1', {'uk': ['x'], 'en': ['x']}, '205'); assert 'збірка / build 205' in t, t
        la = os.environ['LOCALAPPDATA']; os.environ['LOCALAPPDATA'] = w; os.makedirs(os.path.join(w, 'YiGeYe')); os.makedirs(os.path.join(w, 'game_b', 'x')); MG.put(w, 'YiGeYe/providers.json', '{}'); MG.put(w, 'game_b/x/own.txt', 'x')
        try:
            with zipfile.ZipFile(V('1.2'), 'a') as z: z.writestr('YiGeYe/providers.json', '{}'); z.writestr('game_b/x/own.txt', 'x'); z.writestr('../YiGeYe/providers.json', '{}')
            x = S.PK.plan(d, '1.3', rebuild=True); arc = [a for a, _ in x['files']]; assert 'game_b/x/own.txt' in arc and not any('YiGeYe' in a for a in arc) and any('неприпустимий шлях' in b for b in x['problems']) and any('YiGeYe/providers.json' in b and 'немає файлів' in b for b in x['problems']), ('чужі файли до архіву не йдуть', x)
        finally: os.environ['LOCALAPPDATA'] = la
        open(V('1.2'), 'r+b').truncate(40); shutil.rmtree(os.path.join(d, 'build')); os.remove(os.path.join(d, S.SH.BUILT)); S._cache.clear()
        assert 'не відкривається' in S.PK.plan(d, '1.3')['problems'][0] and S.details('B_UA')['project']['id'] == 'B_UA', 'пошкоджений архів не закриває проєкт'
    finally: WH.APPDATA, S.HOME, S.claude_busy, S.ClaudeOnce = keep

# the subscription's limits come from Studio (limits.json), nobody types them
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as w:
    import cost_estimate as CE
    keep = WH.APPDATA, CE.QUOTA_FILE, CE.spend_between, sys.argv; WH.APPDATA, CE.QUOTA_FILE, CE.spend_between = w, os.path.join(w, 'q.json'), lambda a, b: 50.0
    try:
        now = time.time(); put(CE.QUOTA_FILE, {'measurements': []}); put(os.path.join(w, 'limits.json'), {'t': now, 'plan': 'Claude Max', 'hours': {'used': .5, 'resets': now + 3600}, 'week': {'used': .02, 'resets': now + 86400}})
        for _ in range(2): sys.argv = ['x', 'calibrate']; CE.calibrate()
        assert [(m['kind'], m['plan'], m['pct'], m['budget_usd']) for m in get(CE.QUOTA_FILE)['measurements']] == [('session', 'max', 50.0, 100.0)], 'один вимір; 2% — замало'
        put(os.path.join(w, 'limits.json'), {'t': now, 'plan': 'max', 'hours': {'used': .5, 'resets': now - 5}}); assert CE.live() == {}, 'вікно вже почалося заново'
    finally: WH.APPDATA, CE.QUOTA_FILE, CE.spend_between, sys.argv = keep

# the shared folder: nothing of yours is lost to a colleague with the same name, a tidied folder, an unreadable one or a closed Studio
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as w:
    SH = S.SH; keep = S.HOME, S.PL.APPDATA; S.PL.APPDATA = os.path.join(w, 'app'); cloud = os.path.join(w, 'cloud'); sc = os.path.join(cloud, 'Z_UA'); A, B = os.path.join(w, 'A', 'Z_UA'), os.path.join(w, 'B', 'Z_UA')
    try:
        for x in (cloud, B, os.path.join(A, 'out')): os.makedirs(x)
        put(os.path.join(A, 'project.json'), {'format': 1, 'title': 'Z', 'uid': 'AAAA-AAAA'}); put(os.path.join(A, 'units.json'), [{'key': k, 'en': k.upper()} for k in 'ab']); put(os.path.join(A, 'translation_uk.json'), {'a': 'а', 'b': 'б'})
        put(os.path.join(A, 'out', 'b01.json'), [{'id': 'a', 'uk': 'а'}, {'id': 'b', 'uk': 'б'}]); SH.create(A, cloud); SH.sync(A); put(os.path.join(B, S.PL.LOCAL), {'share': sc}); SH.sync(B)
        mine = 'edits/' + S.PL.me()['id'] + '.jsonl'; ids = lambda d: sorted(x['id'] for x in S.PL.journal(d))  # both computers have the same user name
        S.PL.add_edits(A, [{'id': 'a', 'new': '1'}]); S.PL.add_edits(B, [{'id': 'b', 'new': '2'}]); SH.sync(A); r = SH.sync(B); SH.sync(A)
        assert ids(A) == ids(B) == ids(sc) == ['a', 'b'] and r['needs_merge'], ('однакове ім\'я: правки обох лишаються', ids(A), ids(B), ids(sc))
        assert not any(SH.sync(x)[k] for x in (A, B) for k in ('pulled', 'pushed', 'removed', 'errors')), 'і далі тиша'
        cp = SH.copy  # an edit saved while its file is on the way
        def late(src, dst):
            cp(src, dst)
            if src.endswith('.jsonl') and src.startswith(A): SH.copy = cp; S.PL.add_edits(A, [{'id': 'late', 'new': '3'}])
        S.PL.add_edits(A, [{'id': 'c', 'new': '3'}]); SH.copy = late
        try: SH.sync(A)
        finally: SH.copy = cp
        SH.sync(A); assert 'late' in ids(sc), 'правка під час синхронізації дійде наступного разу'
        os.remove(os.path.join(sc, *mine.split('/'))); os.remove(os.path.join(sc, 'units.json')); os.remove(os.path.join(sc, 'out', 'b01.json')); SH.sync(A)
        assert ids(A) == ids(sc) and 'late' in ids(sc) and os.path.exists(os.path.join(sc, 'units.json')), 'своє повертається у спільну теку'
        assert not os.path.exists(os.path.join(A, 'out', 'b01.json')) and os.path.exists(os.path.join(A, 'studio_backup', 'removed', 'out', 'b01.json')), 'забрана частина — у копії'
        put(os.path.join(A, 'out', 'b01.json'), [{'id': 'a', 'uk': 'а'}, {'id': 'b', 'uk': 'б'}]); SH.sync(A); sd = os.scandir
        def shut(p='.'):
            if str(p).startswith(sc) and str(p).endswith('out'): raise PermissionError(13, 'хмара не відповідає', str(p))
            return sd(p)
        os.scandir = shut
        try: SH.sync(A); assert False, 'теку не прочитано, а синхронізація пішла далі'
        except PermissionError: pass
        finally: os.scandir = sd
        assert os.path.exists(os.path.join(A, 'out', 'b01.json')), 'непрочитана тека — не видалені файли'
        # Studio closed between the sync and the merge; scripts of another person in any spelling
        S.HOME = os.path.join(w, 'A'); S.SHARE.clear(); S.share_run('Z_UA'); assert not os.path.exists(os.path.join(A, SH.MERGE_WAIT)), 'перебудовано'
        put(os.path.join(sc, 'edits', 'olena.jsonl'), {'id': 'a', 'ts': 9e9, 'new': 'Олени', 'by': 'Олена'}); SH.sync(A); S.SHARE.clear(); s = S.share_run('Z_UA')
        assert get(os.path.join(A, 'translation_uk.json'))['a'] == 'Олени' and not s['merge'] and not s['merge_error'], ('відкладену перебудову не забуто', s)
        put(os.path.join(sc, 'edits', 'olena.jsonl'), {'id': 'a', 'ts': 9e9, 'new': 'Нове', 'by': 'Олена'}); open(os.path.join(sc, 'Rules.py'), 'w').write('RULES = []'); s = S.share_run('Z_UA')
        assert s['merge'] and 'rules.py' in s['merge_error'] and get(os.path.join(A, SH.CODE_NEW)) == ['Rules.py'], ('Rules.py теж чекає', s)
        S.code_trust({'id': 'Z_UA'}); put(os.path.join(A, S.RECEIVED), {})
        try: S.local_merge({'id': 'Z_UA'}); assert False, 'отриманий rules.py запущено без перегляду'
        except ValueError as e: assert 'rules.py' in str(e), e
        S._picked.add(os.path.normcase(os.path.abspath(sc))); S.HOME = os.path.join(w, 'B2'); os.makedirs(S.HOME)
        try: S.share_join({'path': sc}); assert False, 'приєднався з чужим ім\'ям'
        except ValueError as e: assert 'Впишіть своє ім' in str(e), e
        S.me_set({'name': S.PL.me()['name']}); assert S.share_join({'path': sc})['same'], 'свій другий комп\'ютер — можна'
    finally: S.HOME, S.PL.APPDATA = keep

# one bad file or two clicks at once
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as w:
    import http.client, zipfile
    import make_game as MG
    keep = S.HOME, WH.APPDATA, S.claude_busy; S.HOME = WH.APPDATA = w; S.claude_busy = lambda p: False; d, g = MG.make(w); pj = os.path.join(d, 'project.json'); txt = open(pj, encoding='utf-8').read()
    try:
        bad = txt.rstrip().rstrip('}') + ',}'; open(pj, 'w', encoding='utf-8').write(bad); S.load_project('B_UA')
        try: S.game_set({'id': 'B_UA', 'title': 'Нова'}); assert False, 'назву записано поверх пошкодженого файлу'
        except ValueError as e: assert 'не читається' in str(e), e
        assert open(pj, encoding='utf-8').read() == bad, 'пошкоджений project.json лишається як є'
        open(pj, 'w', encoding='utf-8').write(txt); z = os.path.join(d, 'release', 'Bad_Ukrainian_v0.1.zip')
        with zipfile.ZipFile(z, 'w', zipfile.ZIP_DEFLATED) as o: o.writestr('a.txt', 'текст ' * 3000)
        b = bytearray(open(z, 'rb').read()); i = b.index(b'a.txt') + 5; b[i:i + 12] = b'\xff' * 12; open(z, 'wb').write(b); S._cache.clear()
        assert S.summary('B_UA') and [x['ok'] for x in S.release_info(S.load_project('B_UA'))['packages'] if x['name'].startswith('Bad')] == [False], 'пошкоджений архів не ховає ігор'
        os.remove(z)
        S.PL.add_edits(d, [{'id': k, 'old': '', 'new': 'x', 'kind': 'suggest'} for k in 'ab']); S.PL.add_edits(d, [{'id': 'a', 'kind': 'reject', 'ref': S.PL.suggestions(d)['a'][0]['ref']}])
        assert list(S.PL.suggestions(d)) == ['b'], 'відповідь закриває лише свою пропозицію'
        ran, br = [], S.build_run; S.build_run = lambda p, b, cmd: ran.append(1)
        try:
            S.BUILDS.clear(); mi = S.mod_info; S.mod_info = lambda p: (time.sleep(.05), mi(p))[1]; ts = [threading.Thread(target=S.build_start, args=({'id': 'B_UA'},)) for _ in range(4)]
            for t in ts: t.start()
            for t in ts: t.join()
        finally: S.build_run, S.mod_info = br, mi; S.BUILDS.clear()
        assert len(ran) == 1, ('чотири натискання — одна збірка', len(ran))
        put(os.path.join(d, 'status.json'), {'stage': 'recon', 'done': '<img src=x>', 'total': '9'}); a = S.activity('B_UA')[0]; assert a['stage'] == 'recon' and a['done'] is None and a['total'] is None, ('у status.json — лише числа', a)
        la = os.environ['LOCALAPPDATA']; os.environ['LOCALAPPDATA'] = w; os.makedirs(os.path.join(w, 'YiGeYe'))
        try:
            for m, ok in (('YiGeYe', False), ('', False), ('Mods', True)): assert S.PK.ours({'mod_dir': os.path.join(w, m)}, os.path.join(w, m or 'YiGeYe', 'x.json')) == ok, ('mod_dir з чужого project.json', m)
        finally: os.environ['LOCALAPPDATA'] = la
        srv = S.ThreadingHTTPServer(('127.0.0.1', 0), S.H); threading.Thread(target=srv.serve_forever, daemon=True).start()
        for host, code in (('evil.example', 403), ('127.0.0.1', 200)):
            c = http.client.HTTPConnection('127.0.0.1', srv.server_port, timeout=10); c.request('GET', '/', headers={'Host': f'{host}:{srv.server_port}'}); r = c.getresponse(); t = r.read().decode('utf-8'); c.close()
            assert r.status == code and (S.TOKEN in t) == (code == 200), ('сторінка з токеном — лише на свою адресу', host, r.status)
        srv.shutdown(); srv.server_close()
    finally: S.HOME, WH.APPDATA, S.claude_busy = keep
rows = [{'en': e, 'uk': u} for e, u in (('The Iron Sword', 'Залізний меч'), ('Swordfish', 'Меч-риба'), (None, ''), ('Two swords\nof iron', 'Дві шаблі'), ('sword sword', ''))]
assert S.term_use(rows, *S.one_text(rows), ['Sword', 'меч'], False) == {'n': 3, 'miss': 1}, 'рядки з терміном'

# pipeline.py: an older project's list, number ids, a second division
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
    J = lambda *x: os.path.join(d, *x); put(J('units.json'), [{'key': k, 'en': f'He is number {k}'} for k in '1234']); put(J('translation_uk.json'), [{'id': '4', 'uk': 'чотири'}]); os.makedirs(J('out')); put(J('out', 'b01.json'), [{'id': 1, 'uk': 'один'}])
    pipe('batches', d, '1', '--missing', '--no-memory', '--by', 'claude'); assert [x['id'] for x in get(J('batches', 'b02.json'))] == ['2', '3'], 'перекладене в списку не перекладати знову'
    pipe('merge', d); assert get(J('translation_uk.json')) == {'1': 'один', '4': 'чотири'}, get(J('translation_uk.json'))
    pipe('split', d, 'review', '4'); os.makedirs(J('review_out'), exist_ok=True); put(J('review_out', 'review1.json'), [{'id': '1', 'uk': 'Один'}]); pipe('split', d, 'review', '2')
    assert sorted(os.listdir(J('review'))) == ['review2.json', 'review3.json'], ('новий поділ: старих частин немає, готовий номер не зайнято', os.listdir(J('review')))
    pipe('merge', d); assert get(J('translation_uk.json'))['1'] == 'Один', 'правки старого поділу лишаються'
    pipe('split', d, 'gender', '2', '--min-words', '50'); assert os.listdir(J('gender')) == [] if os.path.isdir(J('gender')) else True, 'порожніх частин немає'

assert R.next_version('1.9') == '1.10' and R.next_major('1.3') == '2.0', 'номери версій'
assert [v for v, _ in S.changelog_sections('## 0.2.0 — x\n- b\n\n## 0.1.0 — y\n')] == ['0.2.0', '0.1.0'], 'CHANGELOG.md'
# the download of a model ends while the models are being listed: the page must ask once more, not show «no model» for good
om = S.OLL.models; S.LOCAL_JOB.update(on=True, text='x', share=.9, error=''); S.OLL.models = lambda u=None: S.LOCAL_JOB.update(on=False) or []
assert S.local_models()['job']['on'], 'стан завантаження читається до списку моделей'; S.OLL.models = om; S.LOCAL_JOB.clear()
# a session belongs to a game only when its first prompt is about that game
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as w:
    keep, was = S.HOME, os.environ['USERPROFILE']; S.HOME = os.environ['USERPROFILE'] = w; pr = os.path.join(w, '.claude', 'projects', 'x'); os.makedirs(pr)
    try:
        for n, g in (('Aa_UA', 'Iron Fog'), ('Bb_UA', 'Iron Fog 2'), ('Cc_UA', 'Red Harbor')):
            os.makedirs(os.path.join(w, 'games', n)); put(os.path.join(w, 'games', n, 'project.json'), {'name': n[:2], 'uid': n, 'game_path': 'Q:/g/' + g})
        for n, text in (('one', 'українізуй Red Harbor'), ('list', 'на сайті немає Iron Fog, Red Harbor'), ('id', 'Cc_UA: терміни, як в Iron Fog'), ('two', 'переклади Iron Fog 2')):
            put(os.path.join(pr, n + '.jsonl'), {'type': 'user', 'message': {'content': text}})
        got = {n: sorted(os.path.basename(f)[:-6] for f in S.project_sessions(S.load_project(n))) for n in ('Aa_UA', 'Bb_UA', 'Cc_UA')}
        assert got == {'Aa_UA': [], 'Bb_UA': ['two'], 'Cc_UA': ['id', 'one']}, got
    finally: S.HOME = keep; os.environ['USERPROFILE'] = was
print('OK')
