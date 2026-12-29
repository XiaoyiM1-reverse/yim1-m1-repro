"""Observe resident overlay bytes across boot and simulated activity, including alias writes."""
from playback31 import playback
from settings31 import settings
from task31 import worker
from joint31 import trial,sha,d,json,test,uc
if not __debug__:raise RuntimeError('checks required')
lo=0x164ff00;hi=0x16a58e4
expected=bytes(trial[0x75f00:]);assert len(expected)==hi-lo
report={}
for fn in [settings,playback,worker]:
 def observe(u,events):
  writes=[]
  def record(u,access,addr,n,val,_):writes.append([hex(addr),n])
  for prefix in [0,0x40000000,0xc0000000]:
   assert u.mem_read(prefix+lo,hi-lo)==expected
   u.hook_add(uc.UC_HOOK_MEM_WRITE,record,begin=prefix+lo,end=prefix+hi-1)
  fn(u,events)
  for prefix in [0,0x40000000,0xc0000000]:assert u.mem_read(prefix+lo,hi-lo)==expected
  assert not writes,writes[:8];report[fn.__name__]=writes
 test('valid',observe)
print('resident overlay writes',report);(d/'resident31.json').write_text(json.dumps(dict(module=sha(trial),overlay=sha(expected),writes=report,scope='sampled CPU writes only, not DMA or concurrency'),indent=2))
