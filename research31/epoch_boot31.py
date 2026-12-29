"""Observe native UI-generated OSD submissions. No synthetic submit call."""
from retry_sealed31 import p,segments,trial,sha,json,image
from joint31 import test,sym,pack,uc
from guard_test31 import check
from unicorn.arm_const import *
import playback31,extensionboot31,jobs31,tick31,firstboot31,resume31
if not __debug__:raise RuntimeError('checks required')
folder=p.parent/'epoch-experiment';ext=(folder/'extension31.partial.raw').read_bytes();assert sha(ext)=='c1032442589e9acd7cf6ad1a0360bb5844dfecbcff100686b502cb7d2a2ae6a9'
new=json.loads((folder/'extension31.symbols.json').read_text());mod=bytearray(trial);mod[0x58600:0x75f00]=ext.ljust(0x1d900,b'\0')
for off,key in [(0x27fc,'enter'),(0x27f4,'draw'),(0x27f8,'msg'),(0x2800,'exit')]:
 k='ext_4004_'+key;assert mod[off:off+4]==pack(sym[k]);mod[off:off+4]=pack(new[k])
mod[20:24]=bytes(4);mod[20:24]=pack(-check(mod)&0xffffffff);assert check(mod)==0 and mod[0x75f00:]==trial[0x75f00:]
sym.update(new);(folder/'init31.json').write_bytes((p.parent/'init31.json').read_bytes())
for unit in (playback31,extensionboot31,jobs31,tick31,firstboot31,resume31):unit.d=folder
syms=json.loads((p/'symbols.json').read_text());rows=[]
def run(u,events):
 def install(invoke,draw,plane,size):
  slot=0xc1417dcc;held=False;log=[];u.mem_write(slot,bytes(24));u.mem_write(0xc140e558,pack(33));u.lab_native_request=True
  def clock(u,off,n,_):assert off==0x54 and n==4;return 0
  u.mmio_map(0x22810000,4096,clock,None,None,None);u.mem_map(0x42ef4000,12*0x64800)
  def hook(u,pc,n,_):
   nonlocal held
   arg=u.reg_read(UC_ARM_REG_R0)
   if pc==sym['submit31']:assert arg==15;log.append('submit');return
   if pc==sym['draw31']:assert held and arg==15;log.append('queued');return
   if pc==draw:
    if held:assert arg==15;log.append('deliver')
    return
   if pc==0x198e8c:assert not held and arg==33;held=True
   if pc==0x198d04:assert held and arg==33;held=False
   if pc==0x28620:assert not held and arg==1;log.append('signal')
   u.reg_write(UC_ARM_REG_R0,0);u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))
  for h in [sym['submit31'],sym['draw31'],draw,0x198e8c,0x198d04,0x28620,0x321ff0]:u.hook_add(uc.UC_HOOK_CODE,hook,begin=h,end=h)
  def consume(label,invoke):
   assert u.mem_read(slot,9)==pack(sym['draw31'])+pack(15)+bytes(1),log
   invoke(0x5a42c,0);assert log==['submit','signal','queued','deliver'] and not held and u.mem_read(slot,8)==bytes(8),log
   rows.append([label,log.copy()]);log.clear()
  def transition(label,invoke,tap,enter,leave,draw):
   assert log==['submit','signal'] and not held
   if cut and label==choice:
    main=u.context_save();end=0x1f10000
    token=u.hook_add(uc.UC_HOOK_CODE,lambda u,a,n,_:u.emu_stop(),begin=cut,end=cut)
    u.reg_write(UC_ARM_REG_SP,0x1e80000);u.reg_write(UC_ARM_REG_LR,end);u.reg_write(UC_ARM_REG_R0,0)
    u.emu_start(0x5a42c,end,count=6000000);u.hook_del(token)
    assert held and u.reg_read(UC_ARM_REG_PC)==cut,(hex(cut),log)
    saved=u.context_save();u.context_restore(main);invoke(leave)
    mode=pack(2 if label=='scan' else 3)
    assert u.mem_read(sym['retiring31'],4)==pack(1) and u.mem_read(sym['g_pb_mode'],4)==mode
    invoke(enter);assert u.mem_read(sym['g_pb_mode'],4)==mode
    before=sha(u.mem_read(plane,size));waiting=log.copy()
    for _ in range(3):
     u.lab_ms+=500;invoke(sym['ext_tick'])
     assert held and u.mem_read(sym['retiring31'],4)==pack(1) and u.mem_read(sym['g_pb_mode'],4)==mode
     assert log==waiting and sha(u.mem_read(plane,size))==before,(label,hex(cut),log)
    u.context_restore(saved)
    u.emu_start(cut,end,count=6000000)
    assert not held and u.reg_read(UC_ARM_REG_PC)==end and u.reg_read(UC_ARM_REG_SP)==0x1e80000 and u.mem_read(slot,8)==bytes(8)
    drained=sha(u.mem_read(plane,size));u.context_restore(main);invoke(sym['ext_tick'])
    assert u.mem_read(sym['retiring31'],4)==bytes(4) and u.mem_read(sym['g_pb_mode'],4)==bytes(4)
    frame=sha(u.mem_read(plane,size));invoke(sym['ext_tick']);assert sha(u.mem_read(plane,size))==frame
    if label=='scan':assert u.mem_read(plane,size)==b'\x18'*size
    invoke(enter);assert u.mem_read(sym['g_pb_mode'],4)==pack(1)
    cuts.append(dict(choice=label,pc=hex(cut),waiting_ticks=3,changed_during_drain=drained!=before,final=frame,reentered=True,trace=log.copy()))
    raise Observed
   invoke(leave);assert u.mem_read(sym['g_pb_mode'],4)==bytes(4)
   u.lab_ms+=500;invoke(enter);invoke(draw,15);assert u.mem_read(sym['g_pb_mode'],4)==pack(1)
   before=sha(u.mem_read(plane,size));invoke(0x5a42c,0)
   assert log==['submit','signal','queued'] and not held and u.mem_read(slot,8)==bytes(8),log
   assert sha(u.mem_read(plane,size))==before
   stale.append([label,log.copy()]);log.clear();u.lab_ms+=500
   x=380 if label=='scan' else 140
   tap(0x400d0,x,390);tap(0x400d1,x,390)
   assert u.mem_read(sym['g_pb_mode'],4)==pack(2 if label=='scan' else 3)
  if delayed:u.lab_epoch_transition=transition
  u.lab_consume=consume
 u.lab_native_epoch=install;playback31.playback(u,events)
