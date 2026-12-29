"""Enumerate instruction cuts of a standalone ARM page-ticket model; no installed hooks."""
from pathlib import Path
import sys,json,hashlib
src=Path(__file__).resolve().parent;root=src.parent;sys.path[:0]=[str(root/'tools'),str(root/'build/py31')]
import cc,unicorn as uc
from unicorn.arm_const import *
if not __debug__:raise RuntimeError('checks required')
base=0x100000;deliver=0x101000;end=0x101100;state=0x200000
obj=cc.build([str(src/'page_epoch31.c')],base=base,symbols={'deliver31':deliver},ram=state,ram_size=64,keep=['begin31','retire31','queued31'])
assert obj.bss==(state,16)
def setup():
 u=uc.Uc(uc.UC_ARCH_ARM,uc.UC_MODE_ARM);u.ctl_set_cpu_model(UC_CPU_ARM_946);u.mem_map(base,8192,5);u.mem_write(base,obj.data);u.mem_map(state,0x4000);u.events=[]
 def send(u,pc,n,_):
  u.events.append([u.reg_read(UC_ARM_REG_R0),u.reg_read(UC_ARM_REG_R1)]);u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))
 u.hook_add(uc.UC_HOOK_CODE,send,begin=deliver,end=deliver);return u
def invoke(u,name,a=0,b=0,steps=100):
 sp=state+(0x3000 if name=='queued31' else 0x2000)
 for reg,v in [(UC_ARM_REG_R0,a),(UC_ARM_REG_R1,b),(UC_ARM_REG_LR,end),(UC_ARM_REG_SP,sp)]:u.reg_write(reg,v)
 u.emu_start(obj.sym[name],end,count=steps)
 if steps==100:assert u.reg_read(UC_ARM_REG_PC)==end and u.reg_read(UC_ARM_REG_SP)==sp
 return u.reg_read(UC_ARM_REG_R0)
rows=[]
for old,new in [(2,2),(2,3),(3,2),(3,3)]:
 for steps in range(1,100):
  u=setup();ticket=invoke(u,'begin31',old,15);assert ticket==1
  invoke(u,'queued31',ticket,steps=steps);pc=u.reg_read(UC_ARM_REG_PC)
  if pc==end:break
  saved=u.context_save();drained=invoke(u,'retire31');newticket=invoke(u,'begin31',new,27);assert newticket==2*drained and drained in (0,1)
  count=len(u.events);u.context_restore(saved);u.emu_start(pc,end,count=100)
  assert u.reg_read(UC_ARM_REG_PC)==end and u.reg_read(UC_ARM_REG_SP)==state+0x3000
  if newticket:assert len(u.events)==count
  else:assert invoke(u,'retire31')==1 and invoke(u,'begin31',new,27)==2
  assert u.events in ([],[[old,15]])
  rows.append(dict(old=old,new=new,cut=hex(pc),deferred=not newticket,late_old=len(u.events)>count))
  u.events.clear();invoke(u,'queued31',1);invoke(u,'queued31',0);assert not u.events
  invoke(u,'queued31',2);assert u.events==[[new,27]]
 else:raise AssertionError('unbounded callback')
assert any(t['deferred'] for t in rows) and any(not t['deferred'] for t in rows)
print('cuts',len(rows),'deferred',sum(t['deferred'] for t in rows),'finish after retire',sum(t['late_old'] for t in rows))
(root/'build/lab31/page-epoch31.json').write_text(json.dumps(dict(code=hashlib.sha256(obj.data).hexdigest(),rows=rows,scope='isolated serialized producer/worker; draining required before resource teardown; no actual queue ABI validation'),indent=2))
