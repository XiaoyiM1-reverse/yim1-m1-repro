"""Manual producer/consumer interleave at stock USB wait boundary. No hardware."""
from usb_dispatch31 import uc,b,p,pack,hashlib,json
from unicorn.arm_const import *
if not __debug__:raise RuntimeError('checks required')
results=[];cur=0xc146184c;flag=0xc14c4bae;queue=0xc159c750;table=0xc146185c;stop=0x2001800
from stop_result31 import obj
import itertools
for adapter,mode in itertools.product((False,True),(4,5,8,13)):
 for idx in [0,7]:
  for waits in [1,3]:
   u=uc.Uc(uc.UC_ARCH_ARM,uc.UC_MODE_ARM);u.ctl_set_cpu_model(UC_CPU_ARM_946)
   u.mem_map(0,0xa00000,5);u.mem_write(8192,b);u.mem_map(0xc0900000,0xd00000);u.mem_write(0xc09b0000,(p/'data31.raw').read_bytes());u.mem_map(0x2000000,0x4000)
   for a,v in [(cur,mode),(0xc09b0624,18),(cur+8,1),(cur+12,33),(0xc159c74c,2),(0xc140e350,44)]:u.mem_write(a,pack(v))
   u.mem_write(queue,bytes([0,idx,idx]));u.mem_write(flag,b'\x55\xaa');u.mem_write(table,bytes(256))
   u.reg_write(UC_ARM_REG_R0,mode);u.reg_write(UC_ARM_REG_SP,0x2001000);u.reg_write(UC_ARM_REG_LR,stop)
   log=[];slot=table+idx*32;locked=False
   def rd(h):return int.from_bytes(u.mem_read(h,4),'little')
   def hook(u,pc,n,_):
    global locked
    arg=u.reg_read(UC_ARM_REG_R0);log.append(hex(pc))
    if pc==0x109bac:assert arg==mode and locked;return
    if pc in (0x198e8c,0x198d04):
     assert arg==33 and locked==(pc==0x198d04);locked=not locked
    if pc==0x1957ac:assert arg==44 and u.reg_read(UC_ARM_REG_R1)==256 and not locked
    if pc==0x197554:
     assert arg==0xffffffff and rd(slot)==0x109bac and not locked
     u.emu_stop();return
    if pc==0x197678:
     assert arg==17 and rd(slot)==0 and not locked;u.emu_stop();return
    u.reg_write(UC_ARM_REG_R0,17 if pc==0x367c else 0);u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))
   for pc in [0x30f8d8,0x42c648,0x309ccc,0x2ffc40,0x367c,0x198e8c,0x198d04,0xa5358,0x109bac,0x1957ac,0x197554,0x197678,0x344874]:u.hook_add(uc.UC_HOOK_CODE,hook,begin=pc,end=pc)
   inner=[]
   u.hook_add(uc.UC_HOOK_CODE,lambda u,pc,n,_:inner.append(u.reg_read(UC_ARM_REG_R0)),begin=0x2fe844,end=0x2fe844)
   pc=0x2fe16c
   if adapter:
    u.mem_map(obj.base&~4095,4096,5);u.mem_write(obj.base,obj.data);pc=obj.sym['stop_result31']
   for n in range(waits):
    u.emu_start(pc,stop,count=5000);assert u.reg_read(UC_ARM_REG_PC)==0x197554,log
    assert u.mem_read(queue,3)==bytes([1,(idx+1)%8,idx]) and rd(slot+4)==mode and rd(slot+28)==17
    assert u.mem_read(flag,2)==b'\x55\xaa' and rd(cur+8)==1
    pc=u.reg_read(UC_ARM_REG_LR);assert pc==0x2fe7bc
   saved=u.context_save();u.reg_write(UC_ARM_REG_SP,0x2003000);u.reg_write(UC_ARM_REG_LR,stop)
   u.emu_start(0x2fe84c,stop,count=5000);assert u.reg_read(UC_ARM_REG_PC)==0x197678,log
   assert u.mem_read(queue,3)==bytes([0,(idx+1)%8,(idx+1)%8]) and u.mem_read(flag,2)==bytes(2)
   assert log.count('0x109bac')==1 and log.count('0x1957ac')==waits
   u.context_restore(saved);u.reg_write(UC_ARM_REG_R0,0);u.emu_start(pc,stop,count=5000)
   assert u.reg_read(UC_ARM_REG_PC)==stop and u.reg_read(UC_ARM_REG_SP)==0x2001000 and rd(cur+8)==0 and rd(cur)==mode
   assert all(u.mem_read(table+i*32,32)==bytes(32) for i in range(8) if i!=idx)
   assert inner==[0] and rd(slot+24)==0 and u.reg_read(UC_ARM_REG_R0)==0
   results.append(dict(mode=mode,index=idx,waits=waits,inner=inner[0],trace=log))
assert len(results)==32 and results[:16]==results[16:]
print('queue cases',len(results));(p/'usb-queue31.json').write_text(json.dumps(dict(adapter=hashlib.sha256(obj.data).hexdigest(),input=hashlib.sha256(b).hexdigest(),cases=results,scope='stock then adapter; manual interleave; lower OS and hardware mocked; consumer stops at wakeup'),indent=2))