class Observed(Exception):pass
stale=[];cut=0;cuts=[]
for delayed in (False,True):
 test('valid',run,module=mod,decoded=segments,loader_symbols=syms)
 expected=json.loads((p/'baseline/playback31.json').read_bytes())
 if delayed:expected['overlay_dispatch']=['enter','exit','enter','draw','exit']
 assert json.loads((folder/'playback31.json').read_bytes())==expected
assert len(rows)==4 and rows[:2]==rows[2:] and len(stale)==2
native_rows=rows.copy();native_stale=stale.copy()
for choice in ('scan','enter'):
 for cut in (sym['draw31']+20,sym['draw31']+60,sym['ext_4004_draw']+40,sym['ext_4004_draw']+44):
  try:test('valid',run,module=mod,decoded=segments,loader_symbols=syms)
  except Observed:continue
  raise AssertionError('cut not reached')
assert len(cuts)==8;print('interleavings',cuts);(folder/'preempt.json').write_text(json.dumps(dict(firmware=sha(image),module=sha(mod),cuts=cuts,scope='manual UI/OSD interleave; lower UI and semaphore simulated'),indent=2))
print('during drain',sum(r['changed_during_drain'] for r in cuts),'clean reentries',sum(r['reentered'] for r in cuts));(folder/'native.json').write_text(json.dumps(dict(firmware=sha(image),module=sha(mod),rows=native_rows,stale=native_stale,scope='RAM experiment; UI-driven submission; mock events, semaphore, overlay and display services'),indent=2))
