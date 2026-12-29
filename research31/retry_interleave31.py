"""Forced main ticks during worker execution. No device access, no overlapping worker threads."""
from retry_sealed31 import p,segments,trial,ram,sha,json,image
from joint31 import ctypes,uc,pack
from unicorn.arm_const import *
if not __debug__:raise RuntimeError('checks required')
sym=json.loads((p/'symbols.json').read_text());state=0xc14c21dc;sd=0xc14010cc;end=0x1f10000;entry=0xc1632604
results=[]
def simulate(mod,cut,cycle):
 buf=ctypes.create_string_buffer(0x2000000);u=uc.Uc(uc.UC_ARCH_ARM,uc.UC_MODE_ARM);u.ctl_set_cpu_model(UC_CPU_ARM_946)
 for a in (0,0x40000000,0xc0000000):u.mem_map_ptr(a,len(buf),uc.UC_PROT_ALL,ctypes.addressof(buf))
 for a,b in segments:u.mem_write(a,b)
 for a in [sd,sd+4,0xc1409898]:u.mem_write(a,pack(1))
 u.mem_write(0xc09c1c55,b'\0');u.mem_write(0x1e00000,pack(123));events=[];pending=[]
 def trap(u,pc,n,key):
  events.append(key);rc=0
  if key=='entry':u.emu_stop();return
  if key=='work_post':pending.append(u.reg_read(UC_ARM_REG_R0))
  if key=='file_size':rc=len(mod)
  if key=='file_read':
   u.mem_write(0x415da000,bytes(mod));u.mem_write(u.reg_read(UC_ARM_REG_R0)+12,pack(len(mod)))
  u.reg_write(UC_ARM_REG_R0,rc);u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))
 for k,h in dict(sym,entry=entry).items():
  if k.startswith(('file_','dcache_','icache_','work_','entry')):u.hook_add(uc.UC_HOOK_CODE,trap,k,begin=h,end=h)
 def tick(ready):
  u.mem_write(sd,pack(ready));u.reg_write(UC_ARM_REG_SP,0x1f00000);u.reg_write(UC_ARM_REG_R4,0x1e00000)
  u.emu_start(0x26288,0x2628c,count=2000);assert u.reg_read(UC_ARM_REG_PC)==0x2628c and u.reg_read(UC_ARM_REG_R0)==123
 tick(1);assert pending==[sym['plus_load']]
 u.reg_write(UC_ARM_REG_SP,0x1d00000);u.reg_write(UC_ARM_REG_LR,end)
 hc=u.hook_add(uc.UC_HOOK_CODE,lambda u,h,n,_:u.emu_stop(),begin=cut,end=cut)
 u.emu_start(pending.pop(),end,count=3000000);assert u.reg_read(UC_ARM_REG_PC)==cut
 u.hook_del(hc);ctx=u.context_save();before=bytes(u.mem_read(state,8)).hex()
 if cycle:tick(0)
 tick(1);tick(1);extra=len(pending)
 u.context_restore(ctx);u.emu_start(cut,end,count=3000000)
 assert u.reg_read(UC_ARM_REG_PC)==entry and u.mem_read(state+4,4)==pack(1)
 assert extra==0 and events.count('work_post')==1 and u.mem_read(state,8)==pack(4)+pack(1),(hex(cut),cycle,before,events)
 assert not pending and events.count('file_read')==events.count('entry')==1
 return dict(cut=hex(cut),cycle=cycle,before=before,duplicate_posts=extra)
for mod in [trial,ram]:
 rows=[simulate(mod,cut,cycle) for cut in (0x91ba40,0x91ba90,0x91baa0,0x91bb24,0x91bb28,0x91bb34,0x91bb44,0x91bb48,0x91bb4c,0x91bb50) for cycle in (False,True)]
 results.append(rows)
assert results[0]==results[1];print('extra posts',[r['cut'] for r in results[0] if r['duplicate_posts']]);(p/'interleave31.json').write_text(json.dumps(dict(candidate=sha(image),rows=results[0],scope='manual preemption, simulated disk, serialized workers'),indent=2))
