"""Verify UVC ordering at firmware service boundaries, no device operations."""
from jobs31 import *
from guard_test31 import ram
if not __debug__:raise RuntimeError('checks required')
out={}
def usb(u,events):
 jobs(u,events)
 cur=0xc146184c;want=sym['g_uvc_want'];log=[];trace=[]
 def rd(a):return int.from_bytes(u.mem_read(a,4),'little')
 def intercept(u,a,n,_):
  arg=u.reg_read(UC_ARM_REG_R0);assert rd(want)==0
  if a==0x159ac:log.append('encoder-stop')
  elif a==sym['stop_result31']:
   assert arg==8 and rd(cur)==8;log.append('usb-stop');u.mem_write(cur,pack(0))
  else:
   assert arg==8 and not rd(cur);log.append('usb-open');u.mem_write(cur,pack(8))
  u.reg_write(UC_ARM_REG_R0,0);u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))
 for pc in (0x159ac,sym['stop_result31'],0xb4cc4):u.hook_add(uc.UC_HOOK_CODE,intercept,begin=pc,end=pc)
 u.lab_delay_observer=lambda t:log.append(t)
 def invoke(name,expected,pending):
  log.clear();u.reg_write(UC_ARM_REG_LR,0x1f10000);u.emu_start(sym[name],0x1f10000,count=300000)
  assert u.reg_read(UC_ARM_REG_PC)==0x1f10000 and u.reg_read(UC_ARM_REG_SP)==0x1f00000
  assert log==expected and rd(want)==pending,(name,log,rd(want))
  trace.append([name,log.copy(),rd(want),rd(cur),u.mem_read(0xc14c76d7,1)[0]])
 u.mem_write(sym['dev_usb_mode'],pack(1));assert not rd(cur)
 plug='dev_usb_plug_hook';unplug='dev_usb_unplug_hook';tick='ext_tick'
 for a in range(0xc1510e80,0xc1510e9c+1,4):u.mem_write(a,pack(0xa55aa55a))
 invoke(plug,[],1);assert u.mem_read(0xc1510e80,20)==bytes(20) and u.mem_read(0xc1510e94,12)==pack(0xa55aa55a)*3
 invoke(tick,['usb-open'],0);invoke(plug,[],1);invoke(tick,[],0)
 assert rd(sym['g_uvc_nonblock'])==1 and rd(sym['g_usb_nb_mode'])==8
 stop=['encoder-stop',50,'usb-stop']
 u.mem_write(want,pack(3));invoke(tick,stop+[100,'usb-open'],0)
 invoke(unplug,[],2);invoke(tick,stop,0);invoke(unplug,[],2);invoke(tick,[],0)
 assert not rd(sym['g_uvc_nonblock']) and not rd(sym['g_usb_nb_mode']) and not rd(cur)
 invoke(plug,[],1);invoke(unplug,[],2);invoke(tick,[],0)
 assert [step[-1] for step in trace]==[1,1,1,1,1,1,0,0,0,1,1,0],trace
 out[label]=trace
for label,module in [('baseline',trial),('model',ram)]:test('valid',usb,module=module)
assert out['baseline']==out['model'];print('USB steps',len(out['model']),out['model'][-3:]);(d/'usb-sequence31.json').write_text(json.dumps(dict(model=sha(ram),baseline=sha(trial),steps=out,scope='manual event ordering; mocked firmware service returns, no real delays'),indent=2))
