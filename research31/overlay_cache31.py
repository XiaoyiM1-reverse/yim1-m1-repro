"""Continue the same guarded RAM machine up to, but not through, device-specific logic."""
from guard_joint31 import *
if not __debug__:raise RuntimeError('checks required')
def run(u,events,*,resident=ram,firmware=image,output=None,after_clock=None):
 exercise(u,events,resident=resident,scenarios=[('retry',bytes(resident),0)] if output is not None else None)
 assert u.reg_read(UC_ARM_REG_PC)==0x15f783e and u.reg_read(UC_ARM_REG_CPSR)&32
 start=0x55f0000;work=0x45670000
 u.mem_protect(start,0x56000,uc.UC_PROT_READ|uc.UC_PROT_EXEC)
 u.mem_map(work-4096,0x12000);u.mem_write(work-4096,b'\xa5'*0x12000)
 stack=u.reg_read(UC_ARM_REG_SP);calls=[];writes=[];hardware=[]
 write_limit=232
 def onwrite(u,t,addr,n,value,_):
  if after_clock is not None and getattr(u,'lab_service_write',None) and u.lab_service_write(addr,n,value):return
  assert (work<=addr and addr+n<=work+65536) or (stack-write_limit<=addr and addr+n<=stack),(hex(addr),n)
  if addr>=work:writes.append((addr,n,value))
 def record(u,pc,size,_):
  lo=u.reg_read(UC_ARM_REG_R0);hi=u.reg_read(UC_ARM_REG_R1);assert hi-lo==4095 and lo%4096==0
  calls.append(lo)
 def read(u,off,size,_):
  assert (off,size)==(0x54,4);hardware.append(off);return 0
 def reject(*args):raise AssertionError('unexpected MMIO write')
 u.mmio_map(0x22810000,4096,read,None,reject,None)
 u.hook_add(uc.UC_HOOK_MEM_WRITE,onwrite);u.hook_add(uc.UC_HOOK_CODE,record,begin=0x56113a8,end=0x56113a8)
 before=len(events);u.emu_start(0x15f783f,0x191bd4,count=120000)
 assert u.reg_read(UC_ARM_REG_PC)==0x191bd4 and u.reg_read(UC_ARM_REG_LR)==0x55f6308
 assert u.reg_read(UC_ARM_REG_SP)==stack-232 and not u.reg_read(UC_ARM_REG_CPSR)&32
 # Both loops compare the just-serviced page start before advancing, so the
 # first services 0xc5c46000 even though its threshold is 0xc5c45f40.
 def pages(lo,threshold):return list(range(lo,((threshold+4095)&~4095)+4096,4096))
 expected=pages(0xc5680000,0xc5c45f40)+pages(0xc63be000,0xc63be000+0x158000)
 assert calls==expected and events[before:]==['dcache_drop']*len(expected),(len(calls),len(expected),len(events)-before,[(hex(c),hex(e)) for c,e in zip(calls,expected) if c!=e][:2],hex(calls[-1]))
 assert hardware==[0x54] and writes[:16384]==[(work+4*i,4,0) for i in range(16384)] and len(writes)==16396
 assert u.mem_read(work-4096,4096)==u.mem_read(work+65536,4096)==b'\xa5'*4096
 assert u.mem_read(0x4164ff00,len(resident)-offset)==u.mem_read(start,len(resident)-offset)==resident[offset:]
 report=dict(module=sha(resident),firmware=sha(firmware),cache_calls=len(calls),workspace_writes=len(writes),workspace=sha(u.mem_read(work,65536)),scope='cache mock, one synthetic MMIO read; stopped before first clock service')
 # Use the real microsecond conversion. The startup harness already models now_ms=1000.
 write_limit=360;hits=[]
 u.mem_write(0xc09cf064,pack(12000000)+pack(12000)+pack(1200))
 def snapshot(u,pc,n,_):
  hits.append(pc);out=u.reg_read(UC_ARM_REG_R0);assert out==stack-244
  u.mem_write(out,pack(0)+pack(1));u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))
 u.hook_add(uc.UC_HOOK_CODE,snapshot,begin=0x191a8c,end=0x191a8c)
 u.emu_start(0x191bd4,0x55f6310,count=3000)
 assert hits==[0x191a8c] and u.reg_read(UC_ARM_REG_PC)==0x55f6310 and u.reg_read(UC_ARM_REG_SP)==stack-232
 assert u.reg_read(UC_ARM_REG_R5)==1000000 and u.reg_read(UC_ARM_REG_R0)==1000
 report.update(scope='mock cache, MMIO, clock snapshot and milliseconds; stock microsecond wrapper executed',microseconds=1000000,milliseconds=1000)
 if after_clock is not None:
  write_limit=3584
  after_clock(u,stack,hardware,writes)
 if output is not None:
  output.update(report);return
 print(report);(d/'overlay-cache31.json').write_text(json.dumps(report,indent=2))
if __name__=='__main__':test('valid',run,module=ram)
