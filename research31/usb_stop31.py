"""Observe actual stop wrapper with lower boundaries stubbed. Never manufacture a mode reset."""
from jobs31 import *
from guard_test31 import ram
if not __debug__:raise RuntimeError('checks required')
results={}
def probe(u,events):
 jobs(u,events);cur=0xc146184c;want=sym['g_uvc_want'];log=[];rows=[];writes=[]
 def rd(a):return int.from_bytes(u.mem_read(a,4),'little')
 def hook(u,pc,n,_):
  arg=u.reg_read(UC_ARM_REG_R0);ret=0
  if pc==0x2fdfe0:
   assert rd(cur)==arg==mode;log.append('open-failure');ret=1
  elif pc==0x2fe16c:
   assert arg==mode;log.append('stop');return
  elif pc==0x2fe6ec:
   assert arg==0x109bac and u.reg_read(UC_ARM_REG_R1)==1 and u.reg_read(UC_ARM_REG_R2)==mode
   log.append('dispatch');ret=dispatch_rc
  else:log.append(hex(pc))
  u.reg_write(UC_ARM_REG_R0,ret);u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))
 for pc in (0x2fdfe0,0x159ac,0x2fe16c,0x30f8d8,0x42c648,0x309ccc,0x2ffc40,0x2fe6ec):u.hook_add(uc.UC_HOOK_CODE,hook,begin=pc,end=pc)
 u.lab_delay_observer=lambda t:log.append(t)
 u.hook_add(uc.UC_HOOK_MEM_WRITE,lambda u,t,a,n,v,_:writes.append([hex(u.reg_read(UC_ARM_REG_PC)),hex(a),v]),begin=cur,end=cur+11)
 def invoke(name):
  u.reg_write(UC_ARM_REG_LR,0x1f10000);u.emu_start(sym[name],0x1f10000,count=400000)
  assert u.reg_read(UC_ARM_REG_PC)==0x1f10000 and u.reg_read(UC_ARM_REG_SP)==0x1f00000
 for dispatch_rc in [0,0xffffffff]:
  for index,mode in enumerate([4,8,5,13]):
   u.mem_write(cur,pack(0));u.mem_write(sym['dev_usb_mode'],pack(index));u.mem_write(0xc159c748,pack(0));log.clear();writes.clear()
   invoke('dev_usb_plug_hook');assert not log and rd(want)==1
   invoke('ext_tick');assert log[:1]==['open-failure'] and log[-1]=='dispatch'
   assert rd(want)==rd(sym['g_uvc_nonblock'])==rd(sym['g_usb_nb_mode'])==0 and u.mem_read(0xc14c76d7,1)==bytes(1)
   assert rd(cur)==mode and writes==[['0x2fe0c0','0xc1461850',0],['0x2fe0c4','0xc146184c',mode],['0xdea0','0xc1461854',0]]
   first=log.copy();log.clear();invoke('dev_usb_plug_hook');invoke('ext_tick');assert log==first
   log.clear();invoke('dev_usb_unplug_hook');invoke('ext_tick');assert log==first[1:] and rd(cur)==mode
   rows.append(dict(mode=mode,dispatch_rc=dispatch_rc,after=rd(cur),services=first,unplug=log.copy(),writes=writes.copy()))
 results[label]=rows
for label,module in [('baseline',trial),('model',ram)]:test('valid',probe,module=module)
assert results['baseline']==results['model'];print(results['model'][:4]);(d/'usb-stop31.json').write_text(json.dumps(dict(module=sha(ram),results=results,scope='real stop wrapper; lower cleanup and task dispatch mocked, no inferred mode reset'),indent=2))
