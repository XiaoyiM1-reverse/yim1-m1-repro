"""Enumerate known table targets without claiming runtime coverage."""
import os
os.environ.update(M1_TABLES31='1',M1_CALLBACKS31='1')
from indirect31 import *
from refs31 import image
import struct,json
adrp=image[0x75f00:];addr=0x55f0000
assert adrp[:4]==b'ADRP' and len(adrp)==int.from_bytes(adrp[4:8],'little') and sum(t[0] for t in struct.iter_unpack('<I',adrp))&0xffffffff==0
slotmap={}; other=[]
for pc,mode,via,status,value,origin in rows:
 if status!='unresolved':continue
 k=int(pc,16)|mode;reg=insns[k].operands[0].reg;slot=None
 for _ in range(10):
  if len(pred[k])!=1:break
  k=next(iter(pred[k]));i=insns[k]
  if reg not in i.regs_access()[1]:continue
  if i.id==ARM_INS_LDR and i.operands[1].mem.base in abi[k]:
   mem=i.operands[1].mem;slot=abi[k][mem.base][0]+mem.disp
   if mem.index:
    assert slot==0x160f96c and i.operands[1].shift.value==2
    if pc=='0x15f93a8':
     assert mem.index==ARM_REG_R4 and f.word(0x15f938c)==0xe3a04000 and f.word(0x15f93ac)==0xe2844001 and f.word(0x15f93b0)==0xe354000f
    else:
     assert pc=='0x15faeac' and mem.index==ARM_REG_R5 and f.word(0x15fae8c)==0xe3a05000 and f.word(0x15faeb0)==0xe2855001 and f.word(0x15faeb4)==0xe355000f
    targets=[f.word(slot+n*4) for n in range(15)]
    assert all(f.base<=t<f.end for t in targets)
   else:
    assert addr+16<=slot<addr+40 and slot%4==0
    targets=[struct.unpack_from('<I',adrp,slot-addr)[0]]
    assert addr+40<=targets[0]<addr+len(adrp)
   slotmap[pc]=dict(slot=hex(slot),targets=list(map(hex,targets)))
  break
 if slot is None:other.append(pc)
print('tables',len(slotmap),'other',other)
print('missing main callbacks',list(map(hex,sorted({int(t,16) for r in slotmap.values() for t in r['targets'] if int(t,16)<f.end and int(t,16) not in insns}))))
(f.d/'callback31.json').write_text(json.dumps(dict(tables=slotmap,remaining=other),indent=2))
# These are conditional candidate sets, not claims of actual execution.
conditional={}
for pc in [0x15e7218,0x15e722e,0x15e7252,0x15e725a,0x15e7262,0x15e727a,0x15e727e,0x15e72b0]:
 reg=ARM_REG_R6 if pc==0x15e7252 else ARM_REG_R5 if pc==0x15e72b0 else ARM_REG_R4
 assert insns[pc|1].operands[0].reg==reg
 caller=0x15f4f89
 assert insns[caller].operands[0].imm==0x15e71f0
 target=abi[caller][ARM_REG_R1 if reg==ARM_REG_R6 else ARM_REG_R0][0]
 assert target in insns and target in (0x15f7341,0x15f7361)
 conditional[hex(pc)]={'via':'known caller 0x15f4f88 only','targets':[hex(target)]}
assert insns[0x1607209].operands[0].reg==ARM_REG_R2
pair=[]
for h in [0x16071e6,0x16071ea]:
 op=insns[h|1];assert op.id==ARM_INS_LDR and op.operands[0].reg==ARM_REG_R2 and op.operands[1].mem.base==ARM_REG_PC
 dest=f.word(((h+4)&~3)+op.operands[1].mem.disp);assert dest in insns;pair.append(hex(dest))
conditional['0x1607208']={'via':'conditional literals','targets':pair}
assert set(conditional)<=set(other) and len(slotmap)==11
remaining=sorted(set(other)-set(conditional));print('tables',len(slotmap),'conditional',len(conditional),'unclassified',len(remaining))
(f.d/'callback-review31.json').write_text(json.dumps(dict(tables=slotmap,conditional=conditional,unclassified=remaining),indent=2))
