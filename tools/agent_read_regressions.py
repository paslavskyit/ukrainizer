"""Portable, offline regression suite for agent_read. Run with python -I."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import random
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(Path(__file__).resolve().parent))
from benchmark_agent_read import parse, synthetic, expected, edited, encoded


def check(folder):
    folder=Path(folder)
    folder.mkdir(parents=True,exist_ok=True)
    env=dict(os.environ,TMPDIR=str(folder),TEMP=str(folder),TMP=str(folder),YIGEYE_READ_SESSION='a'*32)
    script=ROOT/'skill/scripts/agent_read.py'
    def cli(path,*flags):
        result=subprocess.run([sys.executable,'-I',str(script),str(path),*flags],env=env,capture_output=True,check=True)
        return result.stdout.replace(b'\r\n',b'\n'),result.stderr
    def read(path,old=None,*flags):
        return parse(cli(path,*flags)[0],old)
    path=folder/'sample.txt'; path.write_text('sample',encoding='utf8')
    mode,v,old=read(path); assert mode=='FULL'
    # Same launch identity does NOT imply same context.
    assert read(path)[0]=='FULL'
    assert read(path,old,'--since',v)[0]=='UNCHANGED'
    assert read(path,None,'--since',v,'--full')[0]=='FULL'
    # Same size + mtime, different bytes: a cached stat alone is not authoritative.
    stamp=path.stat()
    path.write_text('change',encoding='utf8'); os.utime(path,ns=(stamp.st_atime_ns,stamp.st_mtime_ns))
    assert read(path,old,'--since',v)[2]==['change']
    # State and protocol byte accounting are independent of provider billing.
    out,stderr=cli(path,'--stats')
    stats=json.loads(stderr); assert stats['stdout_bytes']==len(out) and stats['saved_bytes']==0
    ver=parse(out)[1]; out,stderr=cli(path,'--since',ver,'--stats')
    stats=json.loads(stderr); assert stats['stdout_bytes']==len(out) and stats['saved_bytes']>0

    path=folder/'units.json'; data=synthetic('units',5001)
    path.write_bytes(encoded('units',data)); _,v,old=read(path)
    b=edited('units',data,.01); path.write_bytes(encoded('units',b))
    with ThreadPoolExecutor(max_workers=4) as pool:
        answers=list(pool.map(lambda _:read(path,old,'--since',v),range(4)))
    assert all(mode=='DELTA' and state==expected('units',b) for mode,_,state in answers)
    c=b[:]; c[2:2]=synthetic('units',2); del c[100:104]
    path.write_bytes(encoded('units',c))
    # Older retained version works after multiple other reads.
    mode,vc,state=read(path,old,'--since',v)
    assert mode=='DELTA' and state==expected('units',c)
    # Corrupt the old snapshot, not the current source; changed read falls back to FULL.
    snapshots=list((folder/'YiGeYe-agent-read-v3'/'views').rglob(v+'.bin'))
    assert len(snapshots)==1
    snapshots[0].write_bytes(b'broken')
    mode,_,state=read(path,old,'--since',v)
    assert mode=='FULL' and state==expected('units',c)
    # Cache eviction doesn't change correctness.
    assert read(path,None,'--since','0'*24)[0]=='FULL'

    # Index/range: cold, another range, edit outside range, edit inside range.
    path=folder/'ranged.json'; data=synthetic('units',10000)
    path.write_bytes(encoded('units',data))
    _,v,old=read(path,None,'--rows','1','80')
    assert old==expected('units',data,(1,80))
    _,_,other=read(path,None,'--rows','81','160')
    assert other==expected('units',data,(81,160))
    data[-1]=dict(data[-1],uk='outside'); path.write_bytes(encoded('units',data))
    assert read(path,old,'--rows','1','80','--since',v)[0]=='UNCHANGED'
    data[20]=dict(data[20],uk='inside'); path.write_bytes(encoded('units',data))
    mode,_,state=read(path,old,'--rows','1','80','--since',v)
    assert mode=='DELTA' and state==expected('units',data,(1,80))
    # Broken index or malformed JSON must not masquerade as a valid view.
    for index in (folder/'YiGeYe-agent-read-v3'/'indices').glob('*'): index.write_bytes(b'bad')
    assert read(path,None,'--rows','81','160')[2]==expected('units',data,(81,160))
    path.write_text('[{"x":1},]',encoding='utf8')
    assert subprocess.run([sys.executable,'-I',str(script),str(path),'--rows','1','1'],env=env,capture_output=True).returncode!=0

    # Maps: canonical formatting, nested values, escaped punctuation and duplicate keys.
    path=folder/'translation_uk.json'; obj={str(i):f'Привіт {i}' for i in range(1000)}
    obj['special']={'s':'escaped "},] \\ \u2028 text','empty':[]}
    path.write_bytes(json.dumps(obj,ensure_ascii=False).encode())
    _,v,old=read(path)
    assert {k:v for line in old for k,v in json.loads(line).items()}==obj
    path.write_bytes(json.dumps(obj,ensure_ascii=False,indent=2).encode())
    assert read(path,old,'--since',v)[0]=='UNCHANGED'
    obj['500']+='!'; path.write_bytes(json.dumps(obj,ensure_ascii=False).encode())
    mode,_,state=read(path,old,'--since',v)
    assert mode=='DELTA' and {k:v for line in state for k,v in json.loads(line).items()}==obj
    path.write_text('{"a":1,"a":2,"b":3}',encoding='utf8')
    assert read(path,None,'--rows','1','1')[2]==['{"a":2}\n']

    # High-duplication rows and random edit/insert/delete combinations.
    path=folder/'repeated.txt'; a=['same\n']*5000
    path.write_bytes(''.join(a).encode()); _,v,old=read(path)
    a[2500]='different\n'; path.write_bytes(''.join(a).encode())
    mode,v,old=read(path,old,'--since',v); assert mode=='DELTA' and old==a
    rng=random.Random(2026)
    for _ in range(12):
        at=rng.randrange(len(a)); a[at:at+rng.randrange(4)]=[f'entry {rng.randrange(5)}\n']*rng.randrange(4)
        path.write_bytes(''.join(a).encode()); _,v,old=read(path,old,'--since',v)
        assert old==a
    # The diff algorithm must reconstruct arbitrary edits even when its complexity
    # guard skips SequenceMatcher; no timing assertion on shared CI machines.
    sys.path.insert(0,str(ROOT/'skill/scripts'))
    import agent_read
    rng=random.Random(2718)
    for _ in range(200):
        before=[f'{rng.randrange(8)}\n' for _ in range(rng.randrange(60))]
        after=before[:]
        for _ in range(rng.randrange(10)):
            at=rng.randrange(len(after)+1)
            after[at:at+rng.randrange(5)]=[f'{rng.randrange(8)}\n']*rng.randrange(5)
        delta=agent_read.changes([agent_read.digest(x.encode()) for x in before],
                                 [agent_read.digest(x.encode()) for x in after],after)
        output=('DELTA '+'0'*24+' (zero-based offsets in previous view)\n'+delta+'\n').encode()
        assert parse(output,before)[2]==after
    before=['a\n','b\n']*2500; after=['b\n','a\n']*2500
    delta=agent_read.changes([agent_read.digest(x.encode()) for x in before],
                             [agent_read.digest(x.encode()) for x in after],after)
    assert parse(('DELTA '+'0'*24+' (zero-based offsets in previous view)\n'+delta+'\n').encode(),before)[2]==after

    # Retention is bounded per view; stale readers receive a safe full snapshot.
    path=folder/'retention.txt'; path.write_bytes(b'base\n'*20)
    _,first,old=read(path)
    for i in range(agent_read.MAX_VERSIONS+2):
        path.write_bytes(b'base\n'*20+f'{i}\n'.encode())
        read(path)
    assert read(path,old,'--since',first)[0]=='FULL'
    print('agent_read regressions: OK')


if __name__=='__main__':
    with tempfile.TemporaryDirectory() as d: check(Path(d))
