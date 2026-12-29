"""Stock stop through synchronous dispatcher, with task and hardware helpers mocked."""
import sys,json,struct,hashlib
from pathlib import Path
p=Path(__file__).resolve().parents[1]/'build/lab31';sys.path.insert(0,str(p.parent/'py31'))
import unicorn as uc
from unicorn.arm_const import *
if not __debug__:raise RuntimeError('checks required')
b=(p/'trial.arm').read_bytes();assert hashlib.sha256(b).hexdigest()==json.loads((p/'mapped.json').read_text())['trial_mapped_sha256']
pack=lambda x:struct.pack('<I',x)
results=[]
for mode in [4,5,8,13]:
 for depth in [0,7,8]:
  u=uc.Uc(uc.UC_ARCH_ARM,uc.UC_MODE_ARM);u.ctl_set_cpu_model(UC_CPU_ARM_946)
  u.mem_map(0,0xa00000,5);u.mem_write(8192,b);u.mem_map(0xc0900000,0xd00000);u.mem_write(0xc09b0000,(p/'data31.raw').read_bytes());u.mem_map(0x2000000,8192)
  cur=0xc146184c;flag=0xc14c4bae;stop=0x2001800;sp=0x2001000
  for a,v in [(cur,mode),(cur+4,0),(0xc09b0624,17),(cur+8,1),(cur+12,33),(0xc159c74c,2),(0xc159c750,depth)]:u.mem_write(a,pack(v))
  u.mem_write(flag,b'\x55\xaa');u.reg_write(UC_ARM_REG_R0,mode);u.reg_write(UC_ARM_REG_SP,sp);u.reg_write(UC_ARM_REG_LR,stop)
  log=[];writes=[];inner=[]
  u.hook_add(uc.UC_HOOK_CODE,lambda u,pc,n,_:inner.append(u.reg_read(UC_ARM_REG_R0)),begin=0x2fe1c8,end=0x2fe1c8)
  def hook(u,pc,n,_):
   log.append(hex(pc));arg=u.reg_read(UC_ARM_REG_R0)
   if pc==0x109bac:assert arg==mode;return
   if pc in (0x198e8c,0x198d04):assert arg==33,(hex(pc),arg)
   u.reg_write(UC_ARM_REG_R0,17 if pc==0x367c else 0);u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))
  for pc in [0x30f8d8,0x42c648,0x309ccc,0x2ffc40,0x367c,0x198e8c,0x198d04,0xa5358,0x109bac]:u.hook_add(uc.UC_HOOK_CODE,hook,begin=pc,end=pc)
  u.hook_add(uc.UC_HOOK_MEM_WRITE,lambda u,t,a,n,v,_:writes.append([hex(u.reg_read(UC_ARM_REG_PC)),hex(a),n,v]),begin=0xc0900000,end=0xc15fffff)
  u.emu_start(0x2fe16c,stop,count=5000);assert u.reg_read(UC_ARM_REG_PC)==stop and u.reg_read(UC_ARM_REG_SP)==sp,(mode,depth,hex(u.reg_read(UC_ARM_REG_PC)),hex(u.reg_read(UC_ARM_REG_SP)),log,writes[-6:])
  assert log.count('0x109bac')==log.count('0x198e8c')==log.count('0x198d04')==int(depth<8),log
  assert u.mem_read(flag,2)==(bytes(2) if depth<8 else b'\x55\xaa') and u.mem_read(cur,4)==pack(mode) and u.mem_read(cur+8,4)==bytes(4)
  assert u.reg_read(UC_ARM_REG_R0)==0
  assert not any(int(a,16)<=cur<int(a,16)+n for _,a,n,_ in writes)
  assert sum(int(a,16)==flag for _,a,n,_ in writes)==int(depth<8)
  assert inner==[0xffffffff if depth==8 else 0],(mode,depth,inner)
  results.append(dict(mode=mode,depth=depth,inner=inner[0],services=log,writes=writes,rc=u.reg_read(UC_ARM_REG_R0)))
print('cases',len(results),'return values',sorted(set(r['rc'] for r in results)));(p/'usb-dispatch31.json').write_text(json.dumps(dict(input=hashlib.sha256(b).hexdigest(),cases=results,scope='same task plus full queue; OS and hardware helpers stubbed'),indent=2))
