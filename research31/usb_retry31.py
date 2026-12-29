"""Failure, retry and replacement with stock mode retained. No physical USB."""
from jobs31 import *
from guard_test31 import ram
if not __debug__:raise RuntimeError('checks required')
results={}
def probe(u,events):
 jobs(u,events);cur=0xc146184c;want=sym['g_uvc_want'];rows=[];trace=[]
 def rd(a):return int.from_bytes(u.mem_read(a,4),'little')
 def hook(u,pc,n,_):
  arg=u.reg_read(UC_ARM_REG_R0);ret=0
  if pc==0x2fdfe0:
   assert rd(cur)==arg==mode;trace.append('setup');ret=int(failure==1)
  elif pc==0x2fe64c:trace.append('create');ret=int(failure==2)
  elif pc==0x13dcc:assert arg==0xd3;trace.append('cancel')
  elif pc==0xb4934:assert arg==2 and u.reg_read(UC_ARM_REG_R1)==4;trace.append('timer')
  elif pc==sym['stop_result31']:assert arg==mode;trace.append('stop');return
  elif pc==0x109bac:assert arg==mode;trace.append('callback');return
  elif pc==0x159ac:trace.append('encoder-stop')
  elif pc==0x367c:ret=17
  elif pc in (0x198e8c,0x198d04):assert arg==33
  u.reg_write(UC_ARM_REG_R0,ret);u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))
 for pc in (0x2fdfe0,0x2fe64c,0x13dcc,0xb4934,0x159ac,sym['stop_result31'],0x30f8d8,0x42c648,0x309ccc,0x2ffc40,0x367c,0x198e8c,0x198d04,0xa5358,0x109bac):u.hook_add(uc.UC_HOOK_CODE,hook,begin=pc,end=pc)
 u.lab_delay_observer=lambda t:trace.append(t)
 for a,v in [(0xc09b0624,17),(cur+12,33),(0xc159c74c,2),(0xc159c750,0),(0xc159c748,0)]:u.mem_write(a,pack(v))
 def invoke(name):
  u.reg_write(UC_ARM_REG_LR,0x1f10000);u.emu_start(sym[name],0x1f10000,count=400000)
  assert u.reg_read(UC_ARM_REG_PC)==0x1f10000 and u.reg_read(UC_ARM_REG_SP)==0x1f00000
 def step(request,expected,opened):
  trace.clear();invoke(request);assert trace==[]
  invoke('ext_tick');assert trace==expected,(mode,failure,trace,expected)
  assert rd(cur)==mode and rd(want)==0 and rd(sym['g_usb_nb_mode'])==(mode if opened else 0)
  assert rd(sym['g_uvc_nonblock'])==int(opened) and u.mem_read(0xc14c76d7,1)[0]==int(opened)
 modes=[4,8,5,13]
 for stage in (1,2):
  for index,mode in enumerate(modes):
   u.mem_write(sym['dev_usb_mode'],pack(index));failure=stage
   tail=(['encoder-stop',50] if mode==8 else [])+['stop','callback']
   u.mem_write(0xc14c4bae,b'\x55\xaa')
   step('dev_usb_plug_hook',['setup']+(['create','cancel'] if stage==2 else [])+tail,False)
   assert u.mem_read(0xc14c4bae,2)==bytes(2)
   failed=trace.copy();failure=0
   step('dev_usb_plug_hook',['setup','create','timer'],True);recovered=trace.copy()
   step('dev_usb_plug_hook',[],True)
   step('dev_usb_unplug_hook',tail,False)
   rows.append(dict(mode=mode,stage=stage,failed=failed,retry=recovered,unplug=trace.copy()))
 pending=sym['cleanup_pending31'];depth=0xc159c750;flag=0xc14c4bae
 inject=[]
 def fill_after_check(u,pc,n,_):
  if inject and inject[-1]==pc:
   inject.pop();u.mem_write(depth,bytes([8]))
 for pc in (sym['stop_result31'],0x2fe6ec):u.hook_add(uc.UC_HOOK_CODE,fill_after_check,begin=pc,end=pc)
 inner=[]
 def drain_after_decline(u,pc,n,_):
  rc=u.reg_read(UC_ARM_REG_R0)
  inner.append(rc)
  if inject==['drain']:
   assert rc==0xffffffff
   inject.clear();u.mem_write(depth,bytes([7]))
 u.hook_add(uc.UC_HOOK_CODE,drain_after_decline,begin=0x2fe844,end=0x2fe844)
 transient=[]
 for index,mode in enumerate(modes):
  u.mem_write(sym['dev_usb_mode'],pack(index));failure=0
  tail=(['encoder-stop',50] if mode==8 else [])+['stop','callback']
  step('dev_usb_plug_hook',['setup','create','timer'],True)
  for request in [2,3]:
   trace.clear();u.mem_write(depth,pack(8));u.mem_write(want,pack(request))
   for _ in range(3):invoke('ext_tick');assert not trace and rd(pending)==request-1 and rd(want)==0
   u.mem_write(depth,pack(7));invoke('ext_tick');assert trace==tail+([100] if request==3 else []) and not rd(pending),(mode,trace)
   assert rd(want)==int(request==3) and not rd(sym['g_uvc_nonblock'])
   if request==2:step('dev_usb_plug_hook',['setup','create','timer'],True)
   else:
    trace.clear();invoke('ext_tick');assert trace==['setup','create','timer']
   rows.append(dict(mode=mode,full_request=request,recovered=True))
  if mode==8:
   trace.clear();u.mem_write(want,pack(3))
   def fill(t):
    trace.append(t)
    if t==50:u.mem_write(depth,pack(8))
   u.lab_delay_observer=fill;invoke('ext_tick');assert trace==['encoder-stop',50] and rd(pending)==2
   u.lab_delay_observer=lambda t:trace.append(t)
   trace.clear();u.mem_write(depth,pack(0));invoke('ext_tick');assert trace==tail+[100] and rd(want)==1
   trace.clear();invoke('ext_tick');assert trace==['setup','create','timer']
   rows.append(dict(mode=mode,filled_at_delay=True))
  for boundary in (sym['stop_result31'],0x2fe6ec):
   trace.clear();u.mem_write(depth,bytes([7]));u.mem_write(flag,b'\x55\xaa');u.mem_write(want,pack(3));inject.append(boundary)
   invoke('ext_tick');assert not inject and u.mem_read(flag,2)==b'\x55\xaa' and 'callback' not in trace
   print('late-full',mode,hex(boundary),trace,rd(pending),rd(want))
   assert rd(pending)==2 and rd(want)==0 and 'setup' not in trace
   trace.clear();u.mem_write(depth,bytes([0]));invoke('ext_tick');assert trace==tail+[100] and rd(want)==1 and not rd(pending)
   trace.clear();invoke('ext_tick');assert trace==['setup','create','timer']
   rows.append(dict(mode=mode,late_full=hex(boundary),recovered=True))
  for previous in (0x100,0x200,0):
   trace.clear();u.mem_write(depth,bytes([7]));u.mem_write(flag,pack(previous)[:2]);u.mem_write(want,pack(3));inject.extend(['drain',0x2fe6ec]);invoke('ext_tick')
   assert not inject and 'callback' not in trace and u.mem_read(flag,2)==pack(previous)[:2]
   assert inner[-1]==0xffffffff
   transient.append(dict(mode=mode,initial=previous,trace=trace.copy(),pending=rd(pending),dispatch_rc=inner[-1]))
   assert rd(pending)==2 and not rd(want) and 'setup' not in trace
   trace.clear();invoke('ext_tick');assert trace==tail+[100] and rd(want)==1 and not rd(pending) and u.mem_read(flag,2)==bytes(2)
   trace.clear();invoke('ext_tick');assert trace==['setup','create','timer']
  step('dev_usb_unplug_hook',tail,False)
 print('transient',transient);(d/('usb-transient-'+label+'.json')).write_text(json.dumps(transient,indent=2))
 results[label]=rows
for label,module in [('baseline',trial),('model',ram)]:test('valid',probe,module=module)
assert results['baseline']==results['model'];print('matched',len(results['model']),'sequences');(d/'usb-retry31.json').write_text(json.dumps(dict(module=sha(ram),results=results,scope='actual stock open/stop and synchronous dispatch; simulated service errors and OS'),indent=2))
