"""Independent inventory of embedded firmware addresses, no source modifications."""
from pathlib import Path
import csv,re,struct,collections
import map31 as m
if not __debug__:raise RuntimeError('checks required')
d=m.p;src=m.repo/'src/mta'
def clean(s):return re.sub(r'/\*.*?\*/|//[^\n]*',lambda t:'\n'*t[0].count('\n'),s,flags=re.S)
exclude={0x18000,0x20002,0x30002,0x10054,0x10055,0x20077,0x400d0,0x400d1,0x400d2,0x400d6,0x400db,0x10000,0x1fc00,0x10090,0x10091,0x100b0,0x100b1,0x100c0,0x5a000,0xfd000}
refs=collections.defaultdict(list)
for file in ['ext32plus','mta_ble','mta_dev','mta_ui','mta_wifi','mta_sock']:
 text=clean((src/(file+'.c')).read_text(encoding='utf8'))
 for n,line in enumerate(text.splitlines(),1):
  for token in re.findall('0x[0-9a-fA-F]+',line):
   h=int(token,16)
   if 0x10000<=h<0x43f438 and h not in exclude or 0x54b188<=h<=0x54b1e3 or 0x85d94c<=h<=0x85d95b:refs[h].append(f'{file}:{n}')
manual={0x15990:0x159ac,0x15b74:0x15b90,0x2ad98:0x2ad3c,0x32a98:0x32a5c,0x162624:0x1625dc}
def signature(buf,h):
 words=struct.unpack_from('<8I',buf,h-8192);out=[]
 for n,op in enumerate(words):
  if op&0xf7f0000==0x51f0000:
   pool=h+4*n+8+(1 if op&0x800000 else -1)*(op&4095)
   out.append((op>>12,struct.unpack_from('<I',buf,pool-8192)[0]))
  else:out.append(op>>24 if op&0xe000000==0xa000000 else op)
 return out
rows=[]
for h,sites in sorted(refs.items()):
 if h>=0x43f800:
  anchor,size=(0x54b188,92) if h<0x600000 else (0x85d94c,16)
  i=anchor-0x43f800;key=m.r[i-16:i+size+16];j=m.s.find(key)
  dst=h+j-i+16 if j>=0 and m.s.count(key)==m.r.count(key)==1 else None
  why='descriptor-context' if dst else 'missing-descriptor'
 elif h in manual:
  dst=manual[h];count=3 if h==0x32a98 else 8
  assert signature(m.x,h)[:count]==signature(m.y,dst)[:count],hex(h)
  why='literal-resolved-'+str(count)
 else:
  j,why=m.lookup((h&~3)-8192);dst=None if j is None else j+8192+(h&3)
 rows.append((hex(h),hex(dst) if dst else '',why,';'.join(sites)))
with (d/'source31.csv').open('w',encoding='utf-8-sig',newline='') as f:
 w=csv.writer(f);w.writerow(['VA32','candidate31','basis','occurrences']);w.writerows(rows)
print('source',len(rows),collections.Counter(r[2].split()[0] for r in rows));print([r[:2] for r in rows if not r[1]])
