from pathlib import Path
import sys,struct,json
root=Path(__file__).resolve().parents[1];d=root/'build/lab31';sys.path[:0]=[str(root/'build/py31'),str(root/'tools')]
import unicorn as uc, m1codec as mc
from unicorn.arm_const import *
if not __debug__:raise RuntimeError('checks required')
f=mc.Firmware((d/'31-l1.NOT-FOR-FLASH.img').read_bytes());assert all(a==b for _,a,b in f.check())
def decode(i,n):return mc.decode(mc.parse(f.rec('MAIN').body[i:i+n])[0])
t=decode(8192,0x2f91f7);r=decode(0x2fb800,0x3eef86);sym=json.loads((d/'symbols.json').read_text());base=0xc15da000
pack=lambda v:struct.pack('<I',v)
# ABI test module, not the enhanced module
module=bytearray(struct.pack('<8I',0x4c50314d,1,64,base,base+36,0,0x314c3133,0)+b'3-f3'+pack(0xe3a00031)+pack(0xe12fff1e)+bytes(20))
def seal(m):m[20:24]=bytes(4);m[20:24]=pack(-sum(struct.unpack('<16I',m))&0xffffffff)
seal(module);(d/'abi-test-only.raw').write_bytes(module)
results={}
for case in ['not-ready','missing','oversize','short','old-tag','bad-sum','bad-entry','good']:
 u=uc.Uc(uc.UC_ARCH_ARM,uc.UC_MODE_ARM);u.ctl_set_cpu_model(UC_CPU_ARM_946)
 for a,n in [(0,0xa00000),(0x40026000,4096),(0xc09c1000,4096),(0xc1401000,0x9000),(0xc14c2000,4096),(0x415da000,4096),(base,4096),(0x2000000,65536)]:u.mem_map(a,n)
 u.mem_write(8192,t);u.mem_write(0x43f800,r);u.mem_write(0x40026288,t[0x24288:0x2428c]);u.reg_write(UC_ARM_REG_SP,0x200f000);u.reg_write(UC_ARM_REG_R4,0x2001000);u.mem_write(0x2001000,pack(123))
 for h in [0xc14010cc,0xc14010d0,0xc1409898]:u.mem_write(h,pack(int(case!='not-ready')))
 m=module.copy();events=[];posted=[];writes=[]
 guard=bytes(range(32));u.mem_write(0xc14c21bc,guard);u.mem_write(0xc14c21e4,guard)
 def watch(u,access,a,size,value,data):
  if 0x200e000<=a and a+size<=0x200f000:return
  writes.append((hex(a),size,value));assert size==4 and a in (0xc14c21dc,0xc14c21e0,0x40026288)
 u.hook_add(uc.UC_HOOK_MEM_WRITE,watch)
 if case=='old-tag':m[24:28]=b'2-f2';seal(m)
 if case=='bad-sum':m[-1]=1
 if case=='bad-entry':m[16:20]=pack(base+64);seal(m)
 def cb(u,a,size,_):
  if a==base+36:events.append('entry');return
  if a not in stubs:return
  k=stubs[a];events.append(k);ret=0;arg=u.reg_read(UC_ARM_REG_R0)
  if k=='work_post':posted.append(arg)
  if k=='file_open':ret=int(case=='missing')
  if k=='file_size':ret=0xfd004 if case=='oversize' else 64
  if k=='file_read':
   assert u.reg_read(UC_ARM_REG_R1)==0x415da000 and u.reg_read(UC_ARM_REG_R2)==64
   u.mem_write(0x415da000,bytes(m));u.mem_write(base,bytes(m));u.mem_write(arg+12,pack(60 if case=='short' else 64))
  u.reg_write(UC_ARM_REG_R0,ret);u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))
 stubs={v:k for k,v in sym.items() if k not in ['orig_262d4','loader_v','hook_tick','plus_load']}
 u.hook_add(uc.UC_HOOK_CODE,cb);u.emu_start(0x26288,0x2628c,count=2000);assert u.reg_read(UC_ARM_REG_PC)==0x2628c and u.reg_read(UC_ARM_REG_R0)==123
 assert posted==([] if case=='not-ready' else [sym['plus_load']])
 if posted:
  u.reg_write(UC_ARM_REG_LR,0x2000100);u.emu_start(posted[0],0x2000100,count=3000);assert u.reg_read(UC_ARM_REG_PC)==0x2000100
 assert ('entry' in events)==(case=='good') and (u.mem_read(0x40026288,4)==pack(0xeb0b7cd8))==(case=='good')
 assert u.mem_read(0xc14c21bc,32)==guard==u.mem_read(0xc14c21e4,32)
 assert u.reg_read(UC_ARM_REG_SP)==0x200f000
 assert u.mem_read(0xc14c21e0,4)==pack(int(case=='good'))
 assert [v for a,n,v in writes if a=='0x40026288']==([0xeb0b7cd8] if case=='good' else [])
 print(case,events);results[case]=events
 (d/('writes-'+case+'.json')).write_text(json.dumps(writes))
(d/'smoke.json').write_text(json.dumps(results,indent=2))
