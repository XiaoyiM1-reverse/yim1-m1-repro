"""Check the 160-byte service object in both versions. No devices."""
from overlay_callers31 import p,q,a,b,mapped,meta,sha,json
import sys,struct,collections
sys.path.insert(0,str(p.parent/'py31'))
import unicorn as uc
from unicorn.arm_const import *
if not __debug__:raise RuntimeError('checks required')
sp=0x2001000;end=0x2001800;obj=0x2002100;reports=[]
for v,text,entry in [('31',mapped[:len(b)],0x37fcc),('32',a,0x38014)]:
 u=uc.Uc(uc.UC_ARCH_ARM,uc.UC_MODE_ARM);u.ctl_set_cpu_model(UC_CPU_ARM_946);u.mem_map(0,0xa00000,5);u.mem_write(8192,text);u.mem_map(0x2000000,0x3000);u.mem_map(0xc0900000,0xd00000);u.mem_write(0xc09b0000,(p/('data'+v+'.raw')).read_bytes()[:0x52e50]);recent=collections.deque(maxlen=10);rows=[]
 u.hook_add(uc.UC_HOOK_BLOCK,lambda u,h,n,_:recent.append(hex(h)))
 u.hook_add(uc.UC_HOOK_MEM_INVALID,lambda u,t,h,n,val,_:print('fault',hex(h),hex(u.reg_read(UC_ARM_REG_PC)),list(recent)) or False)
 def write(u,t,h,n,val,_):
  if not (sp-2048<=h<h+n<=sp or obj<=h<h+n<=obj+160):print('external',hex(h),hex(u.reg_read(UC_ARM_REG_PC)));u.emu_stop()
 u.hook_add(uc.UC_HOOK_MEM_WRITE,write)
 def boundary(u,pc,n,_):
  assert u.reg_read(UC_ARM_REG_R1)==0x30190004 and pc==limit
  u.emu_stop()
 limit=0x21bb4c if v=='31' else 0x21bb8c
 u.hook_add(uc.UC_HOOK_CODE,boundary,begin=limit,end=limit)
 for mode in (3,5,6,7,9,1):
  u.mem_write(obj-32,b'\xa5'*224);u.reg_write(UC_ARM_REG_SP,sp);u.reg_write(UC_ARM_REG_LR,end)
  for j,x in enumerate([obj,4,1,mode]):u.reg_write(UC_ARM_REG_R0+j,x)
  u.emu_start(entry,end,count=50000);ret=u.reg_read(UC_ARM_REG_R0);data=bytes(u.mem_read(obj,160))
  assert u.reg_read(UC_ARM_REG_PC)==(limit if mode==1 else end),(v,mode,hex(u.reg_read(UC_ARM_REG_PC)),recent)
  depth=sp-u.reg_read(UC_ARM_REG_SP);assert 0<=depth<=2048
  assert u.mem_read(obj-32,32)==u.mem_read(obj+160,32)==b'\xa5'*32
  if mode!=1:assert ret==0xffffffad and data==b'\xa5'*160
  if mode!=1:assert depth==0
  else:assert depth>0 and data!=b'\xa5'*160;ret=None
  rows.append([mode,ret,depth,sha(data)])
 reports.append(rows)
assert reports[0]==reports[1];print(reports[0]);(q/'service-object31.json').write_text(json.dumps(dict(firmware=meta['candidate'],rows=reports[0],scope='isolated wrapper, simulated RAM'),indent=2))
