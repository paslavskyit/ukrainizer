"""Who can translate besides Claude Code: local programs and cloud APIs with a key. One list for translate_llm.py and ЇҐЄ Studio.

  python -I providers.py                      # the list: name, address, which key each one needs (and whether it is set)
  python -I providers.py models  <name>       # models the provider offers (the key from the environment)
  python -I providers.py balance <name>       # money left, where the provider tells it (OpenRouter, DeepSeek)

Keys are read from the environment variable of each provider (ЇҐЄ Studio passes them from its encrypted store).
Prices are dollars per million tokens: Anthropic's are known here, OpenRouter tells its own, for the rest type them in Studio.
"""
import json, os, re, sys, urllib.error, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path: sys.path.insert(0, HERE)  # python -I does not add the script's folder
import ollama_setup as OS_  # noqa: E402

# api: ollama (its own /api/chat), openai (/chat/completions — most of them), anthropic (the official SDK)
CATALOG = {
    'ollama': {'title': 'Ollama', 'kind': 'local', 'api': 'ollama', 'url': OS_.address(), 'env': None,
               'note': 'Модель на вашій відеокарті. Безкоштовно, але слабше за хмарні моделі, особливо в діалогах.'},
    'lmstudio': {'title': 'LM Studio', 'kind': 'local', 'api': 'openai', 'url': 'http://127.0.0.1:1234/v1', 'env': None,
                 'down': 'LM Studio не відповідає: відкрийте LM Studio й увімкніть сервер (вкладка Developer → Start Server), тоді натисніть «Перевірити» ще раз',
                 'note': 'Інша програма для моделей на вашому комп\'ютері. Увімкніть у ній сервер (Developer → Start Server).'},
    'anthropic': {'title': 'Anthropic API (Claude)', 'kind': 'cloud', 'api': 'anthropic', 'url': 'https://api.anthropic.com', 'env': 'ANTHROPIC_API_KEY',
                  'keys': 'platform.claude.com → API keys', 'billing': 'platform.claude.com → Billing', 'model': 'claude-opus-5-5',
                  'note': 'Моделі Claude через ваш ключ: платите за токени. Haiku — найдешевший. Цим самим ключем може працювати й агент.'},
    'openai': {'title': 'OpenAI', 'kind': 'cloud', 'api': 'openai', 'url': 'https://api.openai.com/v1', 'env': 'OPENAI_API_KEY',
               'keys': 'platform.openai.com → API keys', 'billing': 'platform.openai.com → Billing'},
    'gemini': {'title': 'Google Gemini', 'kind': 'cloud', 'api': 'openai', 'url': 'https://generativelanguage.googleapis.com/v1beta/openai', 'env': 'GEMINI_API_KEY',
               'keys': 'aistudio.google.com → Get API key', 'billing': 'aistudio.google.com → Usage', 'rpm': 10,
               'note': 'Має безкоштовну квоту запитів на день. На безкоштовному тарифі Google може вчитися на ваших текстах.'},
    'openrouter': {'title': 'OpenRouter', 'kind': 'cloud', 'api': 'openai', 'url': 'https://openrouter.ai/api/v1', 'env': 'OPENROUTER_API_KEY',
                   'keys': 'openrouter.ai → Keys', 'billing': 'openrouter.ai → Credits', 'balance': 'openrouter',
                   'note': 'Сотні моделей з одним ключем і одним балансом. Ціни й залишок Studio бере в самого OpenRouter.'},
    'groq': {'title': 'Groq', 'kind': 'cloud', 'api': 'openai', 'url': 'https://api.groq.com/openai/v1', 'env': 'GROQ_API_KEY',
             'keys': 'console.groq.com → API Keys', 'billing': 'console.groq.com → Settings → Limits', 'rpm': 25,
             'note': 'Дуже швидкий, має безкоштовну квоту з лімітом токенів на хвилину й на день.'},
    'deepseek': {'title': 'DeepSeek', 'kind': 'cloud', 'api': 'openai', 'url': 'https://api.deepseek.com', 'env': 'DEEPSEEK_API_KEY',
                 'keys': 'platform.deepseek.com → API keys', 'billing': 'platform.deepseek.com → Top up', 'balance': 'deepseek'},
    'mistral': {'title': 'Mistral', 'kind': 'cloud', 'api': 'openai', 'url': 'https://api.mistral.ai/v1', 'env': 'MISTRAL_API_KEY',
                'keys': 'console.mistral.ai → API keys', 'billing': 'console.mistral.ai → Usage'},
    'custom': {'title': 'Свій сервер (API OpenAI)', 'kind': 'cloud', 'api': 'openai', 'url': '', 'env': 'CUSTOM_LLM_API_KEY', 'optional_key': True,
               'note': 'Будь-яка адреса з /chat/completions: vLLM, llama.cpp, Together, Fireworks тощо. Ключ — якщо сервер його просить.'},
}

