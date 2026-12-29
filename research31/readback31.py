"""Read the actual trial bytes via Capstone, separately from relocation encoding."""
from trial31 import trial,base,d,sha,r
import capstone as cs,collections,json
if not __debug__:raise RuntimeError('assertions required')
arm=cs.Cs(cs.CS_ARCH_ARM,cs.CS_MODE_ARM);arm.detail=True
counts=collections.Counter();pcs=set()
for pc,thumb,old,via in sorted(r.ind.f.external):
 assert pc not in pcs;pcs.add(pc)
 expected=r.lookup[old]
 if via.startswith('literal:'):
  slot=int(via.split(':')[1],16);assert slot in r.ind.f.pool and slot not in r.ind.f.occupied
  got=int.from_bytes(trial[slot-base:slot-base+4],'little');counts['literal']+=1
 else:
  assert not thumb
  i=next(arm.disasm(bytes(trial[pc-base:pc-base+4]),pc,count=1))
  assert i.mnemonic==via and i.operands[0].type==cs.arm.ARM_OP_IMM
  got=i.operands[0].imm;counts['direct']+=1
 assert got==expected,(hex(pc),hex(got),hex(expected))
for pc,mode,via,status,value,origin in r.ind.rows:
 if not value or int(value,16)>=base or 'arithmetic' in status:continue
 addr=int(origin,16);assert addr in r.ind.f.pool
 assert int.from_bytes(trial[addr-base:addr-base+4],'little')==r.lookup[int(value,16)]
 counts['indirect_literal']+=1
assert len(pcs)==715
report=dict(module=sha(trial),references=counts,uncertain=sum(not row[4] for row in r.ind.rows),scope='direct and pool word readback, not dynamic coverage')
print(report);(d/'readback31.json').write_text(json.dumps(report,indent=2))
