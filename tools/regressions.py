"""Local safety, process lease, translation memory and cache regression tests."""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import test_profile
sys.path.insert(0, str(ROOT / 'studio'))
import studio as app
from agents.isolation import clean_env, check_codex_folder
from services import memory


def must_reject(call):
    try: call()
    except ValueError: return
    raise AssertionError('request should have been rejected')


def check(folder):
    with patch.dict(os.environ, {'OPENAI_API_KEY':'fake', 'GITHUB_TOKEN':'fake', 'DB_PASSWORD':'fake'}):
        assert not {'OPENAI_API_KEY','GITHUB_TOKEN','DB_PASSWORD'} & clean_env().keys()
    path = folder/'sample.txt'
    path.write_text('sample')
    cmd = [sys.executable, '-I', str(ROOT/'skill/scripts/agent_read.py'), str(path)]
    env = dict(os.environ, TEMP=str(folder), TMP=str(folder), YIGEYE_READ_SESSION='a'*32)
    assert subprocess.check_output(cmd, env=env).startswith(b'FULL ')
    assert subprocess.check_output(cmd, env=env).startswith(b'UNCHANGED ')
    assert subprocess.check_output(cmd+['--full'], env=env).startswith(b'FULL ')
    assert subprocess.check_output(cmd, env=dict(env,YIGEYE_READ_SESSION='b'*32)).startswith(b'FULL ')
    assert app.folder_trusted(str(folder))
    (folder/'.mcp.json').write_text('{}')
    must_reject(lambda: check_codex_folder(folder))
    assert not app.folder_trusted(str(folder))
    # Confirm Windows releases the process lease both on normal exit and on exceptions.
    with app.billing.process_limit(folder, 'custom', True):
        child = subprocess.run([sys.executable, '-I', __file__, '--probe', str(folder)])
        assert child.returncode == 27
        with app.billing.process_limit(folder, 'other', True): pass
    with app.billing.process_limit(folder, 'custom', True): pass
    with patch.object(app,'active_agent',return_value='claude'), patch.object(app,'agent_info',return_value={'auth':'key'}), patch.object(app,'prov_cfg',return_value={'budget_tokens':1}):
        must_reject(app._conversations_service.guard_interactive)

    client = SimpleNamespace(tin=100, by='codex', model='test')
    key = memory.request_key('A', client, ['same'], ['speaker A'])
    memory.remember(key, 'Вітаю', client)
    assert memory.reuse(key) == 'Вітаю'
    assert memory.report('A') == {'hits':1, 'estimated':100}
    assert memory.reuse(memory.request_key('A', client, ['same'], ['speaker B'])) is None
    assert memory.reuse(memory.request_key('B', client, ['same'], ['speaker A'])) is None
    with patch.object(memory.time, 'monotonic', return_value=1e12):
        assert memory.reuse(key) is None

    def game(name, uk, speaker):
        d = folder / name
        d.mkdir()
        (d/'units.json').write_text(json.dumps([dict(id='x', en='Ready', speaker=speaker)]))
        (d/'translation_uk.json').write_text(json.dumps(dict(x=uk)))
        return str(d)
    dirs = [game('A_UA','','Alex'),game('B_UA','Готовий','Alex'),game('C_UA','Готова','Maria')]
    with patch.object(app,'project_dirs',return_value=dirs), patch.object(app,'load_project',return_value={'dir':dirs[0]}):
        hits = memory.suggest(app,'A_UA','x')
        assert [x['uk'] for x in hits] == ['Готовий'], hits
        (Path(dirs[1])/'translation_uk.json').write_text('{"x":""}')
        assert memory.suggest(app,'A_UA','x') == []

    usage = app.TL
    cl = usage.Client('custom','m',url='http://127.0.0.1',key='',budget_tokens=10)
    with patch.object(cl, 'post') as post:
        try: cl.ask([dict(role='user', content='Test')])
        except usage.Budget: pass
        else: raise AssertionError('insufficient budget')
        post.assert_not_called()
    with tempfile.TemporaryDirectory() as work:
        cl = usage.Client('custom','m',url='http://127.0.0.1',key='',budget_tokens=4000)
        with patch.object(cl, 'post', return_value={'usage':{'prompt_tokens':100,'completion_tokens':20,
                    'prompt_tokens_details':{'cached_tokens':60}}}) as post:
            cl.ask([dict(role='user',content='Test')])
            assert 0 < post.call_args.args[1]['max_tokens'] < 4000
        usage.log_usage(cl,work,'row',[])
        assert json.loads(Path(usage.usage_path(work)).read_text(encoding='utf8'))['cached']==60


if __name__ == '__main__':
    if '--probe' in sys.argv:
        try:
            with app.billing.process_limit(sys.argv[-1], 'custom', True): pass
        except ValueError: sys.exit(27)
        sys.exit(1)
    with tempfile.TemporaryDirectory() as d: check(Path(d))
    print("OK")
