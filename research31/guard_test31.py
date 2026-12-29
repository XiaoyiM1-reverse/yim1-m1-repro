"""Exercise guarded page dispatch in RAM only, without entering the overlay."""
from overlay_joint31 import combined,trial,check,exercise,offset,word,d,sha,json,struct
import sys
sys.path.insert(0,str(d.parents[1]/'tools'))
import cc
if not __debug__:raise RuntimeError('checks required')
src=d.parents[1]/'research31';start=0x1632600+(d/'extension31.partial.raw').stat().st_size;pos=start-0x15da000
assert start==json.loads((d/'extension31.symbols.json').read_text())['ext_end'] and start%4==0
code=cc.build([str(src/'guard_worker31.c'),str(src/'compare_overlay31.c')],base=start,keep=['checked_worker','overlay_equal'])
worker=code.sym['checked_worker'];assert not code.bss[1] and pos+len(code.data)<offset-64 and not any(combined[pos:offset])
assert combined[0x1d864:0x1d868]==word(0x15f7a35)
ram=bytearray(combined);ram[pos:pos+len(code.data)]=code.data;ram[0x1d864:0x1d868]=word(worker)
# Paired with guard_worker31.c only; first two bytes are Thumb MOVS r0,#0.
assert ram[0x1db22:0x1db28]==bytes.fromhex('0020786205a8')
ram[0x1db22:0x1db24]=bytes.fromhex('0620')
ram[20:24]=bytes(4);ram[20:24]=word(-check(ram)&0xffffffff)
assert check(ram)==0 and ram[offset:]==combined[offset:]
results={}
for k in ('valid','not-ready','missing','truncated','header','short','tail','magic','size'):
 results[k]=exercise(k,True,trial=ram,worker=worker)
for k,sd in [('old-header',trial),('old-overlay',ram[:offset]+trial[offset:])]:
 assert check(sd)==0
 results[k]=exercise('version-mismatch' if k=='old-header' else 'content-mismatch',True,trial=ram,sd_image=sd,worker=worker)
for where in (0x2132c,len(ram)-offset-4):
 sd=bytearray(ram);sd[offset+where]^=1;sd[offset+8:offset+12]=bytes(4);sd[offset+8:offset+12]=word(-check(sd[offset:])&0xffffffff)
 assert check(sd)==check(sd[offset:])==0 and ram[:32]==sd[:32]
 results[hex(where)]=exercise('content-mismatch',True,trial=ram,worker=worker,sd_image=sd)
assert [k for k,r in results.items() if '0x15f783e' in r['page_trace']]==['valid']
print('worker',hex(worker),len(code.data),{k:r['status'] for k,r in results.items()})
(d/'guard-test31.json').write_text(json.dumps(dict(simulated=sha(ram),baseline=sha(trial),worker=sha(code.data),results=results,scope='page and worker RAM simulation; no concurrent observers or target execution'),indent=2))
