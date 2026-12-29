"""Trace writes to the two service fields with/without the original read-only segment."""
from overlay_callers31 import p,q,a,b,mapped,meta,sha,json
import sys,struct,collections
sys.path.insert(0,str(p.parent/'py31'))
import unicorn as uc
from unicorn.arm_const import *
if not __debug__:raise RuntimeError('checks required')
sp=0x2001000;end=0x2001800;obj=0x2002100;results=[]
for v,text,entry,gcd in [('31',mapped[:len(b)],0x37fcc,0x76384),('32',a,0x38014,0x763d8)]:
 for full in (False,True):
  u=uc.Uc(uc.UC_ARCH_ARM,uc.UC_MODE_ARM);u.ctl_set_cpu_model(UC_CPU_ARM_946);u.mem_map(0,0xa00000,5);u.mem_write(8192,text);u.mem_map(0x2000000,0x3000);u.mem_map(0xc0900000,0xd00000);u.mem_write(0xc09b0000,(p/('data'+v+'.raw')).read_bytes()[:0x52e50]);writes=[];reads=collections.deque(maxlen=16);ro=[]
  if full:u.mem_write(0x43f800,mapped[0x43d800:] if v=='31' else (p/'rodata32.raw').read_bytes()[:0x570618])
  def rd(u,t,h,n,val,_):
   if h>=0xc0000000 or 0x43f800<=h<0x9b0000:
    item=[hex(u.reg_read(UC_ARM_REG_PC)),hex(h),n,int.from_bytes(u.mem_read(h,n),'little')];reads.append(item)
    if h<0x9b0000:ro.append(item)
  def wr(u,t,h,n,val,_):
   if h<obj+126 and h+n>obj+122:writes.append([hex(u.reg_read(UC_ARM_REG_PC)),h-obj,n,val,list(reads)[-4:]])
  mmio=[]
  def device_write(u,o,n,val,_):
   mmio.append([hex(o),n,val]);u.emu_stop()
  u.mmio_map(0x30190000,4096,lambda u,o,n,_:0,None,device_write,None);u.hook_add(uc.UC_HOOK_MEM_READ,rd);u.hook_add(uc.UC_HOOK_MEM_WRITE,wr)
  u.mem_write(obj-32,b'\xa5'*224);u.reg_write(UC_ARM_REG_SP,sp);u.reg_write(UC_ARM_REG_LR,end)
  for j,x in enumerate([obj,4,1,1]):u.reg_write(UC_ARM_REG_R0+j,x)
  u.hook_add(uc.UC_HOOK_MEM_INVALID,lambda u,t,h,n,val,_:print('fault',v,full,hex(u.reg_read(UC_ARM_REG_PC)),hex(h),n,writes[-2:]) or False)
  u.emu_start(entry,gcd,count=50000);assert (full and mmio) or u.reg_read(UC_ARM_REG_PC)==gcd
  dims=struct.unpack('<HH',u.mem_read(obj+122,4));args=[u.reg_read(UC_ARM_REG_R0+j) for j in (0,1)]
  assert dims==((640,480) if full else (0,0)) and [t[1:4] for t in writes[-2:]]==[[122,2,dims[0]],[124,2,dims[1]]]
  assert mmio==([['0x64c',4,0]] if full else []) and (full or args==[0,0])
  for i,addr in enumerate((0x83e16c,0x83e1fc)):
   assert any(t[1:]==[hex(addr-(4 if v=='32' else 0)),4,dims[i]] for t in ro)
  print(v,full,dims,mmio,writes[-2][4][1],writes[-1][4][0]);results.append(dict(version=v,full=full,dims=dims,args=None if mmio else args,writes=writes,ro=ro,mmio=mmio))
(q/'service-dims31.json').write_text(json.dumps(dict(firmware=meta['candidate'],results=results,scope='missing rodata control stops at reduction; full mapping stops at first simulated device write'),indent=2))
