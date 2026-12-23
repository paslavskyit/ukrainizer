"""Called by the installer (installer/studio.iss), not by hand.

  python -I after_install.py install [--home FOLDER]   # remember the games folder (an earlier choice wins), connect the skill
  python -I after_install.py remove                    # take the skill link and the start with Windows away; games and settings stay
  python -I after_install.py home FILE                 # write the games folder into FILE: the uninstaller tells the user where the translations stay
  python -I after_install.py forget                    # the user agreed to it: settings and keys go; games and own words (KEEP) never do
"""
import json, os, shutil, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, 'studio'), os.path.join(ROOT, 'skill', 'scripts')]
import computer, where  # noqa: E402


# Named one by one, so nothing unknown is ever deleted: extra.csv (own dictionary) and ui_memory.json (shared strings) are the
# user's work, and somebody may have put the games folder itself in here.
SETTINGS = ('studio.json', 'providers.json', 'claude_pay.json', 'me.json', 'backup.json', 'limits.json', 'quota.json', 'window.txt', 'studio.log', 'studio.old.log')


def forget():
    base = where.APPDATA; window = os.path.join(os.path.dirname(base), 'ЇҐЄ Studio')  # the window's own data (StudioShell.cs)
    for x in SETTINGS:
        try: os.remove(os.path.join(base, x))
        except OSError: pass
    for x in (os.path.join(base, 'updates'), os.path.join(window, 'WebView2')): shutil.rmtree(x, ignore_errors=True)
    for x in (base, window):
        try: os.rmdir(x)  # only an empty one
        except OSError: pass


def main(a):
    skill = os.path.join(ROOT, 'skill')
    if a[:1] == ['remove']:
        computer.skill_unlink(skill)
        if computer.autostart_on(ROOT): computer.autostart_set('')  # the entry of another copy is not ours to remove
        return 0
    if a[:1] == ['home'] and len(a) == 2:
        with open(a[1], 'w', encoding='utf-8-sig') as f: f.write(where.home())
        return 0
    if a[:1] == ['forget']: forget(); return 0
    if a[:1] != ['install']: return 2
    s = where.settings()
    if '--home' in a and not s.get('home'):
        s['home'] = os.path.abspath(a[a.index('--home') + 1]); os.makedirs(where.APPDATA, exist_ok=True)
        with open(os.path.join(where.APPDATA, 'studio.json'), 'w', encoding='utf-8') as f: json.dump(s, f, ensure_ascii=False)
    try: os.makedirs(os.path.join(where.home(), 'games'), exist_ok=True)
    except OSError: pass  # a drive that is gone: Studio lets the user choose another folder
    computer.skill_link(skill); return 0


if __name__ == '__main__': sys.exit(main(sys.argv[1:]))
