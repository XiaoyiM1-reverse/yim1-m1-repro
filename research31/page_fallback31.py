"""Exercise author page branches after failed overlay load. Never enter overlay code."""
from retry_sealed31 import p,segments,trial,ram,sha,json,image
from guard_joint31 import exercise,test,worker,offset
import extensionboot31
from joint31 import uc,pack
from unicorn.arm_const import *
if not __debug__:raise RuntimeError('checks required')
folder=p/'fallback';folder.mkdir(exist_ok=True);extensionboot31.d=folder
(folder/'init31.json').write_bytes((p.parent/'init31.json').read_bytes())
syms=json.loads((p/'symbols.json').read_text());protected=bytes(ram[:offset])+bytes(trial[offset:]);rows=[]
active=0x416d6d64
# Start with the active bit set to test clearing on failed re-entry.
def run(u,events):
 def stale(u,pc,n,_):u.mem_write(active,pack(1))
 token=u.hook_add(uc.UC_HOOK_CODE,stale,begin=0x15f781c,end=0x15f781c)
 exercise(u,events,resident=protected,posted=worker,scenarios=[('reentry',sd,status)])
 u.hook_del(token);assert u.mem_read(active,8)==pack(0)+pack(status)
 def stub(u,pc,n,_):
  u.reg_write(UC_ARM_REG_R0,0x4004 if pc==0x15e787c else 0);u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))
 for pc in (0x15e787c,0x15feac8,0x15fc050,0x15e7d10):u.hook_add(uc.UC_HOOK_CODE,stub,begin=pc,end=pc)
 touched=[]
 u.hook_add(uc.UC_HOOK_MEM_READ,lambda u,t,a,n,v,_:touched.append(a),begin=0x55f0000,end=0x56459e3)
 for op,first,skip,branch in [('draw',0x15f7875,0x15f789a,0x15f7896),('message',0x15f78f9,0x15f7940,0x15f7930),('exit',0x15f7989,0x15f799a,0x15f7998)]:
  ctx=u.context_save();u.reg_write(UC_ARM_REG_R1,0x1d01000);u.reg_write(UC_ARM_REG_LR,0x1f10000)
  u.mem_write(0x1d01000,bytes(32));u.mem_write(active+12,pack(0))
  def pause(u,pc,n,_):u.emu_stop()
  hooks=[u.hook_add(uc.UC_HOOK_CODE,pause,begin=h,end=h) for h in (skip,branch)]
  u.emu_start(first,0x1f10000,count=100);pc=u.reg_read(UC_ARM_REG_PC);assert pc==skip and not touched,(op,hex(pc),touched)
  u.context_restore(ctx);u.mem_write(active,pack(1));u.reg_write(UC_ARM_REG_R1,0x1d01000);u.reg_write(UC_ARM_REG_LR,0x1f10000)
  u.emu_start(first,0x1f10000,count=100);pc=u.reg_read(UC_ARM_REG_PC);assert pc==branch and len(touched)==1,(op,hex(pc),touched)
  assert touched==[{'draw':0x55f0014,'message':0x55f0018,'exit':0x55f0024}[op]]
  rows.append(dict(status=status,operation=op,skip=hex(skip),control=hex(branch),slot=hex(touched.pop())))
  for hook in hooks:u.hook_del(hook)
  u.context_restore(ctx);u.mem_write(active,pack(0))
 # Exercise other known users of the activation bit. Simulate the first BLX
 # return in the two-call path only; never fetch an instruction from ADRP.
 for op,first,skip,branch,slot in [('key',0x15f2c07,0x15f2c7a,0x15f2c50,0x20),('close',0x15f2d1d,0x15f2d2e,0x15f2d2c,0x24),('poll',0x15fc487,0x15fc496,0x15fc494,0x20),('frame',0x15f4b33,0x15f4b58,0x15f4d0c,0x1c)]:
  ctx=u.context_save();hooks=[u.hook_add(uc.UC_HOOK_CODE,pause,begin=h,end=h) for h in (skip,branch,0x15f4d1a)]
  for enabled in (0,1):
   u.context_restore(ctx);u.mem_write(active,pack(enabled));u.mem_write(active+8,pack(1))
   u.reg_write(UC_ARM_REG_R4,0x10050);u.reg_write(UC_ARM_REG_R7,0x4000)
   u.emu_start(first,0x1f10000,count=100);pc=u.reg_read(UC_ARM_REG_PC)
   assert pc==(branch if enabled else skip) and touched==([0x55f0000+slot] if enabled else []),(op,enabled,hex(pc),touched)
   touched.clear()
   if op=='frame' and enabled:
    u.reg_write(UC_ARM_REG_R0,0);u.emu_start(0x15f4d0f,0x1f10000,count=20)
    assert u.reg_read(UC_ARM_REG_PC)==0x15f4d1a and touched==[0x55f0024];touched.clear()
  rows.append(dict(status=status,operation=op,skip=hex(skip),control=hex(branch),slot=hex(0x55f0000+slot)))
  if op=='frame':rows.append(dict(status=status,operation='frame-followup',skip=hex(skip),control='0x15f4d1a',slot='0x55f0024'))
  for hook in hooks:u.hook_del(hook)
  u.context_restore(ctx);u.mem_write(active,pack(0));u.mem_write(active+8,pack(0))
for sd,status in [(bytes(trial),3),(bytes(ram),5)]:test('valid',run,module=protected,decoded=segments,loader_symbols=syms)
assert len(rows)==16 and len({r['control'] for r in rows})==8;print('fallback controls',len(rows));(folder/'branches.json').write_text(json.dumps(dict(firmware=sha(image),module=sha(protected),rows=rows,scope='post-failure prefixes, force-active positive controls, no overlay execution or concurrency'),indent=2))
