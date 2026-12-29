"""Exercise the two real selector paths from their base load through the indexed read."""
import sys,json
from pathlib import Path
p=Path(__file__).resolve().parents[1]/'build/lab31';sys.path.insert(0,str(p.parent/'py31'))
import unicorn as uc
from unicorn.arm_const import *
if not __debug__:raise RuntimeError('assertions required')
report={}
for v,start,read,addr in [('32',0xb498c,0xb49b8,0xc1510e8c),('31',0xb4954,0xb497c,0xc1510e80)]:
 code=(p/('text'+v+'.raw')).read_bytes();out=[]
 for idx in range(5):
  u=uc.Uc(uc.UC_ARCH_ARM,uc.UC_MODE_ARM);u.ctl_set_cpu_model(UC_CPU_ARM_946)
  u.mem_map(0x2000,0x440000);u.mem_write(0x2000,code);u.mem_map(0xc1510000,4096)
  for k in range(5):u.mem_write(addr+4*k,(0x12340000+k).to_bytes(4,'little'))
  u.reg_write(UC_ARM_REG_R0,1);u.reg_write(UC_ARM_REG_R5,idx);seen=[]
  u.hook_add(uc.UC_HOOK_MEM_READ,lambda u,t,a,n,val,data:seen.append([hex(a),n]),begin=0xc1510000,end=0xc1510fff)
  u.emu_start(start,read+4,count=32)
  assert u.reg_read(UC_ARM_REG_PC)==read+4 and u.reg_read(UC_ARM_REG_R4)==0x12340000+idx and seen==[[hex(addr+4*idx),4]],seen
  out.append(seen[0][0])
 report[v]=out
print(report);(p/'array31.json').write_text(json.dumps(report,indent=2))
