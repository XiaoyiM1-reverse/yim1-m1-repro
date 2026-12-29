"""Check RAM/SD pairing on the actual sealed retry image. Never transfer to overlay code."""
from retry_sealed31 import p,segments,trial,ram,sha,json,image
from guard_joint31 import exercise,test,results,worker,offset
from overlay_joint31 import combined,check
import extensionboot31
if not __debug__:raise RuntimeError('checks required')
folder=p/'pairing';folder.mkdir(exist_ok=True);extensionboot31.d=folder
(folder/'init31.json').write_bytes((p.parent/'init31.json').read_bytes())
syms=json.loads((p/'symbols.json').read_text());report={}
for name,module,job,alternate in [('baseline',trial,0x15f7a35,ram),('model',ram,worker,trial)]:
 mixed=bytes(module[:offset])+bytes(alternate[offset:]);assert check(mixed)==0 and mixed[:32]==module[:32] and mixed[offset:]!=module[offset:]
 if name=='baseline':assert mixed==combined
 for case,sd,status in [('matching',bytes(module),0),('different-header',bytes(alternate),3),('same-header-mixed',mixed,0 if name=='baseline' else 5)]:
  results.clear()
  def run(u,events):
   exercise(u,events,resident=module,posted=job,scenarios=[(case,sd,status)])
   if status==0:assert bytes(u.mem_read(0x55f0000,len(module)-offset))==sd[offset:]
  test('valid',run,module=module,decoded=segments,loader_symbols=syms)
  item=results[case];assert item['status'][-1]==status
  report[name+':'+case]=dict(module=sha(module),source=sha(sd),resident_overlay=sha(module[offset:]),sd_overlay=sha(sd[offset:]),**item)
print({k:v['status'][-1] for k,v in report.items()});(p/'identity31.json').write_text(json.dumps(dict(firmware=sha(image),cases=report,status='HOLD',scope='mock file service, synchronous handoff, stop before overlay entry'),indent=2))
