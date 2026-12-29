"""Exercise original exit after failed read. Mock cache effects and UI helpers only at boundaries."""
from page_fallback31 import protected,worker,exercise,test,segments,syms,p,folder,trial,ram,sha,json,image,uc,pack,active
from unicorn.arm_const import *
if not __debug__:raise RuntimeError('assertions required')
rows=[];late=[];windows=[]
def run_exit(u,events):
 exercise(u,events,resident=protected,posted=worker,scenarios=[('fail',sd,status)])
 assert u.mem_read(active,8)==pack(0)+pack(status)
 for wait in [0,3,200]:
  ctx=u.context_save();delays=[];cache=[];calls=[];reads=[];hooks=[]
  def hook(u,pc,n,_):
   arg=u.reg_read(UC_ARM_REG_R0);ret=0
   if pc==0x160b3e8:
    assert arg==5;delays.append(arg)
    if wait<200 and len(delays)==wait:u.mem_write(active+12,pack(0))
   elif pc==0x160b3f0:cache.append((arg,u.reg_read(UC_ARM_REG_R1)))
   else:
    calls.append(hex(pc))
    if pc==0x160b404:ret=1234
   u.reg_write(UC_ARM_REG_R0,ret);u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))
  for h in [0x160b3e8,0x160b3f0,0x160b404,0x15efae0,0x15f7a30]:hooks.append(u.hook_add(uc.UC_HOOK_CODE,hook,begin=h,end=h))
  hooks.append(u.hook_add(uc.UC_HOOK_MEM_READ,lambda u,t,a,n,v,_:reads.append(a),begin=0x55f0000,end=0x56459e3))
  if wait==200:
   # Pause an actual draw immediately after it raises the pending flag.
   u.mem_write(active+12,bytes(8));u.reg_write(UC_ARM_REG_SP,0x1e80000);u.reg_write(UC_ARM_REG_LR,0x1f10000);u.reg_write(UC_ARM_REG_R0,15)
   u.emu_start(0x15f7875,0x15f7880,count=32)
   assert u.reg_read(UC_ARM_REG_PC)==0x15f7880 and u.mem_read(active+12,4)==pack(1)
   suspended=u.context_save();u.context_restore(ctx)
  else:u.mem_write(active+12,pack(int(bool(wait)))+pack(0))
  u.reg_write(UC_ARM_REG_LR,0x1f10000)
  u.emu_start(0x15f7989,0x1f10000,count=100000)
  assert u.reg_read(UC_ARM_REG_PC)==0x1f10000 and u.reg_read(UC_ARM_REG_SP)==0x1f00000
  assert not reads and len(delays)==wait and calls==['0x160b404','0x15efae0','0x15f7a30']
  assert cache==[(lo,lo+4095) for lo in range(0xc55f0000,0xc6517000,4096)],(len(cache),cache[:1],cache[-1:])
  assert u.mem_read(active,8)==pack(0)+pack(status) and u.mem_read(0x416d6bb4,4)==pack(1234)
  assert u.mem_read(active+12,4)==pack(int(wait==200))
  rows.append(dict(status=status,delays=len(delays),pending=int.from_bytes(u.mem_read(active+12,4),'little'),cache=len(cache),calls=calls))
  if wait==200:
   def resumed(u,pc,n,_):
    if pc==0x15f7896:u.emu_stop();return
    if pc==0x160b4dc:assert u.reg_read(UC_ARM_REG_R2)==status
    ui.append(hex(pc));u.reg_write(UC_ARM_REG_R0,page if pc==0x15e787c else 0);u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))
   for h in (0x15e787c,0x15f2d68,0x15e9b58,0x160b4dc,0x160b43c,0x15e9b90,0x15f7896):hooks.append(u.hook_add(uc.UC_HOOK_CODE,resumed,begin=h,end=h))
   for page,enabled in [(0xa00,0),(0x4004,0),(0x4004,1)]:
    ui=[];reads.clear();u.context_restore(suspended);u.mem_write(active,pack(enabled));u.mem_write(active+12,pack(1))
    u.emu_start(0x15f7881,0x1f10000,count=128)
    if enabled:
     assert u.reg_read(UC_ARM_REG_PC)==0x15f7896 and reads==[0x55f0014] and u.reg_read(UC_ARM_REG_R0)==15
    else:
     assert u.reg_read(UC_ARM_REG_PC)==0x1f10000 and u.reg_read(UC_ARM_REG_SP)==0x1e80000 and not reads and u.mem_read(active+12,4)==bytes(4)
     assert len(ui)==(1 if page==0xa00 else 6),ui
    late.append(dict(status=status,page=hex(page),forced_active=enabled,ui=ui,slots=list(map(hex,reads))))
   # Test a proposed admission rule: refuse reactivation while an old draw
   # is pending. Also simulate a page switch after the old draw read the ID.
   for cut in (0x15f7874,0x15f787e,0x15f7880,0x15f7884,0x15f788a,0x15f789a):
    u.context_restore(ctx);u.mem_write(active,pack(0)+pack(status)+bytes(12));reads.clear();ui=[];page=0x4004
    u.reg_write(UC_ARM_REG_SP,0x1e80000);u.reg_write(UC_ARM_REG_LR,0x1f10000);u.reg_write(UC_ARM_REG_R0,15)
    if cut!=0x15f7874:
     stop_at=u.hook_add(uc.UC_HOOK_CODE,lambda u,a,n,_:u.emu_stop(),begin=cut,end=cut)
     u.emu_start(0x15f7875,0x1f10000,count=48);u.hook_del(stop_at)
     assert u.reg_read(UC_ARM_REG_PC)==cut,(hex(cut),hex(u.reg_read(UC_ARM_REG_PC)))
    suspended2=u.context_save();busy=bool(int.from_bytes(u.mem_read(active+12,4),'little'))
    assert busy==(cut>=0x15f7880)
    for guard in (False,True):
     reads.clear();ui.clear();u.context_restore(suspended2);page=0x4004
     admitted=not (guard and busy);u.mem_write(active,pack(int(admitted)));u.mem_write(active+12,pack(int(busy)))
     u.emu_start(cut|1,0x1f10000,count=128);pc=u.reg_read(UC_ARM_REG_PC)
     reached=pc==0x15f7896
     assert reached==(admitted and cut<0x15f789a) and reads==([0x55f0014] if reached else []),(hex(cut),pc,reads)
     if not reached:assert pc==0x1f10000 and u.mem_read(active+12,4)==bytes(4)
     windows.append(dict(status=status,cut=hex(cut),busy=busy,guard=guard,slot_read=reached,fallback='0x160b4dc' in ui))
  for token in hooks:u.hook_del(token)
  u.context_restore(ctx)
for status,sd in [(3,bytes(trial)),(5,bytes(ram))]:test('valid',run_exit,module=protected,decoded=segments,loader_symbols=syms)
assert len(windows)==24
print('residual windows',sorted(set(t['cut'] for t in windows if t['guard'] and t['slot_read'])))
(folder/'admission31.json').write_text(json.dumps(dict(firmware=sha(image),module=sha(protected),windows=windows,scope='isolated draw suspension points, simulated reactivation; no overlay instructions executed'),indent=2))
assert len(late)==6;print(late);(folder/'late-draw31.json').write_text(json.dumps(dict(firmware=sha(image),module=sha(protected),late=late,scope='manual pause before page read; forced reactivation control, no overlay execution'),indent=2))
assert len(rows)==6;print(rows);(folder/'exit31.json').write_text(json.dumps(dict(firmware=sha(image),module=sha(protected),rows=rows,scope='synthetic in-flight flags, manual clear, cache and UI stubs, no overlay execution'),indent=2))
