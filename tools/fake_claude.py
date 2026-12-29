"""Підставний Claude Code для тестів: говорить тим самим потоком JSON, що й `claude -p --input-format stream-json` (studio/agent.py).

Що робити, каже слово в повідомленні: «питання», «дозвіл», «план», «помічник», «довго», «впади», «ліміт», «вхід», «Зроби паузу»; інакше — коротка відповідь.
Розмову пише в $FAKE_CLAUDE_HOME/.claude/projects/fake/<сесія>.jsonl, як справжній. Не відповідає взагалі, якщо задано $FAKE_CLAUDE_SILENT.
"""
import json, os, queue, sys, threading, time, uuid

sys.stdin.reconfigure(encoding='utf-8'); sys.stdout.reconfigure(encoding='utf-8'); sys.stderr.reconfigure(encoding='utf-8')
arg = lambda k: sys.argv[sys.argv.index(k) + 1] if k in sys.argv else ''
SID, HOME = arg('--resume') or str(uuid.uuid4()), os.environ.get('FAKE_CLAUDE_HOME')
MODEL = {'haiku': 'claude-haiku', 'opus': 'claude-opus', 'default': 'claude-opus'}
model, mode, inbox, answers, cut = arg('--model') or 'default', 'default', queue.Queue(), queue.Queue(), threading.Event()
out = threading.Lock()


def send(**m):
    with out: print(json.dumps({**m, 'session_id': SID}, ensure_ascii=False), flush=True)


def log(role, content):
    if not HOME: return
    d = os.path.join(HOME, '.claude', 'projects', 'fake'); os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, SID + '.jsonl'), 'a', encoding='utf-8') as f:
        f.write(json.dumps({'type': role, 'cwd': os.getcwd(), 'message': {'role': role, 'content': content, **({'model': 'claude-opus', 'usage': {'input_tokens': 21000}} if role == 'assistant' else {})}}, ensure_ascii=False) + '\n')


def event(**e): send(type='stream_event', event=e, parent_tool_use_id=None)


def text(t):
    event(type='message_start'); event(type='content_block_start', index=0, content_block={'type': 'text', 'text': ''})
    for i in range(0, len(t), 12): event(type='content_block_delta', index=0, delta={'type': 'text_delta', 'text': t[i:i + 12]}); time.sleep(.005)
    block({'type': 'text', 'text': t})


def block(b): log('assistant', [b]); send(type='assistant', parent_tool_use_id=None, message={'role': 'assistant', 'content': [b], 'usage': {'input_tokens': 1000, 'cache_read_input_tokens': 20000}})


def tool(name, inp, **ask):
    """One tool call; with ask — only after the host's answer. -> the answer or None"""
    tid, rid, r = 'toolu_' + uuid.uuid4().hex[:8], str(uuid.uuid4()), None; block({'type': 'tool_use', 'id': tid, 'name': name, 'input': inp})
    if ask or name == 'AskUserQuestion':
        send(type='control_request', request_id=rid, request={'subtype': 'can_use_tool', 'tool_name': name, 'input': inp, 'tool_use_id': tid, **ask})
        while (r := answers.get())['request_id'] != rid: pass
        r = r['response']
    no = bool(r and r['behavior'] == 'deny')
    send(type='user', parent_tool_use_id=None, message={'role': 'user', 'content': [{'type': 'tool_result', 'tool_use_id': tid, 'content': r['message'] if no else 'ok', 'is_error': no}]}); return r


def result(**kw): send(type='result', **{'subtype': 'success', 'is_error': False, 'result': '', 'total_cost_usd': .01, **kw})


def init(): send(type='system', subtype='init', model=MODEL.get(model, model), permissionMode=mode)


