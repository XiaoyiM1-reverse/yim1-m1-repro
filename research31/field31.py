"""Cross-check inferred fields by matched effective addresses on straight ARM paths."""
from pathlib import Path
import csv,json,struct,collections,capstone as cs
from capstone.arm import *
if not __debug__:raise RuntimeError('assertions required')
p=Path(__file__).resolve().parents[1]/'build/lab31'
fields={int(r[1],16) for r in json.loads((p/'ram-main31.json').read_text()) if r[-1]=='inferred'}
fields.update([0xc1559754,0xc1559eb4,*range(0xc1510e8c,0xc1510ea0,4)])
eng=cs.Cs(cs.CS_ARCH_ARM,cs.CS_MODE_ARM);eng.detail=True
text={v:(p/f'text{v}.raw').read_bytes() for v in ['32','31']}
def read(v,pc):return struct.unpack_from('<I',text[v],pc-8192)[0]
def trace(v,start):
 regs={};results={}
 for op in eng.disasm(text[v][start-8192:start-8192+96],start):
  args=op.operands;always=op.cc==ARM_CC_AL
  if op.id in [ARM_INS_B,ARM_INS_BL,ARM_INS_BLX,ARM_INS_BX] or ARM_REG_PC in op.regs_access()[1]:break
  orig=dict(regs)
  for r in op.regs_access()[1]:regs.pop(r,None)
  if not args or args[0].type!=ARM_OP_REG:continue
  if op.address==start:
   if not always or op.id!=ARM_INS_LDR or args[1].mem.base!=ARM_REG_PC:break
   regs[args[0].reg]=read(v,start+8+args[1].mem.disp);continue
  if len(args)==2 and args[1].type==ARM_OP_MEM and not args[1].mem.index and not op.writeback and args[1].mem.base in orig:
   eff=orig[args[1].mem.base]+args[1].mem.disp
   results[op.address-start]=(eff,op.mnemonic+' '+op.op_str,op.address)
  if not always:continue
  if len(args)==3 and op.id in (ARM_INS_ADD,ARM_INS_SUB) and args[1].type==ARM_OP_REG and args[1].reg in orig and args[2].type==ARM_OP_IMM and not args[2].shift.value:
   regs[args[0].reg]=orig[args[1].reg]+(1 if op.id==ARM_INS_ADD else -1)*args[2].imm
  elif len(args)==2 and op.id==ARM_INS_MOV and args[1].type==ARM_OP_REG and args[1].reg in orig and not args[1].shift.value:regs[args[0].reg]=orig[args[1].reg]
  if not regs:break
 return results
witnesses=collections.defaultdict(list);conflicts=[]
with (p/'ram-deltas31.csv').open() as fp:
 for row in csv.DictReader(fp):
  h=int(row['32'],16)
  if not any(abs(h-k)<4096 for k in fields):continue
  a,b=[int(row['load'+v],16) for v in ('32','31')];x,y=trace('32',a),trace('31',b)
  for off in sorted(x.keys() & y.keys()):
   old,desc,pc=x[off];new,desc2,pc2=y[off]
   if old not in fields or desc!=desc2:continue
   rec=[hex(a),hex(b),hex(pc),hex(pc2),desc,hex(old),hex(new)]
   if old-new!=12:conflicts.append(rec)
   else:witnesses[hex(old)].append(rec)
report={'matches':witnesses,'conflicts':conflicts,'missing':sorted(hex(a) for a in fields if hex(a) not in witnesses)}
print({k:len(v) for k,v in witnesses.items()},'missing',report['missing'],'conflicts',conflicts[:3]);(p/'field31.json').write_text(json.dumps(report,indent=2));assert not conflicts
