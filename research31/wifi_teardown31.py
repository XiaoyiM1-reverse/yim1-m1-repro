"""Execute both original teardown wrappers; observe pending state at UI transfer boundary."""
from retry_sealed31 import p,segments,trial,ram,sha,json,image
import playback31,extensionboot31,jobs31,tick31
from joint31 import test,sym,pack,uc
from unicorn.arm_const import *
if not __debug__:raise RuntimeError('checks required')
folder=p/'teardown';folder.mkdir(exist_ok=True);(folder/'init31.json').write_bytes((p.parent/'init31.json').read_bytes())
for unit in (playback31,extensionboot31,jobs31,tick31):unit.d=folder
syms=json.loads((p/'symbols.json').read_text());results={}
def observe(u,events):
 trace=[];active=False;keep=sym['dev_keep_wifi'];state=0xc1434550;session=0xc14344f4;rows=[]
 def rd(a):return int.from_bytes(u.mem_read(a,4),'little')
 def mark(u,pc,n,_):
  nonlocal active
  if pc==sym['dev_wifi_force_stop']:
   assert not active;active=True;trace.clear();u.mem_write(keep,pack(1));u.mem_write(state,pack(2));u.mem_write(state-4,pack(busy))
   u.mem_write(session+16,b'\x55\xaa'+bytes([early,1]));u.mem_write(session+24,pack(handle));return
  if not active:return
  assert rd(keep)==0;trace.append(hex(pc))
  if pc in [0x1639b4,0x1625dc]:return
  if pc==0x163e10:assert u.reg_read(UC_ARM_REG_R0)==0xac and u.reg_read(UC_ARM_REG_R1)==3
  if pc==0x15daf0:assert u.reg_read(UC_ARM_REG_R0)==0x6e and u.reg_read(UC_ARM_REG_R1)==handle
  ret=branch if pc==0x14e6a0 else rd(session+12) if pc==0x15a574 else 0
  u.reg_write(UC_ARM_REG_R0,ret);u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))
 def delay(t):
  if active:
   assert t==250;trace.append('delay')
   if completed:u.mem_write(state,pack(0))
 def boundary(name):
  nonlocal active
  if name not in ('enter','scan'):return
  assert active and rd(keep)==0 and rd(state-4)==1,(active,rd(keep),rd(state-4),trace)
  assert rd(session+24)==0 and rd(session+16)==early<<16
  path=['0x1639b4']
  if not busy:path+=['0x163e10','0x311abc','0x14deb8','0x14e6a0']+(['0x3b4554','0x7d190'] if branch==3 else ['0x24bb8'])
  path+=['0x1625dc','0x163018']+(['0x15daf0'] if handle else [])+([] if early else ['0x15a574'])+['delay']
  assert trace==path,(trace,path)
  assert rd(state)==(0 if completed else 2)
  rows.append(dict(target=name,trace=trace.copy(),remaining=rd(state)));active=False;u.mem_write(state,pack(0))
 for h in [sym['dev_wifi_force_stop'],0x1639b4,0x1625dc,0x163e10,0x311abc,0x14deb8,0x14e6a0,0x3b4554,0x7d190,0x24bb8,0x163018,0x15daf0,0x15a574]:u.hook_add(uc.UC_HOOK_CODE,mark,begin=h,end=h)
 u.lab_transfer_observer=boundary;u.lab_delay_observer=delay;playback31.playback(u,events)
 assert [r['target'] for r in rows]==['scan','enter'];results[label].append(rows)
for label,mod in [('baseline',trial),('model',ram)]:
 results[label]=[]
 for busy,branch,early,handle in [(0,3,1,0),(0,0,0,17),(1,0,1,17)]:
  for completed in (True,False):test('valid',observe,module=mod,decoded=segments,loader_symbols=syms)
assert results['baseline']==results['model'];print('entries while state remains positive per module',sum(bool(r['remaining']) for pair in results['model'] for r in pair))
(p/'wifi-teardown31.json').write_text(json.dumps(dict(firmware=sha(image),baseline=sha(trial),model=sha(ram),results=results,scope='stock stop/session wrappers, simulated lower calls and asynchronous completion, no hardware'),indent=2))
