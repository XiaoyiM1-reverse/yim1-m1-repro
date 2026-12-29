"""Isolated dispatch fragments. Check selected target before executing the indirect transfer."""
from trial31 import trial,d,sha,base,struct,json,r
import unicorn as uc
from unicorn.arm_const import *
if not __debug__:raise RuntimeError('checks required')
word=lambda h:struct.unpack_from('<I',trial,h-base)[0]
results=[]
def machine():
 u=uc.Uc(uc.UC_ARCH_ARM,uc.UC_MODE_ARM);u.ctl_set_cpu_model(UC_CPU_ARM_946)
 u.mem_map(base,0x59000,uc.UC_PROT_READ|uc.UC_PROT_EXEC);u.mem_write(base,bytes(trial[:0x58600]))
 u.mem_map(0x2000000,0x2000);u.mem_map(0xc09bc000,4096);u.reg_write(UC_ARM_REG_SP,0x2000800)
 return u
def run(u,start,stop):
 u.emu_start(start,stop,count=40);assert u.reg_read(UC_ARM_REG_PC)==stop,(hex(start),hex(stop),hex(u.reg_read(UC_ARM_REG_PC)))
def verify(u,site,reg,expected,case):
 assert u.reg_read(UC_ARM_REG_R0+reg)==expected and expected!=0
 assert r.ind.insns[site].op_str=='r'+str(reg)
 results.append([hex(site),case,hex(expected)])
for z in (0,1):
 u=machine();u.reg_write(UC_ARM_REG_CPSR,(u.reg_read(UC_ARM_REG_CPSR)&~(1<<30))|(z<<30))
 run(u,0x15e5334,0x15e5354);run(u,0x15e58a0,0x15e58b0)
 target=[0x15dad38,0x15dabd4][z];assert target in r.ind.insns;verify(u,0x15e58b0,4,target,z)
for val in [0x12c8a0,0x12d858,0x12c8d8,0x12d890,0]:
 u=machine();u.reg_write(UC_ARM_REG_R4,val);u.reg_write(UC_ARM_REG_R5,word(0x15e9210))
 accept=val in (0x12c8a0,0x12d858);run(u,0x15e919c,0x15e91ac if accept else 0x15e91b8)
 if accept:verify(u,0x15e91ac,4,val,hex(val))
 else:results.append(['0x15e91ac',hex(val),'skipped'])
for page,want in [(0xc09b89b4,0x139924),(0xc09c5160,0x168d00)]:
 u=machine();u.reg_write(UC_ARM_REG_R10,0x2001000);u.mem_write(0xc09bc0dc,struct.pack('<I',page));run(u,0x15f540c,0x15f5448);verify(u,0x15f5448,2,want,hex(page))
for idx in range(64,73):
 u=machine();u.reg_write(UC_ARM_REG_R0,idx);u.reg_write(UC_ARM_REG_R6,16)
 desc=word(0x160f088+4*(idx-64));target=word(desc+24)
 run(u,0x15f528c,0x15f52b8 if target else 0x15f5308)
 if target:
  assert target in r.ind.insns;verify(u,0x15f52b8,1,target,idx)
 else:results.append(['0x15f52b8',idx,'null-skip'])
assert len(results)==18
print('verified',len(results),'cases across',len(set(row[0] for row in results)),'sites')
(d/'dispatch-cases31.json').write_text(json.dumps(dict(module=sha(trial),results=results,scope='fragment inputs; targets not executed'),indent=2))
