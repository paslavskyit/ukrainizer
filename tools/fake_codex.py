"""Offline Codex app-server for Studio tests. No credentials, files or network."""
import json
import os
import sys

sys.stdin.reconfigure(encoding='utf8')
sys.stdout.reconfigure(encoding='utf8')
assert sys.argv[1:] == ['app-server', '--forced-login-method', 'chatgpt']
assert not {'ANTHROPIC_API_KEY', 'OPENAI_API_KEY', 'CODEX_API_KEY'}.intersection(os.environ)
thread = '0196f801-1111-4444-9999-111111111111'


def send(**msg):
    print(json.dumps(msg), flush=True)


def event(method, **data):
    send(method=method, params=dict(threadId=thread, **data))


def finish(text):
    event('item/agentMessage/delta', itemId='m', delta=text[:3])
    event('item/completed', item=dict(id='m', type='agentMessage', text=text))
    event('thread/tokenUsage/updated', tokenUsage=dict(last=dict(totalTokens=40), total=dict(inputTokens=31, outputTokens=9)))
    event('turn/completed', turn=dict(id='t', status='completed'))


for line in sys.stdin:
    msg = json.loads(line)
    method = msg.get('method')
    if method == 'initialized': continue
    rid = msg['id']
    p = msg.get('params', {})
    if not method:
        if rid == 'approve':
            assert msg['result']['decision'] == 'accept'
            finish('Дозвіл отримано')
        elif rid == 'ask':
            assert msg['result']['answers']['q']['answers'] == ['Так']
            finish('Відповідь отримано')
        continue
    if method == 'initialize':
        send(id=rid, result=dict(userAgent='fake'))
    elif method == 'account/read':
        send(id=rid, result=dict(account=dict(type='chatgpt')))
    elif method in ('thread/start','thread/resume'):
        assert p['modelProvider'] == 'openai'
        if method == 'thread/resume': assert p['threadId'] == thread
        if p.get('ephemeral'): assert p['sandbox'] == 'read-only' and p['approvalPolicy'] == 'never'
        else: assert p['sandbox'] == 'workspace-write' and p['approvalPolicy'] in ('on-request', 'untrusted')
        send(id=rid, result=dict(thread=dict(id=thread), model='test-codex'))
    elif method == 'model/list':
        send(id=rid, result=dict(data=[dict(model='test-codex', displayName='Test Codex')]))
    elif method == 'turn/start':
        assert p['threadId'] == thread
        send(id=rid, result=dict(turn=dict(id='t')))
        event('turn/started', turn=dict(id='t'))
        text = p['input'][0]['text']
        if text == 'approve':
            send(id='approve', method='item/commandExecution/requestApproval', params=dict(command='example', cwd=os.getcwd()))
        elif text == 'question':
            send(id='ask', method='item/tool/requestUserInput', params=dict(questions=[dict(id='q', question='Згодні?')]))
        elif text != 'wait':
            finish('{"uk":"Готово"}')
    elif method == 'turn/interrupt':
        send(id=rid, result={})
        event('turn/completed', turn=dict(id='t', status='interrupted'))
    else:
        send(id=rid, error=dict(code=-32601, message=method))
