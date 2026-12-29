"""Compare embedded CPU2 resource bytes across startup stages. No CPU2 execution."""
from guard_test31 import ram
from joint31 import trial,test,d,sha,json,struct,image,uc
from settings31 import settings
from playback31 import playback
from task31 import worker
from refs31 import image as author
if not __debug__:raise RuntimeError('assertions required')
start=0x440e00;size=0xe6e00;end=start+size;delta=start-0x43f800
stock=(d/'rodata31.raw').read_bytes()[delta:delta+size];stock32=(d/'rodata32.raw').read_bytes()[delta:delta+size]
assert stock==stock32 and sha(stock)=='a48744ebf2e7f8c4fe895f8ddd7b4823dab82b7307acb19a185e31684579cc7a'
expected=bytearray(stock);plan=[];tab=0x1610344-0x15da000
for n in range(42):
 off=tab+n*16;addr,old,mask,new=struct.unpack_from('<4I',author,off)
 assert addr==0x45da50+4*n and mask==0 and struct.unpack_from('<I',stock,addr-start)[0]==old
 assert trial[off:off+16]==ram[off:off+16]==author[off:off+16]
 struct.pack_into('<I',expected,addr-start,new);plan.append((addr,4,new))
results={}
for label,module in [('baseline',trial),('model',ram)]:
 for fn in [settings,playback,worker]:
  def observe(u,events):
   stores=[];aliases=(0,0x40000000,0xc0000000)
   def record(u,t,a,n,v,_):stores.append((a&0x3fffffff,n,v&0xffffffff))
   for alias in aliases:
    assert u.mem_read(alias+start,size)==stock
    u.hook_add(uc.UC_HOOK_MEM_WRITE,record,begin=alias+start,end=alias+end-1)
   fn(u,events)
   assert stores==plan,(len(stores),stores[:3])
   for alias in aliases:assert u.mem_read(alias+start,size)==expected
   results[label+':'+fn.__name__]=len(stores)
  test('valid',observe,module=module)
report=dict(firmware=sha(image),baseline=sha(trial),model=sha(ram),original=sha(stock),runtime=sha(expected),writes=results,changed_bytes=sum(a!=b for a,b in zip(stock,expected)),changed_words=sum(stock[i:i+4]!=expected[i:i+4] for i in range(0,size,4)),scope='CPU1 resource buffer after module entry, not device-side CPU2 copy, execution or DMA')
print(report);(d/'cpu2-runtime31.json').write_text(json.dumps(report,indent=2))
