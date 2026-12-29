"""RAM-only integration fixture. Not for installation. Leaves historical records intact."""
import reloc31 as r
from refs31 import image,base,d,m
import hashlib,struct,json,csv
if not __debug__:raise RuntimeError('checks required')
sha=lambda data:hashlib.sha256(data).hexdigest()
assert sha(image)=='784e67e541ab62e0c14b0da78ef6196625625258d1d9813e7d3c93e4c8dd0586'
ext=(d/'extension31.partial.raw').read_bytes();sym=json.loads((d/'extension31.symbols.json').read_text())
assert sha(ext)=='af49788a9f5937b9713bdade19c4d1d9917cc81bd1c7e1f188d2b6107e816716'
assert len(ext)<=0x1d900 and sym['ext_entry']==0x1632604 and ext[:4]==b'3-f3'
with (d/'tables31.csv').open(encoding='utf-8-sig') as f:
 records=[row for row in csv.DictReader(f) if row['type']=='branch']
assert len(records)==131
for row in records:
 slot,h,old,dst,new=[int(row[k],16) for k in ('record','32','word32','candidate31','word31')]
 assert r.mapped(h)==dst and struct.unpack_from('<I',r.mapper.x,h-8192)[0]==old and struct.unpack_from('<I',r.mapper.y,dst-8192)[0]==new
 assert not any(a in r.ind.f.occupied for a in range(slot,slot+16,2))
 r.schedule(slot,h,dst);r.schedule(slot+4,old,new)
for slot,key in [(0x15dc7fc,'enter'),(0x15dc7f4,'draw'),(0x15dc7f8,'msg'),(0x15dc800,'exit')]:
 assert r.ind.f.word(slot)==sym['ext_4004_'+key]
import strict31,groups31
groups31.inspect(r,m,base,d)
for adr in (0x160b224,0x160b2e0):
 r.schedule(adr,0x400262f8,0x400262ac)
 r.schedule(adr+4,0xeb003628,0xeb003629)
r.schedule(0x160b240,0xfffd9d00,(-0x262ac-8)&0xffffffff)
assert r.ind.f.word(0x160b290)==0xe3a00fbe and r.ind.f.word(0x160b294)==0xe3800a26
r.schedule(0x160b290,0xe3a00fbe,0xe3a00000|r.enc[0x2ac])
import pointers31
slots=pointers31.resolve(r)
assert len(slots)==53
shared={int(row[0],16) for row in slots}&set(r.writes)
assert shared=={0x15ec134,0x160043c,0x1600680,0x16083c4}
for location,src,dst,reason in slots:
 assert dst
 if int(location,16) in shared:
  assert r.writes[int(location,16)]==(int(src,16),int(dst,16))
 r.schedule(int(location,16),int(src,16),int(dst,16))
import rammap31
rammap31.migrate(r)
trial=strict31.bind(bytearray(image))
for addr,(old,new) in r.writes.items():
 assert addr%4==0 and base+32<=addr<base+len(m) and struct.unpack_from('<I',trial,addr-base)[0]==old
 struct.pack_into('<I',trial,addr-base,new)
trial[0x58600:0x75f00]=ext.ljust(0x1d900,b'\0')
trial[24:28]=b'31L1';trial[20:24]=bytes(4)
check=lambda raw:sum(w for w, in struct.iter_unpack('<I',raw))&0xffffffff
struct.pack_into('<I',trial,20,-check(trial)&0xffffffff)
assert check(trial)==check(trial[0x75f00:])==0 and trial[0x75f00:]==image[0x75f00:]
assert len(trial)==len(image)<=0xfd000 and base+len(trial)<=0x16a5900
for addr in [0x15dfa84,0x15e053c]:assert struct.unpack_from('<I',trial,addr-base)[0]==0xe12fff1e
manifest=dict(scope='RAM fixture only; runtime coverage incomplete',sha256=sha(trial),changed_words=sum(a!=b for a,b in r.writes.values()),size=len(trial),records=len(records),overlay_hash=sha(trial[0x75f00:]))
print(manifest);(d/'ram-trial.json').write_text(json.dumps(manifest,indent=2))
