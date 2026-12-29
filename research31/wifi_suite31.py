"""Check the isolated chooser revision against the sealed retry startup baseline."""
from wifi_guard31 import module,trial,folder,syms,segments,sym,pack,test,json,sha,image,results,ext,p
import settings31,task31,playback31,firstboot31,resume31,extensionboot31,struct
if not __debug__:raise RuntimeError('assertions required')
for unit in (settings31,task31,firstboot31,resume31):unit.d=folder
old=json.loads((p.parent/'extension31.symbols.json').read_text());ref=json.loads((p.parent/'suite31.json').read_text())
assert len(results)==6 and ref['module']==sha(trial)
old_targets={v for k,v in old.items() if 0x1632600<=v<0x164ff00 and k in sym and sym[k]!=v and not k.startswith('$')}
assert old_targets
hits=[]
for i in range(0,0x58600,4):
 v=struct.unpack_from('<I',trial,i)[0];addr=(v&0x3fffffff)&~1
 if addr in old_targets:hits.append(i)
assert hits==[0x2800],hits
assert trial[0x2800:0x2804]==pack(old['ext_4004_exit']) and module[0x2800:0x2804]==pack(sym['ext_4004_exit'])
assert all(20<=i<24 or 0x2800<=i<0x2804 or 0x58600<=i<0x58600+len(ext) for i,(a,b) in enumerate(zip(module,trial)) if a!=b)
reports={}
for name,fn in [('settings',settings31.settings),('playback',playback31.playback),('worker',task31.worker),('timeout',lambda u,e:extensionboot31.check(u,e,True)),('bad-initializer',lambda u,e:firstboot31.run(u,e,True)),('old',None),('tail-corrupt',None)]:
 events=test('valid' if fn else name,fn,module=module,decoded=segments,loader_symbols=syms)
 assert events==ref['events'][name],name;reports[name]=len(events)
for name in ('playback31.json','settings31.json','task31.json'):
 a=json.loads((p/'baseline'/name).read_text());b=json.loads((folder/name).read_text());print(name,'fields changed',[k for k in a if a[k]!=b[k]])
 assert a==b,name
print('paths',len(reports),'old slot offsets',hits);(folder/'suite.json').write_text(json.dumps(dict(firmware=sha(image),module=sha(module),events=reports,slots=hits,scope='isolated RAM, aligned symbol scan and mocked services only'),indent=2))
