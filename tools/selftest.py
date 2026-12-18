"""Самоперевірка запису правок: ЇҐЄ Studio (save_row) і конвеєр скіла (merge / apply / split). Лише стандартна бібліотека.

Запуск:  python -I tools\\selftest.py      Код виходу 0 і «OK» — усе гаразд; інакше AssertionError з назвою випадку.
"""
import shutil, json, os, subprocess, sys, tempfile
sys.dont_write_bytecode = True
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'studio'))
import studio as S  # noqa: E402
import release_snapshot as R  # noqa: E402  (studio put skill/scripts on sys.path)

PIPE = os.path.join(ROOT, 'skill', 'scripts', 'pipeline.py')


def put(p, data): json.dump(data, open(p, 'w', encoding='utf-8'), ensure_ascii=False)
def get(p): return json.load(open(p, encoding='utf-8'))
def pipe(*args):
    r = subprocess.run([sys.executable, '-I', PIPE, *args], capture_output=True, encoding='utf-8', errors='replace')
    assert r.returncode == 0, f'pipeline.py {args[0]} впав:\n{r.stderr}'


with tempfile.TemporaryDirectory() as tmp:
    S.ROOT = tmp  # Studio looks for projects (<Name>_UA) here
    d = os.path.join(tmp, 'T_UA'); os.makedirs(os.path.join(d, 'out'))
    tr, ov = os.path.join(d, 'translation_uk.json'), os.path.join(d, 'overrides.json')
    put(os.path.join(d, 'project.json'), {'game_path': tmp})
    put(os.path.join(d, 'units.json'), [{'key': 'a', 'en': 'Open {0}'}, {'key': 'b', 'en': 'Close'}, {'key': 'c', 'en': 'Wait'}])
    put(os.path.join(d, 'out', 'b01.json'), [{'id': 'a', 'uk': 'Відкрити {0}'}, {'id': 'b', 'uk': 'Закрити'}])  # 'c' пропущено
    pipe('merge', d)

    code, _ = S.save_row({'id': 'T_UA', 'k': 'b', 'uk': 'Зачинити'})
    assert code == 200 and get(tr)['b'] == 'Зачинити' and get(ov) == {'b': 'Зачинити'}, 'правка Studio (dict)'

    broken = '{"b": "Зачинити",}'
    open(ov, 'w', encoding='utf-8').write(broken)
    code, _ = S.save_row({'id': 'T_UA', 'k': 'a', 'uk': 'Відчинити {0}'})
    assert code == 500 and open(ov, encoding='utf-8').read() == broken, 'пошкоджений overrides.json не перезаписується'

    put(ov, {'b': 'Зачинити'})
    pipe('merge', d)
    assert get(tr)['b'] == 'Зачинити', 'merge зберігає ручні правки'
    open(os.path.join(d, 'rules.py'), 'w', encoding='utf-8').write("import re\nRULES = [(re.compile('Зачинити'), 'Закрити')]\n")
    pipe('apply', d)
    assert get(tr)['b'] == 'Зачинити', 'ручна правка сильніша за rules.py'
    put(ov, [{'id': 'b', 'uk': 'Причинити', 'why': ''}])
    pipe('apply', d)
    assert get(tr)['b'] == 'Причинити', 'apply читає overrides.json у вигляді списку'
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
    assert code == 200 and get(tr)[1]['uk'] == 'Зачинити' and get(ov)[0]['uk'] == 'Зачинити', 'правка Studio (list)'

    # the format of new games: a good project passes, every kind of mistake is named, an older project is left alone
    import project as PJ
    gid = S.create({'game_path': tmp, 'name': 'Fresh', 'title': 'Нова'}); gd = os.path.join(tmp, S.GAMES, gid)
    assert get(os.path.join(gd, 'project.json'))['format'] == 1 and S.PROJ.check(gd) == [], 'новий проєкт — формат 1'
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
    p_ = get(os.path.join(gd, 'project.json')); p_.update(game_path='C:/G', mod_dir='Mods/ua'); put(os.path.join(gd, 'project.json'), p_)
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
with tempfile.TemporaryDirectory() as tmp:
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
with tempfile.TemporaryDirectory() as tmp:
    f = os.path.join(tmp, 'Game.locmeta'); b = M.MAGIC + b'\x02' + L.fsb('pl') + L.fsb('pl/Game.locres') + struct.pack('<i', 2) + L.fsb('en') + L.fsb('pl') + b'\0\0\0\0'
    open(f, 'wb').write(b); m = M.read(f)
    assert M.dump(m) == b and m['cultures'] == ['en', 'pl'], 'locmeta: байт-у-байт'
    assert M.add(m)['cultures'] == ['uk', 'en', 'pl'] and M.add(m)['native'] == 'pl', 'locmeta: нова мова'
    n = M.add(dict(m, cultures=['en']), native=True); assert (n['native'], n['native_locres'], n['cultures']) == ('uk', 'uk/Game.locres', ['uk', 'en', 'pl']), 'locmeta: нова мова оригіналу'

assert R.next_version('1.9') == '1.10' and R.next_major('1.3') == '2.0', 'номери версій'
assert [v for v, _ in S.changelog_sections('## 0.2.0 — x\n- b\n\n## 0.1.0 — y\n')] == ['0.2.0', '0.1.0'], 'CHANGELOG.md'
print('OK')
