"""Minimal RTOS fixture. Keep real semaphore/flag allocators. Capture task creation and starts."""
import struct
import unicorn as uc
from unicorn.arm_const import UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_LR,UC_ARM_REG_PC
if not __debug__:raise RuntimeError('assertions required')
def install(u):
 def rd(a):return int.from_bytes(u.mem_read(a,4),'little')
 def put(a,x):u.mem_write(a,struct.pack('<I',x))
 pools=[];tasks={};starts=[];u.kernel31=dict(tasks=tasks,starts=starts,pools=pools)
 for pool,head,stride in [(0x1959f4,0xc15cbae4,24),(0x198efc,0xc15d1e64,28)]:
  assert rd(pool)==head and rd(pool+4)==head+8
  size=rd(pool+8);assert size=={24:0x1c20,28:0x36b0}[stride] and size%stride==0 and size>=16*stride
  nodes=[head]+[head+8+i*stride for i in range(16)]
  assert not any(u.mem_read(head,8+16*stride))
  for i,p in enumerate(nodes):put(p,nodes[(i+1)%len(nodes)]);put(p+4,nodes[i-1])
  pools.append([head,stride])
 def scheduler(u,pc,size,_):
  arg=u.reg_read(UC_ARM_REG_R0)
  if pc==0x2eac:
   desc=list(struct.unpack('<7I',u.mem_read(arg,28)));ret=len(tasks)+1
   tasks[ret]=desc
  else:
   starts.append([arg,u.reg_read(UC_ARM_REG_R1)]);ret=0
  u.reg_write(UC_ARM_REG_R0,ret);u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))
 for pc in [0x2eac,0x312c]:u.hook_add(uc.UC_HOOK_CODE,scheduler,begin=pc,end=pc)
 def low(u,access,a,n,v,_):raise AssertionError(('unexpected low write',hex(u.reg_read(UC_ARM_REG_PC)),hex(a),hex(v)))
 for alias in (0,0x40000000,0xc0000000):u.hook_add(uc.UC_HOOK_MEM_WRITE,low,begin=alias,end=alias+8191)
