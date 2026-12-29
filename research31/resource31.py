"""Check version-specific assumptions of notes/net_space.md. Not a reachability proof."""
import numpy as np,hashlib,json
from pathlib import Path
if not __debug__:raise RuntimeError('assertions required')
d=Path(__file__).resolve().parents[1]/'build/lab31'
report={}
for v,delta in [('31',40),('32',0)]:
 sections=[(base,np.fromfile(d/(k+v+'.raw'),'<u4')) for k,base in [('text',8192),('rodata',0x43f800),('data',0xc09b0000)]]
 x=sections[0][1];r=sections[1][1].tobytes()
 def refs(h):return [int(start+i*4) for start,b in sections for i in np.where(b==h)[0]]
 i=np.where(((x&0xf000000)==0xb000000)&((x>>28)!=15))[0];dst=i*4+8200+((x[i]<<8).view('<i4')>>6)
 def callers(h):return [int(j) for j in i[dst==h]*4+8192]
 setter=callers(0x42ec40-delta);assert len(setter)==1 and x[(setter[0]-8192-4)//4]==0xe3a00001
 assert callers(0x43f34c-delta)==[0x438d2c-delta]
 assert refs(0x4319bc-delta)==[0xc0a02dbc] and not refs(0xc0a02db4)
 assert [j for j in callers(0x2eac) if j>=0x427000]==[h-delta for h in [0x4274a4,0x427db4,0x42fbc0,0x42fcb8]]
 local=0x91b858+delta//10
 assert refs(local)==[0x43f3f4-delta,0xc0a02e40]
 assert refs(0xdfcdf794)==[0x48f3c4,0x527a8c]
 source=0x440e00+0xdfcdf794-0xdfc90000
 def part(h,n):return r[h-0x43f800:h-0x43f800+n]
 assert part(source,0x4b275)==part(local,0x4b275)
 payload=part(0x440e00,0xe6e00)
 report[v]=dict(setter_caller=hex(setter[0]),local=hex(local),remote=hex(source),cpu2=hashlib.sha256(payload).hexdigest())
 if v=='31':
  for name in ['stock','trial']:
   buf=(d/(name+'.arm')).read_bytes();assert buf[0x440e00-8192:0x440e00-8192+len(payload)]==payload
  assert buf[local+8-8192:local+8-8192+748]==(d/'loader.raw').read_bytes()
report['scope']='static direct references only; not indirect or hardware execution'
print(report);(d/'resource31.json').write_text(json.dumps(report,indent=2))
