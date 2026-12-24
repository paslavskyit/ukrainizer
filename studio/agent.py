"""Claude Code without a terminal: Studio starts the user's own `claude` with JSON on stdin / stdout, shows the talk on the page
and passes the answers back. Standard library only; the sign-in is Claude Code's own, nothing of it is read here.
Anthropic does not document these messages (its Agent SDK uses them), so everything about them is in this one file, what is
unknown is skipped, and the page always offers the terminal instead.

Agent.items is the talk as the page shows it. Every item carries «v», the number of its last change, so a page asks only for
what is newer than what it has (events). Kinds: user, text, work (tool calls in a row), ask (AskUserQuestion), allow (a permission), note.
"""
import ctypes, json, os, re, subprocess, threading, time

FLAGS = ['-p', '--input-format', 'stream-json', '--output-format', 'stream-json', '--verbose', '--include-partial-messages', '--permission-prompt-tool', 'stdio']
KEEP = 400  # items kept in memory for one session
HELLO = 25  # seconds Claude Code has to answer the first message
HIDDEN = {'TodoWrite', 'TaskCreate', 'TaskUpdate', 'TaskList', 'TaskGet', 'ToolSearch', 'AskUserQuestion'}  # its own bookkeeping, or shown otherwise
SERVICE = re.compile(r'<(system-reminder|local-command-[a-z]+|command-[a-z]+|task-notification)[^>]*>.*?</\1>', re.S)
CUT = '[Request interrupted by user'
MODES = ('default', 'acceptEdits', 'auto', 'plan')  # never bypassPermissions
IMAGES = {'image/png', 'image/jpeg', 'image/webp', 'image/gif'}
NOWIN = 0x08000000
SAID = {'authentication_failed': 'Claude Code не ввійшов в акаунт Claude.', 'oauth_org_not_allowed': 'Цей акаунт Claude не дає працювати в Claude Code.', 'rate_limit': 'Ліміт вичерпано. ШІ зможе працювати далі, коли він відновиться.'}  # its own words name commands of the terminal


def base(p): return re.split(r'[\\/]', str(p or '').rstrip('\\/'))[-1]


def cut(s, n): s = ' '.join(str(s or '').split()); return s if len(s) <= n else s[:n - 1] + '…'


def label(name, inp):
    """A tool call in the words of the user, one short line."""
    i = inp if isinstance(inp, dict) else {}; f = base(i.get('file_path') or i.get('notebook_path') or i.get('path'))
    if name in ('Bash', 'PowerShell'): return cut(i.get('description') or i.get('command'), 140)
    if name == 'Read': return f'Читає {f}'
    if name == 'Write': return f'Пише {f}'
    if name in ('Edit', 'MultiEdit', 'NotebookEdit'): return f'Змінює {f}'
    if name in ('Grep', 'Glob'): return 'Шукає ' + cut(i.get('pattern'), 100)
    if name == 'WebSearch': return 'Шукає в інтернеті: ' + cut(i.get('query'), 100)
    if name == 'WebFetch': return 'Відкриває ' + cut(i.get('url'), 120)
    if name in ('Agent', 'Task'): return 'Помічник: ' + cut(i.get('description'), 120)
    if name == 'Skill': return 'Відкриває скіл ' + cut(i.get('skill'), 60)
    return name.replace('mcp__', '').replace('__', ' · ')


def detail(name, inp):
    """What exactly happens: the user is asked to allow this, and a step of the talk unfolds to it."""
    i = inp if isinstance(inp, dict) else {}
    if name in ('Bash', 'PowerShell'): return str(i.get('command') or '')[:4000]
    if name == 'ExitPlanMode': return str(i.get('plan') or '')[:8000]
    if name == 'Write': return f'{i.get("file_path")}\n\n{str(i.get("content") or "")[:1500]}'
    if name == 'Edit': return f'{i.get("file_path")}\n\n− {str(i.get("old_string") or "")[:700]}\n+ {str(i.get("new_string") or "")[:700]}'
    return '\n'.join(f'{k}: {cut(v if isinstance(v, str) else json.dumps(v, ensure_ascii=False), 600)}' for k, v in i.items())


