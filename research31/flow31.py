"""Conservative recursive ARM/Thumb traversal of original main, not a linear scan."""
from refs31 import m,d,base
import capstone as cs,struct,collections,csv
from capstone.arm import *
if not __debug__:raise RuntimeError('checks required')
engines=[cs.Cs(cs.CS_ARCH_ARM,mode) for mode in (cs.CS_MODE_ARM,cs.CS_MODE_THUMB)]
for e in engines:e.detail=True
word=lambda a:struct.unpack_from('<I',m,a-base)[0]
end=base+len(m)
seeds={base+0x24,word(base+0x54),0x15f781d,0x15f7875,0x15f78f9,0x15f7989,0x15da354,0x15da36c,0x15da384}
with (d/'tables31.csv').open(encoding='utf-8-sig') as f:
 for row in csv.DictReader(f):
  if row['type']=='branch':seeds.add(word(int(row['record'],16)+12))
import os
expanded=os.environ.get('M1_TABLES31')=='1'
if expanded:
 # Task descriptor observed at simulated acre_tsk, not a direct branch.
 seeds.add(0x15dcc94)
 assert word(0x15f93b0)==0xe354000f and word(0x15f9448)==0x160f96c
 seeds.update(word(0x160f96c+4*n) for n in range(15))
explore=os.environ.get('M1_CALLBACKS31')=='1'
if explore:
 assert expanded
 with (d/'callback-seeds.csv').open() as fp:
  for row in csv.DictReader(fp):
   addr=int(row['target'],16);assert word(int(row['source'],16))==addr
   seeds.add(addr)
 if os.environ.get('M1_DEEP31','1')=='1':
  for slot in range(0x160f088,0x160f0ac,4):
   record=word(slot);assert record==0x160f0ac+8*(slot-0x160f088)
   seeds.update(word(record+n) for n in range(4,32,4) if word(record+n))
  for h in range(base+32,0x160b6c4,4):
   if word(h) in {0x15dabd4,0x15dad38,0x15e2f55,0x15e6d79,0x15ec138,0x15edcd0,0x15ee844,0x15f5d50,0x15f5e40,0x15f6048,0x15f7341,0x15f7361,0x15f7e14,0x15f8328,0x15fe060,0x1603f18,0x1603f48,0x160b3a0}:seeds.add(word(h))
queue=collections.deque(sorted(seeds));visited=set();external=set();unresolved=set();pool=set();bad=[];overlap=set();occupied={}
def edge(pc,mode,to,how):
 if base+32<=to<end:queue.append(to)
 elif 0x2000<=to<0x43f438:external.add((pc,mode,to,how))
 else:unresolved.add((pc,mode,hex(to),how))
while queue:
 addr=queue.popleft();mode=addr&1;pc=addr&~1;regs={}
 while base+32<=pc<end and (pc,mode) not in visited:
  if pc%4 and not mode:bad.append(hex(pc));break
  visited.add((pc,mode));ins=next(engines[mode].disasm(m[pc-base:pc-base+4],pc,count=1),None)
  if ins is None:bad.append(hex(pc));break
  for h in range(pc,pc+ins.size,2):
   if h in occupied:overlap.add(h)
   occupied[h]=(pc,mode)
  ops=ins.operands;always=ins.cc in (ARM_CC_AL,ARM_CC_INVALID);nxt=pc+ins.size
  if ins.id in (ARM_INS_BLX,ARM_INS_BL,ARM_INS_B,ARM_INS_BX):
   call=ins.id in (ARM_INS_BL,ARM_INS_BLX);op=ops[0]
   if op.type==ARM_OP_IMM:edge(pc,mode,op.imm|(mode^int(ins.id==ARM_INS_BLX)),ins.mnemonic)
   elif op.reg in regs:
    val,where=regs[op.reg];edge(pc,mode,val,'literal:'+hex(where))
   elif op.reg!=ARM_REG_LR:unresolved.add((pc,mode,'?',ins.mnemonic+' '+ins.op_str))
   # Both callers terminate in a Thumb loop; the next bytes are literal pools.
   if call and op.type==ARM_OP_IMM and op.imm==0x1609dac:
    assert m[0x1609e16-base:0x1609e18-base]==bytes.fromhex('fae7')
    break
   if not call and always:break
   regs.clear()
  else:
   written=ins.regs_access()[1]
   for reg in written:regs.pop(reg,None)
   if ins.id==ARM_INS_LDR and len(ops)==2 and ops[1].type==ARM_OP_MEM and ops[1].mem.base==ARM_REG_PC and not ops[1].mem.index:
    where=((pc+4)&~3 if mode else pc+8)+ops[1].mem.disp
    if base<=where<=end-4:
     val=word(where);pool.add(where)
     if ops[0].reg==ARM_REG_PC:edge(pc,mode,val,'literal:'+hex(where))
     elif always:regs[ops[0].reg]=(val,where)
   if ARM_REG_PC in written and always:
    if ins.id not in (ARM_INS_POP,ARM_INS_LDM,ARM_INS_LDR) and ins.op_str!='pc, lr':unresolved.add((pc,mode,'?',ins.mnemonic+' '+ins.op_str))
    break
  pc=nxt
for name,items in [('edges',external),('unknown',unresolved)]:
 with (d/(('callbacks31-' if explore else 'expanded31-' if expanded else 'main31-')+name+'.csv')).open('w',newline='') as f:
  w=csv.writer(f);w.writerow(['pc','thumb','target','via']);w.writerows((hex(a),b,hex(c) if isinstance(c,int) else c,k) for a,b,c,k in sorted(items))
print('seeds',len(seeds),'instructions',collections.Counter(b for a,b in visited),'outside',len(external),'unique',len({v[2] for v in external}),'unresolved',len(unresolved),'invalid',bad[:10],len(bad),'overlap',len(overlap),'pool conflict',len(pool&occupied.keys()))
