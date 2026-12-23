"""Runs with the Python that goes into the installer: do all packages load there, is nothing private inside. python -I verify.py <app folder>"""
import glob, os, re, sys

sys.dont_write_bytecode = True; sys.stdout.reconfigure(encoding='utf-8'); app = os.path.abspath(sys.argv[1])
assert os.path.normcase(sys.prefix).startswith(os.path.normcase(app)), sys.prefix
assert all(os.path.normcase(p).startswith(os.path.normcase(app)) for p in sys.path if p), f'чужі теки в sys.path: {sys.path}'
import anthropic, Crypto.Cipher.AES, fontTools.ttLib, numpy, PIL.Image, pip, pymorphy3, UnityPy, UnityPy.export  # noqa: E401,F401,E402
from spylls.hunspell import Dictionary  # noqa: E402
import importlib.util  # noqa: E402
assert importlib.util.find_spec('pymorphy3_dicts_ru') is None, 'російський словник'
assert pymorphy3.MorphAnalyzer(lang='uk').word_is_known('українізатор'), 'ВЕСУМ'
assert Dictionary.from_files(os.path.join(app, 'dicts', 'uk_UA', 'uk_UA')).lookup('переклад'), 'Hunspell'
assert not glob.glob(os.path.join(app, '**', '*fmod*.dll'), recursive=True), 'FMOD не можна поширювати'
sys.path[:0] = [os.path.join(app, 'studio')]
import studio as S  # noqa: E402
assert S.WHERE.INSTALLED and S.ROOT == app and S.HOME != app, (S.ROOT, S.HOME)
assert os.path.isfile(S.SHELL) and os.path.isfile(S.VENV_PY) and os.path.isfile(S.HOOK), 'вікно, Python, хук'
for f in glob.glob(os.path.join(app, '**', '*'), recursive=True):  # own folders only
    r = os.path.relpath(f, app)
    assert not re.search(r'(^|\\)(games|exports|drafts|extra\.csv|studio\.log|\.git)(\\|$)', r) or r.startswith('venv_uk'), f'зайве в збірці: {r}'
print('OK')
