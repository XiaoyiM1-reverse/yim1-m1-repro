"""Compare startup from two sealed images; isolate all continuation reports."""
import sys
from retry_sealed31 import p,segments,trial,ram,d,sha,image,json,obj
import joint31 as joint
from settings31 import settings
from playback31 import playback
from task31 import worker
from extensionboot31 import check
from firstboot31 import run
if not __debug__:raise RuntimeError('checks required')
syms=json.loads((p/'symbols.json').read_text());assert syms['plus_load']==obj.sym['plus_load']!=joint.symbols['plus_load']
ref=json.loads((d/'suite31.json').read_text());assert sha(joint.image)==ref['firmware'] and sha(trial)==ref['module']
outputs={}
for name,mod in [('baseline',trial),('model',ram)]:
 folder=p/name;folder.mkdir(exist_ok=True)
 for key in ['init31.json','extension31.symbols.json']:(folder/key).write_bytes((d/key).read_bytes())
 for unit in ['firstboot31','resume31','extensionboot31','tick31','jobs31','settings31','playback31','task31']:sys.modules[unit].d=folder
 cases={}
 for case,fn in [('valid',settings),('valid',playback),('valid',worker),('valid',lambda u,e:check(u,e,True)),('valid',lambda u,e:run(u,e,True)),('old',None),('tail-corrupt',None)]:
  k=['settings','playback','worker','timeout','bad-initializer','old','tail-corrupt'][len(cases)]
  events=joint.test(case,fn,module=mod,decoded=segments,loader_symbols=syms)
  assert events==ref['events'][k],k;cases[k]=len(events)
 for f,h in ref['outputs'].items():
  data=(folder/f).read_bytes()
  if f in ('extensionboot31.json','tick31.json'):
   r=json.loads(data);assert r['queue'][0]==syms['plus_load'];r['queue'][0]=joint.symbols['plus_load']
   assert sha((d/f).read_bytes())==h and r==json.loads((d/f).read_bytes()),f
  else:assert sha(data)==h,f
 outputs[name]=dict(module=sha(mod),events=cases,checks={f:sha((folder/f).read_bytes()) for f in ref['outputs']})
assert outputs['model']['checks']==outputs['baseline']['checks']
print('matched 14 paths, 8 paired reports, new worker',hex(syms['plus_load']))
(p/'retry-joint31.json').write_text(json.dumps(dict(candidate=sha(image),reference=sha(joint.image),outputs=outputs,scope='decoded ARM with OS/file/UI mocks; only first queue pointer normalized for comparison'),indent=2))
