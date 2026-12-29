"""Data reference inventory for independent trial build. Never touch decoded instructions."""
import csv,struct

def collect(r):
 f=r.ind.f;word=f.word
 slots={}
 def add(h,reason):
  assert h not in f.occupied and h+2 not in f.occupied
  slots[h]=reason
 with (r.d/'author_literals.csv').open(encoding='utf-8-sig') as file:
  for row in csv.DictReader(file):
   h=int(row['slot'],16)
   if h in f.pool and h not in r.writes and int(row['value'],16)!=int(row['candidate'],16):add(h,'decoded pool reference')
 for slot,pc in [(0x15ec134,0x15ec110),(0x15ec8c0,0x15ec89c),(0x160043c,0x1600110),(0x1600680,0x160060a)]:
  op=word(pc)&65535
  assert op&0xf800==0x4800 and ((pc+4)&~3)+4*(op&255)==slot
  add(slot,'thumb literal candidate')
 assert word(0x1608384)==0xe59f3038
 add(0x16083c4,'ARM literal candidate')
 assert word(0x15f9418)==0x160f918 and word(0x15e26e8)==0x160d2ac and word(0x16096fc)==word(0x1609f64)==0x1610900
 for start,count,step in [(0x160f918,12,4),(0x160f8d4,3,8),(0x160fa74,2,4),(0x160d2ac,5,4),(0x1610900,5,12),(0x1610908,5,12)]:
  for i in range(count):add(start+step*i,'table:'+hex(start))
 assert 0x15ea790 in f.occupied and 0x15ea790 not in slots
 assert word(0x15f54f0)==0x160ed38
 for slot in (0x160ed3c,0x160ed48):add(slot,'settings dispatch pair')
 for slot in (0x15e93bc,0x15e9e48,0x15f3d68):
  assert slot in f.pool and word(slot) in (0x185bc0,0x12d9bc)
  add(slot,'forwarded callback')
 return slots

def resolve(r):
 slots=collect(r);records=[]
 for slot,reason in sorted(slots.items()):
  old=r.ind.f.word(slot);dst=r.mapped(old)
  if old in (0x139948,0x168d3c):
   page,idx={0x139948:(0xc09b89b4,0x8dc8),0x168d3c:(0xc09c5160,0x15574)}[old]
   for version,buf in [('32',r.mapper.x),('31',r.mapper.y)]:
    data=(r.d/('data'+version+'.raw')).read_bytes()
    a=struct.unpack_from('<I',data,idx)[0]
    assert a==(old if version=='32' else {0x139948:0x139924,0x168d3c:0x168d00}[old])
    ins=struct.unpack_from('<I',buf,a-8192+8)[0];assert ins>>12==0xe59f4
    assert struct.unpack_from('<I',buf,a-8192+16+(ins&4095))[0]==page
   dst=a
  if old==0x9f3ac:
   dst=0x9f358
   for data,a in [(r.mapper.x,old),(r.mapper.y,dst)]:
    assert struct.unpack_from('<5I',data,a-8200)==(0x11940,0xbb80,0x7553900,a-0x314,0xf62800)
  records.append([hex(slot),hex(old),hex(dst) if dst else '',reason])
 with (r.d/'data-slots31.csv').open('w',newline='') as fp:
  w=csv.writer(fp);w.writerow(['slot','before','candidate','evidence']);w.writerows(records)
 print('slots',len(records),'unresolved',[t for t in records if not t[2]])
 return records
if __name__=='__main__':
 import reloc31 as r
 resolve(r)
