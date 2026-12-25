#!/usr/bin/env python3
"""Draw menu pages with the camera's own constructor and draw code, bitmaps and fills included.

  import render; e = render.boot('ENG'); render.page(e, 0xC09CBAC0); render.shot(e).save('x.png')

The four overlay planes are read back from plane memory and put together with the firmware palette."""
import os, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); os.chdir(ROOT); os.makedirs('work/test', exist_ok=True); sys.dont_write_bytecode = True
sys.path[:0] = [os.path.join(ROOT, d) for d in ('sim', 'tests', 'tools')]
import armemu
def _alias_page(self,p):                      # DRAM is visible twice: 0xC... cached, 0x4... uncached
    g=self.pages.get(p)
    if g is None:
        g=self.pages[p]=bytearray(1<<armemu.PAGE)
        if p>>16 in (0x4,0xC): self.pages[p^0x80000]=g
    return g
armemu.Emu._page=_alias_page
import fw_load, nd1res as R
from PIL import Image as PI
PAL=R.palette()
def boot(lang='CHS', rec=None):
    e,_,ok=fw_load.boot(rec or R.load(),lang); assert ok==1
    e.call(0x214F74,0x2D0); e.call(0x214F7C,0x1E0); e.w32(0xC1417DC8,0xFF)
    e.max_insn=80_000_000
    return e
def planes(e): return {p:0x40000000+4*e.call(0x51E28,p) for p in range(1,5)}
def clear(e,v=0x18):
    for a in planes(e).values(): e.write_bytes(a,bytes([v])*(720*480))
def ctor(e,page): e.call(e.r32(page+0x418),page,0)
def draw(e,page,off=0x41C):
    e.w32(0xC09BBF58+0x184,page)          # current page
    e.call(e.r32(page+off),e.r32(page+0x444),0)
def page(e,page_,off=0x41C): ctor(e,page_); clear(e); draw(e,page_,off)
def plane_img(e,p,bg=(18,18,18)):
    b=e.read_bytes(planes(e)[p],720*480); out=PI.new('RGB',(720,480),bg)
    out.putdata([PAL[v][:3] if PAL[v][3] else bg for v in b]); return out
def shot(e,order=(1,2,3,4),bg=(18,18,18)):
    out=[bg]*(720*480)
    for p in order:
        b=e.read_bytes(planes(e)[p],720*480)
        for i,v in enumerate(b):
            c=PAL[v]
            if c[3]: out[i]=c[:3]
    im=PI.new('RGB',(720,480)); im.putdata(out); return im
def used(e):
    r={}
    for p,a in planes(e).items():
        b=e.read_bytes(a,720*480); r[p]=sum(1 for v in b if PAL[v][3])
    return r
if __name__=='__main__':
    pg=int(sys.argv[1],16); out=sys.argv[2]; lang=sys.argv[3] if len(sys.argv)>3 else 'CHS'
    t=time.time(); e=boot(lang); page(e,pg); shot(e).save(out); print(out,used(e),'%.0fs'%(time.time()-t))
