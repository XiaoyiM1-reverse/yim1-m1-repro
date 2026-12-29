"""Pair-specific review only. Do not transfer simulated-model evidence to the baseline."""
from retry_evidence31 import validate,read,p,json,digest
from release_gate31 import evaluate
if not __debug__:raise RuntimeError('checks required')
base=validate(read('retry-rebuild31.json'))
args=[read(name+'.json') for name in ['ram-trial','overlay-load31','overlay-audit31','overlay-dispatch31','overlay-constraints31','overlay-dependencies31','readback31']]
assert base['baseline']==args[0]['sha256']
def review(identity):
 assert identity['firmware']==base['candidate']
 rows=identity['cases'];assert len(rows)==6
 reasons=evaluate(*args)
 for label in ['baseline','model']:
  for case in ['matching','different-header','same-header-mixed']:
   r=rows[label+':'+case];assert r['module']==base[label]
   assert (r['source']==r['module'])==(case=='matching')
   assert (r['sd_overlay']==r['resident_overlay'])==(case=='matching')
   status=r['status'][-1];assert (status==0)==('0x15f783e' in r['boundaries'])
   if case=='matching':assert status==0
   elif case=='different-header':assert status==3
   elif status==0:reasons.append(label+': mixed overlay accepted')
   else:assert status==5
 return dict(firmware=identity['firmware'],module=base['baseline'],status='HOLD',reasons=reasons,simulation_only=base['model'],identity_report=digest(p/'retry-lab/identity31.json'))
evidence=read('retry-lab/identity31.json');report=review(evidence)
assert 'baseline: mixed overlay accepted' in report['reasons'] and 'model: mixed overlay accepted' not in report['reasons']
for case in ('stale','swapped','missing'):
 bad=json.loads(json.dumps(evidence))
 if case=='stale':bad['firmware']='old'
 elif case=='swapped':bad['cases']['baseline:matching']['module']=base['model']
 else:del bad['cases']['model:matching']
 try:review(bad)
 except AssertionError:continue
 raise AssertionError(case)
print(report['status'],report['reasons']);(p/'retry-lab/gate31.json').write_text(json.dumps(report,indent=2))
