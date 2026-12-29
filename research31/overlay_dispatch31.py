"""Isolated dispatch-only check. Stop before any stock routine is executed."""
import sys,struct,hashlib,json,csv
from pathlib import Path
p=Path(__file__).resolve().parents[1]/'build/lab31';sys.path.insert(0,str(p.parent/'py31'))
import unicorn as uc
from unicorn.arm_const import *
if not __debug__:raise RuntimeError('checks required')
base=0x55f0000
b=(p.parents[1]/'out/7_3.2+增强版/M1PLUS.BIN').read_bytes()[0x75f00:]
report=json.loads((p/'overlay-audit31.json').read_text());assert hashlib.sha256(b).hexdigest()==report['sha256']
assert not report['decode_conflicts'] and not report['pool_overlap']
lookup={}
for file,i,j in [('link31.csv',1,2),('callback-edgecheck31.csv',0,1),('map.csv',2,3),('source31.csv',0,1)]:
 with (p/file).open(encoding='utf-8-sig') as f:
  for row in list(csv.reader(f))[1:]:
   if row[j]:
    h,t=int(row[i],16),int(row[j],16);assert lookup.setdefault(h,t)==t
u=uc.Uc(uc.UC_ARCH_ARM,uc.UC_MODE_ARM);u.ctl_set_cpu_model(UC_CPU_ARM_946);u.mem_map(base,0x56000);u.mem_write(base,b);u.mem_map(0,0x440000,uc.UC_PROT_READ|uc.UC_PROT_EXEC)
import numpy as np
extra={0x191c10:(0x191bd4,17,16,16),0x251e8:(0x2519c,2,32,64),0x3350:(0x3350,4,32,64)}
windows={}
for v in ('32','31'):
 words=np.fromfile(p/f'text{v}.raw','<u4');positions=np.flatnonzero(words>>24==0xeb)
 targets=positions*4+8200+((words[positions]<<8).view('<i4')>>6)
 for old,(new,count,left,right) in extra.items():
  h=old if v=='32' else new
  assert np.count_nonzero(targets==h)==count
  buf=words.copy()
  if old==0x251e8:buf[(buf&0xe000000)==0xa000000]&=0xff000000
  buf=buf.tobytes();index=h-8192;window=buf[index-left:index+right];assert buf.count(window)==1
  if v=='32':windows[old]=window
  else:assert windows[old]==window and lookup.setdefault(old,new)==new
rows=[]
for i in range(0,len(b)-7,4):
 op,h=struct.unpack_from('<II',b,i)
 if op!=0xe51ff004 or not 8192<=h<0x43f438:continue
 u.emu_start(base+i,h,count=1);assert u.reg_read(UC_ARM_REG_PC)==h
 t=lookup.get(h);rows.append(dict(pc=hex(base+i),old=hex(h),candidate=hex(t) if t else None,result='unknown' if t is None else ('unchanged' if h==t else 'stale')))
assert len(rows)==28
from collections import Counter
stats=Counter(row['result'] for row in rows);print(stats);assert stats['stale']>=8
(p/'overlay-dispatch31.json').write_text(json.dumps(dict(scope='unmodified overlay only; transfer instruction, not target function',counts=stats,rows=rows),indent=2))
