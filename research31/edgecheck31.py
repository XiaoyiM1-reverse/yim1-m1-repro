"""Compare discovered references with 3.1. No writes to code images."""
import csv,collections,json
import flow31 as flow
import map31 as mapper
from pathlib import Path
if not __debug__:raise RuntimeError('assertions required')
d=flow.d
assert not flow.bad and not flow.overlap and not flow.pool.intersection(flow.occupied)
known={}
for fn,src,dst in [('map.csv',2,3),('link31.csv',1,2),('source31.csv',0,1),('tables31.csv',2,4)]:
 with (d/fn).open(encoding='utf-8-sig') as f:
  for r in list(csv.reader(f))[1:]:
   if r[dst]:
    a,b=int(r[src],16),int(r[dst],16)
    assert known.setdefault(a,b)==b,(fn,hex(a),hex(b),hex(known[a]))
counts=collections.Counter();rows=[];missing=[]
for h in sorted({t for _,_,t,_ in flow.external}):
 edges=sorted(e for e in flow.external if e[2]==h)
 for pc,thumb,_,how in edges:
  if how.startswith('literal:'):
   pool=int(how.split(':')[1],16);assert pool in flow.pool and flow.word(pool)==h
  else:
   op=flow.word(pc);assert not thumb and (op&0x0e000000)==0x0a000000
   assert pc+8+4*((op&0x7fffff)-(op&0x800000))==h
 j,method=mapper.lookup(h-8192)
 dst=None if j is None else j+8192
 if h in known:
  assert dst is None or known[h]==dst,(hex(h),hex(known[h]),hex(dst))
  dst=known[h];method='prior-table '+method
 if dst is None:missing.append(hex(h))
 counts[method.split()[0]]+=1
 rows.append([hex(h),hex(dst) if dst else '',method,len(edges),';'.join(hex(e[0]) for e in edges)])
with (d/('callback-edgecheck31.csv' if flow.explore else 'edgecheck31.csv')).open('w',newline='') as f:
 w=csv.writer(f);w.writerow(['source32','candidate31','evidence','edges','pcs']);w.writerows(rows)
print('targets',counts,'missing',missing)
print('ambiguous pairs',[(a,v) for a,v in collections.Counter(r[1] for r in rows if r[1]).items() if v>1])
# Cross-check original branch destinations independently of body matching.
import numpy as np
incoming=[]
for buf in [mapper.x,mapper.y]:
 words=np.frombuffer(buf,dtype='<u4')
 idx=np.where(((words&0xe000000)==0xa000000)&(words>>28!=15))[0]
 incoming.append(collections.Counter(idx*4+8200+((words[idx]<<8).view('<i4')>>6)))
review=[]
for row in rows:
 a,b=[int(r,16) for r in row[:2]]
 n,m=incoming[0][a],incoming[1][b]
 if n!=m:
  offsets={(0x14a08c,0x14a048):[4,12],(0x14d71c,0x14d6d8):[8,12],(0x15ede8,0x15eda4):[8,24,28]}
  assert (a,b) in offsets
  assert mapper.u[a-8192:a-8192+20]==mapper.w[b-8192:b-8192+20]
  for offset in offsets[a,b]:
   def target(buf,pc):
    op=int.from_bytes(buf[pc-8192:pc-8188],'little');assert op&0xf000000==0xb000000
    return pc+8+4*((op&0x7fffff)-(op&0x800000))
   old=target(mapper.x,a+offset);new=target(mapper.y,b+offset)
   z,why=mapper.lookup(old-8192)
   assert z is not None and z+8192==new,(hex(old),hex(new),why)
  review.append([hex(a),hex(b),n,m])
targets,edges_expected=(229,715) if flow.explore else (175,476) if flow.expanded else (172,456)
assert len(rows)==targets==len(set(t[1] for t in rows)) and not missing and sum(t[3] for t in rows)==edges_expected
print('cross-checked differing incoming counts',review)
(d/'edge-review.json').write_text(json.dumps(dict(review=review,zero_incoming=sum(incoming[0][int(t[0],16)]==0 for t in rows),scope='direct branch patterns; not reachability'),indent=2))
