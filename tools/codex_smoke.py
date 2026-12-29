"""Offline by default. --live sends one short source line through ChatGPT."""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'studio'))
from agents import codex


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('project', type=Path)
    parser.add_argument('--live', action='store_true')
    args = parser.parse_args()
    folder = args.project.resolve(strict=True)
    rows = json.loads((folder / 'units.json').read_text(encoding='utf-8-sig'))
    text = next(r['en'] for r in rows if isinstance(r.get('en'), str)
                and 6 <= len(r['en']) <= 60 and r['en'].isalpha() and r['en'].isascii())
    if not args.live:
        codex.command = lambda: [sys.executable, '-I', str(ROOT / 'tools' / 'fake_codex.py')]
    client = codex.Once(str(folder))
    answer = client.ask([{'content': 'Translate only this word to Ukrainian as JSON {"uk":"..."}. Input: '+json.dumps(text)}])
    assert json.loads(answer)['uk'].strip()
    print('OK', 'live' if args.live else 'offline', folder.name, len(rows), 'rows', client.tin, client.tokens)


if __name__ == '__main__':
    main()
