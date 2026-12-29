"""Probe real OSD producer and consumer up to the stock mask processing boundary."""
from pathlib import Path
import sys,json,hashlib,struct
p=Path(__file__).resolve().parents[1]/'build/lab31/retry-lab';sys.path.insert(0,str(p.parents[1]/'py31'))
import unicorn as uc
from unicorn.arm_const import *
if not __debug__:raise RuntimeError('checks required')
b=(p/'trial.arm').read_bytes();meta=json.loads((p/'mapped.json').read_text());assert hashlib.sha256(b).hexdigest()==meta['trial_mapped_sha256']
slot=0xc1417dcc;backup=slot+12;mask=slot-4;sem=0xc140e558;end=0x2001800;q=0x2000100;draw=0x2000200
rows=[]
for flag in (0,1):
 for ticket in (1,2,15,0x80000001,0xffffffff):
  u=uc.Uc(uc.UC_ARCH_ARM,uc.UC_MODE_ARM);u.ctl_set_cpu_model(UC_CPU_ARM_946);u.mem_map(0,0xa00000,5);u.mem_write(8192,b);u.mem_map(0xc1400000,0x20000);u.mem_map(0x2000000,8192)
  pack=lambda n:struct.pack('<I',n);rd=lambda a:int.from_bytes(u.mem_read(a,4),'little')
  u.mem_write(sem,pack(33));u.mem_write(mask,b'\xa5'*32);events=[];held=False
  def hook(u,pc,n,_):
   global held
   a=u.reg_read(UC_ARM_REG_R0);events.append([hex(pc),a])
   if pc in (0x198e8c,0x198d04):
    assert a==33 and held==(pc==0x198d04);held=not held
   elif pc==0x28620:assert not held and a==1+flag
   else:assert held and a==rd(mask)==ticket
   u.reg_write(UC_ARM_REG_R0,0);u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))
  for pc in (0x198e8c,0x198d04,0x28620,draw):u.hook_add(uc.UC_HOOK_CODE,hook,begin=pc,end=pc)
  u.reg_write(UC_ARM_REG_SP,0x2001000)
  for value in (0x73,ticket):
   u.mem_write(q,pack(draw)+pack(value)+bytes([flag,9,9,9]));u.reg_write(UC_ARM_REG_R0,q);u.reg_write(UC_ARM_REG_LR,end);u.emu_start(0x5692c,end,count=100)
   assert u.reg_read(UC_ARM_REG_PC)==end and not held and u.reg_read(UC_ARM_REG_R0)==1
   assert u.mem_read(slot,9)==u.mem_read(q,9) and u.mem_read(backup,9)==(u.mem_read(q,9) if flag else b'\xa5'*9)
  u.mem_write(q,bytes(12));u.reg_write(UC_ARM_REG_R0,0);u.reg_write(UC_ARM_REG_LR,end);u.emu_start(0x5a42c,0x5a320,count=100)
  assert u.reg_read(UC_ARM_REG_PC)==0x5a320 and u.reg_read(UC_ARM_REG_R0)==ticket==rd(mask) and held
  assert events[-1]==[hex(draw),ticket] and sum(h==hex(draw) for h,a in events)==1
  rows.append(dict(flag=flag,argument=ticket,post_draw_mask=rd(mask),lock_held=held))
print('OSD cases',len(rows));(p/'osd-contract31.json').write_text(json.dumps(dict(firmware=meta['candidate'],rows=rows,scope='sequential posts; semaphore, event and callback mocked; stopped before plane update'),indent=2))
