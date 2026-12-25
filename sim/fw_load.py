# run the firmware's own language loader against a record held in memory
import time; import os, sys; ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); os.chdir(ROOT); os.makedirs('work/test', exist_ok=True); sys.dont_write_bytecode = True
sys.path[:0] = [os.path.join(ROOT, d) for d in ('sim', 'tests', 'tools')]
from armemu import Emu
import nd1res as R
def boot(rec, code):
    e=Emu(); e.io_read=lambda a,s:0; e.max_insn=60_000_000; e.reads=[]
    def header(e):                       # 0x2dddc(partition, dst, sector)
        assert e.r[0]==0xA, hex(e.r[0]); s=e.r[2]; e.write_bytes(e.r[1],rec[s*512:s*512+512]); e.reads.append(('hdr',s)); e.r[0]=0; return True
    def nand(e):                         # 0xf4a0c(absolute sector, count, dst)
        o=(e.r[0]-0xB000)*512; n=e.r[1]*512; assert 0<=o and o+n<=len(rec),(hex(e.r[0]),e.r[1]); e.write_bytes(e.r[2],rec[o:o+n]); e.reads.append(('data',e.r[0],e.r[1],hex(e.r[2]))); e.r[0]=1; return True
    e.hooks[0x2dddc]=header; e.hooks[0xf4a0c]=nand
    t=e.alloc(16); e.write_bytes(t,b'LANG='+code.encode()+b'\0\0'); lid=e.call(0x2e4a8,t)
    e.w8(0xc09b0cd0,0xff)
    ok=e.call(0x2e6c4,lid)               # reload wrapper, mode 0
    return e,lid,ok
def text(e,i):
    p=e.call(0x2eb70,i); b=b''
    while p:
        c=e.read_bytes(p,2); p+=2
        if c==b'\0\0': break
        b+=c
    return b.decode('utf-16-be')
def glyph(e,style,ch):
    t=e.call(0x2eb30,style); n=e.call(0x2eb38)
    for i in range(n):
        if e.r32(t+4*i)==ord(ch):
            p=e.call(0x2eb40,i); h,w=e.r8(p+3),e.r8(p+4); return i,p,h,w
if __name__=='__main__':
    d=R.load()
    for code in ('CHS','ENG'):
        t=time.time(); e,lid,ok=boot(d,code)
        print(code,'language id',hex(lid),'loader returns',ok,'font flag',e.r8(0xc150b288),'glyphs',e.call(0x2eb38),'strings',e.r32(0xc150b2a4),e.reads[-3:],'%.1fs'%(time.time()-t))
        S=R.strings(d,code); print('  all strings equal:',all(text(e,i)==S[i] for i in S),'| width by firmware vs tool, style 1:',[(S[i],e.call(0x14d71c,i,1),R.measure(d,code,S[i],1)[0]) for i in (87,99,100,101,102)])
