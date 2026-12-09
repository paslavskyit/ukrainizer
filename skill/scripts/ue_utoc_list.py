import struct, sys
sys.stdout.reconfigure(encoding="utf-8")
P=sys.argv[1]
b=open(P,'rb').read()
assert b[:16]==b'-==--==--==--==-'
ver=b[16]
(hsz,n,nblk,blksz,ncm,cmlen,cbs,dirsz,parts)=struct.unpack_from('<IIIIIIIII',b,20)
cid=struct.unpack_from('<Q',b,56)[0]
flags=b[80]
nseeds=struct.unpack_from('<I',b,84)[0]
psize=struct.unpack_from('<Q',b,88)[0]
nnoph=struct.unpack_from('<I',b,96)[0]
print('ver',ver,'entries',n,'flags',flags,'blocksize',cbs,'dirsz',dirsz,'seeds',nseeds,'noph',nnoph,file=sys.stderr)
p=hsz
chunkids=b[p:p+12*n]; p+=12*n
offlen=b[p:p+10*n]; p+=10*n
p+=4*nseeds
p+=4*nnoph
blocks=b[p:p+12*nblk]; p+=12*nblk
cms=[b[p+i*cmlen:p+(i+1)*cmlen].split(b'\0')[0].decode() for i in range(ncm)]; p+=ncm*cmlen
print('compression',cms,file=sys.stderr)
if flags&4:
    hs=struct.unpack_from('<I',b,p)[0]; p+=4; p+=hs*2; p+=20*nblk
d=b[p:p+dirsz]
q=0
def u32():
    global q; v=struct.unpack_from('<I',d,q)[0]; q+=4; return v
def fstr():
    global q; L=struct.unpack_from('<i',d,q)[0]; q+=4
    if L==0: return ''
    if L<0: s=d[q:q-2*L].decode('utf-16-le'); q+=-2*L; return s[:-1]
    s=d[q:q+L]; q+=L; return s[:-1].decode('utf-8','replace')
mount=fstr()
dirs=[(u32(),u32(),u32(),u32()) for _ in range(u32())]
files=[(u32(),u32(),u32()) for _ in range(u32())]
strs=[fstr() for _ in range(u32())]
NONE=0xffffffff
def offl(i):
    x=offlen[i*10:i*10+10]
    off=int.from_bytes(x[0:5],'big'); ln=int.from_bytes(x[5:10],'big'); return off,ln
out=[]
def walk(di,path):
    name,child,sib,ff=dirs[di]
    if name!=NONE: path=path+strs[name]+'/'
    f=ff
    while f!=NONE:
        fn,nx,ud=files[f]; out.append((path+strs[fn],ud)); f=nx
    c=child
    while c!=NONE:
        walk(c,path); c=dirs[c][2]
walk(0,mount)
for path,ud in out:
    o,l=offl(ud); print(path,ud,o,l)
