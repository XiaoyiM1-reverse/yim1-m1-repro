"""Identify historical records independently of their runtime use."""
from refs31 import m,d,root,base
import csv,sys,struct,hashlib
sys.path.insert(0,str(root/'tools'))
import m1codec as mc
if not __debug__:raise RuntimeError('assertions required')
f=mc.Firmware((root/'out/4_Live图版/firmware.bin').read_bytes()); assert all(a==b for _,a,b in f.check())
a=(d/'text32.raw').read_bytes();b=mc.decode(mc.parse(f.stream('text'))[0]);assert len(a)==len(b)
rows=[]
for i in range(32,len(m)-15,4):
 h,n,old,new=struct.unpack_from('<4I',m,i);j=(h&~1)-8192
 if not (0<=j<=len(a)-4 and j%4==0 and n==1 and old!=new):continue
 if m[i+8:i+12]==a[j:j+4] and m[i+12:i+16]==b[j:j+4]:rows.append([hex(base+i),hex(h),hex(old),hex(new)])
with (d/'tables31.csv').open(encoding='utf-8-sig') as fp:encoded={t['record'] for t in csv.DictReader(fp) if t['type']=='encoded'}
assert len(encoded)==8 and encoded<={r[0] for r in rows}
with (d/'historical32.csv').open('w',encoding='utf-8-sig',newline='') as fp:
 w=csv.writer(fp);w.writerow(['record','encoded_address','stock32','f2']);w.writerows(rows)
print('matched one-word records:',len(rows),'encoded subset:',len(encoded),'F2:',mc.sha256(f.build()))
