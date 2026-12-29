"""Observe Wi-Fi teardown ordering before both transfer choices; no radio activity."""
from retry_sealed31 import p,segments,trial,ram,sha,json,image
import playback31,extensionboot31,jobs31,tick31
from joint31 import test,sym,pack,uc
from unicorn.arm_const import *
if not __debug__:raise RuntimeError('assertions required')
folder=p/'handoff';folder.mkdir(exist_ok=True);(folder/'init31.json').write_bytes((p.parent/'init31.json').read_bytes())
for unit in (playback31,extensionboot31,jobs31,tick31):unit.d=folder
syms=json.loads((p/'symbols.json').read_text());results={}
def observe(u,events):
 trace=[];active=False;keep=sym['dev_keep_wifi'];state=0xc1434550
 def mark(u,pc,n,_):
  nonlocal active
  if pc==sym['dev_wifi_force_stop']:
   assert not active;active=True;trace.append('force');u.mem_write(keep,pack(1));u.mem_write(state,pack(initial));return
  if not active:return
  assert u.mem_read(keep,4)==bytes(4)
  if pc==0x163a18:trace.append('state');return
  if pc==sym['wifi_stop_v']:trace.append('veneer');return
  if pc==0x1639b4:
   trace.append('stop');sp=u.reg_read(UC_ARM_REG_SP);ret=int.from_bytes(u.mem_read(sp+8,4),'little');u.reg_write(UC_ARM_REG_SP,sp+12)
  else:
   assert pc==0x1625dc;trace.append('session');ret=u.reg_read(UC_ARM_REG_LR);u.mem_write(state,pack(0))
  u.reg_write(UC_ARM_REG_PC,ret)
 def boundary(name):
  nonlocal active
  if name in ('enter','scan'):
   assert active and u.mem_read(keep,4)==bytes(4);trace.append(name);active=False
 for h in [sym['dev_wifi_force_stop'],0x163a18,sym['wifi_stop_v'],0x1639b4,0x1625dc]:u.hook_add(uc.UC_HOOK_CODE,mark,begin=h,end=h)
 u.lab_transfer_observer=boundary;u.lab_delay_observer=lambda t:trace.append(t) if active else None
 playback31.playback(u,events)
 expected=['force','state']+(['veneer','stop','session',250] if initial else [])
 assert trace==expected+['scan']+expected+['enter'],trace
 results[label+str(initial)]=trace
for label,mod in [('baseline',trial),('model',ram)]:
 for initial in [0,1,2]:test('valid',observe,module=mod,decoded=segments,loader_symbols=syms)
print('matched',len(results),'dual-choice sequences');(p/'wifi-handoff31.json').write_text(json.dumps(dict(firmware=sha(image),baseline=sha(trial),model=sha(ram),cases=results,scope='state injected at force-stop; session/stop services, radio, overlay entry and delays mocked'),indent=2))
