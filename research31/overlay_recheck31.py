"""Independent propagation on model bytes, re-decoding PC-relative references."""
from overlay_readers31 import *
from overlay_indirect31 import f,rows,analyze,SimpleNamespace,Counter
from overlay_dispatch31 import lookup
literal={int(old,16):int(new,16) for _,kind,old,new,_ in refs['literals'] if kind=='code candidate'}
for _,old,new,_ in refs['computed']:literal[int(old,16)]=int(new,16)
literal.update({0x1b0860:0x1b0820,0x1b07dc:0x1b079c,0x42ff98:0x42ff70,0x4281d8:0x4281b0,0x2c9c:0x2c9c})
for h,t in literal.items():assert lookup.get(h,t)==t
pool=set()
for pc,mode in f.visited:
 i=next(f.engines[mode].disasm(bytes(model[pc-base:pc-base+4]),pc,count=1))
 if i.id==ARM_INS_LDR and len(i.operands)==2 and i.operands[1].type==ARM_OP_MEM and i.operands[1].mem.base==ARM_REG_PC and not i.operands[1].mem.index:
  addr=(((pc+4)&~3) if mode else pc+8)+i.operands[1].mem.disp
  if base<=addr<=base+len(model)-4:pool.add(addr)
assert pool==f.pool
sim=SimpleNamespace(**vars(f));sim.m=bytes(model);sim.pool=pool;sim.word=lambda h:struct.unpack_from('<I',sim.m,h-base)[0]
insns,pred,strict,abi=analyze(sim);checked=[];other=[]
for row in rows:
 pc=int(row['pc'],16);key=pc if pc in insns else pc|1;reg=insns[key].operands[0].reg
 if row['basis'] in ('unknown','two-instruction mock CPU'):continue
 old=int(row['target'],16);want=literal[old] if row['kind']=='stock' else old
 actual=abi[key].get(reg)
 assert actual and actual[0]==want,(row,actual,hex(want))
 if row['basis']=='strict':assert strict[key][reg]==actual
 (checked if row['kind']=='stock' else other).append((hex(pc),hex(old),hex(want)))
assert len(checked)==47 and len(other)==15
print('stock',len(checked),'internal',len(other),'changed',sum(o!=n for _,o,n in checked))
(p/'overlay-recheck31.json').write_text(json.dumps(dict(scope='simulation model, static propagation, no integration',model=sha256(model).hexdigest(),stock=checked,internal=other),indent=2))
