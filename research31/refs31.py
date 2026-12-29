"""Classify possible author literal slots without changing the module."""
from pathlib import Path
import csv,struct,collections,hashlib
root=Path(__file__).resolve().parents[1];d=root/'build/lab31'
image=(root/'out/7_3.2+增强版/M1PLUS.BIN').read_bytes()
base=0x15da000
assert len(image)==833764 and image[:4]==b'M1PL' and sum(i for i, in struct.iter_unpack('<I',image))%2**32==0
m=image[:0x58600]; refs=collections.defaultdict(list)
for i in range(32,len(m)-3,2):
    op=struct.unpack_from('<I',m,i)[0]
    if i%4==0 and (op&0x0f7f0000)==0x051f0000 and op>>28!=15:
        at=i+8+((op&4095) if op&(1<<23) else -(op&4095))
        refs[at].append(('ARM',i,(op>>12)&15))
    if op&0xf800==0x4800:
        refs[((i+4)&~3)+4*(op&255)].append(('Thumb',i,(op>>8)&7))
known={}
for fname,ix in [('map.csv',(0,2,3)),('link31.csv',(0,1,2))]:
    with (d/fname).open(encoding='utf-8-sig') as f:
        for row in list(csv.reader(f))[1:]:
            name,src,dst=[row[k] for k in ix]
            if not dst:continue
            h=int(src,16);v=int(dst,16)
            if h in known:assert known[h][1]==v,(h,known[h],v)
            known[h]=name,v
stats=collections.Counter()
with (d/'author_literals.csv').open('w',encoding='utf-8-sig',newline='') as f:
    w=csv.writer(f);w.writerow(['slot','value','symbol','candidate','load candidates','call hints','review'])
    for i in range(32,len(m),4):
        val=struct.unpack_from('<I',m,i)[0]
        if val not in known:continue
        name,dst=known[val];loads=[];calls=[]
        for mode,j,reg in refs[i]:
            loads.append(f'{mode}:{base+j:08X}:r{reg}')
            step=4 if mode=='ARM' else 2
            for a in range(j+step,min(len(m)-step+1,i if i>j else len(m),j+step*9),step):
                instr=int.from_bytes(m[a:a+step],'little')
                if (step==4 and instr&0x0fffffff in (0x12fff30+reg,0x12fff10+reg)) or (step==2 and instr in (0x4780+reg*8,0x4700+reg*8)):
                    calls.append(f'{mode}:{base+a:08X}');break
        kind='nearby-BX/BLX' if calls else 'load-only' if loads else 'no-load'
        stats[kind,val!=dst]+=1
        w.writerow([hex(base+i),hex(val),name,hex(dst),' '.join(loads),' '.join(calls),kind])
print(hashlib.sha256(image).hexdigest(),stats)
