"""Verify MAIN's linked section manifest against pinned stock; no device access."""
from audit31 import A,original,candidate,mc,bulk,out,struct,json
if not __debug__:raise RuntimeError('assertions required')
assert mc.sha256(original)=='97dfa394efc91f8643c3b1a0673be2dd96590754b29080ce60d3498ebe3d15be'
def parse(body):
 rows={};h=0x1000
 while h:
  assert 0x1000<=h<=0x1778 and not h%4 and h not in rows
  nxt,ptr,addr,n,flags,link=struct.unpack_from('<6I',body,h)
  assert ptr==h+24 and (not nxt or ptr<nxt<=0x17a0)
  end=body.index(0,ptr,nxt or 0x17a0);name=bytes(body[ptr:end]).decode('ascii')
  assert name.startswith('.') and (end+4)&~3==(nxt or 0x17a0)
  rows[h]=(name,addr,n,flags,link);h=nxt
 assert len(rows)==len({r[0] for r in rows.values()})==55
 for name,_,_,_,link in rows.values():
  if link:assert link in rows and name=='.ROM'+rows[link][0] or (name=='.romovltext_LIB' and link==0x1778)
 return rows
stock=bytes(A.records[0].body);new=bytes(mc.Firmware(candidate).records[0].body)
rows=parse(stock);assert rows==parse(new) and new[:8192]==stock[:8192]
byname={r[0]:r[1:] for r in rows.values()};segments={};prev=0
for name,addr,n,flags,link in rows.values():
 if not name.startswith('.ROM.') or not n:continue
 section,va,size,_,_=rows[link];off=addr-0x10000000
 assert prev<=off and off+n<=len(new);prev=off+n
 raw=bool(flags&0x30 or size==n);values=[]
 for body in [stock,new]:
  buf=body[off:off+n]
  if raw:assert size==n
  else:
   buf,used,stats=bulk.ring_decode(buf,size);assert not stats['unwritten'] and len(buf)==size and used<=n
  values.append(buf)
 before,after=values
 assert before[-4:]==after[-4:]
 if section not in ('.text','.rodata'):assert before==after
 segments[section]=dict(offset=hex(off),va=hex(va),length=size,stored=n,tail=before[-4:].hex(),raw=raw)
assert len(segments)==7 and byname['.secinfo'][:2]==(4096,0x7a4)
for name,lo,hi in [('.bss',0xc14c21dc,0xc14c21e4),('.heap',0xc15da000,0xc16d7000),('.xc_subcpu',0xdfc90000,0xdfd76e00)]:
 addr,n=byname[name][:2];assert addr<=lo<hi<=addr+n
rejected=[]
for off,value in [(0x1000,0x1000),(0x10f8,0x2000),(0x1230,0x1114),(0x1778,0x1000)]:
 bad=bytearray(new[:8192]);struct.pack_into('<I',bad,off,value)
 try:parse(bad)
 except AssertionError:rejected.append(hex(off));continue
 raise AssertionError(hex(off))
report=dict(candidate=mc.sha256(candidate),records=len(rows),manifest=mc.sha256(new[4096:0x17a4]),tail_word=hex(struct.unpack_from('<I',new,0x17a0)[0]),segments=segments,rejected=rejected,scope='section metadata and static containment only, not live RAM ownership')
print(report);(out/'sections31.json').write_text(json.dumps(report,indent=2))
