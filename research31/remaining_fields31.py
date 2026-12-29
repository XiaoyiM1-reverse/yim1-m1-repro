"""Micro-execute two stock ARM instruction sequences in both versions. No MMIO."""
from pathlib import Path
import sys,json,struct,hashlib
p=Path(__file__).resolve().parents[1]/'build/lab31';sys.path.insert(0,str(p.parent/'py31'))
import unicorn as uc
from unicorn.arm_const import *
if not __debug__:raise RuntimeError('checks required')
report={}
for v,delta,shift in [('32',0,0),('31',12,0x4c)]:
 code=(p/('text'+v+'.raw')).read_bytes();u=uc.Uc(uc.UC_ARCH_ARM,uc.UC_MODE_ARM);u.ctl_set_cpu_model(UC_CPU_ARM_946)
 u.mem_map(0x2000,0x440000);u.mem_write(0x2000,code);u.mem_map(0xc150b000,0x2000);u.mem_map(0xc1559000,4096);u.mem_map(0x800000,4096)
 sp=0x800800;u.reg_write(UC_ARM_REG_SP,sp);u.mem_write(sp,b'\x12\x34\x56\0')
 def run(pc,n):
  u.emu_start(pc,pc+n*4,count=n+1);assert u.reg_read(UC_ARM_REG_PC)==pc+n*4
 writes=[]
 u.hook_add(uc.UC_HOOK_MEM_WRITE,lambda u,t,a,n,x,_:writes.append((a,n,x)),begin=0xc150b000,end=0xc150cfff)
 # Address formation for two palette indices plus neighbors, first bank.
 for idx in (219,220,221,242,243,244):
  u.reg_write(UC_ARM_REG_R10,idx);u.reg_write(UC_ARM_REG_R7,0);u.reg_write(UC_ARM_REG_R6,0x70)
  run(0x524f8-shift,10)
  assert writes[-1]==(0xc150b9ec-delta+idx*4,4,int.from_bytes(bytes([0x70,0x12,0x56,0x34]),'little')),writes[-1]
 assert writes[1][0]==0xc150bd5c-delta and writes[4][0]==writes[1][0]+0x5c
 # Run as far as the memory initialization call with flag clear.
 start=0x19ecd0-(0x40 if v=='31' else 0)
 u.reg_write(UC_ARM_REG_R5,0);run(start,15)
 args=[u.reg_read(UC_ARM_REG_R0+i) for i in range(3)]
 assert args==[0xc1559754-delta,0,0x44],args
 assert u.reg_read(UC_ARM_REG_R6)==0xc1559414-delta
 report[v]=dict(text=hashlib.sha256(code).hexdigest(),palette=[hex(a) for a,n,x in writes],object_init=[hex(x) for x in args])
print(report);(p/'remaining-fields31.json').write_text(json.dumps(report,indent=2))
