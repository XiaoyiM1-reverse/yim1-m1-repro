"""Observe L1 retry semantics with changing readiness and real module bytes. Stop at entry."""
from joint31 import uc,ctypes,symbols,segments,trial,sha,image,d,json,pack
from guard_test31 import ram
from unicorn.arm_const import *
if not __debug__:raise RuntimeError('assertions required')
state=0xc14c21dc;sd1=0xc14010cc;sd2=0xc14010d0;sysready=0xc1409898;osd=0xc09c1c55
end=0x1f10000;sp=0x1f00000;entry=0xc1632604;results={}
def run(case,mod,experiment=None,*,sealed=None):
 buf=ctypes.create_string_buffer(0x2000000);u=uc.Uc(uc.UC_ARCH_ARM,uc.UC_MODE_ARM);u.ctl_set_cpu_model(UC_CPU_ARM_946)
 for start in [0,0x40000000,0xc0000000]:u.mem_map_ptr(start,len(buf),uc.UC_PROT_ALL,ctypes.addressof(buf))
 for va,data in (segments if sealed is None else sealed):u.mem_write(va,data)
 if experiment is not None:
  if sealed is None:u.mem_write(experiment.base,experiment.data)
  else:assert u.mem_read(experiment.base,len(experiment.data))==experiment.data
 for a in [sd1,sd2,sysready]:u.mem_write(a,pack(1))
 u.mem_write(osd,b'\0');u.mem_write(0x1e00000,pack(123));u.reg_write(UC_ARM_REG_R4,0x1e00000);u.reg_write(UC_ARM_REG_SP,sp)
 baseline=u.mem_read(0x26288,4);log=[];queue=[];fault=case
 def service(u,pc,n,name):
  log.append(name);a,b,c=[u.reg_read(UC_ARM_REG_R0+i) for i in range(3)];rc=0
  if name=='entry':u.emu_stop();return
  if name=='work_post':
   assert a==(experiment.sym['plus_load'] if experiment else symbols['plus_load']) and c==4 and u.mem_read(b,4)==bytes(4)
   if fault=='post-error':rc=1
   else:queue.append(a)
  if name=='file_open':rc=int(fault=='missing')
  if name=='file_size':rc=len(mod)
  if name=='file_read':
   assert b==0x415da000 and c==len(mod);length=c-4 if fault=='short' else c
   u.mem_write(b,bytes(mod[:length]));u.mem_write(a+12,pack(length));rc=int(fault=='read-error')
  u.reg_write(UC_ARM_REG_R0,rc);u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))
 for name,pc in dict(symbols,entry=entry).items():
  if name.startswith(('file_','work_','dcache_','icache_','entry')):u.hook_add(uc.UC_HOOK_CODE,service,name,begin=pc,end=pc)
 def tick():
  u.emu_start(0x26288,0x2628c,count=2000);assert u.reg_read(UC_ARM_REG_PC)==0x2628c and u.reg_read(UC_ARM_REG_SP)==sp
 def consume(ok):
  u.reg_write(UC_ARM_REG_LR,end);u.emu_start(queue.pop(0),end,count=3000000)
  assert u.reg_read(UC_ARM_REG_PC)==(entry if ok else end)
  assert u.mem_read(0x26288,4)==(pack(0xeb0b7cd8) if ok else baseline)
  assert u.mem_read(state+4,4)==pack(int(ok))
 if experiment:
  fault=case.split(':')[0];persistent=case.endswith(':persistent');terminal=fault=='invalid'
  if terminal:mod=bytes(mod[:-1])+bytes([mod[-1]^1])
  for attempt in range(1 if terminal or not persistent else 3):
   if attempt:
    for _ in range(32):tick();assert not queue and log.count('work_post')==attempt
   tick();assert log.count('work_post')==attempt+1
   if fault!='post-error':
    assert len(queue)==1
    field={'sd1':sd1,'sd2':sd2,'system':sysready,'osd':osd}.get(fault)
    if field:
     u.mem_write(field,b'\1' if field==osd else pack(0));tick();assert len(queue)==1
    consume(False)
    if field:u.mem_write(field,b'\0' if field==osd else pack(1))
  if persistent or terminal:
   assert u.mem_read(state,4)==pack(4);before=len(log)
   for _ in range(200):tick()
   assert not queue and len(log)==before
   u.mem_write(sd1,pack(0));tick();u.mem_write(sd1,pack(1));assert u.mem_read(state,4)==bytes(4)
   if terminal:mod=bytes(mod[:-1])+bytes([mod[-1]^1])
  else:
   for _ in range(32):tick();assert not queue and log.count('work_post')==1
  fault=None;tick();assert len(queue)==1;tick();assert len(queue)==1;consume(True)
  assert log.count('entry')==1 and u.mem_read(0x415da000,len(mod))==mod
  return log
 tick()
 if case=='post-error':assert not queue and u.mem_read(state,4)==bytes(4)
 else:
  assert len(queue)==1
  field={'sd1':sd1,'sd2':sd2,'system':sysready,'osd':osd}.get(case.split(':')[0])
  if field:u.mem_write(field,b'\1' if field==osd else pack(0))
  consume(False);assert u.reg_read(UC_ARM_REG_SP)==sp
  if field:
   if case.endswith(':observed'):tick()
   assert log==['work_post'];u.mem_write(field,b'\0' if field==osd else pack(1))
  else:assert log.count('file_close')==int(case!='missing')
 fault=None;tick();retry=bool(queue)
 if not retry:
  u.mem_write(sd1,pack(0));tick();assert not queue and u.mem_read(state,4)==bytes(4)
  u.mem_write(sd1,pack(1));tick()
 assert len(queue)==1;tick();assert len(queue)==1;consume(True)
 assert log.count('entry')==1 and u.mem_read(0x415da000,len(mod))==mod
 return dict(immediate=retry,entry=log.count('entry'),calls=log)
for name,module in [('baseline',trial),('model',ram)]:
 results[name]={case:run(case,module) for case in ['post-error','sd1','sd2','system','osd','missing','short','read-error','sd1:observed','sd2:observed','system:observed','osd:observed']}
assert results['baseline']==results['model'];print({k:r['immediate'] for k,r in results['model'].items()})
(d/'loader-retry31.json').write_text(json.dumps(dict(firmware=sha(image),baseline=sha(trial),model=sha(ram),cases=results,scope='manual queue; SD readiness reset is a simulated state change, not hardware removal'),indent=2))
