"""Run isolated fresh ARM machines against one immutable in-memory trial. No delivery."""
import sys,json,hashlib
from pathlib import Path
if not __debug__:raise RuntimeError('checks required')
from trial31 import trial,d,sha,manifest
from joint31 import test,image
from settings31 import settings
from playback31 import playback
from task31 import worker
from overlay_load31 import exercise
from extensionboot31 import check
from firstboot31 import run
from audit31 import audit
assert audit(image)['candidate']==sha(image)
assert sha(trial)==manifest['sha256']
results={}
for name,fn in [('bad-initializer',lambda u,e:run(u,e,True)),('timeout',lambda u,e:check(u,e,True)),('settings',settings),('playback',playback),('worker',worker)]:
 results[name]=test('valid',fn);assert sha(trial)==manifest['sha256']
for name in ['old','tail-corrupt']:results[name]=test(name)
loading={}
for case in ('not-ready','missing','truncated','header','short','tail','magic','size','valid'):
 one=exercise(case);two=exercise(case,True)
 assert all(one[k]==two[k] for k in ('calls','reads','status'))
 loading[case]=two
files=['settings31.json','playback31.json','task31.json','extensionboot31.json','extension-timeout31.json','jobs31.json','tick31.json','group-check31.json']
report=dict(firmware=sha(image),module=sha(trial),overlay=sha(trial[0x75f00:]),events=results,loading=loading,outputs={f:sha((d/f).read_bytes()) for f in files},scope='Mocked OS and hardware; no overlay execution; HOLD')
(d/'suite31.json').write_text(json.dumps(report,sort_keys=True,indent=2));print('suite',len(results),len(loading)*2,report['module'])
