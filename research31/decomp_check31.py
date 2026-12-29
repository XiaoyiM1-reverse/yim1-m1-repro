"""Bounded stock vs candidate decompiler comparison. Not all firmware functions."""
from pathlib import Path
import hashlib,re,json,difflib,sys
if not __debug__:raise RuntimeError('assertions required')
p=Path(__file__).resolve().parents[1]/'build/lab31'
retry='--retry-lab' in sys.argv
if retry:p=p/'retry-lab'
sha=lambda data:hashlib.sha256(data).hexdigest()
meta=json.loads((p/'mapped.json').read_text());assert meta['candidate']==sha((p/'31-l1.NOT-FOR-FLASH.img').read_bytes())
fn={};outputs={};warn={}
for v in ['stock','trial']:
 assert meta[v+'_mapped_sha256']==sha((p/(v+'.arm')).read_bytes())
 data=(p/(v+'.pseudo.c')).read_bytes();outputs[v]=sha(data)
 pieces=re.split(r'/\* ([a-f0-9]+:\w+) \*/',data.decode('utf8'))
 fn[v]={k:t.strip() for k,t in zip(pieces[1::2],pieces[2::2])}
 assert len(fn[v])==len(pieces)//2 and all(fn[v].values())
 warn[v]={k:[s.strip() for s in t.splitlines() if 'WARNING:' in s] for k,t in fn[v].items() if 'WARNING:' in t}
a,b=fn['stock'],fn['trial'];assert len(a)==16 and a.keys()<=b.keys()
expected={'91b864:loader_v','91b884:hook_tick'}|({'91b940:ready','91b98c:plus_load'} if retry else {'91b914:ready','91b960:plus_load'})
assert set(b)-set(a)==expected
if retry:
 prior=json.loads((p.parent/'decomp-check31.json').read_text())
 assert prior['pseudo']['stock']==outputs['stock'] and prior['original']==meta['base']
 assert prior['pseudo']['trial']==sha((p.parent/'trial.pseudo.c').read_bytes())
 parts=re.split(r'/\* ([a-f0-9]+:\w+) \*/',(p.parent/'trial.pseudo.c').read_bytes().decode('utf8'))
 previous={k:t.strip() for k,t in zip(parts[1::2],parts[2::2])}
 assert all(previous[k]==b[k] for k in a)
 assert previous['91b884:hook_tick']!=b['91b884:hook_tick'] and previous['91b960:plus_load']!=b['91b98c:plus_load']
changed=[k for k in a if a[k]!=b[k]];assert changed==['261d0:main_loop']
k=changed[0];before='orig_call(100,0xffffffff);';after='loader_v(100,0xffffffff);'
assert a[k].count(before)==b[k].count(after)==1 and a[k].replace(before,after)==b[k]
report=dict(firmware=meta['candidate'],original=meta['base'],pseudo=outputs,unchanged=sorted(set(a)-set(changed)),added=sorted(set(b)-set(a)),main_diff=list(difflib.unified_diff(a[k].splitlines(),b[k].splitlines(),n=1)),warnings=warn,scope='selected ARM functions, no runtime equivalence claim')
print('identical',len(report['unchanged']),'changed',changed,'added',len(report['added']),'functions with warnings',{v:len(w) for v,w in warn.items()});(p/'decomp-check31.json').write_text(json.dumps(report,indent=2))
