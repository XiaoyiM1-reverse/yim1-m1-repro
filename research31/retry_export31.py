"""Regenerate comparison inputs from the sealed retry lab and pinned original."""
from audit31 import original,out,mc,bulk,json,audit
from retry_build31 import obj
if not __debug__:raise RuntimeError('checks required')
p=out/'retry-lab';image=(p/'31-l1.NOT-FOR-FLASH.img').read_bytes();meta=audit(image,loader=obj.data)
assert meta['candidate']=='d975ad96468bcd7e080729607ebb1d5c792a6621cef6233853f4bbce6d1146a7'
assert [obj.sym[k] for k in ['loader_v','hook_tick','ready','plus_load']]==[0x91b864,0x91b884,0x91b940,0x91b98c]
for label,raw in [('stock',original),('trial',image)]:
 b=mc.Firmware(raw).rec('MAIN').body
 def decode(off,n,size):
  data,used,stats=bulk.ring_decode(b[off:off+n],size);assert not stats['unwritten'] and len(data)==size;return bytes(data)
 mapped=decode(8192,0x2f91f7,0x43d410).ljust(0x43f800-8192,b'\0')+decode(0x2fb800,0x3eef86,0x57061c)
 if label=='stock':assert mapped==(out/'stock.arm').read_bytes()
 else:
  ref=(out/'trial.arm').read_bytes();i=obj.base-8192
  assert mapped[:i]==ref[:i] and mapped[i:i+len(obj.data)]==obj.data and mapped[i+len(obj.data):]==ref[i+len(obj.data):]
 (p/(label+'.arm')).write_bytes(mapped);meta[label+'_mapped_sha256']=mc.sha256(mapped)
(p/'mapped.json').write_text(json.dumps(meta,indent=2));print(meta['candidate'])
