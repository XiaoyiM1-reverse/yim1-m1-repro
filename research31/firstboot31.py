"""Check real startup writes through the first author table in isolated RAM."""
from joint31 import *
from collections import deque
from reloc31 import mapped
from refs31 import base
if not __debug__:raise RuntimeError('assertions required')
def run(u,events,corrupt=False):
    planned={}
    for pc in range(0x1610a3c,0x1610b8c,16):
        va,before,kind,to=struct.unpack_from('<4I',trial,pc-base)
        assert va not in planned and u.mem_read(va,4)==pack(before) and kind in [0xea000000,0xeb000000]
        delta=to-va-8;assert not delta%4 and -0x2000000<=delta<0x2000000
        planned[va]=kind|((delta//4)&0xffffff)
    if corrupt:u.mem_write(0x2000,pack(0))
    path=deque(maxlen=15);writes={};stubbed=[]
    def block(u,pc,size,_):path.append(hex(pc))
    def write(u,access,a,size,val,_):
        va=a&0x3fffffff
        if va<0x9b0000:
            assert va in planned and va not in writes and size==4 and planned[va]==val,(hex(va),hex(val))
            writes[va]=val
    def stub(u,pc,size,_):
        stubbed.append(hex(pc));u.reg_write(UC_ARM_REG_R0,getattr(u,'lab_ms',1000) if pc==mapped(0x191bf0) else 0);u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))
    for a in (0x191bf0,0x5118,0x515c):
        h=mapped(a);assert h is not None;u.hook_add(uc.UC_HOOK_CODE,stub,begin=h,end=h)
    monitor=u.hook_add(uc.UC_HOOK_BLOCK,block);guard=u.hook_add(uc.UC_HOOK_MEM_WRITE,write)
    stop=0x160b1d0
    try:u.emu_start(0x160b19c,stop,count=50000)
    finally:print('corrupt',corrupt,'PC',hex(u.reg_read(UC_ARM_REG_PC)),list(path),'writes',len(writes),'mocks',stubbed)
    assert u.reg_read(UC_ARM_REG_PC)==stop
    assert writes==({} if corrupt else planned) and u.reg_read(UC_ARM_REG_R0)==int(not corrupt)
    for h,v in writes.items():assert u.mem_read(h,4)==pack(v)
    u.hook_del(monitor);u.hook_del(guard)
    return dict(corrupt=corrupt,writes=len(writes),mocks=stubbed)
if __name__=='__main__':
 results=[]
 for flag in [True,False]:test('valid',lambda u,e:results.append(run(u,e,flag)))
 (d/'firstboot31.json').write_text(json.dumps(results,indent=2))
