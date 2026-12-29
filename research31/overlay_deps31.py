"""Inventory local overlay transfer dependencies; no changes to ADRP."""
import overlay_audit31 as a
import overlay_dispatch31 as dispatch
import map31 as mapper
import rammap31 as ram
from capstone.arm import *
import json,collections
if not __debug__:raise RuntimeError('checks required')
refs=[];methods={}
def target(v):
 if v not in methods:
  j,why=mapper.lookup(v-8192)
  if j is None:methods[v]=(None,'unresolved')
  else:methods[v]=(j+8192,why)
 return methods[v]
for slot,pcs in sorted(a.pools.items()):
 v=a.word(slot)
 if 0xc14e10c4<=v<=0xc15747c4:
  refs.append([hex(slot),'RAM',hex(v),hex(ram.resolve(v)),list(map(hex,pcs))]);continue
 if not 0x100000<=v<0x43f438 or v in [4000000,4000001] or slot>=0x5611320:continue
 t,why=target(v)
 if v in dispatch.lookup:assert t==dispatch.lookup[v]
 refs.append([hex(slot),'code candidate',hex(v),hex(t) if t else None,list(map(hex,pcs))])
# Strict local pair MOV/ORR followed by BLX reg. Distinguish shared branch targets.
combined=[]
for pc,mode in sorted(a.seen):
 if mode or not all((pc+k,0) in a.seen for k in [4,8]):continue
 x,y,z=[a.word(pc+k) for k in [0,4,8]]
 if x&0xffff0000!=0xe3a00000 or z&0xfffffff0!=0xe12fff30:continue
 reg=z&15
 if (x>>12)&15!=reg or y>>12!=0xe3800+17*reg:continue
 ins=list(a.eng[0].disasm(a.b[pc-a.base:pc-a.base+12],pc));assert len(ins)==3
 value=(ins[0].operands[-1].imm|ins[1].operands[-1].imm)&0xffffffff
 if not 8192<=value<0x43f438:continue
 t,why=target(value);combined.append([hex(pc),hex(value),hex(t) if t else None,why])
assert len(refs)==42 and not a.bad and not (a.used & a.pools.keys())
result=dict(overlay=a.report['sha256'],literals=refs,computed=combined,unresolved_register_transfers=a.unknown,scope='static leads only; unchanged overlay; not a release')
(a.d/'overlay-dependencies31.json').write_text(json.dumps(result,indent=2))
print('literal counts',collections.Counter(r[1] for r in refs),'missing',[t for t in refs if not t[3]],'computed',combined)
