"""Only use supported RAM mappings; separately flag field inferences."""
from pathlib import Path
import csv,collections,json,struct
p=Path(__file__).resolve().parents[1]/'build/lab31'
if not __debug__:raise RuntimeError('checks required')
evidence=collections.defaultdict(set)
with (p/'ram-deltas31.csv').open() as fp:
 for row in csv.DictReader(fp):evidence[int(row['32'],16)].add(int(row['delta']))
for name,h in [('32',0x16004),('31',0x15fd8)]:
 data=(p/('text'+name+'.raw')).read_bytes()
 assert struct.unpack_from('<I',data,h-8192)[0]==0xc14e10b4
 assert struct.unpack_from('<I',data,(0xb4d60 if name=='32' else 0xb4d24)-8192)[0]==(0xc1510e8c if name=='32' else 0xc1510e80)
# Fields without individual literal evidence: both surrounding fields must agree.
fields={0xc151477e:(0xc151477d,0xc1514784),0xc1514838:(0xc1514834,0xc1514898),0xc1514890:(0xc151488c,0xc1514898),0xc15148a0:(0xc1514898,0xc15148a8),0xc15149e0:(0xc15149dc,0xc1514a14),0xc1559754:(0xc1559414,0xc1559dc0),0xc1559eb4:(0xc1559dc0,0xc1559f24)}
for h in range(0xc1510e8c,0xc1510ea0,4):fields[h]=(0xc1510e88,0xc1510ea4)
anchors=sorted(k for k,v in evidence.items() if v=={-12})
fields[0xc150bd5c]=(max(k for k in anchors if k<0xc150bd5c),min(k for k in anchors if k>0xc150bd5c))
def resolve(h):
 if not 0xc14e10c4<=h<=0xc15747c4:return h
 if evidence.get(h)=={-12}:return h-12
 lo,hi=fields[h];assert lo<h<hi and hi-lo<=4096 and evidence[lo]==evidence[hi]=={-12}
 assert not any(lo<k<hi and v!={-12} for k,v in evidence.items())
 return h-12

def migrate(r):
 f=r.ind.f;items=[]
 for addr in sorted(f.pool|{0x160f1dc,0x16108d0}):
  v=f.word(addr);new=resolve(v)
  if new==v:continue
  assert addr not in f.occupied and addr+2 not in f.occupied and addr not in r.writes
  r.schedule(addr,v,new);items.append((hex(addr),hex(v),hex(new),'literal' if evidence.get(v)=={-12} else 'inferred'))
 assert len(items)==121
 (p/'ram-main31.json').write_text(json.dumps(items,indent=2))
 print('RAM words',len(items),collections.Counter(i[3] for i in items))
