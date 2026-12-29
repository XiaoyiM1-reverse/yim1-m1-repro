from pathlib import Path
import numpy as np, csv,collections,struct,capstone
repo=Path(__file__).resolve().parents[1]
p=repo/'build/lab31'
x,y=[(p/f'text{v}.raw').read_bytes()[:n] for v,n in [('32',0x43d438),('31',0x43d410)]]
r,s=[(p/f'rodata{v}.raw').read_bytes()[:n] for v,n in [('32',0x570618),('31',0x57061c)]]
def norm(b):
 a=np.frombuffer(b,'<u4').copy();mask=(a&0xe000000)==0xa000000;a[mask]&=0xff000000;return a.tobytes()
u,w=map(norm,[x,y]);cs=capstone.Cs(capstone.CS_ARCH_ARM,capstone.CS_MODE_ARM)
def asm(b,i):return '; '.join(m+' '+op for _,_,m,op in cs.disasm_lite(b[i:i+12],i+8192))
def lookup(i):
 for a,b,label in [(x,y,'exact'),(u,w,'branch-masked')]:
  for left,right in [(32,64),(0,64),(16,16),(0,32)]:
   start=i-left;key=a[start:i+right];j=b.find(key)
   if start>=0 and j>=0 and j%4==0 and a.count(key)==b.count(key)==1:return j+left,label+f' -{left}/+{right}'
 return None,'unresolved'
rows=list(csv.reader((repo/'地址参考/函数地址.csv').open(encoding='utf-8-sig')))[1:]
refs={0x262d4:'callsite',0x30561c:'orig',0x26c8c:'work_post',0xf06d0:'file_open',0x1ac74:'file_size',0x1acac:'file_read',0x1ac3c:'file_close',0x2c9c:'dcache_clean',0x2ce8:'dcache_drop',0x2d40:'icache_flush'}
counts=collections.Counter()
with (p/'map.csv').open('w',newline='',encoding='utf-8-sig') as f:
 c=csv.writer(f);c.writerow(['name','type','VA32','candidate31','method bytes','ARM32 preview','ARM31 preview'])
 for h,name,k,*_ in [(hex(h),n,'L1') for h,n in refs.items()]+rows:
  va=int(h,16);i=va-8192
  if not 0<=i<len(x)-64 or i%4:continue
  j,t=lookup(i)
  if va==0x30561c:
   def target(b,h):
    op=struct.unpack_from('<I',b,h-8192)[0];assert op>>24==0xeb
    return h+8+((op&0xffffff)<<2)
   assert target(x,0x262d4)==va and lookup(0x262d4-8192)[0]==0x26288-8192
   j=target(y,0x26288)-8192;assert x[i:i+12]==y[j:j+12];t='BL target + identical 12 bytes'
  elif j is None and va in (0x153dc,0x12200c,0x149050):
   j={0x153dc:0x153dc,0x12200c:0x121fe0,0x149050:0x149014}[va]-8192
   assert x[i:i+4]==y[j:j+4];t='manual candidate: '+{0x153dc:'28/32 masked words',0x12200c:'6 BL each',0x149050:'10 BL each; changed body'}[va]
  addr='' if j is None else f'{j+8192:08X}';counts[k,t.split()[0]]+=1
  line=[name,k,f'{va:08X}',addr,t,asm(x,i),'' if j is None else asm(y,j)];c.writerow(line)
  if k=='L1':print(*line)
print(counts)
for h in [0x91b860,0x834674,0xc14c21dc,0x15da000,0xc15da000]:
 for b in [x+r,y+s]:
  print(hex(h),[(d,b.count(struct.pack('<I',h+d))) for d in [0,4,-4]])
i=0x91b860-0x43f800;print('area',r[i:i+1024]==s[i+4:i+1028],s.count(r[i:i+1024]))
