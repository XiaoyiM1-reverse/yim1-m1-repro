"""Real tick call at 3.1 main-loop site after joint startup. No external I/O."""
from extensionboot31 import *
if not __debug__:raise RuntimeError('assertions required')
def tick(u,events):
 check(u,events)
 trace=deque(maxlen=20);hits=[];faults=[]
 watch={sym[k]:k for k in ('ext_tick_v','ext_tick','mta_tick','author_tick_v')}
 watch[mapped(0x33ba0)]='stock_tail'
 def block(u,a,size,_):
  if not trace or trace[-1]!=hex(a):trace.append(hex(a))
  if a in watch:hits.append(watch[a])
 def fault(u,access,addr,size,value,_):faults.append([access,hex(addr),size]);return False
 u.hook_add(uc.UC_HOOK_BLOCK,block);u.hook_add(uc.UC_HOOK_MEM_INVALID,fault)
 def read(a):return int.from_bytes(u.mem_read(a,4),'little')
 # Model only the documented power-on input. All other accesses fail closed.
 reads=[]
 def gpio(u,offset,size,data):
  reads.append([offset,size]);assert offset==0x314 and size==4,(hex(offset),size)
  return 2
 def reject(u,offset,size,value,data):raise AssertionError(('unexpected GPIO write',offset,size))
 u.mmio_map(0x22000000,4096,gpio,None,reject,None)
 assert read(0xc09bc0dc)==0
 u.reg_write(UC_ARM_REG_R0,0);u.reg_write(UC_ARM_REG_R1,0);u.reg_write(UC_ARM_REG_R2,0);u.reg_write(UC_ARM_REG_R3,0)
 try:u.emu_start(0x262ac,0x262b0,count=300000)
 finally:print('tick',hex(u.reg_read(UC_ARM_REG_PC)),hits,list(trace),faults,events[-5:])
 assert u.reg_read(UC_ARM_REG_PC)==0x262b0 and u.reg_read(UC_ARM_REG_SP)==0x1f00000
 assert hits==list(watch.values()) and not faults
 assert read(sym['g_logged_tick'])==1 and read(sym['g_last_ms'])==1000
 text=bytes(u.mem_read(sym['g_blog'],read(sym['g_blen']))).decode('ascii');assert '[5] EXT_TICK page=00000000' in text
 before=bytes(u.mem_read(8192,0x43d410));first=list(hits)
 for frame in range(2,11):
  hits.clear();u.emu_start(0x262ac,0x262b0,count=300000)
  assert u.reg_read(UC_ARM_REG_PC)==0x262b0 and u.reg_read(UC_ARM_REG_SP)==0x1f00000
  assert hits==first and not faults,(frame,hits)
 assert before==bytes(u.mem_read(8192,len(before)))
 assert bytes(u.mem_read(sym['g_blog'],read(sym['g_blen']))).count(b'[5] EXT_TICK')==1
 print('frames',frame,'gpio',len(reads),'queued',list(map(hex,u.lab_queue)))
 (d/'tick31.json').write_text(json.dumps(dict(trace=first,log=text,frames=frame,gpio_reads=reads,queue=u.lab_queue,assumptions='fixed 1000 ms; empty PAGE_NOW; power input 2; queued background jobs not serviced'),indent=2))
if __name__=='__main__':test('valid',tick)
