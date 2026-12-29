"""Fail closed on incompatible overlay or stale review evidence. Not a release authorizer."""
from pathlib import Path
import hashlib,json,sys
p=Path(__file__).resolve().parents[1]/'build/lab31'
def read(name):return json.loads((p/name).read_text(encoding='utf8'))
def evaluate(module,load,review,dispatch,paths,dependencies,readback):
 reasons=[]
 if module['sha256']!=load['module'] or module['sha256']!=readback['module']:reasons.append('module report mismatch')
 if module['overlay_hash']!=review['sha256'] or module['overlay_hash']!=dependencies['overlay']:reasons.append('overlay report mismatch')
 if load['page']['valid']['status']==0 and '0x15f783e' in load['page']['valid']['page_trace']:
  if any(r['result']!='unchanged' for r in dispatch['rows']):reasons.append('reachable overlay: external dispatch mismatch')
  if any(r[2]!=r[3] for r in dependencies['literals']):reasons.append('reachable overlay: literal dependencies differ')
 else:reasons.append('page path requires review')
 if paths['stale_original_bases']:reasons.append('derived calls use old bases')
 if paths['overlay']!=module['overlay_hash']:reasons.append('derived call evidence mismatch')
 if readback['uncertain']:reasons.append('main indirect calls require review')
 return reasons
def evidence_errors(module,suite,rebuild):
 errors=[]
 digest=lambda f:hashlib.sha256((p/f).read_bytes()).hexdigest()
 if suite['firmware']!=digest('31-l1.NOT-FOR-FLASH.img') or suite['module']!=module['sha256'] or suite['overlay']!=module['overlay_hash']:errors.append('suite identity mismatch')
 expected={'settings31.json','playback31.json','task31.json','extensionboot31.json','extension-timeout31.json','jobs31.json','tick31.json','group-check31.json'}
 if set(suite['outputs'])!=expected or any(digest(k)!=suite['outputs'][k] for k in expected):errors.append('test outputs missing or stale')
 if set(suite['events'])!={'settings','playback','worker','timeout','bad-initializer','old','tail-corrupt'} or len(suite['loading'])!=9:errors.append('incomplete regression')
 runs=rebuild['runs']
 if len(runs)!=2 or len({r['dir'] for r in runs})!=2 or len({r['seed'] for r in runs})!=2 or rebuild['diff_vs_lab']:errors.append('clean rebuild mismatch')
 for r in runs:
  if r['trial']!=module['sha256'] or r['hashes'].get('suite31.json')!=digest('suite31.json') or len(r['hashes'])!=13 or any(Path(k).name!=k or digest(k)!=v for k,v in r['hashes'].items()):errors.append('clean build evidence stale');break
 return errors
if __name__=='__main__':
 args=[read(name+'.json') for name in ['ram-trial','overlay-load31','overlay-audit31','overlay-dispatch31','overlay-constraints31','overlay-dependencies31','readback31']]
 suite=read('suite31.json')
 if '--joint-build' in sys.argv:
  from model_evidence31 import verify,core
  complete=read('model-rebuild31.json');verify(complete)
  rebuild=dict(complete,runs=[dict(t,hashes={k:t['hashes'][k] for k in core}) for t in complete['runs']])
 else:rebuild=read('rebuild31.json')
 reasons=evaluate(*args)+evidence_errors(args[0],suite,rebuild)
 if '--test' in sys.argv:
  if not __debug__:raise RuntimeError('assertions required')
  assert len(reasons)==4 and all('report mismatch' not in r for r in reasons),reasons
  assert 'module report mismatch' in evaluate(dict(args[0],sha256='bad'),*args[1:])
  assert 'overlay report mismatch' in evaluate(dict(args[0],overlay_hash='bad'),*args[1:])
  for bad in [dict(suite,outputs={}),dict(suite,events={}),dict(suite,firmware='bad'),dict(suite,module='bad')]:assert evidence_errors(args[0],bad,rebuild)
  assert evidence_errors(args[0],suite,dict(rebuild,runs=rebuild['runs'][:1]*2))
  print('HOLD regression passed',reasons)
 else:
  report=dict(status='HOLD' if reasons else 'REVIEW',reasons=reasons,module=args[0]['sha256'],firmware=hashlib.sha256((p/'31-l1.NOT-FOR-FLASH.img').read_bytes()).hexdigest())
  (p/'release-gate31.json').write_text(json.dumps(report,indent=2));print(report);sys.exit(2 if reasons else 0)
