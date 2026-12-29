"""Reconcile nonidentical BL windows without treating ordinal pairing as proof."""
from overlay_callers31 import *
import capstone
cs=capstone.Cs(0,0)
def va(i):return int(i)*4+8192
def callsites(idx,target):return idx[1][idx[2]==target]
def signature(idx,sites):return np.stack([idx[0][i-12:i+13] for i in sites])
def decode(buf,j):
 ins=next(cs.disasm(buf[4*j:4*j+4],va(j)),None);return ins.mnemonic+' '+ins.op_str if ins else 'unknown'
gaps=[];counts=collections.Counter();stale={}
for r in rows:
 x,y=int(r['old'],16),int(r['new'],16);o=callsites(old,x);n=callsites(new,y)
 if x!=y and r['old_address_calls']:stale[hex(x)]=[hex(va(j)) for j in callsites(new,x)]
 left,right=signature(old,o),signature(new,n);local=0
 for i,(j,k) in enumerate(zip(o,n)):
  delta=np.flatnonzero(left[i,7:18]!=right[i,7:18])-5
  if not len(delta):continue
  local+=1;ls=np.count_nonzero(left!=right[i],axis=1);rs=np.count_nonzero(right!=left[i],axis=1)
  mutual=bool(ls[i]==ls.min() and rs[i]==rs.min() and (ls==ls[i]).sum()==(rs==rs[i]).sum()==1)
  radius=min(abs(int(t)) for t in delta)-1
  changes=[]
  for t in delta:
   h,l=int(j+t),int(k+t);u=int.from_bytes(a[h*4:h*4+4],'little');v=int.from_bytes(mapped[l*4:l*4+4],'little')
   changes.append(dict(offset=int(t),old=hex(u),new=hex(v),left=decode(a,h),right=decode(mapped,l)))
  category='mutual' if mutual else 'review';counts[category]+=1
  gaps.append(dict(target=hex(y),pc32=hex(va(j)),pc31=hex(va(k)),radius=radius,mutual=mutual,distance=int(ls[i]),changes=changes))
 assert local==r['count']-r['matching']
assert len(gaps)==46 and sum(map(len,stale.values()))==4
print(counts,'radius',collections.Counter(r['radius'] for r in gaps),'stale',stale)
print('review',[(r['pc32'],r['pc31'],r['distance']) for r in gaps if not r['mutual']])
print('inner',[(r['pc32'],[(v['left'],v['right']) for v in r['changes'] if abs(v['offset'])<=1]) for r in gaps if not r['radius']])
# Two neighboring five-instruction wrappers exchange places. Reject even a
# mutual best rank if the immediately surrounding instructions disagree.
for row in gaps:
 if row['radius']==0:
  j=(int(row['pc32'],16)-8192)//4;sites=callsites(new,int(row['target'],16))
  matches=[k for k in sites if np.array_equal(old[0][j-2:j+3],new[0][k-2:k+3])]
  assert len(matches)==1 and va(matches[0])!=int(row['pc31'],16)
  row['wrapper_pc31']=hex(va(matches[0]));row['ordinal_rejected']=True
  assert decode(a,int(j+2)).startswith('mov pc,')
assert {r['pc32']:r['wrapper_pc31'] for r in gaps if 'wrapper_pc31' in r}=={'0x3fbe34':'0x3fbe20','0x3fbe48':'0x3fbe0c'}
print('corrected',[(r['pc32'],r['wrapper_pc31']) for r in gaps if 'wrapper_pc31' in r])
(q/'caller-gaps31.json').write_text(json.dumps(dict(firmware=meta['candidate'],gaps=gaps,counts=counts,collisions=stale,scope='ordinal hypotheses with independent reciprocal 25-word Hamming rank; not proof of ABI or reachability'),indent=2))
