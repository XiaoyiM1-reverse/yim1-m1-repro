from loader_retry31 import run,trial,ram,sha,image,d,json
from retry_build31 import obj
cases=['post-error','sd1','sd2','system','osd','missing','short','read-error']
results={}
for name,module in [('baseline',trial),('model',ram)]:
 results[name]={k:run(k,module,obj) for k in cases+[t+':persistent' for t in cases]+['invalid']}
assert results['baseline']==results['model']
print('matched',len(results['model']),'cases');(d/'retry-test31.json').write_text(json.dumps(dict(parent=sha(image),loader=sha(obj.data),module=sha(ram),scope='RAM replacement only, not sealed firmware; manual task sequencing',results=results),indent=2))
