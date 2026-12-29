"""Independent caller-context cross-check. No modifications to the overlay or firmware."""
from pathlib import Path
import numpy as np,hashlib,json,collections
if not __debug__:raise RuntimeError('checks required')
p=Path(__file__).resolve().parents[1]/'build/lab31';q=p/'retry-lab'
read=lambda f:json.loads(f.read_bytes());sha=lambda b:hashlib.sha256(b).hexdigest()
meta=read(q/'mapped.json');mapped=(q/'trial.arm').read_bytes();assert sha(mapped)==meta['trial_mapped_sha256']
a=(p/'text32.raw').read_bytes()[:0x43d438];b=(p/'text31.raw').read_bytes()[:0x43d410]
assert sha(a)=='da781ebd70ce1cae6ded261e2e8e66d66c165ad1939c90bdc9a6eb7432610992' and sha(b)=='cc4924c30507e1b31fcf6cc4149922c02245626ebc11a236285414410f0f66cb'
assert b[:0x24288]==mapped[:0x24288] and b[0x2428c:]==mapped[0x2428c:len(b)]
def index(buf):
 w=np.frombuffer(buf,'<u4');i=np.flatnonzero(w>>24==0xeb);dst=i*4+8200+((w[i]<<8).view('<i4')>>6)
 norm=w.copy();norm[(w&0xe000000)==0xa000000]&=0xff000000;norm[(w&0xf7f0000)==0x51f0000]&=0xfffff000
 return norm,i,dst
old=index(a);new=index(mapped[:len(b)])
def contexts(idx,target):
 w,i,dst=idx;out=collections.defaultdict(list)
 for j in i[dst==target]:
  assert 5<=j<len(w)-5
  out[w[j-5:j+6].tobytes()].append(hex(int(j)*4+8192))
 return out
rows=[]
for row in read(p/'overlay-dispatch31.json')['rows']:
 x,y=[int(row[k],16) for k in ('old','candidate')];u=contexts(old,x);v=contexts(new,y);n=sum(map(len,u.values()));assert n and n==sum(map(len,v.values()))
 pairs=[[u[k][0],v[k][0]] for k in u.keys() if len(u[k])==len(v.get(k,[]))==1]
 same=sum(min(len(t),len(v.get(k,[]))) for k,t in u.items());wrong=contexts(new,x) if x!=y else {}
 rows.append(dict(old=hex(x),new=hex(y),count=n,matching=same,unique=pairs,old_address_calls=sum(map(len,wrong.values()))))
assert len(rows)==28 and len({r['new'] for r in rows})==28
print('calls',sum(r['count'] for r in rows),'matched',sum(r['matching'] for r in rows),'unique',sum(len(r['unique']) for r in rows),'no unique',[r['old'] for r in rows if not r['unique']]);print('stale addresses with callers',[(r['old'],r['old_address_calls']) for r in rows if r['old_address_calls']])
(q/'overlay-callers31.json').write_text(json.dumps(dict(firmware=meta['candidate'],rows=rows,scope='aligned ARM BL and locally unique 11-word contexts per candidate, not semantic or runtime equivalence'),indent=2))
