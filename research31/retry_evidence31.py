"""Verify the clean retry rebuild and its nested runtime reports against current bytes."""
from model_evidence31 import p,read,core,extra,verify,hashlib,json
if not __debug__:raise RuntimeError('checks required')
retry={'sections31.json','retry-test31.json','loader-retry31.json'}|{'retry-lab/'+k for k in ['31-l1.NOT-FOR-FLASH.img','loader.raw','symbols.json','mapped.json','stock.arm','trial.arm','sealed-check31.json','retry-joint31.json','interleave31.json']}
def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def validate(r):
 runs=r['runs'];assert all(set(t['hashes'])==core|extra|retry for t in runs)
 base=verify(dict(r,runs=[dict(t,hashes={k:t['hashes'][k] for k in core|extra}) for t in runs]))
 folders=[p]+[p.parent/t['dir']/'build/lab31' for t in runs]
 assert len({f.resolve() for f in folders})==3
 for k in retry:assert all(digest(f/k)==runs[0]['hashes'][k]==runs[1]['hashes'][k] for f in folders),k
 retry_dir=p/'retry-lab';meta=read('retry-lab/mapped.json');joint=read('retry-lab/retry-joint31.json');sealed=read('retry-lab/sealed-check31.json');decomp=read('retry-lab/decomp-check31.json')
 img=digest(retry_dir/'31-l1.NOT-FOR-FLASH.img');assert img==joint['candidate']==sealed['candidate']==meta['candidate']==decomp['firmware']!=base['firmware']
 assert joint['reference']==base['firmware'] and sealed['cases']==34 and sealed['loader']==digest(retry_dir/'loader.raw')
 trace=read('retry-lab/interleave31.json');assert trace['candidate']==img and len(trace['rows'])==20
 cuts={0x91ba40,0x91ba90,0x91baa0,0x91bb24,0x91bb28,0x91bb34,0x91bb44,0x91bb48,0x91bb4c,0x91bb50}
 assert {(int(t['cut'],16),t['cycle']) for t in trace['rows']}=={(pc,flag) for pc in cuts for flag in (True,False)}
 for t in trace['rows']:
  pc=int(t['cut'],16);assert t['duplicate_posts']==0
  assert t['before']==('01000080' if pc<=0x91bb4c else '04000000')+('00000000' if pc<=0x91bb44 else '01000000'),t
 assert len(decomp['unchanged'])==15 and len(decomp['added'])==4
 for k in ('stock','trial'):
  assert digest(retry_dir/(k+'.arm'))==meta[k+'_mapped_sha256'] and digest(retry_dir/(k+'.pseudo.c'))==decomp['pseudo'][k]
 suite=read('suite31.json');expected={k:len(v) for k,v in suite['events'].items()}
 for tag,key in [('baseline','reference'),('model','model')]:
  report=joint['outputs'][tag];assert report['module']==sealed[tag]==base[key] and report['events']==expected
  assert set(report['checks'])==set(suite['outputs']) and len(report['checks'])==8
  for k,v in report['checks'].items():
   assert all(digest(f/'retry-lab'/tag/k)==v for f in folders),k
 return dict(status='HOLD',candidate=img,baseline=base['reference'],model=base['model'],compared=len(core|extra|retry),nested_per_directory=16,scope='reproducibility with mocked runtime; no release')
if __name__=='__main__':
 r=read('retry-rebuild31.json');report=validate(r)
 for k in ('retry-lab/loader.raw','retry-lab/31-l1.NOT-FOR-FLASH.img','retry-lab/retry-joint31.json','retry-lab/interleave31.json'):
  bad=json.loads(json.dumps(r));bad['runs'][1]['hashes'][k]='0'*64
  try:validate(bad)
  except AssertionError:continue
  raise AssertionError('stale report not detected')
 print(report);(p/'retry-evidence31.json').write_text(json.dumps(report,indent=2))
