"""One RAM fixture with Wi-Fi handoff and content guard. Never execute original overlay."""
from wifi_suite31 import module,trial,folder,syms,segments,sym,pack,test,json,sha,image,ext,p,ref
from wifi_guard31 import observe,results as taps
import wifi_guard31 as wifi
from guard_test31 import code,worker,pos,offset,check,combined
from guard_joint31 import exercise,results
import settings31,playback31,task31,firstboot31,extensionboot31
if not __debug__:raise RuntimeError('assertions required')
assert pos==0x58600+len(ext)==sym['ext_end']-0x15da000 and pos+len(code.data)<=offset-64
assert not any(module[pos:offset]) and module[0x1d864:0x1d868]==pack(0x15f7a35) and module[0x1db22:0x1db28]==bytes.fromhex('0020786205a8')
paired=bytearray(module);paired[pos:pos+len(code.data)]=code.data;paired[0x1d864:0x1d868]=pack(worker);paired[0x1db22:0x1db24]=b'\x06\x20'
paired[20:24]=bytes(4);paired[20:24]=pack(-check(paired)&0xffffffff);paired=bytes(paired)
assert check(paired)==0 and paired[offset:]==trial[offset:] and sha(paired[offset:])==ref['overlay']
assert len(paired)==len(trial) and all(any(a<=k<b for a,b in [(20,24),(0x2800,0x2804),(0x1d864,0x1d868),(0x1db22,0x1db24),(0x58600,pos+len(code.data))]) for k,(x,y) in enumerate(zip(trial,paired)) if x!=y)
for pc in [0x15dfa84,0x15e053c]:assert paired[pc-0x15da000:pc-0x15da000+4]==pack(0xe12fff1e)
def boot(fn,case='valid'):return test(case,fn,module=paired,decoded=segments,loader_symbols=syms)
for name,fn in [('settings',settings31.settings),('playback',playback31.playback),('worker',task31.worker),('timeout',lambda u,e:extensionboot31.check(u,e,True)),('bad-initializer',lambda u,e:firstboot31.run(u,e,True)),('old',None),('tail-corrupt',None)]:
 assert boot(fn,'valid' if fn else name)==ref['events'][name]
for name in ['playback31.json','settings31.json','task31.json']:assert (folder/name).read_bytes()==(p/'baseline'/name).read_bytes()
taps.clear()
for wifi.scenario in ('busy','page','mode','replacement','other-id','negative'):boot(observe)
assert len(taps)==6 and all(v==['scan','enter'] for v in taps.values())
mixed=paired[:offset]+combined[offset:];assert check(mixed)==0 and mixed[:32]==paired[:32] and mixed[offset:]!=paired[offset:]
sequence=[('unguarded',bytes(module),3),('mixed',mixed,5),('same',paired,0)]
results.clear()
def pairing(u,events):
 exercise(u,events,resident=paired,posted=worker,scenarios=sequence)
 assert u.mem_read(0x55f0000,len(paired)-offset)==trial[offset:]
boot(pairing)
assert [results[k]['status'][-1] for k,_,_ in sequence]==[3,5,0]
report=dict(firmware=sha(image),module=sha(paired),overlay=sha(paired[offset:]),paths=sorted(ref['events']),taps=taps,pairing=results,free_bytes=offset-pos-len(code.data),scope='combined RAM fixture only; original overlay still incompatible, stopped before dispatch; HOLD')
print('paired',report['module'],'free',report['free_bytes']);(folder/'paired-guards31.json').write_text(json.dumps(report,indent=2))
