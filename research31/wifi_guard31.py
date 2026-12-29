"""Isolated sealed boot with chooser guard; no module export or radio access."""
from retry_sealed31 import p,segments,trial,sha,json,image
from joint31 import test,sym,pack,uc
from guard_test31 import check
import playback31,extensionboot31,jobs31,tick31
from unicorn.arm_const import *
if not __debug__:raise RuntimeError('checks required')
folder=p.parent/'wifi-experiment';ext=(folder/'extension31.partial.raw').read_bytes();assert sha(ext)=='649bade6daf848c4446d970fea2496c185c792c8ebd1ccd3cd82c1b3b228a85c'
new=json.loads((folder/'extension31.symbols.json').read_text());module=bytearray(trial);module[0x58600:0x58600+len(ext)]=ext
for slot,name in [(0x27fc,'enter'),(0x27f4,'draw'),(0x27f8,'msg'),(0x2800,'exit')]:
 key='ext_4004_'+name;assert module[slot:slot+4]==pack(sym[key]);module[slot:slot+4]=pack(new[key])
module[20:24]=bytes(4);module[20:24]=pack(-check(module)&0xffffffff);assert check(module)==0 and module[0x75f00:]==trial[0x75f00:]
sym.update(new);(folder/'init31.json').write_bytes((p.parent/'init31.json').read_bytes())
for unit in (playback31,extensionboot31,jobs31,tick31):unit.d=folder
syms=json.loads((p/'symbols.json').read_text());results={}
def observe(u,events):
 state=0xc1434550;page=0xc09bc0dc;steps=[];waiting=False
 def rd(a):return int.from_bytes(u.mem_read(a,4),'little')
 def force(u,pc,n,_):
  nonlocal waiting
  if pc==sym['dev_wifi_force_stop']:
   assert not waiting;waiting=True;u.mem_write(state,pack(2));return
  if not waiting:return
  assert not rd(sym['dev_keep_wifi']);u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))
 def delay(t):
  if not waiting:return
  assert t==250;u.mem_write(state,pack(2 if scenario=='busy' else 0))
  if scenario=='page':u.mem_write(page,pack(0))
  if scenario=='replacement':
   u.mem_write(0x1d01000,pack(0x4004));u.mem_write(page,pack(0x1d01000))
  if scenario=='other-id':u.mem_write(0x1d00000,pack(0xa00))
  if scenario=='negative':u.mem_write(state,pack(0xffffffff))
  if scenario=='mode':u.mem_write(sym['g_pb_mode'],pack(0))
 def boundary(name):
  if name in ('scan','enter'):
   assert not waiting and rd(state)==0;steps.append(name)
 def retry(name,tap,x):
  nonlocal waiting
  assert waiting and len(steps)==(0 if name=='scan' else 1)
  assert rd(sym['g_pb_mode'])==(0 if scenario=='mode' else 1)
  u.mem_write(0x1d00000,pack(0x4004))
  waiting=False;u.mem_write(page,pack(0x1d00000));u.mem_write(sym['g_pb_mode'],pack(1));u.mem_write(state,pack(0));u.lab_ms+=500
  # Restore the logical page and simulate a fresh user tap with Wi-Fi idle.
  u.hook_del(handle);tap(0x400d1,x,390);assert steps[-1]==name
  install()
 def install():
  nonlocal handle
  handle=u.hook_add(uc.UC_HOOK_CODE,force,begin=sym['dev_wifi_force_stop'],end=sym['dev_wifi_force_stop'])
 handle=None;install()
 for pc in (0x1639b0,0x1625dc):u.hook_add(uc.UC_HOOK_CODE,force,begin=pc,end=pc)
 u.lab_retry_tap=retry;u.lab_delay_observer=delay;u.lab_transfer_observer=boundary
 playback31.playback(u,events);assert steps==['scan','enter'];results[scenario]=steps
for scenario in ('busy','page','mode','replacement','other-id','negative'):test('valid',observe,module=module,decoded=segments,loader_symbols=syms)
print('guarded retries',results);(folder/'handoff.json').write_text(json.dumps(dict(firmware=sha(image),fixture=sha(module),cases=results,scope='manual UI retry, mocked teardown, no overlay execution'),indent=2))
