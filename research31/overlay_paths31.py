"""Read-only control-flow checks for ADRP, with no radios or target execution."""
from overlay_indirect31 import rows,insns,pred,a,uc,json,Counter,UC_CPU_ARM_946,UC_ARM_REG_PC
from unicorn.arm_const import UC_ARM_REG_R0,UC_ARM_REG_R6,UC_ARM_REG_R7
from capstone.arm import *
if not __debug__:raise RuntimeError('assertions required')
origins={}
for row in rows:
 if row['basis']!='unknown':continue
 pc=int(row['pc'],16);reg=insns[pc].operands[0].reg;stack=list(pred[pc]);seen=set();defs=[]
 while stack:
  h=stack.pop()
  if h in seen:continue
  seen.add(h);i=insns[h]
  if reg in i.regs_access()[1] or not pred[h]:defs.append(h);continue
  stack.extend(pred[h])
 assert defs
 if len(defs)>1:
  assert pc in (0x55f6b18,0x560c454) and len(defs)==2
  kind='conditional'
 else:
  i=insns[defs[0]]
  if i.id==ARM_INS_LDR:kind='stack' if i.operands[1].mem.base==ARM_REG_SP else 'object'
  else:assert i.id==ARM_INS_MOV and i.operands[1].reg==ARM_REG_R0;kind='argument'
 origins[hex(pc)]={'kind':kind,'defs':[hex(v) for v in sorted(defs)]}
assert Counter(r['kind'] for r in origins.values())=={'conditional':2,'stack':2,'object':4,'argument':1}
# End before BLX. Simulate the zero and nonmatching cases as negative controls.
results=[]
for start,branch in [(0x55f6af8,0x55f6b18),(0x560c41c,0x560c454)]:
 for state in [0,1,2,3]:
  u=uc.Uc(uc.UC_ARCH_ARM,uc.UC_MODE_ARM);u.ctl_set_cpu_model(UC_CPU_ARM_946)
  u.mem_map(a.base,0x56000);u.mem_write(a.base,a.b);u.mem_protect(a.base,0x56000,uc.UC_PROT_READ|uc.UC_PROT_EXEC)
  u.mem_map(0x2000000,4096);u.mem_write(0x2000018,state.to_bytes(4,'little'));u.reg_write(UC_ARM_REG_R7,0x2000000);u.reg_write(UC_ARM_REG_R0,state)
  stop=branch if state in (1,2) else (0x560c460 if state==0 and branch==0x560c454 else branch+4)
  u.emu_start(start,stop,count=20);assert u.reg_read(UC_ARM_REG_PC)==stop
  target=None
  if stop==branch:
   target=u.reg_read(UC_ARM_REG_R0);assert target=={1:0x4283ec,2:0x35039c}[state]
   assert insns[branch].id==ARM_INS_BLX and insns[branch].operands[0].reg==ARM_REG_R0
  results.append([hex(start),state,hex(stop),hex(target) if target else None])
report=dict(input=a.report['sha256'],origins=origins,observations=results,scope='stock overlay fragments only; unresolved callback values remain unknown')
(a.d/'overlay-paths31.json').write_text(json.dumps(report,indent=2))
print(Counter(r['kind'] for r in origins.values()),'observed',results)
