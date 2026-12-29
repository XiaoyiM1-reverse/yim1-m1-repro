"""Add reviewed callback pointer regions to an independent traversal, not every integer in data."""
import os,csv
os.environ['M1_TABLES31']='1';os.environ.pop('M1_CALLBACKS31',None)
import flow31 as f
if not __debug__:raise RuntimeError('checks required')
seen={}
for h in sorted(f.pool):
 a=f.word(h)
 if f.base+32<=a<0x160b6c4 and (a&~1) not in f.occupied and a%4!=2:seen.setdefault(a,(h,'literal'))
assert len(seen)==76
for lo,hi in [(0x160f0b0,0x160f0cc),(0x160f130,0x160f14c),(0x160f190,0x160f1a8),(0x160f1b8,0x160f1c4)]:
 for h in range(lo,hi,4):
  a=f.word(h)
  if a and f.base<=a<0x160b6c4:seen.setdefault(a,(h,'callback-array'))
for h in (0x160cb80,0x1610180,0x1610850,0x16105f0,0x160d518,0x160fffc):
 a=f.word(h);assert f.base<=a<0x160b6c4;seen.setdefault(a,(h,'record'))
with (f.d/'callback-seeds.csv').open('w',newline='') as fp:
 w=csv.writer(fp);w.writerow(['target','source','basis'])
 for a,(h,basis) in sorted(seen.items()):w.writerow([hex(a),hex(h),basis])
print('additional roots',len(seen))
