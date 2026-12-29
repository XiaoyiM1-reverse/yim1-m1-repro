"""Offline research build. No device I/O. Requires the original 3.1 zip argument."""
from pathlib import Path
import sys,struct,zipfile,json,hashlib
if not __debug__:raise RuntimeError('assertions required')
p=Path(__file__).resolve().parent;root=p.parent;out=root/'build/lab31';out.mkdir(parents=True,exist_ok=True)
sys.path[:0]=[str(root/'tools'),str(root/'build/py31')]
import cc,m1codec as mc,m1patch as mp,bulk
with zipfile.ZipFile(sys.argv[1]) as z:
 item,=[i for i in z.namelist() if i.split('/')[-1]=='firmware.bin']; raw=z.read(item)
assert mc.sha256(raw)=='97dfa394efc91f8643c3b1a0673be2dd96590754b29080ce60d3498ebe3d15be'
fw=mc.Firmware(raw);assert fw.build()==raw
for k,n,c in [('text',0x43d410,0x2f91f7),('rodata',0x57061c,0x3eef86),('data',0x52e50,0x1c830)]:mc.STREAMS[k].update(size=n,clen=c)
syms=dict(orig_262d4=0x3055f0,work_post=0x26c40,file_open=0xf06a0,file_size=0x1ac28,file_read=0x1ac60,file_close=0x1abf0,dcache_clean=0x2c9c,dcache_drop=0x2ce8,icache_flush=0x2d40)
area=0x91b864;hook=0x26288;ver=0x834678
src=(root/'src/l1/loader.c').read_text(encoding='utf8');src=src[src.index('typedef'):]
for a,b in [('000262D4','00026288'),('400262D4','40026288'),('EB0B7CD0','EB0B7CD8'),('30561c','3055f0'),('32662D32','314C3133'),('2-f2','31L1')]:
 assert a in src;src=src.replace(a,b)
if '--retry-lab' in sys.argv:
 from retry_build31 import s as staged, obj as reference
 assert src==(out/'loader31.c').read_text(encoding='utf8')
 src=staged;out=out/'retry-lab';out.mkdir(exist_ok=True)
(out/'loader31.c').write_text(src,encoding='utf8')
o=cc.build([str(out/'loader31.c')],base=area,symbols=syms,ram=0xc14c21dc,ram_size=8,keep=['loader_v','hook_tick','plus_load'])
assert o.sym['loader_v']==area and len(o.data)<=1024 and o.bss[1]<=8
if '--retry-lab' in sys.argv:assert o.data==reference.data
print(len(o.data),o.bss,o.sym);(out/'loader.raw').write_bytes(o.data)
(out/'symbols.json').write_text(json.dumps({**syms,**{k:o.sym[k] for k in ('loader_v','hook_tick','plus_load')}},indent=2))
bl=struct.pack('<I',0xeb000000+((area-hook-8)//4))
pairs=set()
for name in mc.STREAMS:
 pos=0
 for token in mc.parse(fw.stream(name))[0]:
  length=mc.token_len(token)
  if token>=65536:
   d=mc.token_dist(token,pos)
   if d<mp.NEAR:pairs.add((d,length))
  pos+=length
mp._NEAR_PAIRS=frozenset(pairs)
for k in ['text','rodata']:
 s=mc.STREAMS[k];st=mp.Stream(k,fw.stream(k));base=st.va
 if k=='text':
  assert st.raw[hook-base:hook-base+4]==bytes.fromhex('d87c0beb');edits=[(hook-base,bl)]
 else:
  assert st.raw[ver-base:ver-base+8]==b'3.1-cn \0';edits=[(ver-base,b'3.1-l1 \0'),(area-base,o.data)]
 try:blob,_=mp.patch(st,edits)
 except mp.PatchError as e:
  print(e);blob,_=bulk.replace(st,edits)
 expected=bytearray(st.raw[:st.size]);
 for i,v in edits:expected[i:i+len(v)]=v
 assert len(blob)==s['clen'] and bulk.ring_decode(blob,st.size)[0]==expected
 fw.rec('MAIN').body[s['off']:s['off']+len(blob)]=blob
 print(k,'OK',sum(a!=b for a,b in zip(st.raw,expected)))
image=fw.build();check=mc.Firmware(image);assert all(a==b for _,a,b in check.check()) and len(image)==len(raw)
(out/'31-l1.NOT-FOR-FLASH.img').write_bytes(image);print(mc.sha256(image))
