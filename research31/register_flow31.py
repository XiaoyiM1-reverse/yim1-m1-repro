from capstone.arm import *
from collections import defaultdict,deque

def analyze(f):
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
 return insns,pred,strict,abi
