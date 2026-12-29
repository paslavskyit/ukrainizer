"""Перевірка середовища ЇҐЄ Studio і скіла ukrainizer: пакети з requirements.txt, словники, скіл, Claude Code і Codex.

Запуск:  venv_uk\\Scripts\\python -I tools\\check_env.py
Код виходу 0 — усе гаразд, 1 — чогось бракує (що саме — видно в таблиці).
"""
import importlib, importlib.util, os, shutil, sys

sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HUNSPELL = os.path.join(ROOT, 'dicts', 'uk_UA', 'uk_UA')
SKILL_LINK = os.path.join(os.path.expanduser('~'), '.claude', 'skills', 'ukrainizer')
results = []


def check(name, fn, required=True):
    try:
        note = fn() or ''
        results.append(('OK', name, note))
    except Exception as e:  # noqa: BLE001 — показати будь-яку причину
        results.append(('XX' if required else '!!', name, str(e) if type(e) is RuntimeError else f'{type(e).__name__}: {e}'))


def vesum():
    import pymorphy3
    m = pymorphy3.MorphAnalyzer(lang='uk')
    for w in ('переклад', 'українізатор', 'гравцеві'):
        if not m.word_is_known(w):
            raise RuntimeError(f'ВЕСУМ не знає «{w}»')
    return 'pymorphy3 + ВЕСУМ (lang=uk)'


def no_ru_dict():
    if importlib.util.find_spec('pymorphy3_dicts_ru') is not None:
        raise RuntimeError('стоїть pymorphy3-dicts-ru — запустіть setup.bat, він його прибере')
    return 'свідомо не встановлено'


def hunspell():
    from spylls.hunspell import Dictionary
    if not os.path.exists(HUNSPELL + '.dic'):
        raise FileNotFoundError(HUNSPELL + '.dic')
    d = Dictionary.from_files(HUNSPELL)
    if not d.lookup('переклад'):
        raise RuntimeError('Hunspell не знає «переклад»')
    return HUNSPELL


def module(mod, label):
    return lambda: f"{label} {getattr(importlib.import_module(mod), '__version__', '')}".strip()


def skill_link():
    if not os.path.isfile(os.path.join(SKILL_LINK, 'SKILL.md')):
        raise FileNotFoundError(f'{SKILL_LINK}\\SKILL.md — запустіть setup.bat')
    real, repo = os.path.realpath(SKILL_LINK), os.path.realpath(os.path.join(ROOT, 'skill'))
    if os.path.normcase(real) != os.path.normcase(repo):
        return f'скіл є, але це окрема копія ({real}), не тека репо — setup.bat зробить посилання'
    return f'{SKILL_LINK} -> {repo}'


def claude_cli():
    p = shutil.which('claude')
    if p:
        return p
    p = os.path.join(os.path.expanduser('~'), '.local', 'bin', 'claude.exe')
    if os.path.isfile(p):  # the native installer does not always add its folder to PATH; Studio finds it anyway
        return f'{p} (тека не в PATH: у звичайному терміналі команда claude не працюватиме)'
    raise FileNotFoundError('claude не знайдено (встановлення: irm https://claude.ai/install.ps1 | iex)')


def shell_window():
    p = os.path.join(ROOT, 'studio', 'shell', 'bin', 'StudioShell.exe')
    if not os.path.isfile(p):
        raise FileNotFoundError('не зібрано, Studio відкриється в Edge без прозорості — запустіть setup.bat')
    return p


def local_model():
    sys.path.insert(0, os.path.join(ROOT, 'skill', 'scripts')); import ollama_setup as o
    ms, gpu = o.models(), o.graphics(); card = f'{gpu[0]}, {gpu[1]} ГБ' if gpu else 'відеокарти NVIDIA не знайдено'
    if ms: return f'{", ".join(ms)} ({card})'
    what = 'Ollama є, моделі немає' if ms is not None else 'Ollama не запущено' if o.program() else 'Ollama не встановлено'
    raise RuntimeError(f'{what} — не обов\'язково, потрібна лише для перекладу без токенів Claude ({card}); поставити: Studio, «Огляд» → плитка «Переклад»')


def python_version():
    if sys.version_info < (3, 11):
        raise RuntimeError('потрібен Python 3.11 або новіший')
    return sys.executable


check(f'Python {sys.version.split()[0]}', python_version)
check('Словник ВЕСУМ', vesum)
check('Без російського словника pymorphy3', no_ru_dict, required=False)
check('Словник Hunspell uk_UA', hunspell)
check('fontTools (шрифти)', module('fontTools', 'fonttools'))
check('Pillow (обкладинки, прев\'ю)', module('PIL', 'pillow'))
check('numpy (обкладинки)', module('numpy', 'numpy'))
check('pycryptodome (AES pak)', module('Crypto', 'pycryptodome'))
check('UnityPy (ігри на Unity)', module('UnityPy', 'UnityPy'))
sys.path.insert(0, os.path.join(ROOT, 'studio'))
from agents import codex

def codex_cli():
    return codex.command()[0]

check('Codex CLI', codex_cli, required=False)
check('Скіл ukrainizer у Claude Code', skill_link, required=not codex.find())
check('Claude Code', claude_cli, required=False)
check('Вікно Studio з прозорістю', shell_window, required=False)
check('Локальна модель', local_model, required=False)

for status, name, note in results:
    print(f'  {status}  {name:<34} {note}')
bad = [r for r in results if r[0] == 'XX']
print('\nУсе готово.' if not bad else f'\nБракує: {len(bad)} — див. рядки з XX.')
sys.exit(1 if bad else 0)
