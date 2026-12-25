# Runs the start-up update block of MAIN (0x206AC .. 0x208B8 inside function 0x203E4) with the real updater behind it.
import os, sys
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import updemu as U
class End(Exception): pass
ENDS={0x20828:'endless loop 0x20828 after "BATTERY    LOW"',0x2084C:'endless loop 0x2084C after "PARTITION     ERR"',
      0x20858:'endless loop 0x20858 after "FIRM UP       ERR"',0x208B8:'success branch 0x208B8 (then power control 0xA5360(0))',
      0x208F4:'normal start (0x208F4), no update'}
def run(card=-2,sub=0xB,setting=3,battery=(100,0),pkg=None,typ=1,show=False,**kw):
    c=U.Cam(pkg if pkg is not None else U.official(),verbose=False,battery=battery,**kw)
    e=c.e
    texts=[]; names=[]
    def text(e):
        texts.append(e.im.cstr(e.r[0]) if hasattr(e.im,'cstr') else hex(e.r[0])); e.r[0]=0; return True
    e.hooks[0xC1430]=text
    e.hooks[0xF38F8]=c.ret(card)
    # display, lens, tasks: not part of the decision
    for va in (0x116914,0x33D5C,0x38050,0x4C228,0x46D2C,0x342E4,0xC1408,0x1165E8,0x109FC8,0x109F50,0xB1FC8): e.hooks[va]=c.ret(0)
    # 0x10FDD4 returns when the flag set by 0x110560(1) is 1: use the real function here
    e.hooks.pop(0x10FDD4,None)
    def hk(name):
        def f(e): names.append(name); e.r[0]=0; return True
        return f
    # directory search: log what is looked for
    def chdir(e):
        a=e.r[1]
        names.append('open directory %r'%bytes(e.read_bytes(0xC1401074+0x60,11)).decode('latin1')); e.r[0]=0; return True
    e.hooks[0xF000C]=chdir
    def fopen(e):
        a=e.r[1] if e.r[1]>0x1000 else e.r[0]
        names.append('open file (args %08x %08x %08x %08x)'%tuple(e.r[:4])); 
        for q in e.r[:4]:
            try:
                s=bytes(e.read_bytes(q,11))
                if s[:4]==b'FIRM': names.append('  name %r'%s.decode('latin1'))
            except Exception: pass
        e.r[0]=1; return True
    e.hooks[0xF1BA4]=fopen
    fp=e.alloc(0x40); e.w16(fp,0x104); e.w8(fp+2,typ); e.w8(fp+3,sub)
    e.w8(0xC1403A39,setting)
    sp=e.stack_base+0x80000
    r=e.r
    r[13]=sp; r[4]=0xCA00|sub; r[5]=0xC14E1180; r[6]=0xC1401074; r[7]=0; r[10]=0xC1403A39; r[11]=fp; r[14]=0xFFFF0000; r[15]=0x206AC; e.t=0
    res=[None]
    def mk(va):
        def f(e): res[0]=va; raise End()
        return f
    for va in ENDS: e.code_hooks[va]=mk(va)
    try:
        e.run()
    except End: pass
    except U.PowerCut as x: return 'power cut after %s'%x,texts,names,c
    return ENDS.get(res[0],res[0]),texts,names,c
if __name__=='__main__':
    def show(t,**kw):
        r,tx,nm,c=run(**kw)
        print('%-52s -> %s; flash writes %d'%(t,r,len(c.ops)))
        return tx,nm,c
    tx,nm,c=show('locked card, power switch ON, official file')
    print('   screen texts:',tx); 
    for n in nm: print('   ',n)
    show('card not locked (status 1)',card=1)
    show('no card / not readable (status -5)',card=-5)
    show('PLAYBACK start (sub 0xC)',sub=0xC)
    show('sub 8',sub=8)
    show('setting byte 0xC1403A39 = 1',setting=1)
    show('setting byte = 0xFF (erased settings)',setting=0xFF)
    show('battery 49',battery=(49,0))
    show('battery 50',battery=(50,0))
    p=bytearray(U.official()); p[0x2000]^=1
    show('damaged file (one byte, old SUM)',pkg=bytes(p))
    p=bytearray(U.official()); p[0]=0x20
    show('file does not start with LENGTH=',pkg=bytes(p))
