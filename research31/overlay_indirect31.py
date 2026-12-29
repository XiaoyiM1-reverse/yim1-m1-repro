"""Classify ADRP indirect calls without modifying overlay bytes."""
from types import SimpleNamespace
from collections import Counter
import json
import overlay_audit31 as a
from register_flow31 import analyze
if not __debug__:raise RuntimeError('assertions required')
f=SimpleNamespace(seeds=set(a.roots)|set(a.veneers)|set(a.veneers.values()),visited=a.seen,engines=a.eng,m=a.b,base=a.base,pool=set(a.pools),word=a.word)
insns,pred,strict,abi=analyze(f)
assert len(insns)==len(abi)==len(strict)
rows=[]
for address in a.unknown:
 pc=int(address,16);key=pc if pc in insns else pc|1;i=insns[key];reg=i.operands[0].reg
 v=abi[key].get(reg);row=dict(pc=address,op=i.mnemonic+' '+i.op_str,basis='unknown')
 if v:
  dest,where=v
  if where in f.pool:assert f.word(where)==dest
  else:assert where in insns
  kind='stock' if 8192<=dest<0x43f438 else 'main' if 0x15da000<=dest<0x1632600 else 'overlay' if a.base<=dest<a.end else 'other'
  row.update(target=hex(dest),origin=hex(where),kind=kind,basis='strict' if strict[key].get(reg)==v else 'AAPCS',source='pool' if where in f.pool else 'arithmetic')
 rows.append(row)
assert len(rows)==len({r['pc'] for r in rows})==91
import sys
sys.path.insert(0,str(a.d.parent/'py31'))
import unicorn as uc
from unicorn.arm_const import UC_CPU_ARM_946,UC_ARM_REG_PC,UC_ARM_REG_CPSR
u=uc.Uc(uc.UC_ARCH_ARM,uc.UC_MODE_ARM);u.ctl_set_cpu_model(UC_CPU_ARM_946)
u.mem_map(a.base,0x56000);u.mem_write(a.base,a.b)
for row in rows:
 if row['op']!='bx pc':continue
 pc=int(row['pc'],16);dest=a.word(pc+8)
 assert a.word(pc)==0xe7fd4778 and a.word(pc+4)==0xe51ff004 and (dest,0) in a.seen
 u.emu_start(pc|1,dest,count=2)
 assert u.reg_read(UC_ARM_REG_PC)==dest and not u.reg_read(UC_ARM_REG_CPSR)&32
 row.update(kind='overlay',target=hex(dest),basis='two-instruction mock CPU',source='interworking veneer')
assert sum(t['basis']=='two-instruction mock CPU' for t in rows)==20
print(Counter(r['basis'] for r in rows),Counter(r.get('kind') for r in rows));print('stock',Counter(r['target'] for r in rows if r.get('kind')=='stock'))
(a.d/'overlay-indirect31.json').write_text(json.dumps(dict(sha256=a.report['sha256'],rows=rows),indent=2))
