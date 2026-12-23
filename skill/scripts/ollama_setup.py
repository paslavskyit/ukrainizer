"""Ollama and a local translation model: find what this computer has, install what is missing. ЇҐЄ Studio and setup.ps1 use it.

  python -I ollama_setup.py status     # program, models, graphics card; exit code 0 = ready to translate
  python -I ollama_setup.py install    # whatever is missing: the program (winget), its server, the model

Nothing is downloaded by `status`. Any model already in Ollama will do; MODEL is only what we download when there is none.
An address or a models folder of your own: the same variables Ollama reads (OLLAMA_HOST, OLLAMA_MODELS).
"""
import ctypes, json, os, re, shutil, subprocess, sys, time, urllib.error, urllib.request

MODEL, MODEL_GB, APP_GB = 'hf.co/lapa-llm/lapa-v0.1.2-instruct-GGUF:Q4_K_M', 7.3, 2  # Lapa 12B: a model made for Ukrainian, see model_test.py
HIDDEN = 0x08000000  # no console window


def address():
    h = os.environ.get('OLLAMA_HOST', '').strip().strip('"').rstrip('/')
    m = re.fullmatch(r'(?:(https?)://)?(\[[^\]]+\]|[^:/]*)(?::(\d+))?', h)
    if not h or not m: return 'http://127.0.0.1:11434'
    host = m.group(2) if m.group(2) not in ('', '0.0.0.0', '[::]') else '127.0.0.1'  # "listen everywhere" is not an address to call
    return f'{m.group(1) or "http"}://{host}:{m.group(3) or 11434}'


def program():
    return shutil.which('ollama') or next((p for p in (os.path.expandvars(r'%LOCALAPPDATA%\Programs\Ollama\ollama.exe'),
                                                       os.path.expandvars(r'%ProgramFiles%\Ollama\ollama.exe')) if os.path.isfile(p)), None)


def set_models_dir(path):
    """Models go to another drive: the variable Ollama itself reads, for this Windows user and for what Studio starts from now on."""
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, 'Environment', 0, winreg.KEY_SET_VALUE) as k: winreg.SetValueEx(k, 'OLLAMA_MODELS', 0, winreg.REG_SZ, path)
    os.environ['OLLAMA_MODELS'] = path
    ctypes.windll.user32.SendMessageTimeoutW(0xFFFF, 0x1A, 0, ctypes.c_wchar_p('Environment'), 2, 1000, None)  # WM_SETTINGCHANGE: programs started later see it


def models(url=None):
    """Names of the installed models, or None when the server does not answer."""
    try:
        with urllib.request.urlopen((url or address()) + '/api/tags', timeout=3) as r: ms = json.load(r).get('models') or []
    except (OSError, ValueError): return None
    return sorted((m['name'] for m in ms), key=lambda n: ('lapa' not in n.lower(), n))  # Lapa first: the blind test


def graphics():
    """(name, GB of memory) of an NVIDIA card, or None. Others may work in Ollama too, we just cannot tell."""
    try:
        r = subprocess.run(['nvidia-smi', '--query-gpu=name,memory.total', '--format=csv,noheader,nounits'], capture_output=True, text=True, timeout=10, creationflags=HIDDEN)
        name, mb = r.stdout.strip().splitlines()[0].rsplit(',', 1); return name.strip(), round(int(mb) / 1024)
    except (OSError, ValueError, IndexError, subprocess.SubprocessError): return None


_smi_off = [0]  # a driver that hangs is left alone for a minute, or every poll would wait for it


def load():
    """What the NVIDIA card is doing now: {name, temp °C, use %, mem, total GB, watt}, or None."""
    if time.time() < _smi_off[0]: return None
    try:
        r = subprocess.run(['nvidia-smi', '--query-gpu=name,temperature.gpu,utilization.gpu,memory.used,memory.total,power.draw', '--format=csv,noheader,nounits'],
                           capture_output=True, text=True, timeout=5, creationflags=HIDDEN)
        name, *x = r.stdout.strip().splitlines()[0].rsplit(',', 5); watt = float(x.pop()) if re.fullmatch(r'\s*[\d.]+\s*', x[-1]) else (x.pop(), 0)[1]; t, use, mem, total = map(float, x)
    except (OSError, ValueError, IndexError, subprocess.SubprocessError): _smi_off[0] = time.time() + 60; return None
    return {'name': name.strip(), 'temp': round(t), 'use': round(use), 'mem': round(mem / 1024, 1), 'total': round(total / 1024), 'watt': round(watt)}


def free_ram():
    """GB of physical memory left (None: unknown)."""
    class Status(ctypes.Structure):
        _fields_ = [('size', ctypes.c_ulong), ('load', ctypes.c_ulong)] + [(n, ctypes.c_ulonglong) for n in ('total', 'free', 'tpage', 'fpage', 'tvirt', 'fvirt', 'ext')]
    s = Status(); s.size = ctypes.sizeof(s)
    try: return s.free / 2**30 if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(s)) else None
    except (AttributeError, OSError): return None


