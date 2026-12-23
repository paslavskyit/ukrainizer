"""Where things are on this computer: the program (ROOT), the games (home), the user's own files.

Two kinds of copies:
  a git clone      — games lie in the clone itself, own additions next to the shipped files (as always);
  an installed one — ROOT/installed.json is there (installer/build.ps1). An update replaces the whole program folder, so games lie
                     in a folder the user chose (%LOCALAPPDATA%/YiGeYe/studio.json -> "home") and own additions in %LOCALAPPDATA%/YiGeYe.
"""
import json, os

# realpath: the skill is reached through the link ~/.claude/skills/ukrainizer
ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.realpath(__file__)), '..', '..'))
APPDATA = os.path.join(os.environ.get('LOCALAPPDATA') or os.path.expanduser('~'), 'YiGeYe')
INSTALLED = os.path.isfile(os.path.join(ROOT, 'installed.json'))
PYTHON = os.path.join(ROOT, 'venv_uk', 'Scripts', 'python.exe')  # the installer puts its own Python at the same place


def read(path):
    try:
        with open(path, encoding='utf-8-sig') as f: d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError): return {}


def settings(): return read(os.path.join(APPDATA, 'studio.json'))


def home():
    """The folder with games/ and exports/."""
    return ROOT if not INSTALLED else os.path.normpath(settings().get('home') or os.path.join(os.path.expanduser('~'), 'YiGeYe'))


def own(name, shipped):
    """Path of a file the user adds to: apart from the program in an installed copy, the shipped file itself in a clone."""
    return os.path.join(APPDATA, name) if INSTALLED else shipped


def inside(path, folder):
    a, b = (os.path.normcase(os.path.realpath(x)).rstrip('\\/') for x in (path, folder))
    return a == b or a.startswith(b + os.sep)


def note():
    """For Claude: the skill's instructions name D:\\UKRAINIZER; what to read instead on this computer ('' = exactly that)."""
    if not INSTALLED and os.path.normcase(ROOT) == os.path.normcase(r'D:\UKRAINIZER'): return ''
    t = f'Інструменти на цьому комп\'ютері лежать у {ROOT}: усюди, де в скілі стоїть D:\\UKRAINIZER, бери цей шлях.'
    if INSTALLED:
        t += (f' Проєкти ігор — у {os.path.join(home(), "games")}, а не в теці програми. Python — "{PYTHON}": окремого python на комп\'ютері може не бути, тож '
              'бери цей і там, де в інструкціях просто python. Це встановлена програма, а не git-репо: її файлів (скіл, studio, tools, dicts) не змінюй — '
              'оновлення їх замінить; нічого не коміть, setup.bat тут немає. Бракує пакета — цей Python з -m pip install (після оновлення програми поставити знову).')
    return t
