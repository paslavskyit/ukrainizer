"""Claude Code hook for sessions that ЇҐЄ Studio starts (it passes --settings <project>/studio_hooks.json).

    python -I claude_hook.py <project dir>      (event JSON from Claude Code on stdin)

Every event -> <project>/claude_status.json, so Studio shows exactly what Claude is doing: working, waiting for
the user, done. At session start (and after /compact) Claude gets <project>/studio_brief.md, the project state
Studio wrote just before starting the session. Never fails the session: any error is swallowed, exit code 0.
"""
import json, os, sys, time


def main():
    d = sys.argv[1]
    ev = json.loads(sys.stdin.buffer.read() or b'{}')
    name = ev.get('hook_event_name', '')
    st = {'event': name, 't': time.time(), 'session': ev.get('session_id'), 'transcript': ev.get('transcript_path'),
          'message': ev.get('message', ''), 'source': ev.get('source', '')}
    tmp = os.path.join(d, f'claude_status.json.{os.getpid()}.tmp')
    with open(tmp, 'w', encoding='utf-8') as f: json.dump(st, f, ensure_ascii=False)
    for _ in range(20):  # Studio may be reading it right now
        try: os.replace(tmp, os.path.join(d, 'claude_status.json')); break
        except PermissionError: time.sleep(0.05)
    else: os.remove(tmp)
    brief = os.path.join(d, 'studio_brief.md')
    if name == 'SessionStart' and os.path.exists(brief):
        text = open(brief, encoding='utf-8').read()
        print(json.dumps({'hookSpecificOutput': {'hookEventName': 'SessionStart', 'additionalContext': text}}))


if __name__ == '__main__':
    try: main()
    except Exception: pass