def step(name, inp, state): return {'text': label(name, inp), 'full': detail(name, inp)[:900], 'state': state}


def always(sug):
    """The text of «remember it» for the suggestions Claude Code gives with a permission, '' when it gives none."""
    sug = sug or []; rules = [r.get('toolName', '') + (f'({r["ruleContent"]})' if r.get('ruleContent') else '') for s in sug if s.get('type') == 'addRules' for r in s.get('rules') or []]
    if rules: return 'Завжди дозволяти: ' + cut(', '.join(rules), 90)
    if any(s.get('type') == 'setMode' and s.get('mode') == 'acceptEdits' for s in sug): return 'Дозволити зміни файлів до кінця сесії'
    return 'Дозволити таке до кінця сесії' if sug else ''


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


class Agent:
    kind = 'chat'

    def __init__(self, argv, cwd, env=None, session='', items=(), tell=lambda what, value: None):
        """tell('models' | 'limits', value): what Studio remembers after the session."""
        self.tell = tell
        self.started = time.time(); self.ended = 0; self.changed = threading.Condition(threading.RLock()); self.v = 0; self.n = 0; self.items = []
        self.state, self.t = 'idle', time.time(); self.session = session; self.model = ''; self.models = []; self.limits = {}; self.ctx = 0; self.usd = 0; self.mode = ''; self.plan = ''
        self.pending = {}; self.tools = {}; self.tasks = {}; self.err = b''; self.rid = 0; self.lock = threading.Lock(); self.cur = None
        self.turn = self.stopping = self.cutting = self.ready = self.pausing = False; self.fail = ''
        for x in items: self.add(**x)
        self.p = subprocess.Popen(argv + FLAGS + (['--resume', session] if session else []), cwd=cwd, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=NOWIN)
        self.job = Job(self.p._handle)
        for f in (self._errors, self._read, self._hello): threading.Thread(target=f, daemon=True).start()
        try: self.control('initialize')
        except ValueError: pass  # it ended at once: _read says why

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

    # ---- to Claude
    def write(self, o):
        with self.lock:
            try: self.p.stdin.write((json.dumps(o, ensure_ascii=False) + '\n').encode('utf-8')); self.p.stdin.flush()
            except (OSError, ValueError): raise ValueError('Сесію ШІ завершено: почніть нову або продовжте цю') from None

    def control(self, subtype, **kw):
        self.rid += 1; self.write({'type': 'control_request', 'request_id': f's{self.rid}', 'request': {'subtype': subtype, **kw}})

    def say(self, text, images=(), shown=None):
        """images: [{type, data: base64}]; shown: what the page shows instead of the whole text."""
        text = str(text or '').strip(); images = [x for x in images or () if x.get('type') in IMAGES and x.get('data')][:6]
        if not text and not images: raise ValueError('Напишіть повідомлення')
        c = [{'type': 'image', 'source': {'type': 'base64', 'media_type': x['type'], 'data': x['data']}} for x in images] + ([{'type': 'text', 'text': text}] if text else [])
        self.cur = None; x = self.add('user', text=shown if shown is not None else text, images=len(images)); self.turn = True; self.pausing = False; self.settle()  # first: the answer may begin at once
        try: self.write({'type': 'user', 'message': {'role': 'user', 'content': c if images else text}})
        except ValueError: self.items.remove(x); self.turn = False; self.settle(); raise

    def interrupt(self):
        if self.turn: self.cutting = True; self.control('interrupt')
        for t in list(self.tasks): self.control('stop_task', task_id=t)
        self.tasks.clear(); self.settle()

    def set_model(self, m):
        if m not in [x['value'] for x in self.models]: raise ValueError('Невідома модель')
        self.control('set_model', model=m); self.model = m; self.touch()

    def set_mode(self, m):
        if m not in MODES: raise ValueError('Невідомий режим дозволів')
        self.control('set_permission_mode', mode=m); self.mode = m; self.touch()

    def answer(self, rid, body):
        """The user's answer to a card. ask: {answers: {question: text}} or {do: no}; allow: {do: yes | always | no, text}."""
        with self.changed:
            r = self.pending.pop(rid, None); x = next((x for x in self.items if x.get('rid') == rid), None)
        if not r or not x: raise ValueError('На це вже відповіли, або ШІ пішов далі')
        inp = r.get('input') or {}
        if x['kind'] == 'ask' and body.get('do') != 'no':
            given = body.get('answers') or {}; ans = {q['question']: str(given.get(q['question']) or '').strip()[:4000] for q in x['questions']}
            if not all(ans.values()): self.pending[rid] = r; raise ValueError('Дайте відповідь на кожне запитання')
            res, done = {'behavior': 'allow', 'updatedInput': {**inp, 'answers': ans}}, {'state': 'done', 'answers': ans}
        elif body.get('do') in ('yes', 'always'):
            res, done = {'behavior': 'allow', 'updatedInput': inp}, {'state': 'yes'}
            if body['do'] == 'always' and r.get('permission_suggestions'): res['updatedPermissions'] = r['permission_suggestions']; done['state'] = 'always'
        else:
            why = str(body.get('text') or '').strip()[:4000]
            res, done = {'behavior': 'deny', 'message': 'The user refused.' + (f' They said: {why}' if why else ' Do not retry the same action; ask what to do instead or go on without it.')}, {'state': 'no', 'text': why}
        self.write({'type': 'control_response', 'response': {'subtype': 'success', 'request_id': rid, 'response': res}})
        self.touch(x, **done); self.settle()

    def stop(self):
        """End the session: Claude Code saves it itself and leaves when its input is closed; the unwilling is killed with its helpers."""
        self.stopping = True
        def end():
            try:
                if self.turn: self.control('interrupt')
                self.p.stdin.close()
            except (OSError, ValueError): pass
            try: self.p.wait(4)
            except subprocess.TimeoutExpired: self.job.close(); self.p.kill()
        if self.alive: t = threading.Thread(target=end, daemon=True); t.start(); t.join(6)

    # ---- from Claude
    def _errors(self):
        while b := self.p.stderr.read1(4096): self.err = (self.err + b)[-3000:]

    def _hello(self):
        """No answer to the first message: a Claude Code that speaks otherwise, or one that waits for something only a terminal shows."""
        end = time.time() + HELLO
        while time.time() < end and not self.ready and self.alive: time.sleep(.2)
        if not self.ready and self.alive: self.add('note', bad=True, why='silent', text='Claude Code не відповідає. Відкрийте сесію в терміналі: там буде видно, на що він чекає.')

    def _read(self):
        for line in self.p.stdout:
            try: m = json.loads(line)
            except ValueError: continue
            try: self._one(m)
            except (KeyError, TypeError, AttributeError, ValueError, IndexError, OSError): continue  # a message of a newer Claude Code, or tell() could not save: the talk goes on
        self.p.wait(); self.ended = time.time(); self.turn = False; self.tasks.clear(); self._close_cards(); self.job.close()
        if not self.stopping and self.p.returncode:
            self.add('note', bad=True, why='crash', text='Claude Code завершився з помилкою: ' + (cut(self.err.decode('utf-8', 'replace'), 600) or f'код {self.p.returncode}'))
        self.settle()

    def _close_cards(self):
        for x in self.open(): self.touch(x, state='gone')
        self.pending.clear()

    def _one(self, m):
        k = m.get('type'); mine = not m.get('parent_tool_use_id')
        if k == 'control_request': return self._asked(m)
        if k == 'control_cancel_request':
            self.pending.pop(m.get('request_id'), None); x = next((x for x in self.open() if x['rid'] == m.get('request_id')), None)
            if x: self.touch(x, state='gone')
            self.settle()
        elif k == 'control_response':
            self.ready = True; r = m['response']
            if r.get('subtype') == 'error': return None if 'task' in str(r.get('error')).lower() else self.add('note', bad=True, why='control', text=cut(r.get('error'), 400))
            ms = (r.get('response') or {}).get('models')
            if plan := ((r.get('response') or {}).get('account') or {}).get('subscriptionType'): self.plan = str(plan)
            if ms: self.models = [{'value': x['value'], 'name': x.get('displayName') or x['value'], 'text': x.get('description') or '', 'id': x.get('resolvedModel') or '', 'auto': bool(x.get('supportsAutoMode'))} for x in ms]; self.touch(); self.tell('models', self.models)
        elif k == 'system': self._system(m)
        elif k == 'rate_limit_event':
            i = m.get('rate_limit_info') or {}; w = i.get('unifiedWindows') or {}
            self.limits = {'t': time.time(), 'status': i.get('status'), 'resets': i.get('resetsAt'), **{n: {'used': w[k2].get('utilization'), 'resets': w[k2].get('resetsAt')} for n, k2 in (('hours', 'five_hour'), ('week', 'seven_day')) if w.get(k2)}, 'plan': self.plan}; self.touch(); self.tell('limits', self.limits)
        elif k == 'stream_event' and mine:
            e = m['event']
            if e['type'] == 'message_start':
                self.cur = None
                if not self.turn: self.turn = True; self.settle()  # it woke up by itself: a helper has finished
            elif e['type'] == 'content_block_start' and e['content_block']['type'] == 'text': self.cur = self.add('text', text='', done=False)
            elif e['type'] == 'content_block_delta' and e['delta'].get('type') == 'text_delta' and self.cur: self.touch(self.cur, text=self.cur['text'] + e['delta']['text'])
        elif k == 'assistant' and mine:
            u = m['message'].get('usage') or {}; self.ctx = sum(u.get(x) or 0 for x in ('input_tokens', 'cache_read_input_tokens', 'cache_creation_input_tokens')) or self.ctx
            if m.get('error'): self.fail = str(m['error']); return self._drop()  # its text comes again with the result
            for c in m['message']['content']:
                if c['type'] == 'text' and c['text'].strip():
                    if self.cur and not self.cur['done']: self.touch(self.cur, text=c['text'], done=True)
                    else: self.add('text', text=c['text'], done=True)
                    self.cur = None
                elif c['type'] == 'tool_use' and c['name'] not in HIDDEN: self._step(c['id'], step(c['name'], c['input'], 'run'))
        elif k == 'user' and mine:
            for c in m['message']['content'] if isinstance(m['message']['content'], list) else ():
                if c.get('type') == 'tool_result' and c.get('tool_use_id') in self.tools:
                    x, s = self.tools.pop(c['tool_use_id']); s['state'] = 'bad' if c.get('is_error') else 'ok'; self.touch(x)
        elif k == 'result': self._result(m)

    def _drop(self):
        if self.cur and not self.cur['done']: self.touch(self.cur, kind='void', text='')
        self.cur = None

    def _result(self, m):
        self.usd = m.get('total_cost_usd') or self.usd; self.turn = False; self._close_cards()
        if self.cur and not self.cur['done']: self.touch(self.cur, done=True)  # cut in the middle of a sentence
        self.cur = None
        for x, s in self.tools.values():
            if s['state'] == 'run': s['state'] = ''; self.touch(x)
        self.tools.clear()
        if self.cutting: self.add('note', text='Зупинено')
        elif self.fail or m.get('is_error') or str(m.get('subtype')).startswith('error'):
            self.add('note', bad=True, why=self.fail, text=SAID.get(self.fail) or cut(m.get('result') or '; '.join(map(str, m.get('errors') or [])) or m.get('subtype'), 600))
        for t in [t for t, x in self.tasks.items() if not x['bg']]: del self.tasks[t]
        self.cutting = False; self.fail = ''; self.settle()

    def _system(self, m):
        k = m.get('subtype'); tid = m.get('task_id')
        if k == 'init':
            self.ready = True; self.turn = True; self.session = m.get('session_id') or self.session; self.mode = m.get('permissionMode') or self.mode; got = m.get('model') or ''
            cur = next((x for x in self.models if x['value'] == self.model), None)
            if not cur or cur['id'] and cur['id'].split('[')[0] != got.split('[')[0]: self.model = next((x['value'] for x in self.models if x['id'] == got), got)
            self.settle()
        elif k == 'status' and m.get('permissionMode'): self.mode = m['permissionMode']; self.touch()
        elif k == 'compact_boundary': self.add('note', text='Розмову стиснуто: ШІ далі пам\'ятає її коротко')
        elif k == 'task_started' and tid and not m.get('owned_by_subagent'):  # what a helper runs itself is the helper's own business
            self.tasks[tid] = {'text': cut(m.get('description'), 140), 'last': '', 'agent': 'agent' in str(m.get('task_type')), 'bg': m.get('is_backgrounded') is not False, 't': time.time(), 'uses': 0, 'tokens': 0}; self.settle()
        elif k == 'task_progress' and tid in self.tasks:
            u = m.get('usage') or {}; self.tasks[tid].update(last=cut(m.get('description'), 140), uses=u.get('tool_uses') or 0, tokens=u.get('total_tokens') or 0); self.touch()
        elif k == 'background_tasks_changed':  # the whole list: what is not in it has ended, however it ended
            on = {x.get('task_id') for x in m.get('tasks') or []}; gone = [t for t, x in self.tasks.items() if x['bg'] and t not in on]
            for t in gone: del self.tasks[t]
            if gone: self.settle()
        elif k == 'task_notification' or k == 'task_updated' and str((m.get('patch') or {}).get('status')) in ('completed', 'failed', 'killed', 'stopped'):
            if self.tasks.pop(tid, None): self.settle()

    def _step(self, tid, s):
        x = self.items[-1] if self.items and self.items[-1]['kind'] == 'work' else self.add('work', steps=[])
        x['steps'].append(s); del x['steps'][:-200]; self.touch(x); self.tools[tid] = (x, s)

    def _asked(self, m):
        r, rid = m['request'], m['request_id']
        if r.get('subtype') != 'can_use_tool':  # nothing else is offered to Claude Code, so nothing else may be asked
            return self.write({'type': 'control_response', 'response': {'subtype': 'error', 'request_id': rid, 'error': 'not supported by this host'}})
        name, inp = r.get('tool_name') or '', r.get('input') or {}; self.pending[rid] = r
        if name == 'AskUserQuestion':
            self.add('ask', rid=rid, state='open', questions=[{'question': q['question'], 'header': q.get('header') or '', 'multi': bool(q.get('multiSelect')),
                                                               'options': [{'label': o['label'], 'text': o.get('description') or ''} for o in q.get('options') or []]} for q in inp['questions']])
        else: self.add('allow', rid=rid, state='open', tool=name, title='План роботи' if name == 'ExitPlanMode' else label(name, inp), detail=detail(name, inp), plan=name == 'ExitPlanMode', always=always(r.get('permission_suggestions')))
        self.settle()


