"""Cross-check inferred module fields against independent reports after a trial build."""
import json,hashlib
from rammap31 import p,fields,evidence,resolve
if not __debug__:raise RuntimeError('checks required')
def load(name):return json.loads((p/(name+'.json')).read_text())
proof={}
def record(a,b,basis):
 a,b=int(a,16),int(b,16);assert a in fields and resolve(a)==b and b==a-12
 assert proof.setdefault(a,basis)==basis
last=load('remaining-fields31')
for v in ['32','31']:assert last[v]['text']==hashlib.sha256((p/('text'+v+'.raw')).read_bytes()).hexdigest()
for k,j in [('palette',1),('object_init',0)]:record(last['32'][k][j],last['31'][k][j],k)
touch=load('touchfields31')
for a,b in zip(touch['32'],touch['31']):record(a[1],b[1],'touch-microtest')
array=load('array31')
for a,b in zip(array['32'],array['31']):record(a,b,'timer-microtest')
report=load('field31');assert not report['conflicts']
for group in report['matches'].values():
 for rec in group:record(*rec[-2:],'static-address')
assert proof.keys()==fields.keys()
main=load('ram-main31');source=load('ram-source31');assert len(main)==121 and len(source)==15
for a,b in [(s,t) for _,s,t,_ in main]+list(source.items()):
 assert resolve(int(a,16))==int(b,16) and (int(a,16) in proof or evidence[int(a,16)]=={-12})
print('checked',len(main),'main slots,',len(source),'source values,',len(proof),'nonliteral fields')
(p/'fields-verified31.json').write_text(json.dumps({hex(h):why for h,why in sorted(proof.items())},indent=2))
