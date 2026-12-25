"""End-to-end: the camera's own code creates a new photo file (2BCF8), writes the JPEG (F3A30), then the ring data is appended
with a second F3A30 before the close (F1EF8).  Real file system code of the firmware on a synthetic card."""
import struct, hashlib
import os, sys; ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); os.chdir(ROOT); os.makedirs('work/test', exist_ok=True); sys.dont_write_bytecode = True
sys.path[:0] = [os.path.join(ROOT, d) for d in ('sim', 'tests', 'tools')]
from fs_dir import *
def run(kind, append, verbose=False):
    m=boot(kind, small=True); e=m.e; m.take()
    err=e.alloc(16); cnt=e.alloc(64); arr=e.alloc(20*20010)
    r0=m.call(0x315BE4, DRV, path(e,'\\DCIM\\603YICAM'), err)
    e.call(0x315E8C, DRV, cnt, arr, 0, err)
    n=0
    while e.r8(arr+20*n): n+=1
    print('=====',kind,'append',append,'chdir',r0,'files in folder',n,'last',e.read_bytes(arr+20*(n-1),12))
    e.w32(0xC14093CC, arr)
    # state of the DCF module
    e.w32(0xC1409404, 0x310)          # last file number -> next is +1
    e.write_bytes(0xC14C7B4D, b'YDXJ')
    msgs=[]
    e.hooks[0x1F2C8]=lambda em:(msgs.append(('ERRMSG',hex(em.r[0]),hex(em.r[14]))),em.r.__setitem__(0,0),True)[2]
    # date/time and lens/ID helpers that need the real time clock
    e.w32(0xC1409884,0xFFFFFFFF)
    ret=m.call(0x2BCF8,1,0,0)
    show(m,'open new (2BCF8)',ret,e.icount)
    h=e.r32(0xC1409884); print('   handle [C1409884] = %#x'%h, msgs, 'name', e.read_bytes(0xC14093D0,12))
    if ret<=0: return m
    jpg=0x49437800; ring=0x5CD4E400
    J=b'\xff\xd8'+hashlib.sha256(b'j').digest()*40000+b'\xff\xd9'       # 1.28 MB stand-in for the photo
    e.write_bytes(jpg,J)
    r=m.call(0xF3A30,jpg,len(J)); show(m,'write photo (F3A30) %#x'%len(J),r,e.icount)
    if append:
        R=b'M1LF'+struct.pack('<III',1,30,0)+hashlib.sha256(b'r').digest()*50000   # 1.6 MB stand-in for the ring
        e.write_bytes(ring,R)
        r=m.call(0xF3A30,ring,len(R)); show(m,'append ring (F3A30) %#x'%len(R),r,e.icount)
    else: R=b''
    r=m.call(0xF1EF8,1); show(m,'close (F1EF8)',r,e.icount)
    print('   messages',msgs,'[C1403E38+14] = %#x'%e.r32(0xC1403E38+0x14))
    # read it back through the firmware's directory listing + our own parser of the card
    e.call(0x315E8C, DRV, cnt, arr, 0, err)
    k=0; hit=None
    while e.r8(arr+20*k):
        nm=e.read_bytes(arr+20*k,20)
        if nm.startswith(b'YDXJ0785') : hit=(nm[:11],struct.unpack_from('<I',nm,16)[0])
        k+=1
    print('   files now',k,'entry',hit)
    # raw check: find the data on the card
    img=m.fs.d
    m.J=J; m.R=R
    # search clusters written
    return m
def parse_fat32(m,name):
    fs=m.fs; dd=m.dirs['603YICAM']
    raw=b''.join(fs.d.read(fs.c2l(c),fs.spc) for c in dd['cl'])
    n,_,x=name.partition('.'); want=n.ljust(8).encode()+x.ljust(3).encode()
    for i in range(0,len(raw),32):
        if raw[i:i+11]==want:
            c=struct.unpack_from('<H',raw,i+20)[0]<<16|struct.unpack_from('<H',raw,i+26)[0]; size=struct.unpack_from('<I',raw,i+28)[0]
            out=b''
            while len(out)<size:
                out+=fs.d.read(fs.c2l(c),fs.spc)
                c=struct.unpack('<I',fs.d.read(fs.start+fs.rsv+c//128,1)[4*(c%128):4*(c%128)+4])[0]&0x0FFFFFFF
            return size,size,0,out[:size]
    return None
def parse_exfat(m,name):
    """independent look at the card: find the directory entry in the folder and read the file over its cluster chain"""
    fs=m.fs; dd=m.dirs['603YICAM']
    raw=b''.join(fs.d.read(fs.c2l(c),fs.spc) for c in dd['cl'])
    i=0; want=name.encode('utf-16le')
    while i<len(raw):
        if raw[i]==0x85:
            ns=raw[i+1]; se=raw[i+32:i+64]; nm=b''.join(raw[i+64+32*j+2:i+64+32*j+32] for j in range(ns-1))[:2*se[3]]
            if nm==want:
                first=struct.unpack_from('<I',se,20)[0]; size=struct.unpack_from('<Q',se,24)[0]; valid=struct.unpack_from('<Q',se,8)[0]; fl=se[1]
                out=b''; c=first
                while len(out)<size:
                    out+=fs.d.read(fs.c2l(c),fs.spc)
                    if fl&2: c+=1
                    else: c=struct.unpack('<I',fs.d.read(fs.start+fs.fat_off+c//128,1)[4*(c%128):4*(c%128)+4])[0]
                return size,valid,fl,out[:size]
            i+=32*(ns+1)
        else: i+=32
    return None
if __name__=='__main__':
    kind=sys.argv[1] if len(sys.argv)>1 else 'exfat'
    for ap in (0,1):
        m=run(kind,ap)
        p=(parse_exfat if kind=='exfat' else parse_fat32)(m,'YDXJ0785.JPG')
        if p: print('   independent check: size %#x valid %#x flags %d  content ok: %s'%(p[0],p[1],p[2],p[3]==m.J+m.R))
        else: print('   independent check: no entry')
