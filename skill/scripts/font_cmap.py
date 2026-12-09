import struct,sys,glob,os
sys.stdout.reconfigure(encoding="utf-8")
def cmap(path):
    b=open(path,'rb').read()
    if b[:4]==b'ttcf': b0=struct.unpack_from('>I',b,12)[0]
    else: b0=0
    n=struct.unpack_from('>H',b,b0+4)[0]
    tabs={b[b0+12+16*i:b0+16+16*i].decode('latin1'):struct.unpack_from('>II',b,b0+20+16*i) for i in range(n)}
    off=tabs['cmap'][0]; nt=struct.unpack_from('>H',b,off+2)[0]
    cps=set()
    for i in range(nt):
        pid,eid,so=struct.unpack_from('>HHI',b,off+4+8*i); s=off+so
        fmt=struct.unpack_from('>H',b,s)[0]
        if fmt==4:
            seg=struct.unpack_from('>H',b,s+6)[0]//2
            ends=struct.unpack_from('>%dH'%seg,b,s+14); starts=struct.unpack_from('>%dH'%seg,b,s+16+2*seg)
            for a,e in zip(starts,ends): cps.update(range(a,e+1))
        elif fmt==12:
            ng=struct.unpack_from('>I',b,s+12)[0]
            for g in range(ng):
                a,e,_=struct.unpack_from('>III',b,s+16+12*g); cps.update(range(a,e+1))
    return cps
for f in sorted(glob.glob(sys.argv[1],recursive=True)):
    try:
        cm=cmap(f)
        ru=all(ord(c) in cm for c in 'АБВЖЫЭЁабвжыэё')
        uk=[c for c in 'ІЇЄҐіїєґ’' if ord(c) not in cm]
        print(os.path.basename(f),'RU' if ru else '--','UK missing:',''.join(uk))
    except Exception as e: print(os.path.basename(f),'ERR',e)
