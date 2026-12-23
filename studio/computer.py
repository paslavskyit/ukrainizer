"""What this computer has for ЇҐЄ Studio: the skill link, Claude Code and its sign-in, Git. Only stdlib.

Nothing is installed or changed by the *_state functions. studio.py shows the result in its settings («Цей комп'ютер»),
tools/after_install.py makes the skill link when the installer runs."""
import json, os, shutil, stat, subprocess, sys, time

HIDDEN, NEW_CONSOLE = 0x08000000, 0x00000010
def link_path(): return os.path.join(os.path.expanduser('~'), '.claude', 'skills', 'ukrainizer')


# ---------------------------------------------------------------- the skill: ~/.claude/skills/ukrainizer -> skill/ of this program
def is_link(p):
    try: s = os.lstat(p)
    except OSError: return False
    return stat.S_ISLNK(s.st_mode) or getattr(s, 'st_reparse_tag', 0) == stat.IO_REPARSE_TAG_MOUNT_POINT


def skill_state(skill):
    """ok | none | broken (the link leads nowhere) | other (another copy of the program) | copy (a plain folder)."""
    p = link_path()
    if not os.path.lexists(p): return {'state': 'none', 'at': ''}
    at = os.path.realpath(p)
    if os.path.normcase(at) == os.path.normcase(os.path.realpath(skill)): return {'state': 'ok', 'at': at}
    if not is_link(p): return {'state': 'copy', 'at': p}
    return {'state': 'other' if os.path.isfile(os.path.join(at, 'SKILL.md')) else 'broken', 'at': at}


def skill_link(skill, force=False):
    """Make the link. Another working copy is left alone unless the user asked (force); a plain folder is moved aside, never deleted."""
    import _winapi
    s = skill_state(skill)['state']; p = link_path()
    if s == 'ok' or s in ('other', 'copy') and not force: return skill_state(skill)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    if s == 'copy': os.rename(p, os.path.join(os.path.expanduser('~'), '.claude', 'ukrainizer-skill-backup-' + time.strftime('%Y%m%d-%H%M%S')))
    elif s != 'none': os.rmdir(p)  # removes the link only, not what it leads to
    _winapi.CreateJunction(os.path.realpath(skill), p)
    return skill_state(skill)


def skill_unlink(skill):
    """The program is being removed: take the link away if it is ours (or leads nowhere)."""
    if is_link(link_path()) and skill_state(skill)['state'] in ('ok', 'broken'): os.rmdir(link_path())


# ---------------------------------------------------------------- start with Windows (the user's own Run key, no administrator rights)
RUN_KEY, RUN_NAME = r'Software\Microsoft\Windows\CurrentVersion\Run', 'YiGeYe Studio'


def start_command(root):
    """What opens this copy of Studio: its own Python (venv_uk) when there is one."""
    pyw = os.path.join(root, 'venv_uk', 'Scripts', 'pythonw.exe')
    if not os.path.isfile(pyw): pyw = os.path.join(os.path.dirname(sys.executable), 'pythonw.exe')
    return f'"{pyw}" "{os.path.join(root, "studio", "studio.py")}"'


def autostart():
    """The command Windows runs at sign-in, '' when there is none."""
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k: return str(winreg.QueryValueEx(k, RUN_NAME)[0])
    except OSError: return ''


def autostart_set(cmd):
    """cmd = '' takes the entry away."""
    import winreg
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
        if cmd: winreg.SetValueEx(k, RUN_NAME, 0, winreg.REG_SZ, cmd)
        else:
            try: winreg.DeleteValue(k, RUN_NAME)
            except OSError: pass


def autostart_on(root): return autostart().lower() == start_command(root).lower()


# ---------------------------------------------------------------- Claude Code
def find_claude():
    """The claude command. Installers do not always add their folder to PATH, and a running Studio never sees a new PATH."""
    e = os.path.expandvars
    return shutil.which('claude') or next((p for p in (os.path.join(os.path.expanduser('~'), '.local', 'bin', 'claude.exe'),
                                                       e(r'%LOCALAPPDATA%\Microsoft\WinGet\Links\claude.exe'), e(r'%APPDATA%\npm\claude.cmd')) if os.path.isfile(p)), None)


def argv(exe): return ['cmd.exe', '/c', exe] if exe.lower().endswith(('.cmd', '.bat')) else [exe]


def _out(args, env, timeout=25):
    try:
        r = subprocess.run(args, capture_output=True, stdin=subprocess.DEVNULL, timeout=timeout, creationflags=HIDDEN, env=env)
        return (r.stdout or b'').decode('utf-8', 'replace').strip()
    except (OSError, subprocess.SubprocessError): return ''


def parse_auth(text):
    """`claude auth status` -> (signed in: True / False / None = this version cannot tell, how)."""
    try: d = json.loads(text[text.index('{'):text.rindex('}') + 1])
    except ValueError: return None, ''
    if not isinstance(d.get('loggedIn'), bool): return None, ''
    if not d['loggedIn']: return False, ''
    plan = str(d.get('subscriptionType') or '')
    return True, f'підписка {plan.capitalize()}' if plan else 'ключ API' if 'key' in str(d.get('authMethod', '')).lower() else ''


def claude_state(env=None):
    exe = find_claude()
    if not exe: return {'path': '', 'version': '', 'signed': None, 'how': ''}
    signed, how = parse_auth(_out([*argv(exe), 'auth', 'status'], env))
    return {'path': exe, 'version': _out([*argv(exe), '--version'], env).split(' ')[0][:20], 'signed': signed, 'how': how}


def claude_install(say):
    """The official installer, then winget. Raises RuntimeError with a text for the user."""
    if find_claude(): return
    say('Встановлюю Claude Code з claude.ai…')
    try: subprocess.run(['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-Command', 'irm https://claude.ai/install.ps1 | iex'],
                        capture_output=True, stdin=subprocess.DEVNULL, timeout=900, creationflags=HIDDEN)
    except (OSError, subprocess.SubprocessError): pass
    if find_claude(): return
    if shutil.which('winget'):
        say('Встановлюю Claude Code через winget…')
        try: subprocess.run(['winget', 'install', '-e', '--id', 'Anthropic.ClaudeCode', '--silent', '--disable-interactivity', '--accept-package-agreements', '--accept-source-agreements'],
                            capture_output=True, stdin=subprocess.DEVNULL, timeout=900, creationflags=HIDDEN)
        except (OSError, subprocess.SubprocessError): pass
    if not find_claude(): raise RuntimeError('Claude Code не встановився. Перевірте інтернет і спробуйте ще раз або встановіть вручну: https://code.claude.com/docs/en/setup')


def claude_login(env=None):
    """Claude's own sign-in in its own window: it opens the browser, Studio never sees the password or the token."""
    exe = find_claude()
    if not exe: raise ValueError('Спершу встановіть Claude Code')
    env = {k: v for k, v in (env or os.environ).items() if k.upper() != 'ANTHROPIC_API_KEY'}
    subprocess.Popen([*argv(exe), 'auth', 'login', '--claudeai'], creationflags=NEW_CONSOLE, env=env)


def git_bash():
    """Git Bash is optional for Claude Code: without it commands go through PowerShell."""
    g = shutil.which('git'); roots = [os.path.dirname(os.path.dirname(g))] if g else []
    return next((p for r in roots + [os.path.expandvars(x) for x in (r'%ProgramFiles%\Git', r'%LOCALAPPDATA%\Programs\Git')]
                 if os.path.isfile(p := os.path.join(r, 'bin', 'bash.exe'))), '')
