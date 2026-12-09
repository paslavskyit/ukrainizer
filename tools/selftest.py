"""Самоперевірка запису правок: ЇҐЄ Studio (save_row) і конвеєр скіла (merge / apply / split). Лише стандартна бібліотека.

Запуск:  python -I tools\\selftest.py      Код виходу 0 і «OK» — усе гаразд; інакше AssertionError з назвою випадку.
"""
import json, os, subprocess, sys, tempfile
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
    pipe('split', d, 'review', '1')  # рядок 'c' без перекладу не валить split

    put(tr, [{'id': 'a', 'en': 'Open {0}', 'uk': 'Відкрити {0}'}, {'id': 'b', 'en': 'Close', 'uk': 'Причинити'}])
    code, _ = S.save_row({'id': 'T_UA', 'k': 'b', 'uk': 'Зачинити'})
    assert code == 200 and get(tr)[1]['uk'] == 'Зачинити' and get(ov)[0]['uk'] == 'Зачинити', 'правка Studio (list)'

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

assert R.next_version('1.9') == '1.10' and R.next_major('1.3') == '2.0', 'номери версій'
assert [v for v, _ in S.changelog_sections('## 0.2.0 — x\n- b\n\n## 0.1.0 — y\n')] == ['0.2.0', '0.1.0'], 'CHANGELOG.md'
print('OK')
