"""Re-read clean snapshots and distinguish RAM model evidence from baseline release status."""
import json,hashlib,re
from pathlib import Path
from release_gate31 import read,p,evidence_errors
if not __debug__:raise RuntimeError('assertions required')
core=set('suite31.json 31-l1.NOT-FOR-FLASH.img loader.raw extension31.partial.raw ram-trial.json readback31.json trial.arm stock.arm map.csv ram-deltas31.csv tables31.csv callback-edgecheck31.csv relocation-plan.csv'.split())
extra=set('usb-sequence31.json cpu2-runtime31.json cpu2-order31.json status-trace31.json model-suite31.json overlay-cache31.json guard-test31.json overlay-readers31.json overlay-recheck31.json overlay-model31.json'.split())
extra.update('usb-queue31.json usb-retry31.json usb-matrix31.json usb-transient-model.json usb-transient-baseline.json stop-result31.json'.split())
def verify_usb(model):
 queue=read('usb-queue31.json');stop=read('stop-result31.json');retry=read('usb-retry31.json');matrix=read('usb-matrix31.json')
 assert queue['input']==stop['input']==hashlib.sha256((p/'trial.arm').read_bytes()).hexdigest()
 ext=(p/'extension31.partial.raw').read_bytes();adapter=ext[0x164e400-0x1632600:]
 assert len(adapter)==204 and hashlib.sha256(adapter).hexdigest()==queue['adapter']==stop['code']
 assert len(queue['cases'])==32 and queue['cases'][:16]==queue['cases'][16:]
 assert len(stop['tests'])==15 and all(t['inner']==(0 if t['scenario']=='normal' else 0xffffffff) for t in stop['tests'])
 assert retry['module']==matrix['model']==model
 for report,key,count in [(retry,'results',25),(matrix,'transitions',16)]:
  assert report[key]['baseline']==report[key]['model'] and len(report[key]['model'])==count
 transient=read('usb-transient-model.json');assert transient==read('usb-transient-baseline.json')
 assert len(transient)==12 and {(r['mode'],r['initial']) for r in transient}=={(m,s) for m in (4,5,8,13) for s in (0,256,512)}
 assert all(r['pending']==2 and r['dispatch_rc']==0xffffffff and 'setup' not in r['trace'] for r in transient)
def verify(r):
 runs=r['runs'];assert not r['diff_vs_lab'] and len(runs)==2 and {t['seed'] for t in runs}=={17,39}
 assert len({t['dir'].casefold() for t in runs})==2
 m=read('model-suite31.json');base=read('ram-trial.json');suite=read('suite31.json');model=m['model']
 assert model==r['model'] and model!=base['sha256']==m['baseline'] and m['firmware']==suite['firmware']
 assert m['overlay']!=base['overlay_hash']
 for t in runs:
  assert re.fullmatch('clean31-[a-z0-9_-]+',t['dir']) and set(t['hashes'])==core|extra
  folder=p.parent/t['dir']/'build/lab31';assert folder.resolve().is_relative_to(p.parent.resolve())
  for k,v in t['hashes'].items():
   for path in (p/k,folder/k):assert hashlib.sha256(path.read_bytes()).hexdigest()==v,(k,path)
 projected=dict(r,runs=[dict(t,hashes={k:t['hashes'][k] for k in core}) for t in runs])
 assert not evidence_errors(base,suite,projected)
 for name,key in [('cpu2-runtime31','model'),('cpu2-order31','module'),('status-trace31','module'),('usb-sequence31','model'),('guard-test31','simulated'),('overlay-cache31','module')]:assert read(name+'.json')[key]==model,name
 verify_usb(model)
 assert read('usb-sequence31.json')['steps']['model'][-1][-1]==0
 assert not any(c['premature'] for c in read('status-trace31.json')['cases'].values())
 assert len(read('guard-test31.json')['results'])==13
 for name,h in m['reports'].items():assert name in extra|core and runs[0]['hashes'][name]==h
 return dict(status='HOLD',model=model,firmware=m['firmware'],reference=base['sha256'],verified=len(core|extra),scope='reproducibility only; RAM model is not the baseline or an installable product')
if __name__=='__main__':
 r=read('model-rebuild31.json');report=verify(r)
 for bad in [dict(r,model='invalid'),dict(r,runs=r['runs'][:1]*2),dict(r,diff_vs_lab=['suite31.json']),dict(r,runs=[dict(r['runs'][0],hashes={}),r['runs'][1]])]:
  try:verify(bad)
  except AssertionError:continue
  raise AssertionError('invalid report accepted')
 print(report);(p/'model-evidence31.json').write_text(json.dumps(report,indent=2))
