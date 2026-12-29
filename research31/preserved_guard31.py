"""Factorial control: hold the author's ADRP bytes fixed, vary only worker protection.
No export, no transfer to the incompatible overlay, no changes to the baseline."""
from retry_sealed31 import p,segments,trial,ram,sha,json,image
from guard_joint31 import exercise,test,results,worker,offset
from guard_test31 import code,pos,word,check,combined
import extensionboot31
if not __debug__:raise RuntimeError('checks required')
folder=p/'preserved-pairing';folder.mkdir(exist_ok=True);extensionboot31.d=folder
(folder/'init31.json').write_bytes((p.parent/'init31.json').read_bytes())
syms=json.loads((p/'symbols.json').read_text())
protected=bytes(ram[:offset])+bytes(trial[offset:]);assert check(protected)==0
assert sha(protected[offset:])=='5dad05bdcb9c06b63da6e39826292502849cf7e39d55601664d00cf1478ba55f'
assert protected[28:32]==word(offset) and protected[pos:pos+len(code.data)]==code.data
assert protected[0x1d864:0x1d868]==word(worker) and protected[0x1db22:0x1db24]==b'\x06\x20'
allowed=[(20,24),(0x1d864,0x1d868),(0x1db22,0x1db24),(pos,pos+len(code.data))]
assert len(protected)==len(trial) and all(any(a<=i<b for a,b in allowed) for i,(x,y) in enumerate(zip(protected,trial)) if x!=y)
assert protected[:32]==ram[:32] and protected[offset:]!=ram[offset:]
sequence=[('different-header',bytes(trial),3),('alternate',bytes(ram),5)]
for delta in [0x28,0x2132c,len(protected)-offset-4]:
 sd=bytearray(protected);sd[offset+delta]^=1;sd[offset+8:offset+12]=bytes(4);sd[offset+8:offset+12]=word((-check(sd[offset:]))&0xffffffff)
 assert check(sd)==0 and sd[:32]==protected[:32] and sd[offset:]!=protected[offset:]
 sequence.append((hex(delta),bytes(sd),5))
sequence.append(('same',protected,0))
def run(u,events):
 exercise(u,events,resident=protected,posted=worker,scenarios=sequence)
 assert u.mem_read(0x55f0000,len(protected)-offset)==trial[offset:]
 assert u.mem_read(0x4164ff00,len(protected)-offset)==trial[offset:]
test('valid',run,module=protected,decoded=segments,loader_symbols=syms)
assert len(results)==6 and [k for k,v in results.items() if '0x15f783e' in v['boundaries']]==['same']
assert all(results[k]['status'][-1]==expected for k,_,expected in sequence)
report=dict(firmware=sha(image),baseline=sha(trial),protected=sha(protected),overlay=sha(protected[offset:]),worker=sha(code.data),cases=results,scope='RAM-only control, no overlay instruction executed; stale dispatch targets remain; HOLD')
print({k:v['status'][-1] for k,v in results.items()});(p/'preserved-guard31.json').write_text(json.dumps(report,indent=2))
