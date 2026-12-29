"""Run observed task one iteration at a time on its own synthetic stack."""
from jobs31 import *
if not __debug__:raise RuntimeError('checks required')
def worker(u,events):
 jobs(u,events)
 tid,arg=u.kernel31['starts'][0];desc=u.kernel31['tasks'][tid]
 start=desc[2];limit=desc[4];sp=0x1dc0000;guard=b'\x95'*64
 assert start==0x15dcc94 and limit==3584
 u.mem_write(sp-limit-64,guard+b'\xa5'*limit+guard)
 u.reg_write(UC_ARM_REG_SP,sp);u.reg_write(UC_ARM_REG_R0,arg);u.reg_write(UC_ARM_REG_LR,0x1f10000)
 trace=deque(maxlen=12);writes=[];faults=[];iterations=[]
 def on_block(u,pc,n,_):
  trace.append(hex(pc));assert sp-limit<=u.reg_read(UC_ARM_REG_SP)<=sp
 def on_write(u,kind,addr,n,v,_):
  if addr&0x3fffffff<0x9b0000:writes.append([hex(addr),n,hex(v)])
 def invalid(u,kind,addr,n,v,_):faults.append([kind,hex(addr),n]);return False
 u.hook_add(uc.UC_HOOK_BLOCK,on_block);u.hook_add(uc.UC_HOOK_MEM_WRITE,on_write);u.hook_add(uc.UC_HOOK_MEM_INVALID,invalid)
 delays=[]
 def yield_point(u,pc,size,_):
  if pc==start+8:
   assert u.reg_read(UC_ARM_REG_SP)==sp
   delays.append(u.reg_read(UC_ARM_REG_R0))
  else:u.emu_stop()
 u.hook_add(uc.UC_HOOK_CODE,yield_point,begin=start+8,end=start+12)
 for j,clock in enumerate([1010,1020,1030,2000,3010,6000]):
  u.lab_ms=clock
  try:u.emu_start(start,0x1f10000,count=250000)
  except Exception:print(list(trace),faults,writes[:5]);raise
  assert delays==[10]*(j+1)
  op=int.from_bytes(u.mem_read(start+8,4),'little');assert op>>24==0xeb and start+16+4*((op&0x7fffff)-(op&0x800000))==sym['dly_tsk']
  assert u.mem_read(start+12,4)==pack(0xeafffffb)
  assert u.reg_read(UC_ARM_REG_PC)==start+12 and u.reg_read(UC_ARM_REG_R0)==0 and u.reg_read(UC_ARM_REG_SP)==sp,(j,list(trace),[hex(u.reg_read(reg)) for reg in [UC_ARM_REG_PC,UC_ARM_REG_R0,UC_ARM_REG_SP]])
  assert u.mem_read(sp-limit-64,64)==guard==u.mem_read(sp,64)
  iterations.append(clock)
 assert not faults and not writes,writes[:10]
 report=dict(times=iterations,stack=limit,stack_touched=len(bytes(u.mem_read(sp-limit,limit)).lstrip(b'\xa5')),faults=faults,code_writes=writes,scope='manual scheduling at delay call boundary, no sensor input')
 print(report);(d/'task31.json').write_text(json.dumps(report,indent=2))
if __name__=='__main__':test('valid',worker)
