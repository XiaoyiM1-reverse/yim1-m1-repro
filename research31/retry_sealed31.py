"""Run decoded laboratory retry firmware without injecting loader bytes."""
from loader_retry31 import run,trial,ram,sha,json,d
from retry_build31 import obj
from audit31 import audit,mc,bulk
if not __debug__:raise RuntimeError('checks required')
p=d/'retry-lab';image=(p/'31-l1.NOT-FOR-FLASH.img').read_bytes()
assert sha(image)=='d975ad96468bcd7e080729607ebb1d5c792a6621cef6233853f4bbce6d1146a7'
assert (p/'loader.raw').read_bytes()==obj.data
meta=audit(image,loader=obj.data);body=mc.Firmware(image).rec('MAIN').body
sections=json.loads((d/'sections31.json').read_text())['segments'];segments=[]
for key in ('.text','.rodata','.data'):
 s=sections[key];off=int(s['offset'],16);va=int(s['va'],16);n=s['length'];blob=body[off:off+s['stored']]
 decoded=mc.decode(mc.parse(blob)[0],limit=n);assert decoded==bulk.ring_decode(blob,n)[0]
 segments.append((va,decoded))
assert segments[0][1]==(d/'trial.arm').read_bytes()[:len(segments[0][1])]
prior=json.loads((d/'retry-test31.json').read_text());assert prior['loader']==sha(obj.data) and prior['module']==sha(ram)
for name,module in [('baseline',trial),('model',ram)]:
 assert len(prior['results'][name])==17
 for k,want in prior['results'][name].items():assert run(k,module,obj,sealed=segments)==want,k
meta.update(scope='isolated sealed regression to module entry only; HOLD',model=sha(ram),baseline=sha(trial),cases=34)
print('sealed',meta['candidate'],meta['cases'],meta['rodata']);(p/'sealed-check31.json').write_text(json.dumps(meta,indent=2))
