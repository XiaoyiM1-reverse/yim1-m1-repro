"""Bind local dispatch tests to the current RAM module and audit all unresolved PCs."""
from trial31 import trial,base,d,sha,r,struct,json
import unicorn as uc
from unicorn.arm_const import *
from capstone.arm import ARM_REG_R0,ARM_INS_BLX
if not __debug__:raise RuntimeError('checks required')
def load(name):return json.loads((d/(name+'.json')).read_text())
module=sha(trial);assert module==load('readback31')['module']==load('model-suite31')['baseline']
def bound(name):
 doc=load(name);assert doc['module']==module,name;return doc
review=load('callback-review31');unknown={pc:int(mode) for pc,mode,_,status,_,_ in r.ind.rows if status=='unresolved'}
methods=bound('methods31')['rows'];cases=bound('dispatch-cases31')['results'];runtime=bound('runtime-calls31')['tests'];menu=bound('menu-bounds31')['counts']
assert len(methods)==81 and len(cases)==18 and len(runtime)==8
assert set(menu)==set(map(str,range(64,68))) and all(max(map(int,row))<=20 and sum(row.values())==3360 for row in menu.values())
classes={'table':set(review['tables']),'conditional':set(review['conditional']),'methods':{x['site'] for x in methods},'fragments':{x[0] for x in cases},'runtime':{x[0] for x in runtime}}
assert list(map(len,classes.values()))==[11,9,9,4,4] and set.union(*classes.values())==set(unknown) and len(unknown)==37
assert classes['methods']|classes['runtime']|classes['fragments']==set(review['unclassified'])
u=uc.Uc(uc.UC_ARCH_ARM,uc.UC_MODE_ARM);u.ctl_set_cpu_model(UC_CPU_ARM_946)
u.mem_map(base,0x59000,5);u.mem_write(base,bytes(trial[:0x58600]));u.mem_map(0x55f0000,0x56000,5);u.mem_write(0x55f0000,bytes(trial[0x75f00:]))
observed=[]
for k in ('tables','conditional'):
 for key,info in review[k].items():
  pc=int(key,16);mode=unknown[key];i=r.ind.insns[pc|mode];assert i.id==ARM_INS_BLX and bytes(i.bytes)==trial[pc-base:pc-base+i.size]
  reg=i.operands[0].reg-ARM_REG_R0;assert 0<=reg<=12
  for n,s in enumerate(info['targets']):
   dest=int(s,16)
   if k=='tables':assert int.from_bytes(u.mem_read(int(info['slot'],16)+4*n,4),'little')==dest
   assert dest in r.ind.insns or 0x55f0000<=dest<0x55f0000+len(trial)-0x75f00
   u.reg_write(UC_ARM_REG_R0+reg,dest);u.reg_write(UC_ARM_REG_LR,0);u.emu_start(pc|mode,0,count=1)
   assert u.reg_read(UC_ARM_REG_PC)==dest&~1 and (u.reg_read(UC_ARM_REG_CPSR)>>5)&1==dest&1 and u.reg_read(UC_ARM_REG_LR)==(pc+i.size)|mode
   observed.append([key,s])
assert len(observed)==49
print('classified',len(unknown),'single steps',len(observed));(d/'dispatch-ledger31.json').write_text(json.dumps(dict(module=module,classes={k:sorted(v) for k,v in classes.items()},branch_checks=observed,scope='supplied register values, no target execution; not proof of runtime reachability or exhaustiveness'),indent=2))
