"""Microtests of stock instructions, not full execution through the intervening calls."""
from pathlib import Path
import json,sys
p=Path(__file__).resolve().parents[1]/'build/lab31';sys.path.insert(0,str(p.parent/'py31'))
import unicorn as uc
from unicorn.arm_const import *
if not __debug__:raise RuntimeError('checks required')
results={}
for v,offset,base in [('32',56,0xc151475c),('31',0,0xc1514750)]:
 code=(p/f'text{v}.raw').read_bytes();u=uc.Uc(uc.UC_ARCH_ARM,uc.UC_MODE_ARM);u.ctl_set_cpu_model(UC_CPU_ARM_946)
 u.mem_map(0x2000,0x440000);u.mem_write(0x2000,code);u.mem_map(0xc1514000,4096)
 def execute(start,end):
  u.emu_start(start+offset,end+offset,count=4);assert u.reg_read(UC_ARM_REG_PC)==end+offset
 execute(0x131ca8,0x131cb0);assert u.reg_read(UC_ARM_REG_R4)==base and u.reg_read(UC_ARM_REG_R5)==0
 log=[]
 def observe(u,access,a,n,val,data):log.append([access,hex(a),n])
 u.hook_add(uc.UC_HOOK_MEM_READ|uc.UC_HOOK_MEM_WRITE,observe,begin=0xc1514000,end=0xc1514fff)
 for arg in [3,2]:
  u.mem_write(base+34,b'\xa5');u.reg_write(UC_ARM_REG_R0,arg);execute(0x131cc8,0x131cd0)
  assert u.mem_read(base+34,1)==(b'\0' if arg==2 else b'\xa5')
 execute(0x131ce4,0x131ce8);assert u.reg_read(UC_ARM_REG_R1)==0
 u.mem_write(base+0x134,bytes.fromhex('67452301'))
 for pc in [0x131d78,0x132084]:
  u.reg_write(UC_ARM_REG_R0,0);execute(pc,pc+4);assert u.reg_read(UC_ARM_REG_R0)==0x1234567
 assert log==[[uc.UC_MEM_WRITE,hex(base+34),1],[uc.UC_MEM_READ,hex(base+34),1]]+[[uc.UC_MEM_READ,hex(base+0x134),4]]*2
 results[v]=log
print(results);(p/'touchfields31.json').write_text(json.dumps(results,indent=2))
