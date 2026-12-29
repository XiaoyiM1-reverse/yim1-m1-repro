"""Isolated callback ABI and slot-state tests. No claim of runtime target identity."""
from trial31 import trial,sha,base,d,json,struct,r
import unicorn as uc
from unicorn.arm_const import *
if not __debug__:raise RuntimeError('assertions required')
SP=0x2003000;OBJ=0x2000100;END=0x2003800;SENT=0x2003900
pack=lambda x:struct.pack('<I',x)
results=[]
def machine():
 u=uc.Uc(uc.UC_ARCH_ARM,uc.UC_MODE_ARM);u.ctl_set_cpu_model(UC_CPU_ARM_946)
 for a,n in [(base,0x59000),(0x2000000,0x4000),(0x416d6000,4096),(0xc150c000,4096),(0xc1417000,4096),(0x5000,4096)]:u.mem_map(a,n)
 u.mem_write(base,bytes(trial[:0x58600]));u.mem_protect(base,0x59000,uc.UC_PROT_READ|uc.UC_PROT_EXEC)
 u.reg_write(UC_ARM_REG_SP,SP);u.reg_write(UC_ARM_REG_LR,END)
 return u
def run(u,pc,end):
 u.emu_start(pc,end,count=120);assert u.reg_read(UC_ARM_REG_PC)==end,(hex(pc),hex(u.reg_read(UC_ARM_REG_PC)))
def read(u,h):return int.from_bytes(u.mem_read(h,4),'little')
for site,start,slot,reg in [(0x15e93dc,0x15e93d0,0x15e9e48,UC_ARM_REG_R4),(0x15f9478,0x15f944c,0x15f941c,UC_ARM_REG_R2)]:
 u=machine();value=read(u,slot);assert value==r.mapped(r.ind.f.word(slot))
 u.reg_write(UC_ARM_REG_R0,value);u.reg_write(UC_ARM_REG_R1,OBJ)
 if site==0x15f9478:
  assert read(u,0x15f9488)==0xc150c9e0;u.mem_write(0xc150c9e0,pack(7));u.mem_write(0xc150c9ec,pack(99))
 run(u,start,site);assert u.reg_read(reg)==value and u.reg_read(UC_ARM_REG_R0)==OBJ
 if site==0x15f9478:
  assert read(u,0xc150c9e0)==0xf0008
  run(u,site+4,END);assert read(u,0xc150c9e0)==7 and read(u,0xc150c9ec)==99 and u.reg_read(UC_ARM_REG_SP)==SP
 results.append([hex(site),'known input only',hex(value)])
for case in ['valid','wrong-id','busy','replaced']:
 u=machine();key=11;slot=read(u,0x1608114)+(key&7)*8;assert slot==0x416d662c
 u.mem_write(OBJ+0x1fc,pack(key)+pack(SENT));u.mem_write(slot,pack(19 if case=='wrong-id' else key)+pack(2 if case=='busy' else 1));u.reg_write(UC_ARM_REG_R0,OBJ)
 calls=[]
 def stub(u,pc,size,data):
  calls.append(hex(pc))
  if pc==SENT:
   assert u.reg_read(UC_ARM_REG_R0)==OBJ and read(u,slot+4)==2
   if case=='replaced':u.mem_write(slot,pack(19)+pack(1))
  u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))
 for h in [0x5384,0x5394,SENT]:u.hook_add(uc.UC_HOOK_CODE,stub,begin=h,end=h)
 run(u,0x160808c,END);assert u.reg_read(UC_ARM_REG_SP)==SP
 expected=['0x5384','0x5394'];assert calls==(expected+[hex(SENT)]+expected if case in ('valid','replaced') else expected)
 assert read(u,slot+4)=={'valid':3,'wrong-id':1,'busy':2,'replaced':1}[case]
 results.append(['0x16080ec',case,calls])
for flag in (0,1):
 u=machine();u.reg_write(UC_ARM_REG_R6,OBJ);u.reg_write(UC_ARM_REG_R9,OBJ+64)
 u.mem_write(OBJ,pack(OBJ+128));u.mem_write(OBJ+144,pack(SENT));u.mem_write(OBJ+64,pack(flag))
 run(u,0x1608cfc,0x1608d4c if flag else 0x1608d1c)
 if not flag:assert [u.reg_read(UC_ARM_REG_R0+i) for i in range(4)]==[OBJ+128,0,SP+8,SENT]
 results.append(['0x1608d1c','skipped' if flag else 'object+16'])
print(results);(d/'runtime-calls31.json').write_text(json.dumps(dict(module=sha(trial),tests=results,scope='known inputs, mocked scheduler and synthetic objects; not exhaustive'),indent=2))
