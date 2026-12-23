"""Called by the installer (installer/studio.iss), not by hand.

  python -I after_install.py install [--home FOLDER]   # remember the games folder (an earlier choice wins), connect the skill
  python -I after_install.py remove                    # take the skill link and the start with Windows away; games and settings stay
"""
import json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, 'studio'), os.path.join(ROOT, 'skill', 'scripts')]
import computer, where  # noqa: E402


def main(a):
    skill = os.path.join(ROOT, 'skill')
    if a[:1] == ['remove']:
        computer.skill_unlink(skill)
        if computer.autostart_on(ROOT): computer.autostart_set('')  # the entry of another copy is not ours to remove
        return 0
    if a[:1] != ['install']: return 2
    s = where.settings()
    if '--home' in a and not s.get('home'):
        s['home'] = os.path.abspath(a[a.index('--home') + 1]); os.makedirs(where.APPDATA, exist_ok=True)
        with open(os.path.join(where.APPDATA, 'studio.json'), 'w', encoding='utf-8') as f: json.dump(s, f, ensure_ascii=False)
    try: os.makedirs(os.path.join(where.home(), 'games'), exist_ok=True)
    except OSError: pass  # a drive that is gone: Studio lets the user choose another folder
    computer.skill_link(skill); return 0


if __name__ == '__main__': sys.exit(main(sys.argv[1:]))
