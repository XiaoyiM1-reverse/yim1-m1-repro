"""Exercise remaining descriptor constructors without creating any OS tasks."""
from task_entries31 import allrows,p,struct,json,ins
import sys
sys.path.insert(0,str(p.parent/'py31'))
import unicorn as uc
from unicorn.arm_const import *
if not __debug__:raise RuntimeError('assertions required')
sp=0x2001000;report={}
for ver,step in [('31',0),('32',1)]:
 text=(p/('text'+ver+'.raw')).read_bytes();data=(p/('data'+ver+'.raw')).read_bytes()
 u=uc.Uc(uc.UC_ARCH_ARM,uc.UC_MODE_ARM);u.ctl_set_cpu_model(UC_CPU_ARM_946)
 u.mem_map(8192,0x440000,5);u.mem_write(8192,text);u.mem_map(0xc09b0000,0x53000);u.mem_write(0xc09b0000,data);u.mem_map(0x2000000,8192)
 def rd(h):return int.from_bytes(u.mem_read(h,4),'little')
 def run(first,last):
  u.reg_write(UC_ARM_REG_SP,sp);u.mem_write(sp,b'\xa5'*256);u.emu_start(first,last,count=500)
  assert u.reg_read(UC_ARM_REG_PC)==last and u.reg_read(UC_ARM_REG_SP)==sp
  ptr=u.reg_read(UC_ARM_REG_R0);assert ptr in (sp+32,sp+36)
  return rd(ptr+8)
 shared=[]
 for h,slot in [(0x14200,0x14988),(0x14228,0x14994),(0x14300,0x149c8)]:
  result=run(h,0x153b8);assert result==rd(slot);shared.append(result)
 # Execute the original save/return helpers, mock only task creation and result logging.
 calls=[]
 def mock(u,h,n,_):
  if h==0x2eac:calls.append(rd(u.reg_read(UC_ARM_REG_R0)+8))
  for reg in [UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3,UC_ARM_REG_R12]:u.reg_write(reg,1)
  u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))
 for pc in (0x2eac,0x2f6ec8+step*56):u.hook_add(uc.UC_HOOK_CODE,mock,begin=pc,end=pc)
 kept=run(0x1436c,0x14414);assert kept==rd(0x149e4)==calls[0] and len(calls)==4
 shift=64*step;site=0x20c1c8+shift;array=[]
 for n in range(6):
  u.reg_write(UC_ARM_REG_R4,n);u.reg_write(UC_ARM_REG_R6,0xc09cfd7c);u.mem_write(0xc09cfd7c+n*16,bytes(4))
  result=run(site-44,site);assert result==rd(0xc09cfd80+n*16);array.append(result)
 found={'0x14414':[kept],'0x153b8':shared,hex(site):array}
 assert {r['call'] for r in allrows[ver] if not r['entry']}==set(found)
 for group in found.values():assert all(8192<=v<0x43f438 and v%4==0 and v not in [0x434928+40*step,0x431994+40*step] for v in group)
 report[ver]={h:list(map(hex,values)) for h,values in found.items()}
print(report);(p/'task-tail31.json').write_text(json.dumps(dict(results=report,scope='shared caller cases, preserved r7 under mocked calls, six static table entries; not indirect reachability'),indent=2))
