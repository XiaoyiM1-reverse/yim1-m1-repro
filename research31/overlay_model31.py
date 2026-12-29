"""Separate simulation-only address model. Never writes ADRP or changes the module build."""
from overlay_dispatch31 import b,base,p,uc,struct,json,UC_CPU_ARM_946,UC_ARM_REG_PC,rows
from unicorn.arm_const import UC_ARM_REG_R0,UC_ARM_REG_SP,UC_ARM_REG_LR
from hashlib import sha256
import collections
if not __debug__:raise RuntimeError('checks required')
refs=json.loads((p/'overlay-dependencies31.json').read_text());assert refs['overlay']==sha256(b).hexdigest()
model=bytearray(b);changes={}
def assign(addr,old,new):
 assert addr%4==0 and base+40<=addr<base+len(b) and addr not in changes
 assert struct.unpack_from('<I',b,addr-base)[0]==old
 if old!=new:changes[addr]=(old,new);struct.pack_into('<I',model,addr-base,new)
for row in rows:
 pc=int(row['pc'],16);assert struct.unpack_from('<I',b,pc-base)[0]==0xe51ff004
 assign(pc+4,int(row['old'],16),int(row['candidate'],16))
assert len(changes)==20
for slot,kind,old,new,pcs in refs['literals']:
 assert pcs and kind in ('code candidate','RAM');assign(int(slot,16),int(old,16),int(new,16))
assert len(changes)==62
imm={}
for rotate in range(0,32,2):
 for n in range(256):imm.setdefault(((n>>rotate)|(n<<(32-rotate)))&0xffffffff,(rotate<<7)|n)
def pair(pc,other,old,new):
 x,y=[struct.unpack_from('<I',b,h-base)[0] for h in (pc,other)];reg=(x>>12)&15
 assert x>>16==0xe3a0 and y>>12==0xe3800+reg*17
 def decode(w):
  n=w&255;r=((w>>8)&15)*2;return ((n>>r)|(n<<(32-r)))&0xffffffff
 assert decode(x)|decode(y)==old
 if new==0x34f7e4:
  # Model only: coalesce duplicate delay constants after checking the sole PC-relative reader.
  assert pc==0x560c670 and reg==0 and not any(k&new==k and new^k in imm for k in imm)
  spare=0x560c5a8;shared=0x560ce00;reader=0x560c56c
  assert changes[spare]==changes[shared]==(0x1967ec,0x1967ac)
  del changes[spare]
  assign(reader,0xe59f7034,0xe59f7000|(shared-reader-8))
  assign(spare,0x1967ec,new)
  assign(pc,x,0xe51f0000|(pc+8-spare));assign(other,y,0xe1a00000)
  return reg
 lo=next(k for k in imm if k&new==k and (new^k) in imm)
 assign(pc,x,(x&~4095)|imm[lo]);assign(other,y,(y&~4095)|imm[new^lo]);return reg
pairs=[]
for h,v,t,_ in refs['computed']:
 pc=int(h,16);old=int(v,16);new=int(t,16);pairs.append((pc,pc+4,pair(pc,pc+4,old,new),old,new))
pairs.append((0x56111d4,0x56111dc,pair(0x56111d4,0x56111dc,0x1b0860,0x1b0820),0x1b0860,0x1b0820))
assert model[:40]==b[:40] and model[0x215ac:]==b[0x215ac:]
# Leave the checksum untouched: this memory model is not an installable image.
assert sum(x[0] for x in struct.iter_unpack('<I',model))&0xffffffff
results=[]
for label,buf in [('original',b),('simulated',bytes(model))]:
 u=uc.Uc(uc.UC_ARCH_ARM,uc.UC_MODE_ARM);u.ctl_set_cpu_model(UC_CPU_ARM_946);u.mem_map(base,0x56000);u.mem_write(base,buf);u.mem_protect(base,0x56000,uc.UC_PROT_READ|uc.UC_PROT_EXEC)
 u.mem_map(0x2000000,0x2000);u.mem_map(0,0x440000,uc.UC_PROT_READ|uc.UC_PROT_EXEC)
 u.emu_start(0x560c56c,0x560c570,count=1);assert u.reg_read(UC_ARM_REG_R0+7)==(0x1967ec if label=='original' else 0x1967ac)
 for row in rows:
  pc=int(row['pc'],16);dest=int(row['old' if label=='original' else 'candidate'],16)
  u.emu_start(pc,dest,count=1);assert u.reg_read(UC_ARM_REG_PC)==dest
 for start,stop,reg,old,new in pairs:
  u.emu_start(start,stop+4,count=(stop-start)//4+1);assert u.reg_read(UC_ARM_REG_R0+reg)==(old if label=='original' else new)
 for field,arg in [(9,1),(8,0),(8,1)]:
  u.reg_write(UC_ARM_REG_SP,0x2001000);u.reg_write(UC_ARM_REG_R0,arg)
  start=struct.unpack_from('<I',b,field*4)[0];stop=0x55f92cc if field==8 and arg else (0x191bf0 if label=='original' else 0x191bb4)
  u.emu_start(start,stop,count=10);assert u.reg_read(UC_ARM_REG_PC)==stop
  results.append([label,field,arg,hex(stop)])
print('paired dispatch',len(rows),'arithmetic',len(pairs),'entry traces',results)
(p/'overlay-model31.json').write_text(json.dumps(dict(original=refs['overlay'],model=sha256(model).hexdigest(),changed=len(changes),entries=results,scope='simulation only; checksum intentionally invalid; no target execution or module integration'),indent=2))
