"""Inject failure below the actual 3.1 USB open wrapper. No hardware access."""
from jobs31 import *
from guard_test31 import ram
if not __debug__:raise RuntimeError('checks required')
results={}
def probe(u,events):
 jobs(u,events);cur=0xc146184c;want=sym['g_uvc_want'];log=[];rows=[]
 def rd(a):return int.from_bytes(u.mem_read(a,4),'little')
 def intercept(u,pc,n,_):
  arg=u.reg_read(UC_ARM_REG_R0);ret=0
  if pc==0x2fdfe0:
   assert rd(cur)==arg==mode;log.append('lower-failure');ret=1
  elif pc==0x159ac:log.append('encoder-stop')
  else:
   assert pc==sym['stop_result31'] and arg==mode;log.append('stop');u.mem_write(cur,pack(0))
  u.reg_write(UC_ARM_REG_R0,ret);u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))
 for pc in (0x2fdfe0,0x159ac,sym['stop_result31']):u.hook_add(uc.UC_HOOK_CODE,intercept,begin=pc,end=pc)
 u.lab_delay_observer=lambda t:log.append(t)
 def invoke(name):
  u.reg_write(UC_ARM_REG_LR,0x1f10000);u.emu_start(sym[name],0x1f10000,count=400000)
  assert u.reg_read(UC_ARM_REG_PC)==0x1f10000 and u.reg_read(UC_ARM_REG_SP)==0x1f00000
 for index,mode in enumerate([4,8,5,13]):
  log.clear();u.mem_write(sym['dev_usb_mode'],pack(index));u.mem_write(0xc159c748,pack(0));assert rd(cur)==0
  invoke('dev_usb_plug_hook');assert rd(want)==1 and not log
  invoke('ext_tick');assert log[0]=='lower-failure'
  def state():return [rd(cur),rd(sym['g_uvc_nonblock']),rd(sym['g_usb_nb_mode']),u.mem_read(0xc14c76d7,1)[0]]
  failed=state();before=len(log);invoke('dev_usb_plug_hook');invoke('ext_tick');repeat=log[before:]
  invoke('dev_usb_unplug_hook');invoke('ext_tick');assert state()==[0,0,0,0]
  expected=['lower-failure']+(['encoder-stop',50] if mode==8 else [])+['stop']
  assert failed==[0,0,0,0] and repeat==expected and log==expected*2,(failed,log)
  rows.append(dict(mode=mode,after_error=failed,retry=repeat,services=log.copy()))
 results[label]=rows
for label,module in [('baseline',trial),('model',ram)]:test('valid',probe,module=module)
assert results['baseline']==results['model'];print(results['model']);(d/'usb-error31.json').write_text(json.dumps(dict(module=sha(ram),results=results,scope='lower open service forced failure, stop mocked'),indent=2))
