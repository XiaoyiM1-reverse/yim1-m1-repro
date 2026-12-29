"""Stage source-only snapshots; independently build firmware and RAM trial, never publish."""
from pathlib import Path
import sys,os,hashlib,shutil,tempfile,subprocess,json
if not __debug__:raise RuntimeError('assertions required')
root=Path(__file__).resolve().parents[1];lab=root/'build/lab31'
stock=Path(sys.argv[1]).resolve(strict=True)
def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def build(seed):
 snapshot=Path(tempfile.mkdtemp(prefix='clean31-',dir=root/'build'));print('snapshot',snapshot,flush=True)
 for folder in ['src','tools','地址参考','research31']:
  shutil.copytree(root/folder,snapshot/folder,ignore=shutil.ignore_patterns('__pycache__','*.pyc','.git'))
 for filename in ['official/3.2-cn.zip','out/4_Live图版/firmware.bin','out/7_3.2+增强版/M1PLUS.BIN']:
  dest=snapshot/filename;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(root/filename,dest)
 env=dict(os.environ,PYTHONHASHSEED=str(seed),PYTHONPATH=str(root/'build/py31'),M1_TABLES31='1',M1_CALLBACKS31='1',M1_DEEP31='1')
 modules=['compare','build31','export31','map31','drift31','link31','tables31','seeds31','edgecheck31','readback31','suite31']
 if '--model' in sys.argv:modules+=['overlay_deps31','model_suite31','usb_sequence31','cpu2_runtime31','cpu2_order31','status_trace31','usb_queue31','usb_retry31','usb_matrix31']
 if '--retry-lab' in sys.argv:
  assert '--model' in sys.argv
  modules+=['sections31','retry_test31','retry-image','retry_export31','retry_joint31','retry_interleave31']
 for mod in modules:
  args=[sys.executable,'-B','-X','utf8','research31/'+mod+'.py']
  if mod in ('compare','build31','export31','readback31','suite31','model_suite31','usb_sequence31','cpu2_runtime31','cpu2_order31','status_trace31','usb_retry31','usb_matrix31'):args.append(str(stock))
  if mod=='retry-image':args=[sys.executable,'-B','-X','utf8','research31/build31.py',str(stock),'--retry-lab']
  if mod in ('sections31','retry_test31','retry_export31','retry_joint31','retry_interleave31'):args.append(str(stock))
  print(seed,mod,flush=True)
  if mod=='edgecheck31':
   with (snapshot/'edges-base.log').open('wb') as log:
    subprocess.run(args,cwd=snapshot,env=dict(env,M1_CALLBACKS31='0'),stdout=log,stderr=subprocess.STDOUT,check=True)
  with (snapshot/(mod+'.log')).open('wb') as log:
   subprocess.run(args,cwd=snapshot,env=env,stdout=log,stderr=subprocess.STDOUT,check=True)
  # Reports are consumed only after all steps succeed.
 out=snapshot/'build/lab31';files=['suite31.json','31-l1.NOT-FOR-FLASH.img','loader.raw','extension31.partial.raw','ram-trial.json','readback31.json','trial.arm','stock.arm','map.csv','ram-deltas31.csv','tables31.csv','callback-edgecheck31.csv','relocation-plan.csv']
 if '--model' in sys.argv:files+=['usb-queue31.json','usb-retry31.json','usb-matrix31.json','usb-transient-model.json','usb-transient-baseline.json','stop-result31.json','usb-sequence31.json','cpu2-runtime31.json','cpu2-order31.json','status-trace31.json','model-suite31.json','overlay-cache31.json','guard-test31.json','overlay-readers31.json','overlay-recheck31.json','overlay-model31.json']
 if '--retry-lab' in sys.argv:
  files+=['sections31.json','retry-test31.json','loader-retry31.json']
  files+=['retry-lab/'+k for k in ['31-l1.NOT-FOR-FLASH.img','loader.raw','symbols.json','mapped.json','stock.arm','trial.arm','sealed-check31.json','retry-joint31.json','interleave31.json']]
 hashes={f:digest(out/f) for f in files};manifest=json.loads((out/'ram-trial.json').read_text());assert manifest['sha256']==json.loads((out/'readback31.json').read_text())['module']
 return dict(seed=seed,dir=snapshot.name,hashes=hashes,trial=manifest['sha256'])
if __name__=='__main__':
 runs=[build(n) for n in (17,39)]
 assert runs[0]['hashes']==runs[1]['hashes'] and runs[0]['trial']==runs[1]['trial']
 drift=[f for f,v in runs[0]['hashes'].items() if not (lab/f).exists() or digest(lab/f)!=v]
 report=dict(runs=runs,diff_vs_lab=drift,stock_zip=digest(stock),scope='offline reproducibility only, unchanged incompatible ADRP; HOLD')
 if '--model' in sys.argv:
  report['scope']='guarded RAM model and unchanged baseline; no distributable output; HOLD'
  report['model']=json.loads((lab/'model-suite31.json').read_text())['model']
 dest='model-rebuild31.json' if '--model' in sys.argv else 'rebuild31.json'
 if '--retry-lab' in sys.argv:
  dest='retry-rebuild31.json';report['scope']='sealed retry comparison with two RAM fixtures; HOLD'
 (lab/dest).write_text(json.dumps(report,indent=2));print('matched',len(runs[0]['hashes']),'drift',drift,'RAM',report.get('model',runs[0]['trial']))
 assert not drift,drift
