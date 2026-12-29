"""Get actual task descriptor entry fields, stopping before task creation."""
from pathlib import Path
import sys,json,struct,hashlib
import numpy as np
p=Path(__file__).resolve().parents[1]/'build/lab31';sys.path.insert(0,str(p.parent/'py31'))
import unicorn as uc
from unicorn.arm_const import *
if not __debug__:raise RuntimeError('checks required')
report={}
for v,s in [('31',0),('32',40)]:
 code=(p/('text'+v+'.raw')).read_bytes()[:0x43d410+s];data=(p/('data'+v+'.raw')).read_bytes();x=np.frombuffer(code,'<u4')
 i=np.flatnonzero(((x&0xf000000)==0xb000000)&((x>>28)!=15));dest=i*4+8200+((x[i]<<8).view('<i4')>>6)
 actual=[int(k)*4+8192 for k in i[dest==0x2eac] if int(k)*4+8192>=0x427000]
 sites=[(0x427478,0x42747c,0x2402a0+(64 if s else 0)),(0x427d70,0x427d8c,0x427c04+s),(0x42fb68,0x42fb98,0x43037c+s),(0x42fc5c,0x42fc90,0x430418+s)]
 assert actual==[h+s for _,h,_ in sites]
 cases=[]
 for first,last,target in sites:
  u=uc.Uc(uc.UC_ARCH_ARM,uc.UC_MODE_ARM);u.ctl_set_cpu_model(UC_CPU_ARM_946)
  u.mem_map(8192,0x440000,uc.UC_PROT_READ|uc.UC_PROT_EXEC);u.mem_write(8192,code)
  u.mem_map(0xc09b0000,0x53000,uc.UC_PROT_READ);u.mem_write(0xc09b0000,data)
  u.mem_map(0x2000000,0x2000);u.reg_write(UC_ARM_REG_SP,0x2001000)
  for reg in [UC_ARM_REG_R4,UC_ARM_REG_R7]:u.reg_write(reg,0x2000100)
  def name_copy(u,pc,n,_):
   assert u.reg_read(UC_ARM_REG_R0)==0x2001044 and u.reg_read(UC_ARM_REG_R2)==8
   u.mem_write(0x2001044,b'fixture\0');u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))
  copy=0x18db8c if s else 0x18db50;u.hook_add(uc.UC_HOOK_CODE,name_copy,begin=copy,end=copy)
  u.emu_start(first+s,last+s,count=32);assert u.reg_read(UC_ARM_REG_PC)==last+s
  desc=u.reg_read(UC_ARM_REG_R0);fn=int.from_bytes(u.mem_read(desc+8,4),'little')
  assert fn==target and fn not in (0x434928+s,0x431994+s),(v,hex(last),hex(fn))
  cases.append(dict(call=hex(last+s),descriptor=hex(desc),entry=hex(fn)))
 report[v]=dict(text=hashlib.sha256(code).hexdigest(),tasks=cases)
print(report);(p/'driver-tasks31.json').write_text(json.dumps(dict(versions=report,scope='upper-region direct BL only; task name copy mocked; no proof of global unreachability'),indent=2))
