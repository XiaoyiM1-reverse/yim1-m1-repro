"""Run from verified first table to extension in shared RAM. Stop on unknown bus reads."""
from firstboot31 import *
if not __debug__:raise RuntimeError('checks required')
def resume(u,events):
 from kernel31 import install
 install(u)
 run(u,events)
 path=deque(maxlen=20);writes=[];unknown=[]
 def block(u,pc,size,_):
  if not path or path[-1]!=hex(pc):path.append(hex(pc))
 def write(u,access,addr,size,v,_):
  if addr&0x3fffffff<0x9b0000:writes.append((hex(addr),size,hex(v)))
  if (addr&0x3fffffff)<8192:
   print('low-store',hex(u.reg_read(UC_ARM_REG_PC)),hex(u.reg_read(UC_ARM_REG_LR)),hex(addr),hex(v),list(path)[-5:])
 def missing(u,access,addr,size,v,_):unknown.append([access,hex(addr),size]);return False
 groups=[]
 def inspect(u,pc,size,_):
  ptr=u.reg_read(UC_ARM_REG_R0);n=u.reg_read(UC_ARM_REG_R1);assert 0<n<256
  errors=[]
  for i in range(n):
   va,expected,kind,target=struct.unpack('<4I',u.mem_read(ptr+i*16,16))
   actual=int.from_bytes(u.mem_read(va,4),'little')
   if actual!=expected:errors.append(list(map(hex,[ptr+i*16,va,expected,actual,kind,target])))
  groups.append([hex(ptr),n,errors])
 u.hook_add(uc.UC_HOOK_CODE,inspect,begin=0x15dc214,end=0x15dc214)
 u.hook_add(uc.UC_HOOK_BLOCK,block);u.hook_add(uc.UC_HOOK_MEM_WRITE,write);u.hook_add(uc.UC_HOOK_MEM_INVALID,missing)
 # 0x15e6364 reads 0x920a0 bytes in 32-byte strides, 16 instructions per iteration.
 assert u.mem_read(0x15e63a8,4)==pack(0xc1bd20a0)
 try:u.emu_start(0x160b1d0,sym['ext_begin'],count=100000+16*(0x920a0//32))
 finally:print('resume',hex(u.reg_read(UC_ARM_REG_PC)),list(path),'writes',writes[:12],'unknown',unknown,'events',events[-8:])
 assert u.reg_read(UC_ARM_REG_PC)==sym['ext_begin']
 from groups31 import GROUPS
 assert [(int(a,16),n) for a,n,_ in groups]==GROUPS and not any(c for a,n,c in groups)
 for start,n in GROUPS:
  for off in range(start,start+n*16,16):
   addr,before,op,target=struct.unpack_from('<4I',trial,off-base)
   expected=target if not op else op|(((target-addr-8)>>2)&0xffffff)
   assert u.mem_read(addr,4)==pack(expected),(hex(off),hex(addr))
 assert u.kernel31['tasks']=={1:[0,33,0x15dcc94,19,3584,0,0]} and u.kernel31['starts']==[[1,0]]
 for head,stride in u.kernel31['pools']:
  front=int.from_bytes(u.mem_read(head,4),'little');count,rem=divmod(front-head-8,stride)
  assert not rem and 0<count<16 and u.mem_read(front+4,4)==pack(head)
  u.kernel31.setdefault('consumed',[]).append(count)
 print('kernel',u.kernel31)
 (d/'group-check31.json').write_text(json.dumps(dict(groups=groups,writes=writes,kernel=u.kernel31),indent=2))
 print('groups',[(a,b,len(c)) for a,b,c in groups]);print('mismatches',[i for _,_,c in groups for i in c][:10])
if __name__=='__main__':test('valid',resume)
