"""Send GUI events through the firmware's own handler 0x1499CC and log page changes, posted events, drawing and worker jobs."""
import os, sys; ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); os.chdir(ROOT); os.makedirs('work/test', exist_ok=True); sys.dont_write_bytecode = True
sys.path[:0] = [os.path.join(ROOT, d) for d in ('sim', 'tests', 'tools')]
import render as R
CTX=0xC09BBF58
def new(lang='ENG',ctors=True):
    e=R.boot(lang); e.io_read=lambda a,s:0
    if ctors:
        for i in range(54):                       # as at boot: 0x149C44 runs every constructor
            p=e.im.u32(0x61BB10+4*i); c=e.im.u32(p+0x418)
            if c:
                try: e.call(c,p,0)
                except Exception as x: print('ctor',i,hex(p),x)
    e.log=[]
    e.w32(CTX+0x180,0xFFFFFFFF)
    def rec(name,n=2):
        def f(em): em.log.append((name,)+tuple(hex(em.r[k]) for k in range(n)))
        return f
    e.code_hooks[0x14930C]=rec('OPEN')            # r0 ctx, r1 page id
    e.code_hooks[0x163858]=rec('AP_START',1); e.code_hooks[0x1639EC]=rec('AP_STOP',0)
    e.code_hooks[0x1862D4]=rec('WIFI_PAGE',1); e.code_hooks[0x14977C]=rec('BACK_TO')
    e.code_hooks[0x15A7E0]=rec('SETPROP'); e.code_hooks[0x15DB34]=rec('SETPROP2')
    def post(em): em.log.append(('POST',hex(em.r[0]),hex(em.r[1]),em.read_bytes(em.r[2],min(em.r[3],8)).hex() if em.r[2] and em.r[3]<64 else '')); em.r[0]=0; return True
    e.hooks[0x14DEFC]=post
    def drawreq(em): em.log.append(('DRAWREQ',hex(em.r32(em.r[0])),hex(em.r32(em.r[0]+4)))); em.r[0]=0; return True
    e.hooks[0x56984]=drawreq
    def job(em): em.log.append(('JOB',hex(em.r[0]),hex(em.r[2]),em.read_bytes(em.r[1],min(em.r[2],0x70)).hex())); em.r[0]=1; return True
    e.hooks[0x26C8C]=job
    e.hooks[0x581B0]=lambda em:True
    def one(em): em.r[0]=1; return True
    e.hooks[0x14E734]=one                         # 'first-start wizard done' flag, set on a camera in use
    e.max_insn=3_000_000
    return e
def setpage(e,pg): e.w32(CTX+0x184,pg)
def cur(e): return e.r32(e.r32(CTX+0x184))
def ev(e,id_,payload=b'',param=0,fn=0x1499CC):
    m=e.alloc(0x40); q=e.alloc(0x20); d=e.alloc(0x40)
    e.write_bytes(d,payload+bytes(16)); e.w32(q,param); e.w32(q+4,d if payload else 0); e.w32(m,0); e.w32(m+4,0); e.w32(m+8,id_); e.w32(m+12,q)
    e.log.clear()
    try: e.call(fn,CTX,m); err=''
    except Exception as x: err=' EXC %r pc=%#x lr=%#x'%(x,e.pc,e.r[14])
    return list(e.log),err