def _api(path, body=None, url=None, timeout=5):
    req = urllib.request.Request((url or address()) + path, None if body is None else json.dumps(body).encode(), {'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=timeout) as r: return json.load(r)


def loaded(url=None):
    """{model: (GB, share of it in the graphics card)} of the models in memory now."""
    try: return {m['name']: (m.get('size', 0) / 1e9, m.get('size_vram', 0) / max(1, m.get('size', 0))) for m in _api('/api/ps', url=url).get('models') or []}
    except (OSError, ValueError, KeyError): return {}


def unload(model, url=None):
    """Take the model out of the graphics card now, not minutes later. Never an error: it is called on the way out."""
    try: _api('/api/generate', {'model': model, 'keep_alive': 0}, url); return True
    except (OSError, ValueError): return False


def size(model, url=None):
    """GB of the model's file, 0 when unknown."""
    try: return next((m.get('size', 0) / 1e9 for m in _api('/api/tags', url=url).get('models') or [] if m['name'] == model), 0)
    except (OSError, ValueError, KeyError): return 0


def obstacles(model, url=None):
    """Why it is better not to start now: [text]. The user may start anyway."""
    out, g, ram = [], load(), free_ram()
    if g and model not in loaded(url):
        need, free = size(model, url) * 1.15, g['total'] - g['mem']
        if need > g['total']: out.append(f'модель більша за відеопам\'ять ({need:.0f} з {g["total"]} ГБ): частину рахуватиме процесор, це в рази повільніше')
        elif need > free: out.append(f'вільно лише {free:.1f} ГБ відеопам\'яті, а треба {need:.1f}: закрийте гру чи іншу програму, що займає відеокарту')
    if g and g['temp'] >= 80: out.append(f'відеокарта вже нагріта до {g["temp"]} °C')
    if ram is not None and ram < 3: out.append(f'вільно лише {ram:.1f} ГБ оперативної пам\'яті')
    return out


def serve(url=None, sec=40):
    """Make the server answer; -> is it there."""
    if models(url) is not None: return True
    exe = program()
    if not exe: return False
    subprocess.Popen([exe, 'serve'], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=HIDDEN)
    end = time.time() + sec
    while time.time() < end:
        if models(url) is not None: return True
        time.sleep(1)
    return False


def pull(say, url=None, model=MODEL):
    req = urllib.request.Request((url or address()) + '/api/pull', json.dumps({'model': model}).encode(), {'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            for line in r:
                d = json.loads(line)
                if d.get('error'): raise RuntimeError(f'Модель не завантажилася: {d["error"]}')
                if d.get('total'): say(f'Завантажую модель: {d.get("completed", 0) / 1e9:.1f} з {d["total"] / 1e9:.1f} ГБ', d.get('completed', 0) / d['total'])
                elif d.get('status') == 'success': return
    except (OSError, ValueError) as e: raise RuntimeError(f'Завантаження моделі обірвалося ({e}). Почніть ще раз: воно піде з того самого місця') from None
    if model not in (models(url) or []): raise RuntimeError('Завантаження моделі обірвалося. Почніть ще раз: воно піде з того самого місця')


def install(say, url=None):
    """Only what is missing. say(text, share done or None). Raises RuntimeError with a text for the user."""
    if models(url): return
    home = os.environ.get('OLLAMA_MODELS') or os.path.expanduser('~'); drive = os.path.splitdrive(os.path.abspath(home))[0] + os.sep
    need = MODEL_GB + 1 + (0 if program() or models(url) is not None else 2 * APP_GB)
    if os.path.isdir(drive) and (free := shutil.disk_usage(drive).free / 1e9) < need:
        raise RuntimeError(f'На диску {drive} вільно {free:.0f} ГБ, а потрібно {need:.0f}. Звільніть місце або вкажіть іншу теку моделей у змінній OLLAMA_MODELS')
    if models(url) is None and not program():
        if not shutil.which('winget'): raise RuntimeError('Немає winget, тож Ollama треба встановити вручну: https://ollama.com/download')
        say(f'Встановлюю Ollama (завантаження приблизно {APP_GB} ГБ)…', None)
        r = subprocess.run(['winget', 'install', '-e', '--id', 'Ollama.Ollama', '--silent', '--disable-interactivity', '--accept-package-agreements', '--accept-source-agreements'],
                           capture_output=True, stdin=subprocess.DEVNULL, creationflags=HIDDEN)
        if not program(): raise RuntimeError(f'winget не встановив Ollama (код {r.returncode}). Встановіть вручну: https://ollama.com/download')
        end = time.time() + 20  # the installer starts the program itself: two servers would fight for the port
        while time.time() < end and models(url) is None: time.sleep(1)
    say('Запускаю Ollama…', None)
    if not serve(url): raise RuntimeError('Ollama не запускається. Відкрийте її з меню «Пуск» і спробуйте ще раз')
    if not models(url): say('Завантажую модель…', 0); pull(say, url)


def main():
    sys.stdout.reconfigure(encoding='utf-8'); cmd = sys.argv[1] if len(sys.argv) > 1 else ''
    if cmd == 'status':
        ms, gpu = models(), graphics()
        print('Ollama:    ', program() or ('працює за адресою ' + address() if ms is not None else 'не встановлено'), '' if ms is not None else '(не запущено)' if program() else '')
        print('Моделі:    ', ', '.join(ms) if ms else 'немає' if ms is not None else 'невідомо, поки Ollama не запущено')
        print('Відеокарта:', f'{gpu[0]}, {gpu[1]} ГБ' + ('' if gpu[1] >= 10 else ' — замало для моделі 12B, перекладатиме повільно') if gpu else 'NVIDIA не знайдено — може бути дуже повільно')
        return 0 if ms else 1
    if cmd != 'install': print(__doc__); return 1
    last = ['']
    def say(text, share):
        t = text if share is None else f'{text} ({share:.0%})'
        if t != last[0]: last[0] = t; print('\r' + t.ljust(70), end='' if share is not None else '\n', flush=True)
    try: install(say)
    except RuntimeError as e: print(f'\n{e}'); return 1
    print('\nЛокальна модель готова:', ', '.join(models() or [])); return 0


if __name__ == '__main__': sys.exit(main())
