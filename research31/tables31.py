"""Offline structural audit. Never writes the input module."""
from refs31 import m,d,base
import struct,csv,collections
x=(d/'text32.raw').read_bytes()[:0x43d438];y=(d/'text31.raw').read_bytes()[:0x43d410]
word=lambda b,i:struct.unpack_from('<I',b,i)[0]
with (d/'map.csv').open(encoding='utf-8-sig') as f: mapping={int(r[2],16):int(r[3],16) for r in list(csv.reader(f))[1:] if r[3]}
import map31
# This call has changed predecessors. Require both adjacent calls' targets
# and two equal stack arguments, rather than guessing a fixed delta.
def dest(buf,pc):
 op=word(buf,pc-8192)
 assert op>>24==0xeb
 return pc+8+4*((op&0x7fffff)-(op&0x800000))
for buf,pc,start,nextfn in [(x,0xedc1c,0xecebc,0xed3bc),(y,0xedbec,0xece90,0xed390)]:
 assert dest(buf,pc)==start and dest(buf,pc+8)==nextfn
 assert word(buf,pc-8192-4)==word(buf,pc-8192+4)==0xe28d0014
assert x[0xecebc-8192:0xecebc-8192+32]==y[0xece90-8192:0xece90-8192+32]
mapping[0xedc1c]=0xedbec
seen=[]
def infer(h):
 if h not in mapping:
  j,why=map31.lookup(h-8192)
  if j is not None:mapping[h]=j+8192
 return mapping.get(h)
for i in range(32,len(m)-15,4):
 h,a,b,c=struct.unpack_from('<4I',m,i)
 if not 8192<=h<8192+len(x) or h%4: continue
 if a==word(x,h-8192) and b in (0xea000000,0xeb000000) and base<=c<base+len(m):kind='branch';expected=a
 elif a==1 and b==word(x,h-8192) and c>>24 in (0xea,0xeb):kind='encoded';expected=b
 else:continue
 dst=infer(h);new=word(y,dst-8192) if dst else None
 status='missing' if not dst else 'same-word' if new==expected else 'branch-change' if expected>>24 in (0xea,0xeb) and new>>24==expected>>24 else 'changed'
 seen.append((hex(base+i),kind,hex(h),hex(expected),hex(dst) if dst else '',hex(new) if dst else '',status))
with (d/'tables31.csv').open('w',encoding='utf-8-sig',newline='') as f:
 w=csv.writer(f);w.writerow(['record','type','32','word32','candidate31','word31','status']);w.writerows(seen)
print(collections.Counter((r[1],r[-1]) for r in seen));print(len(set(r[2] for r in seen)),'distinct sites')
