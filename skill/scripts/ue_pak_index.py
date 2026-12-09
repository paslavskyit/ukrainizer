import struct, sys
sys.stdout.reconfigure(encoding="utf-8")
P = sys.argv[1]
class R:
    def __init__(s, b): s.b=b; s.p=0
    def u8(s): v=s.b[s.p]; s.p+=1; return v
    def u32(s): v=struct.unpack_from('<I',s.b,s.p)[0]; s.p+=4; return v
    def i32(s): v=struct.unpack_from('<i',s.b,s.p)[0]; s.p+=4; return v
    def u64(s): v=struct.unpack_from('<Q',s.b,s.p)[0]; s.p+=8; return v
    def raw(s,n): v=s.b[s.p:s.p+n]; s.p+=n; return v
    def fstr(s):
        n=s.i32()
        if n==0: return ''
        if n<0: v=s.raw(-n*2).decode('utf-16-le'); return v[:-1]
        return s.raw(n)[:-1].decode('utf-8')
f=open(P,'rb'); f.seek(0,2); size=f.tell()
f.seek(size-300); tail=f.read(); i=tail.rfind(struct.pack('<I',0x5A6F12E1))
ioff,isz=struct.unpack_from('<QQ',tail,i+8)
comp_names=[tail[i+44+j*32:i+44+(j+1)*32].split(b'\0')[0].decode() for j in range(5)]
f.seek(ioff); r=R(f.read(isz))
mount=r.fstr(); n=r.u32(); seed=r.u64()
has_phi=r.u32()
if has_phi: r.raw(8+8+20)
has_fdi=r.u32()
fdi_off,fdi_sz=r.u64(),r.u64(); r.raw(20)
esz=r.u32(); enc=r.raw(esz)
def decode(o):
    e=R(enc); e.p=o; flags=e.u32()
    off = e.u32() if flags&(1<<31) else e.u64()
    usz = e.u32() if flags&(1<<30) else e.u64()
    cm=(flags>>23)&0x3f
    csz=usz
    if cm: csz = e.u32() if flags&(1<<29) else e.u64()
    nblocks=(flags>>6)&0xffff
    return dict(off=off,usz=usz,csz=csz,comp=cm,blocks=nblocks,bsize=(flags&0x3f)<<11,enc=bool(flags&(1<<22)))
f.seek(fdi_off); d=R(f.read(fdi_sz))
nd=d.u32(); out=[]
for _ in range(nd):
    dn=d.fstr(); nf=d.u32()
    for _ in range(nf):
        fn=d.fstr(); eo=d.i32(); out.append((mount+dn+fn,eo))
flt = sys.argv[2] if len(sys.argv)>2 else ''
for name,eo in out:
    if flt.lower() in name.lower():
        e=decode(eo); print(name, e, comp_names[e['comp']-1] if e['comp'] else '')
print('total',len(out),'comp',comp_names, file=sys.stderr)
