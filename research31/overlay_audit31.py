"""Read-only ADRP compatibility inventory. No execution or changes to the original overlay."""
from pathlib import Path
import struct,collections,csv,hashlib,json
import capstone as c
from capstone.arm import *
if not __debug__:raise RuntimeError('assertions required')
root=Path(__file__).resolve().parents[1];d=root/'build/lab31'
b=(root/'out/7_3.2+增强版/M1PLUS.BIN').read_bytes()[0x75f00:];base=0x55f0000;end=base+len(b)
assert hashlib.sha256(b).hexdigest()=='5dad05bdcb9c06b63da6e39826292502849cf7e39d55601664d00cf1478ba55f'
assert b[:4]==b'ADRP' and sum(i for i, in struct.iter_unpack('<I',b))&0xffffffff==0
eng=[c.Cs(c.CS_ARCH_ARM,m) for m in (0,c.CS_MODE_THUMB)]
for e in eng:e.detail=True
roots=struct.unpack_from('<6I',b,16);queue=collections.deque(roots);seen=set();used=set();pools=collections.defaultdict(list);bad=[];unknown=[];hits=[]
def word(h):return struct.unpack_from('<I',b,h-base)[0]
# Audit all recognized interworking veneers, even if the task callback is indirect.
veneers={}
for h in range(base+0x21320,base+0x215ac,4):
 if word(h)==0xe59fc000 and word(h+4)==0xe12fff1c:
  veneers[h]=word(h+8);queue.append(h)
  if base<=veneers[h]<end:queue.append(veneers[h])
 elif word(h)==0xe51ff004:queue.append(h)
while queue:
 a=queue.popleft();mode=a&1;pc=a&~1
 while base+40<=pc<end and (pc,mode) not in seen:
  i=next(eng[mode].disasm(b[pc-base:pc-base+4],pc,count=1),None)
  if i is None or pc in used:bad.append(hex(pc));break
  seen.add((pc,mode));used.update(range(pc,pc+i.size,2));args=i.operands;always=i.cc in (ARM_CC_AL,ARM_CC_INVALID)
  if i.id in (ARM_INS_B,ARM_INS_BL,ARM_INS_BLX,ARM_INS_BX):
   if args[0].type==ARM_OP_IMM:queue.append(args[0].imm|(mode^int(i.id==ARM_INS_BLX)))
   elif args[0].reg!=ARM_REG_LR:unknown.append(hex(pc))
   if always and i.id in (ARM_INS_B,ARM_INS_BX):break
  elif i.id==ARM_INS_LDR and len(args)==2 and args[1].type==ARM_OP_MEM and args[1].mem.base==ARM_REG_PC and not args[1].mem.index:
   slot=((pc+4)&~3 if mode else pc+8)+args[1].mem.disp
   if base<=slot<=end-4:
    pools[slot].append(pc);v=word(slot)
    if args[0].reg==ARM_REG_PC and base<=v<end:queue.append(v)
    elif base+40<=v<base+0x215ac and v%4!=2:
     entry=next(eng[v&1].disasm(b[(v&~1)-base:(v&~1)-base+4],v&~1,count=1),None)
     if entry and entry.id==ARM_INS_PUSH and 'lr' in entry.op_str:queue.append(v)
   if args[0].reg==ARM_REG_PC and always:break
  elif always and ARM_REG_PC in i.regs_access()[1]:break
  pc+=i.size
mapping={}
for filename,src,dst in [('callback-edgecheck31.csv',0,1),('link31.csv',1,2),('source31.csv',0,1),('map.csv',2,3),('ram-deltas31.csv',0,1),('ram-source31.json',0,1)]:
 if filename.endswith('.json'):rows=list(json.loads((d/filename).read_text()).items())
 else:
  with (d/filename).open(encoding='utf-8-sig') as fp:rows=list(csv.reader(fp))[1:]
 for r in rows:
  if r[dst]:mapping.setdefault(int(r[src],16),set()).add(int(r[dst],16))
for slot,pcs in sorted(pools.items()):
 value=word(slot)
 if value in mapping and value not in mapping[value]:hits.append([hex(slot),hex(value),list(map(hex,sorted(mapping[value]))),list(map(hex,pcs))])
report=dict(sha256=hashlib.sha256(b).hexdigest(),instructions=len(seen),literal_slots=len(pools),unresolved=len(unknown),decode_conflicts=bad,pool_overlap=len(used & pools.keys()),changed_candidates=hits,scope='six roots plus interworking veneers and likely callbacks; no indirect completeness claim')
print({k:v for k,v in report.items() if k not in ('changed_candidates','decode_conflicts')},'bad',len(bad),'candidates',len(hits));print(hits[:6]);(d/'overlay-audit31.json').write_text(json.dumps(report,indent=2))
