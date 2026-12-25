"""GUI emulator with the photo live view page (id 0) open: official constructor, enter and draw functions.

  new()  -> emulator;  draw(e) -> list of drawing calls;  shot(e) -> picture 720x480"""
import struct,collections
import os, sys; ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); os.chdir(ROOT); os.makedirs('work/test', exist_ok=True); sys.dont_write_bytecode = True
sys.path[:0] = [os.path.join(ROOT, d) for d in ('sim', 'tests', 'tools')]
import ev as EV, render as R
LV,VID,RECP,PB,CONN,MENU=0xC09B8088,0xC09B8558,0xC09BA52C,0xC09CC7F0,0xC09CBAC0,0xC09B89B4
CTX=EV.CTX
def new(lang='CHS',enter=True):
    e=EV.new(lang); e.max_insn=60_000_000
    R.draw(e,CONN)                                # fills the colour table of the bitmaps (C14C76DF), as the start pages do on the camera
    EV.setpage(e,LV)
    if enter: e.call(e.r32(LV+0x440),LV)
    return e
def _rec(calls,name):
    def f(em): calls.append((name,)+tuple(em.r[:4])+(em.r32(em.r[13]),em.r32(em.r[13]+4),em.r[14]-4))
    return f
def draw(e,pg=LV,off=0x41C,clear=True,log=True):
    calls=[]
    if log:
        for a,n in ((0x14C108,'rect'),(0x14D68C,'bmp'),(0x14D6D0,'text'),(0x14D90C,'ascii'),(0x14D730,'fill')): e.code_hooks[a]=_rec(calls,n)
    if clear: R.clear(e)
    e.call(e.r32(pg+off),e.r32(pg+0x444),0)
    if log:
        for a in (0x14C108,0x14D68C,0x14D6D0,0x14D90C,0x14D730): e.code_hooks.pop(a,None)
    return calls
def show(e,calls):
    for c in calls:
        n=''
        if c[0]=='bmp':
            p=e.r32(c[6]) if 0<c[6]<0xFFFFFFF0 else 0
            try: n=e.read_bytes(p,5).split(b'\0')[0].decode('latin1')
            except Exception: pass
        print('%-5s plane %d x %4d y %4d w %4d h %4d  colour/obj %8x  from %x %s'%(c[0],c[1]&0xff,c[2]&0xffff,c[3]&0xffff,c[4]&0xffff,c[5]&0xffff,c[6],c[7],n))
def shot(e,bg=(70,90,110)): return R.shot(e,bg=bg)
def ev(e,i,x=None,y=None,data=None):
    p=data if data is not None else (struct.pack('<Ihhhhhh',1,x,y,-1,-1,-1,-1) if x is not None else b'')
    return EV.ev(e,i,p,param=i)
cur=EV.cur
