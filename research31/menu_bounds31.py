"""Exercise real coordinate decoder for the four descriptors with absent action slots."""
from trial31 import trial,d,sha,base,struct,json
import unicorn as uc
from unicorn.arm_const import *
from collections import Counter
if not __debug__:raise RuntimeError('checks required')
def word(pc):return struct.unpack_from('<I',trial,pc-base)[0]
u=uc.Uc(uc.UC_ARCH_ARM,uc.UC_MODE_ARM);u.ctl_set_cpu_model(UC_CPU_ARM_946)
u.mem_map(base,0x59000,uc.UC_PROT_READ|uc.UC_PROT_EXEC);u.mem_write(base,bytes(trial[:0x58600]))
u.mem_map(0x416d4000,0x4000);u.mem_map(0x2000000,8192)
page=word(0x15f6d0c)+0x34;assert page==0x416d6b18
seen=[]
u.hook_add(uc.UC_HOOK_CODE,lambda u,pc,n,_:seen.append(pc),begin=0x15ee318,end=0x15ee318)
report={}
for index in range(64,68):
 desc=word(0x160f088+4*(index-64));assert word(desc+16)==0x15ee319 and word(desc+20)==0
 u.mem_write(page,struct.pack('<I',index));counts=Counter()
 for x in [0,175,176,400,695,696,719]:
  for y in range(480):
   seen.clear();u.reg_write(UC_ARM_REG_SP,0x2001000);u.reg_write(UC_ARM_REG_LR,0x2000100);u.reg_write(UC_ARM_REG_R0,x|(y<<16))
   u.emu_start(0x15f6be5,0x2000100,count=500)
   got=u.reg_read(UC_ARM_REG_R0);want=y//80+1 if x<176 else 20 if x<696 and y<60 else 0
   assert u.reg_read(UC_ARM_REG_PC)==0x2000100 and u.reg_read(UC_ARM_REG_SP)==0x2001000,(hex(u.reg_read(UC_ARM_REG_PC)),x,y)
   assert got==want and len(seen)==int(176<=x<696 and y>=60),(x,y,got,want,seen)
   counts[got]+=1
 assert max(counts)<21;report[index]=dict(counts)
# Independently exercise the branch gates with a fixed page and all observed indices.
# Deliberately stop before indirect transfer; no callback is entered.
for item in [0,1,2,3,4,5,6,20,100,21]:
 u.reg_write(UC_ARM_REG_R4,item)
 first={20:0x15f69c4,100:0x15f692c}.get(item,0x15f69d8)
 u.emu_start(0x15f6925,0x2000100,count=2 if item==20 else 4);assert u.reg_read(UC_ARM_REG_PC)==first,(item,hex(u.reg_read(UC_ARM_REG_PC)))
 if first==0x15f69d8:
  second=0x15f6a5c if item<21 else 0x15f69dc
  u.emu_start(first|1,second,count=2);assert u.reg_read(UC_ARM_REG_PC)==second
print('sampled',sum(sum(c.values()) for c in report.values()),'max',max(max(c) for c in report.values()))
(d/'menu-bounds31.json').write_text(json.dumps(dict(module=sha(trial),counts=report,scope='seven x boundaries, all 480 rows, fixed page; excludes concurrent transitions'),indent=2))
