"""Bind the original comparison routine to the known official 3.1 image only.
Both alternatives contain the same expected bytes: no f2-style variant supported.
"""
import compat31 as c
import struct,hashlib,json
if not __debug__:raise RuntimeError('checks required')
stock=(c.d/'stock.arm').read_bytes();trial=(c.d/'trial.arm').read_bytes()
# Re-derive the entire mapped reference from the pinned official zip, not the trial.
from compare import A
body=A.rec('MAIN').body
unpack=lambda start,n,size:c.mc.decode(c.mc.parse(body[start:start+n])[0],limit=size)
assert stock==unpack(8192,0x2f91f7,0x43d410).ljust(0x43f800-8192,b'\0')+unpack(0x2fb800,0x3eef86,0x57061c)
dest=[0x336b4,0x76428,0x79364,0x796a4,0x797d0,0x7a084,0x7b83c,0x7d520,0x7d624,0x8f96c,0x90878,0x9118c,0x955f8,0x9d508,0x9f358,0x121e88,0x14f56c,0x169258,0x17c324,0x17c694,0x185e40,0x186218,0x3e5bac,0x3e5c2c,0x3e6678,0x6b9270]
assert len(dest)==len(c.records)
def bind(main):
 for (off,h,n),va in zip(c.records,dest):
  size=n*4;expected=stock[va-8192:va-8192+size]
  assert expected==trial[va-8192:va-8192+size] and len(expected)==size
  assert main[off:off+8+2*size]==c.m[off:off+8+2*size]
  struct.pack_into('<I',main,off,va|(h&3));main[off+8:off+8+2*size]=expected*2
 return main
if __name__=='__main__':
 m=bind(bytearray(c.m));checks=[c.check(b,m) for b in (stock,trial,c.stock32,c.old)]
 assert checks==[1,1,0,0],checks
 failures=[]
 for (_,_,n),va in zip(c.records,dest):
  for offset in {0,n*4-1}:
   mutated=bytearray(stock);mutated[va-8192+offset]^=1
   assert c.check(mutated,m)==0,hex(va)
   failures.append(hex(va+offset))
 print('31, L1, 32, F2',checks,'negative controls rejected',len(failures))
 (c.d/'strict31.json').write_text(json.dumps({'matrix':checks,'negative':failures},indent=2))
