"""Process boundaries shared by chat, terminal and project builds."""
import os
import re
from pathlib import Path


def clean_env():
    sensitive = re.compile(r'(?:^|_)(?:API_?KEY|TOKEN|PASSWORD|SECRET|PRIVATE_KEY|ACCESS_KEY_ID|AUTH_TOKEN)$', re.I)
    return {k: v for k, v in os.environ.items() if not sensitive.search(k)
            and k.upper() not in ('OPENAI_BASE_URL', 'ANTHROPIC_BASE_URL', 'CODEX_THREAD_ID',
                                  'CLAUDE_CODE_OAUTH_TOKEN', 'GITHUB_TOKEN', 'SSH_AUTH_SOCK')}


def check_codex_folder(folder):
    root = Path(folder)
    for name in ('.codex', '.agents', '.mcp.json'):
        if os.path.lexists(root / name):
            raise ValueError(f'У проєкті є власні налаштування агента ({name}). Перевірте їх і приберіть перед запуском Codex.')


def agent_env():
    # A process launch can contain multiple independent agent contexts.
    return {k:v for k,v in clean_env().items() if k != 'YIGEYE_READ_SESSION'}
