"""Intraprocedural must analysis for register-indirect calls. AAPCS assumption explicit."""
import flow31 as f
from capstone.arm import *
from collections import defaultdict,Counter,deque
import csv
if not __debug__:raise RuntimeError('assertions required')
assert not (f.overlap or f.bad or f.pool.intersection(f.occupied))
insns={};pred=defaultdict(set);roots=set(f.seeds);outgoing=defaultdict(set)
for pc,mode in f.visited:
 i=next(f.engines[mode].disasm(f.m[pc-f.base:pc-f.base+4],pc,count=1));insns[pc|mode]=i
for key,i in insns.items():
 pc=i.address;mode=key&1;ops=i.operands;always=i.cc in (ARM_CC_AL,ARM_CC_INVALID);call=i.id in (ARM_INS_BL,ARM_INS_BLX)
 def add(k):
  if k in insns:pred[k].add(key);outgoing[key].add(k)
 if (call or i.id in (ARM_INS_B,ARM_INS_BX)) and ops[0].type==ARM_OP_IMM:
  target=ops[0].imm|(mode^int(i.id==ARM_INS_BLX))
  if call:roots.add(target)
  else:add(target)
 if call or not always or (i.id not in (ARM_INS_B,ARM_INS_BX) and ARM_REG_PC not in i.regs_access()[1]):add(key+i.size)
roots.update(k for k in insns if not pred[k]);roots.intersection_update(insns)
volatile={ARM_REG_R0,ARM_REG_R1,ARM_REG_R2,ARM_REG_R3,ARM_REG_R12,ARM_REG_LR,ARM_REG_PC}
def solve(preserve):
 states={k:{} for k in roots};queue=deque(sorted(roots))
 while queue:
  k=queue.popleft();i=insns[k];state=states[k];ops=i.operands;cur=state.copy()
  if i.id==ARM_INS_POP and ARM_REG_PC in i.regs_access()[1] and i.cc not in (ARM_CC_AL,ARM_CC_INVALID):
   # Only the not-taken branch falls through. A taken POP {...,pc} returns.
   assert outgoing[k] <= {k+i.size}
  elif i.id in (ARM_INS_BL,ARM_INS_BLX):
   cur={r:v for r,v in state.items() if preserve and r not in volatile}
  else:
   for r in i.regs_access()[1]:cur.pop(r,None)
   if i.cc in (ARM_CC_AL,ARM_CC_INVALID) and len(ops)==2 and ops[0].type==ARM_OP_REG:
    a,b=ops
    if i.id==ARM_INS_LDR and b.type==ARM_OP_MEM and b.mem.base==ARM_REG_PC and not b.mem.index:
     addr=((i.address+4)&~3 if k&1 else i.address+8)+b.mem.disp
     if addr in f.pool:cur[a.reg]=(f.word(addr),addr)
    if i.id in (ARM_INS_MOV,ARM_INS_MOVS) and b.type==ARM_OP_REG and b.reg in state and not b.shift.value:cur[a.reg]=state[b.reg]
   if i.cc in (ARM_CC_AL,ARM_CC_INVALID) and len(ops) in (2,3) and ops[0].type==ARM_OP_REG and ops[-1].type==ARM_OP_IMM and not ops[-1].shift.value:
    dstreg=ops[0].reg;imm=ops[-1].imm&0xffffffff
    if i.id in (ARM_INS_MOV,ARM_INS_MOVS):cur[dstreg]=(imm,k)
    elif i.id in (ARM_INS_ADD,ARM_INS_SUB,ARM_INS_ORR) and ops[-2].type==ARM_OP_REG and ops[-2].reg in state:
     old=state[ops[-2].reg][0]
     val={ARM_INS_ADD:old+imm,ARM_INS_SUB:old-imm,ARM_INS_ORR:old|imm}[i.id]
     cur[dstreg]=(val&0xffffffff,k)
  for dst in outgoing[k]:
   new=cur if dst not in states else {r:v for r,v in states[dst].items() if cur.get(r)==v}
   if states.get(dst)!=new:states[dst]=new;queue.append(dst)
 return states
strict=solve(False);abi=solve(True)
rows=[]
for pc,mode,_,via in sorted(f.unresolved):
 k=pc|mode;r=insns[k].operands[0].reg;val=abi.get(k,{}).get(r);why='unresolved'
 if val:
  why='strict' if strict.get(k,{}).get(r)==val else 'AAPCS-dependent'
  if val[1] in f.pool:assert f.word(val[1])==val[0]
  else:why+=' arithmetic';assert val[1] in insns
 rows.append([hex(pc),mode,via,why,hex(val[0]) if val else '',hex(val[1]) if val else ''])
for pc,mode,to,how in f.external:
 if not how.startswith('literal:'):continue
 k=pc|mode;i=insns[k];where=int(how.split(':')[1],16)
 if i.id==ARM_INS_LDR:
  assert i.operands[0].reg==ARM_REG_PC and f.word(where)==to
 else:assert abi[k].get(i.operands[0].reg)==(to,where)
assert len(abi)==len(insns) and len(rows)==(108 if f.explore else 59)
with (f.d/('callback-indirect31.csv' if f.explore else 'indirect31.csv')).open('w',newline='') as fp:
 w=csv.writer(fp);w.writerow(['pc','thumb','via','status','candidate','pool_or_defining_instruction']);w.writerows(rows)
print('reached',len(abi),'of',len(insns),Counter(t[3] for t in rows));print(Counter(t[4] for t in rows))
