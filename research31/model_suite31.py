"""Differential test the guarded RAM fixture against baseline without exporting either."""
from guard_test31 import ram,worker as guarded_entry,results as guard_cases
from joint31 import test,image,trial,d,sha,json
from settings31 import settings
from playback31 import playback
from task31 import worker
from extensionboot31 import check
from firstboot31 import run
from overlay_cache31 import run as cache_path
from overlay_load31 import exercise
from overlay_recheck31 import checked,other
if not __debug__:raise RuntimeError('checks required')
ref=json.loads((d/'suite31.json').read_text());assert ref['firmware']==sha(image) and ref['module']==sha(trial)
identity=sha(ram);assert identity!=sha(trial)
results={}
for name,fn in [('bad-initializer',lambda u,e:run(u,e,True)),('timeout',lambda u,e:check(u,e,True)),('settings',settings),('playback',playback),('worker',worker)]:
 results[name]=test('valid',fn,module=ram);assert sha(ram)==identity
for name in ['old','tail-corrupt']:results[name]=test(name,module=ram)
assert results==ref['events']
for f,h in ref['outputs'].items():assert sha((d/f).read_bytes())==h,f
for case in ref['loading']:
 assert ref['loading'][case]==json.loads(json.dumps(guard_cases[case])),case
assert len(guard_cases)==13 and len(checked)==47 and len(other)==15
test('valid',cache_path,module=ram)
cache=json.loads((d/'overlay-cache31.json').read_text());assert cache['module']==identity and cache['firmware']==sha(image)
assert sha(ram)==identity
files=['overlay-cache31.json','guard-test31.json','overlay-readers31.json','overlay-recheck31.json','overlay-model31.json','suite31.json']
report=dict(firmware=sha(image),baseline=sha(trial),model=identity,overlay=sha(ram[0x75f00:]),worker=hex(guarded_entry),equivalent_events=sorted(results),worker_cases=sorted(guard_cases),reports={f:sha((d/f).read_bytes()) for f in files},scope='paired mock regression only; incomplete hardware and overlay execution; HOLD')
(d/'model-suite31.json').write_text(json.dumps(report,sort_keys=True,indent=2));print('guarded model',identity,'paired paths',len(results),'worker cases',len(guard_cases))