# Anthropic's own prices, $ per million tokens: input, output (platform.claude.com/docs pricing, checked 2026-12-23)
PRICES = {
    'claude-fable-5-2': (8, 40), 'claude-fable-5-1': (10, 50), 'claude-fable-5': (10, 50),
    'claude-opus-5-6': (4, 20), 'claude-opus-5-5': (4, 20), 'claude-opus-5': (5, 25), 'claude-opus-4-8': (5, 25), 'claude-opus-4-7': (5, 25), 'claude-opus-4-6': (5, 25), 'claude-opus-4-5': (5, 25),
    'claude-sonnet-5-6': (2, 10), 'claude-sonnet-5-5': (2, 10), 'claude-sonnet-5': (2, 10), 'claude-sonnet-4-6': (3, 15),
    'claude-haiku-5-5': (0.1, 0.5), 'claude-haiku-4-5': (1, 5),
}


def by_name(by):
    """The «by» of a llm_usage.jsonl row -> provider name (Ollama runs were logged as «local»)."""
    return 'ollama' if by == 'local' else by


def needs_key(name):
    c = CATALOG[name]; return bool(c['env']) and not c.get('optional_key')


def price(name, model, own=None, listed=None):
    """(input, output) $ per million tokens, or None when not known. own: what the user typed; listed: the provider's own list."""
    if own and own[0] is not None and own[1] is not None: return float(own[0]), float(own[1])
    if CATALOG.get(name, {}).get('kind') == 'local': return 0.0, 0.0
    if name == 'anthropic' and (m := re.sub(r'-\d{8}$', '', str(model))) in PRICES: return PRICES[m]  # claude-haiku-4-5-20251001
    if listed and model in listed: return tuple(listed[model])
    return None


def _get(url, key=None, timeout=20):
    h = {'User-Agent': 'translate-llm'}
    if key: h['Authorization'] = 'Bearer ' + key
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=timeout) as r: return json.load(r)
    except urllib.error.HTTPError as e:
        text = e.read().decode('utf-8', 'replace')[:300]
        if e.code in (401, 403): raise ValueError('Ключ не підходить (сервер відповів ' + str(e.code) + ')') from None
        raise ValueError(f'Сервер відповів {e.code}: {text}') from None
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise ValueError(unreachable(url, e)) from None


def unreachable(url, e):
    """A plain sentence for a server that does not answer (instead of «[WinError 10061] …»)."""
    host = url.split('/')[2] if '//' in url else url; why = getattr(e, 'reason', e)
    if isinstance(why, ConnectionRefusedError) or '10061' in str(why) or 'refused' in str(why).lower():
        local = host.startswith(('127.', 'localhost'))
        return f'Сервер {host} не відповідає' + (': програма з моделлю на цьому комп\'ютері не запущена або в ній вимкнено сервер' if local else '')
    if 'timed out' in str(why): return f'Сервер {host} не відповів вчасно. Перевірте інтернет і спробуйте ще раз'
    return f'Немає зв\'язку з {host}. Перевірте інтернет і адресу сервера ({why})'


