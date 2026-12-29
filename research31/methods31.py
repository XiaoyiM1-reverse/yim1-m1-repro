"""Exercise isolated real dispatch prefixes without calling any methods.
Synthetic indices are not evidence that all combinations are reachable.
"""
from trial31 import trial,base,d,r,sha,json,struct
import unicorn as uc
from unicorn.arm_const import *
if not __debug__:raise RuntimeError('checks required')
# index instruction, index register, first instruction after slot read, result register, byte offset, transfer, optional null skip
sites=[(0x15ea60a,0,0x15ea618,2,12,0x15ea61c,None),
 (0x15ed44c,3,0x15ed45a,1,8,0x15ed45c,None),
 (0x15edc54,0,0x15edc62,0,28,0x15edc66,0x15edc72),
 (0x15edc78,4,0x15edc86,0,4,0x15edc8a,0x15edc8c),
 (0x15f14aa,0,0x15f14b8,3,16,0x15f14c4,None),
 (0x15f48f2,0,0x15f4900,0,28,0x15f4906,0x15f490a),
 (0x15f689c,2,0x15f68aa,3,16,0x15f68ae,None),
 (0x15f69e0,5,0x15f69ee,1,20,0x15f69f2,None),
 (0x15f6c2a,0,0x15f6c3a,3,16,0x15f6c46,None)]
def word(h):return struct.unpack_from('<I',trial,h-base)[0]
report=[];unknown={int(t[0],16) for t in r.ind.rows if t[3]=='unresolved'}
for start,idx,after,dest,field,call,skip in sites:
 assert call in unknown and r.ind.insns[call|1].op_str=='r'+str(dest)
 for n in range(9):
  tab=0x160f088+n*4;record=word(tab);assert record==0x160f0ac+n*32
  expected=word(record+field);assert not expected or expected in r.ind.insns
  u=uc.Uc(uc.UC_ARCH_ARM,uc.UC_MODE_ARM);u.ctl_set_cpu_model(UC_CPU_ARM_946)
  u.mem_map(base,0x59000,uc.UC_PROT_READ|uc.UC_PROT_EXEC);u.mem_write(base,bytes(trial[:0x58600]));u.mem_map(0x2000000,4096)
  u.reg_write(UC_ARM_REG_SP,0x2000800);u.reg_write(UC_ARM_REG_R0+idx,64+n)
  reads=[];u.hook_add(uc.UC_HOOK_MEM_READ,lambda u,t,a,size,v,_:reads.append((a,size)),begin=0x160f088,end=0x160f1cb)
  stop=call if expected else skip or after
  u.emu_start(start|1,stop,count=24)
  assert u.reg_read(UC_ARM_REG_PC)==stop and u.reg_read(UC_ARM_REG_R0+dest)==expected,(hex(call),n,hex(expected),reads)
  assert reads==[(tab,4),(record+field,4)]
  report.append(dict(site=hex(call),index=64+n,target=hex(expected),status='call-boundary' if expected else 'null-skip' if skip else 'null-input-unproven'))
from refs31 import image
for lo,hi in [(0x160f088,0x160f1cc)]+[(s,c+2) for s,_,_,_,_,c,_ in sites]:
 assert image[lo-base:hi-base]==trial[lo-base:hi-base],hex(lo)
assert len(report)==81
from collections import Counter
print(Counter(t['status'] for t in report));print([t for t in report if t['status']=='null-input-unproven'])
(d/'methods31.json').write_text(json.dumps(dict(module=sha(trial),scope='synthetic indices; no target execution',rows=report),indent=2))
