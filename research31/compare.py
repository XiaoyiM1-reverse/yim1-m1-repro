from pathlib import Path
import sys,zipfile,struct,csv,collections
repo=Path(__file__).resolve().parents[1]
out=repo/'build/lab31';out.mkdir(parents=True,exist_ok=True)
sys.path.insert(0,str(repo/'tools'))
import m1codec as mc
import os
zp=Path(sys.argv[1]) if len(sys.argv)>1 and not sys.argv[1].startswith('-') else Path(os.environ.get('M1_STOCK31_ZIP',repo/'build/inputs/3.1-cn.zip'))
def load(p):
 with zipfile.ZipFile(p) as z:
  name,=[s for s in z.namelist() if s.split('/')[-1].lower()=='firmware.bin']
  raw=z.read(name)
 f=mc.Firmware(raw);print(len(raw),mc.sha256(raw),f.check());assert all(x==y for _,x,y in f.check()) and f.build()==raw
 return f
A,B=load(zp),load(repo/'official/3.2-cn.zip');assert mc.sha256(B.build())==mc.OFFICIAL_SHA256
for r in A.records: print(r.rid,len(r.body),r.body==B.rec(r.rid).body)
a,b=[bytes(f.rec('MAIN').body) for f in (A,B)]
def word(m,i):return struct.unpack_from('<I',m,i)[0]
assert mc.sha256(A.build())=='97dfa394efc91f8643c3b1a0673be2dd96590754b29080ce60d3498ebe3d15be'
def extract(m,v):
 for (k,s),sz,cl in zip(mc.STREAMS.items(),[0x1100,0x1120,0x1398],[0x1228,0x124c,0x1270]):
  assert word(m,sz-4)==s['va']; n=word(m,cl);stream=m[s['off']:s['off']+n];t,f=mc.parse(stream);assert mc.serialise(t,f)==stream
  data=mc.decode(t);print(v,k,hex(len(data)),hex(word(m,sz)),hex(n));(out/(k+v+'.raw')).write_bytes(data)
if __name__=='__main__':extract(a,'31');extract(b,'32')
