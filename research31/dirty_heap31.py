"""Challenge implicit zero-filled heap assumptions using the actual section metadata."""
from joint31 import test,trial,sha,d,json,image,uc,sym
from guard_test31 import ram
from settings31 import settings
from task31 import worker
from playback31 import playback
if not __debug__:raise RuntimeError('checks required')
sec=json.loads((d/'sections31.json').read_text());assert sec['candidate']==sha(image)
lo=0xc15d7ba0;hi=0xc16d7ba0;results=[]
def prepare(u):
 u.mem_write(lo,bytes([fill])*(hi-lo))
 assert u.mem_read(0xc14c21dc,8)==bytes(8)
 assert u.mem_read(0x416a5900,0x1f00)==bytes([fill])*0x1f00
 def monitor(u,t,a,n,v,_):
  addr=a&0x3fffffff
  if t==uc.UC_MEM_READ:
   if any(not written[k] for k in range(addr-0x16a5900,addr-0x16a5900+n)):
    reads.add((hex(u.reg_read(uc.arm_const.UC_ARM_REG_PC)),hex(addr),n))
  else:written[addr-0x16a5900:addr-0x16a5900+n]=bytes([1])*n
 for prefix in (0,0x40000000,0xc0000000):
  u.hook_add(uc.UC_HOOK_MEM_READ|uc.UC_HOOK_MEM_WRITE,monitor,begin=prefix+0x16a5900,end=prefix+0x16affff)
def after(u,events):
 fn(u,events)
 assert u.mem_read(lo,0xc15da000-lo)==bytes([fill])*(0xc15da000-lo)
 assert u.mem_read(0x416a58e4,28)==bytes([fill])*28
 assert u.mem_read(0x416d7000,0xba0)==bytes([fill])*0xba0
 assert u.mem_read(sym['cleanup_pending31'],4)==bytes(4)
 result=dict(path=fn.__name__,module=sha(module),fill=fill,written=sum(written),uninitialized=sorted(reads),bss=sha(u.mem_read(0x416a5900,0x1f00)))
 print('heap',fill,result['written'],len(reads),result['uninitialized'][:3]);results.append(result)
for fn in [settings,playback,worker]:
 for module in [trial,ram]:
  for fill in [0xa5,0x5a]:
   written=bytearray(0xa700);reads=set();test('valid',after,module=module,prepare=prepare)
  assert results[-1]['bss']==results[-2]['bss'] and results[-1]['written']==results[-2]['written']
assert len(results)==12 and not any(row['uninitialized'] for row in results)
(d/'dirty-heap31.json').write_text(json.dumps(dict(results=results,scope='host-prefilled heap; CPU accesses in extension BSS and MTA during three mock paths; host writes not traced'),indent=2))
