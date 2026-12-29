"""Offline, reproducible benchmark. Run from repo:
python -I tools/benchmark_agent_read.py --before /path/to/old/agent_read.py --output /tmp/results.json

The same explicit-version workflow is used for both revisions, without paid APIs.
Each measurement uses a fresh fixture/cache view; timings are wall-clock CLI times.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import re
import statistics
import subprocess
import sys
import tempfile
import time

ROOT=Path(__file__).resolve().parents[1]

def estimate(n): return (n+3)//4

def timing(values):
    a=sorted(values)
    return dict(median_ms=round(statistics.median(a),3),p95_ms=round(a[math.ceil(.95*len(a))-1],3),
                samples_ms=[round(x,3) for x in values])

def synthetic(kind,n):
    places=["Archive","Control room","Workshop","Observation deck","East corridor","Storage"]
    uk=["архів","диспетчерська","майстерня","оглядовий майданчик","східний коридор","склад"]
    if kind=="units":
        return [dict(id=f"quest_{i:05d}",en=f"Check {places[i%6]} before shift {i%17+1}. {{player}}",
                     uk=f"Перевірте: {uk[i%6]} перед зміною №{i%17+1}. {{player}}",
                     speaker=["Operator","Engineer","Guard"][i%3],context=f"Mission {i//12}, checkpoint {i%12}") for i in range(n)]
    if kind=="glossary":
        return [f"| term_{i:04d} — {places[i%6]} | {uk[i%6]} | Уживати в розділі {i%19+1}; не змінювати термін. |\n" for i in range(n)]
    if kind=="notes":
        return [f"- Нотатка {i:04d}: перевірити фразу для локації «{uk[i%6]}». Залишити {{player}} без змін; контекст сцени {i%23+1}.\n" for i in range(n)]
    if kind=="repeated": return ["Однаковий рядок діалогу.\n"]*n
    raise ValueError(kind)

def encoded(kind,data):
    return (json.dumps(data,ensure_ascii=False,indent=2)+"\n").encode() if kind=="units" else "".join(data).encode()

def expected(kind,data,rows=None):
    result=[json.dumps(x,ensure_ascii=False,separators=(",",":"))+"\n" for x in data] if kind=="units" else list(data)
    return result if rows is None else result[rows[0]-1:rows[1]]

def edited(kind,data,fraction):
    new=list(data)
    n=max(1,math.ceil(len(data)*fraction))
    for i in [k*len(data)//n for k in range(n)]:
        new[i]=dict(new[i],uk=new[i]["uk"]+" Підтверджено.") if kind=="units" else new[i].rstrip("\n")+" Уточнено.\n"
    return new

def parse(output,old=None):
    # print adds exactly one newline; remove it (not the newline in the view).
    output=output.replace(b"\r\n",b"\n")
    assert output.endswith(b"\n")
    header,_,body=output[:-1].decode("utf-8").partition("\n")
    mode,version,*_=header.split(" ")
    assert re.fullmatch("[a-f0-9]{24}",version)
    if mode=="FULL":
        lines=body.splitlines(keepends=True)
        assert f"({len(lines)} rows)" in header,(header,len(lines))
        return mode,version,lines
    if mode=="UNCHANGED":
        assert not body
        return mode,version,old
    assert mode=="DELTA" and old is not None,header
    lines=body.splitlines(keepends=True); blocks=[]; at=0
    while at<len(lines):
        m=re.fullmatch(r"@@ old offset (\d+), remove (\d+), insert (\d+) @@\n",lines[at])
        assert m,lines[at]
        pos,remove,insert=map(int,m.groups())
        chunk=lines[at+1:at+1+insert]; assert len(chunk)==insert
        blocks.append((pos,remove,chunk)); at+=1+insert
    state=list(old)
    for pos,remove,values in reversed(blocks): state[pos:pos+remove]=values
    return mode,version,state

def run(script,temp,repeats,legacy):
    env=dict(os.environ,TMPDIR=str(temp),TEMP=str(temp),TMP=str(temp))
    env.pop("YIGEYE_READ_SESSION",None)
    counter=0
    def scope():
        nonlocal counter
        counter+=1
        return f"{counter:032x}"
    def cli(path,session=None,flags=(),version=None):
        e=dict(env)
        if session is not None: e["YIGEYE_READ_SESSION"]=session
        args=[sys.executable,"-I",str(script),str(path),*flags]
        if version is not None: args.extend(("--since",version))
        t=time.perf_counter_ns()
        result=subprocess.run(args,env=e,check=True,capture_output=True)
        return result.stdout.replace(b"\r\n",b"\n"),(time.perf_counter_ns()-t)/1e6,result.stderr
    def raw_cli(path):
        t=time.perf_counter_ns()
        raw=subprocess.check_output([sys.executable,"-I","-c","import pathlib,sys; sys.stdout.buffer.write(pathlib.Path(sys.argv[1]).read_bytes())",str(path)],env=env)
        return raw,(time.perf_counter_ns()-t)/1e6
    def cache_bytes():
        return sum(p.stat().st_size for d in temp.glob("YiGeYe-agent-read-v*") for p in d.rglob("*") if p.is_file())
    results=[]; checks={}
    def record(name,phase,vals,raw_times=(),cache=None):
        modes,outs,full,times=zip(*vals)
        assert len(set(outs))==len(set(full))==1,(name,phase)
        b,f=outs[0],full[0]
        results.append(dict(dataset=name,scenario=phase,output_modes={m:modes.count(m) for m in sorted(set(modes))},
                            stdout_bytes=b,full_stdout_bytes=f,saved_bytes=f-b,saving_pct=round(100*(f-b)/f,4),
                            estimated_tokens=estimate(b),estimated_full_tokens=estimate(f),estimated_saved_tokens=estimate(f)-estimate(b),
                            cli=timing(times),raw_cli=timing(raw_times) if raw_times else None,initial_cache_payload_bytes=cache))
    def matrix(name,kind,n,rows=None,dense=True):
        initial=synthetic(kind,n); sparse=edited(kind,initial,.01)
        shifted=sparse[:]; shifted[3:3]=edited(kind,synthetic(kind,2),1)
        del shifted[len(shifted)//2:len(shifted)//2+3]
        phases=[("FULL",initial),("UNCHANGED",initial),("SPARSE",sparse),("INSERT_DELETE",shifted)]
        if dense: phases.append(("DENSE",edited(kind,shifted,1)))
        vals={k:[] for k,_ in phases}; raw_times=[]; sizes=[]
        flags=() if rows is None else ("--rows",*map(str,rows))
        for i in range(repeats):
            path=temp/(f"{name}_{i}"+(".json" if kind=="units" else ".txt"))
            session=scope(); previous=None; state=None
            for phase,data in phases:
                path.write_bytes(encoded(kind,data))
                size_before=cache_bytes() if phase=="FULL" else 0
                out,ms,_=cli(path,session,flags,previous)
                mode,previous,state=parse(out,state)
                assert state==expected(kind,data,rows),(name,phase,mode)
                if phase=="FULL":
                    assert mode=="FULL"
                    raw,raw_ms=raw_cli(path); assert raw==encoded(kind,data)
                    raw_times.append(raw_ms); sizes.append(cache_bytes()-size_before)
                if phase=="UNCHANGED": assert mode=="UNCHANGED"
                full=len((f"FULL {previous} ({len(state)} rows)\n"+"".join(state)+"\n").encode())
                vals[phase].append((mode,len(out),full,ms))
        for phase in vals: record(name,phase,vals[phase],raw_times,sizes[0])
        print(f"{script.name}: {name} verified",flush=True)
    matrix("units_2000","units",2000)
    matrix("glossary_500","glossary",500)
    matrix("notes_200","notes",200)
    matrix("units_10000_range_80","units",10000,(1,80))
    matrix("units_5000","units",5000,dense=False)
    matrix("units_5001","units",5001,dense=False)
    matrix("notes_8","notes",8)
    # A new range on an already indexed (unchanged) file, but no retained agent context.
    vals={"COLD_RANGE":[],"WARM_OTHER_RANGE":[]}
    data=synthetic("units",10000)
    for i in range(repeats):
        path=temp/f"range_index_{i}.json"; path.write_bytes(encoded("units",data)); s=scope()
        for phase,rows in [("COLD_RANGE",(1,80)),("WARM_OTHER_RANGE",(81,160))]:
            out,ms,_=cli(path,s,("--rows",*map(str,rows)))
            mode,v,state=parse(out)
            assert mode=="FULL" and state==expected("units",data,rows)
            vals[phase].append((mode,len(out),len(out),ms))
    for phase in vals: record("units_10000_cross_range",phase,vals[phase])
    # Same pathological input, three independent observations; preserve exact reconstruction.
    repeated=synthetic("repeated",5000); changed=repeated[:]; changed[2500]="Один змінений рядок.\n"
    vals={"FULL":[],"SPARSE":[]}
    for i in range(3):
        path=temp/f"repeated_{i}.txt"; s=scope(); path.write_bytes(encoded("repeated",repeated))
        out,ms,_=cli(path,s); mode,v,state=parse(out)
        vals["FULL"].append((mode,len(out),len(out),ms))
        path.write_bytes(encoded("repeated",changed)); out,ms,_=cli(path,s,version=v)
        mode,v,state=parse(out,state); assert state==changed
        full=len((f"FULL {v} ({len(state)} rows)\n"+"".join(state)+"\n").encode())
        vals["SPARSE"].append((mode,len(out),full,ms))
    for phase in vals: record("repeated_5000",phase,vals[phase])
    # Compact and pretty translation dictionaries: canonical object-per-row in new version.
    obj={x["id"]:x["uk"] for x in synthetic("units",1000)}
    obj2=dict(obj); obj2["quest_00500"]+=" Уточнено."
    for indent,label in [(None,"compact"),(2,"pretty")]:
        vals={"FULL":[],"SPARSE":[]}
        for i in range(repeats):
            path=temp/f"mapping_{label}_{i}.json"; s=scope(); old=None; v=None
            for phase,data in [("FULL",obj),("SPARSE",obj2)]:
                path.write_bytes((json.dumps(data,ensure_ascii=False,indent=indent)+"\n").encode())
                out,ms,_=cli(path,s,version=v); mode,v,old=parse(out,old)
                if legacy: assert json.loads("".join(old))==data
                else: assert {k:v for line in old for k,v in json.loads(line).items()}==data
                full=len((f"FULL {v} ({len(old)} rows)\n"+"".join(old)+"\n").encode())
                vals[phase].append((mode,len(out),full,ms))
        for phase in vals: record("mapping_"+label,phase,vals[phase])
    # Parallel independent and shared-launch contexts (no implicit version on first read).
    path=temp/"parallel.json"; a=synthetic("units",1000); b=edited("units",a,.01)
    sessions=[scope() for _ in range(4)]; versions=[None]*4; states=[None]*4
    phases=[]
    with ThreadPoolExecutor(max_workers=4) as pool:
        for phase,data in [("initial",a),("unchanged",a),("change",b),("unchanged_after",b)]:
            path.write_bytes(encoded("units",data)); t=time.perf_counter_ns()
            outs=list(pool.map(lambda i:cli(path,sessions[i],version=versions[i]),range(4)))
            modes=[]
            for i,(out,ms,_) in enumerate(outs):
                mode,versions[i],states[i]=parse(out,states[i]); assert states[i]==expected("units",data)
                modes.append(mode)
            phases.append(dict(phase=phase,modes=modes,stdout_bytes=sum(len(x[0]) for x in outs),
                               wall_ms=round((time.perf_counter_ns()-t)/1e6,3)))
        s=scope(); path.write_bytes(encoded("units",a)); out,_,_=cli(path,s)
        _,v,old=parse(out)
        newcomer,_,_=cli(path,s); mode=parse(newcomer)[0]
        checks["new_agent_without_previous_view"]=mode
        if not legacy: assert mode=="FULL"
        path.write_bytes(encoded("units",b)); outs=list(pool.map(lambda _:cli(path,s,version=v),range(4)))
        modes=[]
        for out,_,_ in outs:
            mode,_,state=parse(out,old); assert state==expected("units",b); modes.append(mode)
        checks["shared_scope_explicit_parallel"]=modes
        if not legacy: assert modes==["DELTA"]*4
        path.write_bytes(encoded("units",edited("units",b,.02)))
        out,_,_=cli(path,s,version=v); mode,_,_=parse(out,old)
        checks["older_version_after_newer_reads"]=mode
        if not legacy: assert mode=="DELTA"
        out,_,_=cli(path,s,flags=("--full",)); assert parse(out)[0]=="FULL"
    checks["four_independent_agents"]=phases
    if not legacy:
        out,_,stderr=cli(path,flags=("--stats",)); stats=json.loads(stderr)
        assert stats["stdout_bytes"]==len(out) and stats["saved_bytes"]==0
        v=parse(out)[1]; out,_,stderr=cli(path,flags=("--stats",),version=v); stats=json.loads(stderr)
        assert stats["stdout_bytes"]==len(out) and stats["saved_bytes"]>0
        checks["stats"]=stats
    return dict(script_sha256=hashlib.sha256(script.read_bytes()).hexdigest(),records=results,checks=checks)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--repo",type=Path,default=ROOT)
    p.add_argument("--target",type=Path,help="Override current script")
    p.add_argument("--before",type=Path,help="Original v1/v2 script for paired comparison")
    p.add_argument("--repeats",type=int,default=7)
    p.add_argument("--output",type=Path,default=Path("agent_read_benchmark.json"))
    args=p.parse_args()
    if args.repeats<3: p.error("use at least three repeats")
    target=(args.target or args.repo/"skill/scripts/agent_read.py").resolve()
    result=dict(python=sys.version,platform=platform.platform(),repeats=args.repeats,
                baseline="normalized FULL stdout; raw CLI is direct bytes",token_estimator="ceil(UTF-8 bytes/4), not a model tokenizer")
    for label,script,legacy in ([("before",args.before.resolve(),True)] if args.before else [])+[("after",target,False)]:
        with tempfile.TemporaryDirectory(prefix="agent_read_bench_") as temp:
            result[label]=run(script,Path(temp),args.repeats,legacy)
    args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print("PASS:",args.output)
if __name__=="__main__": main()
