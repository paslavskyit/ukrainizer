"""Assemble the local WebView document in template order, without a JS bundler."""
from pathlib import Path
import re

HERE = Path(__file__).parent
MARKER = re.compile(r'/\*@([a-z]+\.(?:js|css))\*/')


def page():
    template = (HERE.parent / 'index.html').read_text(encoding='utf8')
    return MARKER.sub(lambda m: (HERE / m[1]).read_text(encoding='utf8'), template)
