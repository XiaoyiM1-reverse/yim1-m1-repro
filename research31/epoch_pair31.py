"""RAM-only: relink the guard at the new epoch extension boundary, keep ADRP unchanged."""
import epoch_boot31 as e
from epoch_boot31 import mod,trial,sha,folder,p,syms,segments,sym,pack,test,image,json,ext,check
from guard_test31 import cc,src,offset,combined
from guard_joint31 import exercise,results
import settings31,task31
if not __debug__:raise RuntimeError('checks required')
settings31.d=task31.d=folder
start=sym['ext_end'];pos=start-0x15da000
assert pos==0x58600+len(ext) and start%4==0 and not any(mod[pos:offset])
obj=cc.build([str(src/'guard_worker31.c'),str(src/'compare_overlay31.c')],base=start,keep=['checked_worker','overlay_equal'])
job=obj.sym['checked_worker'];assert start<=job<start+len(obj.data) and not obj.bss[1] and pos+len(obj.data)<=offset-64
buf=bytearray(mod);assert buf[0x1d864:0x1d868]==pack(0x15f7a35) and buf[0x1db22:0x1db28]==bytes.fromhex('0020786205a8')
buf[pos:pos+len(obj.data)]=obj.data;buf[0x1d864:0x1d868]=pack(job);buf[0x1db22:0x1db24]=b'\x06\x20';buf[20:24]=bytes(4);buf[20:24]=pack(-check(buf)&0xffffffff);buf=bytes(buf)
assert check(buf)==0 and buf[offset:]==trial[offset:] and len(buf)==len(trial)
assert all(buf[a-0x15da000:a-0x15da000+4]==pack(0xe12fff1e) for a in (0x15dfa84,0x15e053c))
ref=json.loads((p.parent/'suite31.json').read_bytes());paths={}
for key,fn in [('settings',settings31.settings),('worker',task31.worker),('playback',e.run),('bad-initializer',lambda u,v:e.firstboot31.run(u,v,True)),('timeout',lambda u,v:e.extensionboot31.check(u,v,True)),('old',None),('tail-corrupt',None)]:
 e.cut=0;e.delayed=False
 events=test('valid' if fn else key,fn,module=buf,decoded=segments,loader_symbols=syms)
 assert events==ref['events'][key],key;paths[key]=len(events)
for f in ['settings31.json','playback31.json','task31.json']:assert (folder/f).read_bytes()==(p/'baseline'/f).read_bytes(),f
mixed=buf[:offset]+combined[offset:];assert check(mixed)==0 and mixed[:32]==buf[:32] and mixed[offset:]!=buf[offset:]
sequence=[('old',bytes(mod),3),('mixed',mixed,5),('match',buf,0)]
results.clear()
def pairing(u,events):
 exercise(u,events,resident=buf,posted=job,scenarios=sequence)
 assert u.mem_read(0x55f0000,len(buf)-offset)==buf[offset:]
test('valid',pairing,module=buf,decoded=segments,loader_symbols=syms)
assert [results[k]['status'][-1] for k,_,_ in sequence]==[3,5,0]
expected=e.cuts.copy();e.cuts.clear();e.delayed=True
for case in expected:
 e.choice=case['choice'];e.cut=int(case['pc'],16)
 try:test('valid',e.run,module=buf,decoded=segments,loader_symbols=syms)
 except e.Observed:continue
 raise AssertionError('missing preemption')
assert len(expected)==8 and e.cuts==expected
report=dict(preempt=e.cuts,firmware=sha(image),module=sha(buf),parent=sha(mod),worker=hex(job),guard=sha(obj.data),remaining=offset-pos-len(obj.data),paths=paths,pairing=results,overlay=sha(buf[offset:]),scope='RAM only, system and UI services mocked; incompatible original overlay stopped before execution; HOLD')
print('matched',len(paths),report['worker'],report['remaining'],report['module']);(folder/'epoch-pair31.json').write_text(json.dumps(report,indent=2))
