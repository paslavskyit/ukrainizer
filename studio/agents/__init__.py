"""Local agent lifecycle, Windows jobs and Studio chat events shared by both protocols."""
import ctypes
import json
import threading
import time

KEEP = 400
NOWIN = 0x08000000
IMAGES = {'image/png', 'image/jpeg', 'image/webp', 'image/gif'}


def cut(s, n):
    s = ' '.join(str(s or '').split())
    return s if len(s) <= n else s[:n - 1] + '…'


class Job:
    """Everything a session starts ends with Studio, also when Studio is killed: an unattended session would go on spending."""
    class Limits(ctypes.Structure):  # JOBOBJECT_EXTENDED_LIMIT_INFORMATION
        _fields_ = [('t1', ctypes.c_int64), ('t2', ctypes.c_int64), ('flags', ctypes.c_uint32), ('mn', ctypes.c_size_t), ('mx', ctypes.c_size_t), ('act', ctypes.c_uint32),
                    ('aff', ctypes.c_size_t), ('pri', ctypes.c_uint32), ('sch', ctypes.c_uint32), ('io', ctypes.c_uint64 * 6), ('mem', ctypes.c_size_t * 4)]

    def __init__(self, handle):
        k = self.k = ctypes.WinDLL('kernel32', use_last_error=True); P = ctypes.c_void_p
        k.CreateJobObjectW.restype = P; k.CreateJobObjectW.argtypes = [P, P]; k.SetInformationJobObject.argtypes = [P, ctypes.c_int, P, ctypes.c_uint32]
        k.AssignProcessToJobObject.argtypes = [P, P]; k.CloseHandle.argtypes = [P]
        self.h = k.CreateJobObjectW(None, None); lim = self.Limits(flags=0x2000)  # KILL_ON_JOB_CLOSE
        self.ok = bool(self.h and k.SetInformationJobObject(self.h, 9, ctypes.byref(lim), ctypes.sizeof(lim)) and k.AssignProcessToJobObject(self.h, int(handle)))

    def close(self):
        if self.h: self.k.CloseHandle(self.h); self.h = None


class Session:
    kind = 'chat'
    key = None

    def __init__(self, session, items, tell):
        self.tell = tell
        self.started = time.time(); self.ended = 0; self.changed = threading.Condition(threading.RLock()); self.v = 0; self.n = 0; self.items = []
        self.state, self.t = 'idle', time.time(); self.session = session; self.model = ''; self.models = []; self.limits = {}; self.ctx = 0; self.usd = 0; self.mode = ''; self.plan = ''
        self.pending = {}; self.tools = {}; self.tasks = {}; self.err = b''; self.rid = 0; self.lock = threading.Lock(); self.cur = None
        self.turn = self.stopping = self.cutting = self.ready = self.pausing = False; self.fail = ''
        for x in items: self.add(**x)
        self.provider = type(self).provider

    alive = property(lambda s: s.p.poll() is None)
    busy = property(lambda s: s.alive and s.state in ('working', 'waiting'))

    # ---- the list
    def add(self, kind, **kw):
        with self.changed:
            self.n += 1; self.v += 1; x = {'n': self.n, 'v': self.v, 'kind': kind, 't': time.time(), **kw}; self.items.append(x)
            if len(self.items) > KEEP: del self.items[:len(self.items) - KEEP]
            self.changed.notify_all(); return x

    def touch(self, x=None, **kw):
        with self.changed:
            self.v += 1
            if x is not None: x.update(kw); x['v'] = self.v
            self.changed.notify_all()

    def settle(self):
        """The state follows from what is open: an unanswered card, a running answer or a helper in the background."""
        s = 'ended' if self.ended else 'waiting' if self.pending else 'working' if self.turn or self.tasks else 'idle'
        if s != self.state: self.state, self.t = s, time.time()
        if s in ('idle', 'ended'): self.pausing = False
        self.touch()

    def text(self):
        """The state in words."""
        if self.state == 'waiting':
            x = (self.open() or [{}])[0]
            return 'ШІ чекає на вашу відповідь' if x.get('kind') == 'ask' else 'ШІ пропонує план' if x.get('plan') else 'ШІ просить дозволу на дію'
        if self.state == 'working' and self.pausing: return 'ШІ закінчує почате й зупиниться'
        if self.state == 'working' and not self.turn: return 'Працюють помічники' if any(x['agent'] for x in self.tasks.values()) else 'ШІ чекає на роботу у фоні'
        return {'working': 'ШІ працює', 'idle': 'ШІ відповів і чекає на нову команду', 'ended': 'Сесію ШІ завершено'}[self.state]

    def news(self):
        """What a notification says: the question itself, so the user knows whether to come at once."""
        x = (self.open() or [{}])[0]
        if x.get('kind') == 'ask': return 'ШІ питає: ' + cut(x['questions'][0]['question'], 160) + (f' (і ще запитань: {len(x["questions"]) - 1})' if len(x['questions']) > 1 else '')
        return self.text() if x.get('kind') != 'allow' or x['plan'] else 'ШІ просить дозволу: ' + cut(x['title'], 160)

    def info(self):
        return {'started': self.started, 'state': self.state if self.alive else 'ended', 'text': self.text(), 'age': time.time() - self.t, 'session': self.session, 'model': self.model, 'models': self.models, 'mode': self.mode,
                'limits': self.limits, 'ctx': self.ctx, 'usd': self.usd, 'turn': self.turn, 'pausing': self.pausing, 'tasks': [{**x, 'age': time.time() - x['t']} for x in list(self.tasks.values())]}

    def events(self, since, hold=25):
        """Items changed after `since`; with nothing new the answer waits."""
        end = time.time() + hold
        with self.changed:
            while self.v <= since and self.alive and time.time() < end: self.changed.wait(min(1, max(.05, end - time.time())))
        if since and self.v > since and self.alive: time.sleep(.08)  # words come one by one: a few at once are enough for the eye
        with self.changed: return {'v': self.v, 'first': self.items[0]['n'] if self.items else 0, 'items': [dict(x) for x in self.items if x['v'] > since], **self.info()}

    def open(self): return [x for x in self.items if x['kind'] in ('ask', 'allow') and x['state'] == 'open']

    # ---- newline-delimited JSON
    def write(self, o):
        with self.lock:
            try: self.p.stdin.write((json.dumps(o, ensure_ascii=False) + '\n').encode('utf-8')); self.p.stdin.flush()
            except (OSError, ValueError): raise ValueError('Сесію ШІ завершено: почніть нову або продовжте цю') from None

    def _errors(self):
        while b := self.p.stderr.read1(4096): self.err = (self.err + b)[-3000:]

    def _close_cards(self):
        for x in self.open(): self.touch(x, state='gone')
        self.pending.clear()