def anthropic_client(key, **kw):
    try: import anthropic
    except ImportError: raise ValueError('Немає пакета anthropic: запустіть setup.bat, а встановлену Studio встановіть ще раз') from None
    return anthropic, anthropic.Anthropic(api_key=key, **kw)


def models(name, key=None, url=None):
    """-> ([model ids], {model: (price in, price out)} when the provider tells prices)."""
    c = CATALOG[name]; url = (url or c['url']).rstrip('/')
    if c['api'] == 'ollama':
        ms = OS_.models(url)
        if ms is None: raise ValueError('Ollama не запущено')
        return ms, {}
    if c['api'] == 'anthropic':
        anthropic, cl = anthropic_client(key, max_retries=1, timeout=20)
        try: return [m.id for m in cl.models.list()], {}
        except anthropic.AuthenticationError: raise ValueError('Ключ не підходить') from None
        except anthropic.APIError as e: raise ValueError(f'Anthropic: {getattr(e, "message", e)}') from None
    if not url: raise ValueError('Спершу вкажіть адресу сервера')
    try: d = _get(url + '/models', key)
    except ValueError as e:
        if c.get('down') and 'не відповідає' in str(e): raise ValueError(c['down']) from None
        raise
    ids, prices = [], {}
    for m in (d.get('data') if isinstance(d, dict) else d) or []:
        mid = m.get('id') if isinstance(m, dict) else None
        if not mid: continue
        ids.append(mid.removeprefix('models/'))  # Gemini names them «models/…»
        p = m.get('pricing') or {}
        try: prices[mid] = (float(p['prompt']) * 1e6, float(p['completion']) * 1e6)  # OpenRouter: dollars per token
        except (KeyError, TypeError, ValueError): pass
    return sorted(ids), prices


def balance(name, key):
    """What the provider itself says about the money: {'left', 'used', 'limit', 'currency'} (any may be None), or None when it cannot tell."""
    kind = CATALOG[name].get('balance')
    if kind == 'openrouter':
        d = _get('https://openrouter.ai/api/v1/key', key).get('data') or {}
        out = {'used': d.get('usage'), 'limit': d.get('limit'), 'left': d.get('limit_remaining'), 'currency': 'USD', 'free': d.get('is_free_tier')}
        if out['left'] is None:  # a key without its own limit: the account's credits
            try:
                c = _get('https://openrouter.ai/api/v1/credits', key).get('data') or {}
                if c.get('total_credits') is not None: out['left'] = float(c['total_credits']) - float(c.get('total_usage') or 0)
            except ValueError: pass
        return out
    if kind == 'deepseek':
        d = _get('https://api.deepseek.com/user/balance', key); infos = d.get('balance_infos') or []
        b = next((x for x in infos if x.get('currency') == 'USD'), infos[0] if infos else {})
        return {'left': float(b['total_balance']) if b.get('total_balance') else None, 'used': None, 'limit': None, 'currency': b.get('currency') or 'USD',
                'available': d.get('is_available')}
    return None


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    cmd, name = (sys.argv[1:3] + ['', ''])[:2]
    if cmd in ('models', 'balance') and name in CATALOG:
        key = os.environ.get(CATALOG[name]['env'] or '', '')
        try: print(json.dumps(models(name, key)[0] if cmd == 'models' else balance(name, key), ensure_ascii=False, indent=1))
        except ValueError as e: print(e); return 1
        return 0
    if cmd: print(__doc__); return 1
    for n, c in CATALOG.items():
        env = c['env']; print(f'{n:11} {c["url"] or "(ваша адреса)":55} ' + (f'ключ: {env} ({"є" if os.environ.get(env) else "немає"})' if env else 'без ключа'))
    return 0


if __name__ == '__main__': sys.exit(main())