def history(path, last=120, strip=''):
    """The talk of an earlier session from its transcript, as items for the page or a new Agent: only its last part."""
    out = []
    try:
        with open(path, 'rb') as f:
            f.seek(max(0, os.path.getsize(path) - 3_000_000)); lines = f.read().decode('utf-8', 'replace').splitlines()
    except OSError: return out
    for line in lines:
        try: m = json.loads(line); c = m['message']['content']
        except (ValueError, KeyError, TypeError): continue
        if m.get('isSidechain') or m.get('isMeta') or m.get('isCompactSummary') or m.get('type') not in ('user', 'assistant'): continue
        for b in [{'type': 'text', 'text': c}] if isinstance(c, str) else c if isinstance(c, list) else []:
            if not isinstance(b, dict): continue
            if b.get('type') == 'text' and (t := SERVICE.sub(' ', b['text']).strip()):
                if m['type'] == 'assistant': out.append({'kind': 'text', 'text': t, 'done': True})
                elif t.startswith(CUT): out.append({'kind': 'note', 'text': 'Зупинено'})
                else: out.append({'kind': 'user', 'text': t[len(strip):].strip() or t if strip and t.startswith(strip) else t, 'images': 0})
            elif b.get('type') == 'tool_use' and b['name'] not in HIDDEN:
                if not out or out[-1]['kind'] != 'work': out.append({'kind': 'work', 'steps': []})
                out[-1]['steps'].append(step(b['name'], b.get('input'), 'ok'))
    return out[-last:]
