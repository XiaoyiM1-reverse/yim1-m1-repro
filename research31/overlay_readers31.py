"""Check simulation-only overlay load sites with independent decoding and register readback."""
from overlay_model31 import b,base,p,model,refs,struct,uc,UC_CPU_ARM_946,UC_ARM_REG_PC,UC_ARM_REG_R0,sha256,json
import overlay_audit31 as a
from capstone.arm import *
if not __debug__:raise RuntimeError('assertions required')
spare=0x560c5a8;shared=0x560ce00

def scan(buf,slot):
 # Enumerate the entire displacement window, including undecoded instruction candidates.
 raw=[]
 for pc in range(slot-4104,slot+4096,2):
  w=struct.unpack_from('<I',buf,pc-base)[0]
  if pc%4==0 and w&0xf7f0000==0x51f0000 and pc+8+(1 if w&0x800000 else -1)*(w&4095)==slot:raw.append(pc)
  if w&0xf800==0x4800 and ((pc+4)&~3)+4*(w&255)==slot:raw.append(pc|1)
 assert buf.count(struct.pack('<I',slot))==0
 return raw
assert scan(b,spare)==[0x560c56c] and scan(b,shared)==[0x560c700,0x560c968]
assert scan(model,spare)==[0x560c670] and scan(model,shared)==[0x560c56c,0x560c700,0x560c968]
# Negative control: original reader retained in the model must produce an extra user.
mutant=bytearray(model);at=0x560c56c-base;mutant[at:at+4]=b[at:at+4]
assert scan(mutant,spare)==[0x560c56c,0x560c670]
results={}
for name,buf in [('original',b),('simulated',bytes(model))]:
 u=uc.Uc(uc.UC_ARCH_ARM,uc.UC_MODE_ARM);u.ctl_set_cpu_model(UC_CPU_ARM_946);u.mem_map(base,0x56000);u.mem_write(base,buf);u.mem_protect(base,0x56000,uc.UC_PROT_READ|uc.UC_PROT_EXEC)
 reads=[];checked=[]
 u.hook_add(uc.UC_HOOK_MEM_READ,lambda u,t,addr,size,val,data:reads.append((addr,size)))
 for slot,kind,old,new,users in refs['literals']:
  addr=int(slot,16);expected=int(old if name=='original' else new,16)
  for user in users:
   pc=int(user,16);mode=int((pc,1) in a.seen);assert (pc,mode) in a.seen
   ins=next(a.eng[mode].disasm(buf[pc-base:pc-base+4],pc,count=1));assert ins.id==ARM_INS_LDR and ins.operands[1].mem.base==ARM_REG_PC
   reg=ins.operands[0].reg-ARM_REG_R0;assert 0<=reg<=12,(user,ins.op_str)
   reads.clear();u.reg_write(UC_ARM_REG_R0+reg,0xdeadbeef);u.emu_start(pc|mode,pc+ins.size,count=1)
   want=shared if name=='simulated' and addr==spare else addr
   assert reads==[(want,4)] and u.reg_read(UC_ARM_REG_R0+reg)==expected,(name,user,reads,ins.mnemonic,ins.op_str)
   checked.append([user,hex(want),hex(expected),kind])
 results[name]=checked
assert len(results['original'])==len(results['simulated']) and len(set(t[0] for t in checked))==len(checked)
print('readers per model',len(checked),'unique original slots',len(refs['literals']))
(p/'overlay-readers31.json').write_text(json.dumps(dict(original=sha256(b).hexdigest(),simulation=sha256(model).hexdigest(),observations=results,scope='isolated LDRs only; no arbitrary pointer alias proof'),indent=2))
