"""Static RAM checks for 3.1 vs. 3.2. No claims about computed pointers."""
from pathlib import Path
import json,numpy as np
if not __debug__:raise RuntimeError('checks required')
d=Path(__file__).resolve().parents[1]/'build/lab31'
report={}
for ver,delta in [('31',40),('32',0)]:
    hits=[]
    for k,start in [('data',0xc09b0000),('rodata',0x43f800),('text',0x2000)]:
        w=np.fromfile(d/(k+ver+'.raw'),'<u4'); addresses=w&0x3fffffff
        hits.extend((hex(start+4*int(i)),hex(int(w[i]))) for i in np.where((addresses>=0x14c21dc)&(addresses<0x14c21e4))[0])
    pool=0x433dec-delta
    assert hits==[(hex(pool),hex(0xc14c21dc))]
    idx=np.where((w&0x0f7f0000)==0x051f0000)[0];ops=w[idx]
    locations=idx*4+0x2008+np.where(ops&0x800000,1,-1)*(ops&4095)
    users=[int(i)*4+8192 for i in idx[locations==pool]]
    assert users==[0x433af4-delta,0x433b58-delta]
    report[ver]={'direct_words':hits,'arm_literal_users':list(map(hex,users))}
layout=[('main',0x15da000,0x58600),('extension',0x1632600,(d/'extension31.partial.raw').stat().st_size),('overlay',0x164ff00,0xcb8e4-0x75f00),('BSS',0x16a5900,0x1f00),('MTA',0x16a7800,0x8800),('upper copy',0x16b0000,0)]
report['gaps']={}
for (name,start,size),(_,end,_) in zip(layout,layout[1:]):
    assert start+size<=end
    report['gaps'][name]=end-start-size
report['scope']='Address literals and nominal partition intervals; not live hardware ownership.'
print(report);(d/'ram31.json').write_text(json.dumps(report,indent=2))
