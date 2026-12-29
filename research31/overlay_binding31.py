"""RAM-only model of accidental revision mixing. Not authentication or a release build."""
from overlay_joint31 import combined,trial,offset,word,sha,struct,check,exercise,json,d
if not __debug__:raise RuntimeError('checks required')
# Keep both real images unmodified. Bind a simulated build to a nonexecuted trailer
# in extension padding: outer SUM changes even when the inner SUM is always zero.
size=(d/'extension31.partial.raw').stat().st_size
assert 0x58600+size==json.loads((d/'extension31.symbols.json').read_text())['ext_end']-0x15da000 and offset==0x75f00
pos=offset-64
assert pos>=0x58600+size and combined[0x58600+size:offset]==bytes(offset-0x58600-size)
def bind(raw):
 assert check(raw)==check(raw[offset:])==0 and not any(raw[pos:offset])
 out=bytearray(raw);out[pos:offset]=b'31OV'+word(1)+word(offset)+word(len(raw)-offset)+bytes.fromhex(sha(raw[offset:]))+bytes(16)
 out[20:24]=bytes(4);out[20:24]=word((-check(out))&0xffffffff)
 assert check(out)==0 and out[offset:]==raw[offset:] and out[:20]==raw[:20] and out[24:pos]==raw[24:pos]
 return bytes(out)
variants={'legacy':bytes(trial),'tagged-original':bind(trial),'tagged-model':bind(combined)}
assert len({x[:32] for x in variants.values()})==3
matrix=[]
for left,ram in variants.items():
 for right,sd in variants.items():
  expected=left==right
  res=exercise('valid' if expected else 'version-mismatch',True,trial=ram,sd_image=sd)
  assert res['reads']==([(0,32),(offset,len(sd)-offset)] if expected else [(0,32)])
  assert ('file_seek' in res['calls'])==expected and ('0x15f783e' in res['page_trace'])==expected
  matrix.append([left,right,res['status']])
# Worker compares only headers: also record the known residual for header-preserving replacement.
ram=variants['tagged-model'];mismatch=ram[:offset]+trial[offset:];assert check(mismatch)==0
assert bytes.fromhex(sha(mismatch[offset:]))!=mismatch[pos+16:pos+48]
control=exercise('valid',True,trial=ram,sd_image=mismatch)
assert control['status']==0
report=dict(scope='RAM model only; distinguishes three known builds; does not verify overlay bytes on camera',baseline=sha(trial),variants={k:sha(v) for k,v in variants.items()},matrix=matrix,header_preserving_mismatch='accepted by existing worker, HOLD')
print(matrix);(d/'overlay-binding31.json').write_text(json.dumps(report,indent=2))