def turn(content):
    t = content if isinstance(content, str) else ' '.join(b.get('text', '') for b in content); log('user', content); init(); send(type='brand_new_event', data=[1])
    send(type='rate_limit_event', rate_limit_info={'status': 'allowed', 'resetsAt': time.time() + 3600, 'unifiedWindows': {'five_hour': {'utilization': .31, 'resetsAt': time.time() + 3600}, 'seven_day': {'utilization': .64, 'resetsAt': time.time() + 86400}}})
    if t.startswith('Зроби паузу'): text('Почате закінчено, далі не йду.')
    elif 'питання' in t:
        text('Є одне питання.')
        r = tool('AskUserQuestion', {'questions': [{'question': 'Як писати дати?', 'header': 'Дати', 'multiSelect': False, 'options': [{'label': '24 грудня', 'description': 'Словами, як у книжці'}, {'label': '24.12', 'description': 'Коротко, для тісних місць'}]}]})
        text('Без відповіді.' if r['behavior'] == 'deny' else 'Пишу так: **' + '; '.join(r['updatedInput']['answers'].values()) + '**.')
    elif 'дозвіл' in t:
        tool('Read', {'file_path': 'D:/games/units.json'})
        r = tool('Bash', {'command': 'python -I tools/build.py --install', 'description': 'Збирає й установлює мод'}, permission_suggestions=[{'type': 'addRules', 'rules': [{'toolName': 'Bash', 'ruleContent': 'python -I tools/build.py:*'}], 'behavior': 'allow', 'destination': 'localSettings'}])
        text(('Назавжди.' if r.get('updatedPermissions') else 'Мод зібрано.') if r['behavior'] == 'allow' else 'Гаразд: ' + r['message'])
    elif 'план' in t: text('Погоджено.' if tool('ExitPlanMode', {'plan': '## План\n\n1. Глосарій\n2. Переклад'}, permission_suggestions=[])['behavior'] == 'allow' else 'Змінюю план.')
    elif 'помічник' in t:
        x = {'task_id': 'a1', 'description': 'Перекладає b01', 'task_type': 'local_agent'}; send(type='system', subtype='background_tasks_changed', tasks=[x]); send(type='system', subtype='task_started', is_backgrounded=True, **x)
        send(type='system', subtype='task_started', task_id='sub', description='чуже', task_type='local_bash', owned_by_subagent=True); text('Запустив помічника.'); result()
        time.sleep(.2); send(type='system', subtype='task_progress', task_id='a1', description='Читає b01.json', usage={'tool_uses': 3, 'total_tokens': 28000}); cut.wait(float(os.environ.get('FAKE_CLAUDE_HELPER', '1')))
        send(type='system', subtype='background_tasks_changed', tasks=[]); init(); text('Помічник закінчив.')
    elif 'довго' in t:
        event(type='message_start'); event(type='content_block_start', index=0, content_block={'type': 'text', 'text': ''})
        for i in range(2000):
            if cut.wait(.02): log('user', [{'type': 'text', 'text': '[Request interrupted by user]'}]); return result()
            event(type='content_block_delta', index=0, delta={'type': 'text_delta', 'text': f'{i} '})
    elif 'впади' in t: print('Щось зламалося', file=sys.stderr, flush=True); os._exit(3)
    elif 'ліміт' in t or 'вхід' in t:
        if 'ліміт' in t: send(type='rate_limit_event', rate_limit_info={'status': 'rejected', 'resetsAt': time.time() + 3600, 'unifiedWindows': {'five_hour': {'utilization': 1, 'resetsAt': time.time() + 3600}}})
        e, w = ('rate_limit', "You've hit your limit") if 'ліміт' in t else ('authentication_failed', 'Not logged in · Please run /login')
        send(type='assistant', parent_tool_use_id=None, error=e, message={'role': 'assistant', 'content': [{'type': 'text', 'text': w}], 'usage': {}}); return result(is_error=True, result=w)
    else: text(os.environ.get('FAKE_CLAUDE_TEXT') or f'Модель {model}, режим {mode}, знімків {sum(b.get("type") == "image" for b in content) if isinstance(content, list) else 0}.')
    result()


def work():
    while (c := inbox.get()) is not None: turn(c)
    os._exit(0)


threading.Thread(target=work, daemon=True).start()
for line in sys.stdin:
    m = json.loads(line)
    if os.environ.get('FAKE_CLAUDE_SILENT'): continue
    if m['type'] == 'user':
        # Reset in input order so a following interrupt cannot be lost before the worker starts.
        cut.clear()
        inbox.put(m['message']['content'])
    elif m['type'] == 'control_response': answers.put({**m['response'], 'response': m['response'].get('response') or {}})
    elif m['type'] == 'control_request':
        r = m['request']; k = r['subtype']; res = {}
        if k == 'initialize': res = {'account': {'subscriptionType': 'max'}, 'models': [{'value': 'default', 'displayName': 'Default (recommended)', 'description': 'Opus · For complex work', 'resolvedModel': 'claude-opus', 'supportsAutoMode': True}, {'value': 'haiku', 'displayName': 'Haiku', 'description': 'Fast', 'resolvedModel': 'claude-haiku'}]}
        elif k == 'set_model': model = r['model']
        elif k == 'set_permission_mode': mode = r['mode']
        elif k == 'interrupt': cut.set()
        send(type='control_response', response={'subtype': 'success', 'request_id': m['request_id'], 'response': res})
inbox.put(None); threading.Event().wait()
