"""Check address relationships on original overlay and stock snapshots. No patching."""
from overlay_indirect31 import a,insns,abi,rows,uc,UC_CPU_ARM_946,UC_ARM_REG_PC
from unicorn.arm_const import UC_ARM_REG_R0
from capstone.arm import ARM_REG_R0
import map31 as m
import json
if not __debug__:raise RuntimeError('checks required')
assert (a.d/'text32.raw').read_bytes()[:len(m.x)]==m.x and (a.d/'text31.raw').read_bytes()[:len(m.y)]==m.y
cases=[(0x560cf1c,0x42fe64,0x134),(0x560ca78,0x428170,0x27c),(0x560c474,0x428170,0x68),(0x56111e0,0x1b0860,-0x84),(0x560c444,0x428170,0x27c)]
def match(h):
 j,why=m.lookup(h-8192);assert j is not None and why.startswith('exact'),(hex(h),why)
 return j+8192
u=uc.Uc(uc.UC_ARCH_ARM,uc.UC_MODE_ARM);u.ctl_set_cpu_model(UC_CPU_ARM_946)
u.mem_map(a.base,0x56000);u.mem_write(a.base,a.b);u.mem_protect(a.base,0x56000,uc.UC_PROT_READ|uc.UC_PROT_EXEC)
results=[]
for addr,source,delta in cases:
 i=insns[addr];rd,rs=[arg.reg-ARM_REG_R0 for arg in i.operands[:2]]
 assert 0<=rs<=12 and 0<=rd<=12 and abi[addr][i.operands[1].reg][0]==source
 new_src=match(source);new_dest=match(source+delta)
 assert new_dest-new_src==delta
 for start,want in [(source,source+delta),(new_src,new_dest),(source+4,source+4+delta)]:
  u.reg_write(UC_ARM_REG_R0+rs,start);u.emu_start(addr,addr+4,count=1)
  assert u.reg_read(UC_ARM_REG_PC)==addr+4 and u.reg_read(UC_ARM_REG_R0+rd)==want
  if start==source+4:assert want!=new_dest
 results.append(dict(site=hex(addr),old=hex(source),new=hex(new_src),destination=hex(new_dest),displacement=delta))
# A stable displacement is insufficient if the live base still uses the old value.
assert all(t['old']!=t['new'] for t in results)
report=dict(overlay=a.report['sha256'],cases=results,scope='synthetic input registers; original unmodified code; stop before target dispatch',stale_original_bases=len(results))
(a.d/'overlay-constraints31.json').write_text(json.dumps(report,indent=2));print('matched displacements',len(results),'stale original bases',report['stale_original_bases'])
