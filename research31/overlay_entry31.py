"""Negative compatibility test: observe the stock transfer boundary, never enter stock code."""
from overlay_dispatch31 import b,base,p,lookup,uc,struct,json,UC_CPU_ARM_946,UC_ARM_REG_PC
from unicorn.arm_const import UC_ARM_REG_R0,UC_ARM_REG_SP,UC_ARM_REG_LR
if not __debug__:raise RuntimeError('checks required')
traces=[]
for field,arg in [(9,1),(8,0),(8,1)]:
 start=struct.unpack_from('<I',b,field*4)[0]
 u=uc.Uc(uc.UC_ARCH_ARM,uc.UC_MODE_ARM);u.ctl_set_cpu_model(UC_CPU_ARM_946)
 u.mem_map(base,0x56000);u.mem_write(base,b);u.mem_map(0x2000000,0x2000);u.mem_map(0x191000,0x1000,uc.UC_PROT_ALL)
 u.reg_write(UC_ARM_REG_SP,0x2001000);u.reg_write(UC_ARM_REG_R0,arg)
 path=[]
 def trace(u,pc,n,_):
  assert base<=pc<base+len(b)
  path.append(hex(pc))
 u.hook_add(uc.UC_HOOK_CODE,trace)
 stop=0x55f92cc if field==8 and arg else 0x191bf0
 u.emu_start(start,stop,count=10)
 assert u.reg_read(UC_ARM_REG_PC)==stop
 if stop==0x191bf0:
  assert path[-1]=='0x5611328' and lookup[stop]==0x191bb4
  assert u.reg_read(UC_ARM_REG_LR)==(0x55f681c if field==9 else 0x55f92c0)
 else:assert '0x5611328' not in path
 traces.append(dict(field=field,arg=arg,path=path,stop=hex(stop)))
print(traces);(p/'overlay-entry31.json').write_text(json.dumps(traces,indent=2))
