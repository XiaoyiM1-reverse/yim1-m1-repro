"""Cross-mode ordered transitions; simulate successful services, not USB endpoints."""
from jobs31 import *
from guard_test31 import ram
if not __debug__:raise RuntimeError('checks required')
fw=[4,8,5,13];out={}
def matrix(u,events):
 jobs(u,events);cur=0xc146184c;want=sym['g_uvc_want'];mode=sym['dev_usb_mode'];log=[];results=[]
 def rd(a):return int.from_bytes(u.mem_read(a,4),'little')
 def intercept(u,a,n,_):
  arg=u.reg_read(UC_ARM_REG_R0);assert rd(want)==0
  if a==0x159ac:log.append('encoder-stop')
  elif a==sym['stop_result31']:
   assert arg==rd(cur) and arg in fw;log.append(['stop',arg]);u.mem_write(cur,pack(0))
  else:
   assert arg==fw[rd(mode)] and not rd(cur);log.append(['open',arg]);u.mem_write(cur,pack(arg))
  u.reg_write(UC_ARM_REG_R0,0);u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))
 for pc in (0x159ac,sym['stop_result31'],0xb4cc4):u.hook_add(uc.UC_HOOK_CODE,intercept,begin=pc,end=pc)
 u.lab_delay_observer=lambda t:log.append(t)
 def invoke(name,expected,pending):
  log.clear();u.reg_write(UC_ARM_REG_LR,0x1f10000);u.emu_start(sym[name],0x1f10000,count=350000)
  assert u.reg_read(UC_ARM_REG_PC)==0x1f10000 and u.reg_read(UC_ARM_REG_SP)==0x1f00000
  assert log==expected and rd(want)==pending,(name,log,expected,rd(want))
 def stop(n):return (['encoder-stop',50] if n==8 else [])+[['stop',n]]
 def verify(n):
  assert rd(cur)==rd(sym['g_usb_nb_mode'])==n and rd(sym['g_uvc_nonblock'])==int(bool(n))
  assert u.mem_read(0xc14c76d7,1)[0]==int(bool(n))
  if n:
   for addr in [0xc14619e0,0xc1461b6c]:assert u.mem_read(addr,24)==bytes([12,3])+'YI-M1'.encode('utf-16le')+bytes(12)
 plug='dev_usb_plug_hook';unplug='dev_usb_unplug_hook';tick='ext_tick'
 for i,old in enumerate(fw):
  for j,new in enumerate(fw):
   u.mem_write(mode,pack(i));invoke(plug,[],1);invoke(tick,[['open',old]],0);verify(old)
   u.mem_write(mode,pack(j));u.mem_write(want,pack(3));invoke(tick,stop(old)+[100,['open',new]],0);verify(new)
   results.append([i,j,log.copy()]);invoke(unplug,[],2);invoke(tick,stop(new),0);verify(0)
   invoke(plug,[],1);invoke(unplug,[],2);invoke(tick,[],0);verify(0)
 out[label]=results
for label,module in [('baseline',trial),('model',ram)]:test('valid',matrix,module=module)
assert out['baseline']==out['model'] and len(out['model'])==16
print('matched transitions',len(out['model']));(d/'usb-matrix31.json').write_text(json.dumps(dict(baseline=sha(trial),model=sha(ram),transitions=out,scope='manually queued reopen; service mocks and no real USB'),indent=2))
