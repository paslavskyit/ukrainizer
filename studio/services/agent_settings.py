"""AgentSettingsService operations for Studio."""
from agents import codex as CX
import os, time
import pipeline as PL
import where as WHERE


class AgentSettingsService:
    def __init__(self, app):
        self.app = app

    def active_agent(self):
        return 'codex' if (self.app.prov_raw().get('agent') or {}).get('provider') == 'codex' else 'claude'

    def once_client(self, directory):
        if self.app.active_agent() == 'codex':
            return CX.Once(directory, WHERE.settings().get('codex_model') or '')
        return self.app.ClaudeOnce()

    def agent_info(self):
        if self.app.active_agent() == 'codex':
            return {'provider': 'codex', 'auth': 'account', 'key': False, 'tail': '', 'how': 'ChatGPT',
                    'signed': self.app.cached('codex_status', int(time.time() // 60), CX.status) == 'chatgpt'}
        k = self.app.prov_key('anthropic'); auth = 'key' if k and (self.app.prov_raw().get('agent') or {}).get('auth') == 'key' else 'account'
        return {'provider': 'claude', 'auth': auth, 'key': bool(k), 'tail': k[-4:] if k else '', 'signed': self.app.AGENT_SEEN.get('signed'), 'how': self.app.AGENT_SEEN.get('how', '')}

    def agent_set(self, body):
        """«Агент» in the settings: auth account / key, and a new key at once if there was none."""
        if 'provider' in body:
            selected = body['provider']
            if selected not in ('claude', 'codex'): raise ValueError('Невідомий агент')
            if selected == 'codex': CX.command()
            with self.app.CHAT_LOCK, self.app.PROV_LOCK:
                if selected != self.app.active_agent():
                    if any(self.app.ai_open(t) for t in list(self.app.TERMS.values())) or any(x.get('on') for x in self.app.REVIEW.values()):
                        raise ValueError('Спершу завершіть поточну відповідь, перевірку або термінал агента.')
                    for pid, t in list(self.app.TERMS.items()):
                        if t.alive: t.stop()
                        self.app.TERMS.pop(pid, None)
                    raw = self.app.prov_raw()
                    raw.setdefault('agent', {})['provider'] = selected
                    PL.save(self.app.PROV_FILE, raw)
            return self.app.providers_info()
        if self.app.active_agent() != 'claude': raise ValueError('Спочатку виберіть Claude Code')
        auth = body.get('auth')
        if auth not in ('account', 'key'): raise ValueError('Невідомий вибір')
        with self.app.PROV_LOCK:
            if body.get('key'): self.app.providers_set({'name': 'anthropic', 'key': body['key']})
            if auth == 'key' and not self.app.prov_key('anthropic'): raise ValueError('Спершу вставте ключ API')
            PL.save(self.app.PROV_FILE, {**self.app.prov_raw(), 'agent': {'auth': auth, 'provider': 'claude'}})
        return self.app.providers_info()

    def agent_migrate(self):
        """claude_pay.json of 0.16 and older -> providers.json. A different key already set for the provider stays; then the old file is kept beside as .old."""
        r = self.app.jload(self.app.PAY_FILE, {}) or {}
        if not os.path.isfile(self.app.PAY_FILE): return
        with self.app.PROV_LOCK:
            raw = self.app.prov_raw(); e = raw.setdefault('anthropic', {}); own = e.get('key'); k = r.get('key')
            if k and not own: e['key'] = k
            if k and r.get('mode') == 'api': raw['agent'] = {'auth': 'key'}
            PL.save(self.app.PROV_FILE, raw)
        same = lambda: self.app._dpapi(bytes.fromhex(k), False) == self.app._dpapi(bytes.fromhex(own), False)
        try: lost = bool(k and own) and not same()
        except (ValueError, OSError): lost = True
        os.replace(self.app.PAY_FILE, self.app.PAY_FILE + '.old') if lost else os.remove(self.app.PAY_FILE)

    def claude_env(self, account=False):
        """Environment for every Claude that Studio starts. With the key: it goes in ANTHROPIC_API_KEY (it outranks the sign-in);
        with the account: a key left in Windows' variables is taken out, so the choice on the page is what works."""
        from agents.isolation import agent_env
        env = agent_env()
        if not account and self.app.agent_info()['auth'] == 'key': env['ANTHROPIC_API_KEY'] = self.app.prov_key('anthropic')
        return env
