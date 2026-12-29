"""Run stock display submission down to simulated MMIO. No device access or DMA."""
from overlay_callers31 import a,b,mapped,q,meta,sha,json
import sys,struct,itertools
sys.path.insert(0,str(q.parents[1]/'py31'))
import unicorn as uc
from unicorn.arm_const import *
if not __debug__:raise RuntimeError('checks required')
reg=0x30041000;sp=0x2001000;end=0x2001800;reports=[]
for buf,entry,delta in [(a,0x14d730,64),(mapped[:len(b)],0x14d6ec,0)]:
 u=uc.Uc(uc.UC_ARCH_ARM,uc.UC_MODE_ARM);u.ctl_set_cpu_model(UC_CPU_ARM_946);u.mem_map(0,0x440000,5);u.mem_write(8192,buf);u.mem_map(0x2000000,8192)
 for h in [0xc1459000,0x30002000,0xc150b000,0xc09d0000,reg]:u.mem_map(h,4096)
 u.mem_write(0xc1459afc,struct.pack('<II',41,37));rows=[]
 def rd(off):return int.from_bytes(u.mem_read(reg+off,4),'little')
 def write(u,t,h,n,v,_):
  assert n==4 and h-reg in (0,4,8,16,20,24,28,32,36,40)
  if h==reg and v&1:
   assert rd(4)&1 and rd(8)==255 and rd(40)&0x10003==0
   assert rd(32)==rd(36)==((index+20)&255)*0x1010101
   requests.append([rd(16),rd(24),rd(28),rd(20)])
 def mock(u,pc,n,service):
  x,y,z=[u.reg_read(UC_ARM_REG_R0+j) for j in range(3)];rc=0
  if service=='take':
   assert y==1 and z==0xffffffff and x in (37,41)
   if x==41:
    assert rd(0)&1 and len(requests)==len(waits)+1
    rc=0xffffffff if failure==len(requests) else 0;waits.append(rc)
   else:assert not requests
  elif service=='release':assert (x,y)==(37,1) and not rd(0)&1
  u.reg_write(UC_ARM_REG_R0,rc);u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))
 u.hook_add(uc.UC_HOOK_MEM_WRITE,write,begin=reg,end=reg+4095)
 for service,h in [('cache',0x2bf0),('clock',0x5cb0),('take',0x198e8c+delta),('release',0x198d04+delta)]:u.hook_add(uc.UC_HOOK_CODE,mock,service,begin=h,end=h)
 for width,layer,index,failure in itertools.product([640,720],range(1,9),[0,235,236,255],[0,1,2]):
  requests=[];waits=[];u.mem_write(reg,bytes(40)+struct.pack('<I',0x10003));u.mem_write(0xc09d0628,struct.pack('<II',width,480))
  for r,v in [(UC_ARM_REG_SP,sp),(UC_ARM_REG_LR,end),(UC_ARM_REG_R0,layer),(UC_ARM_REG_R1,index)]:u.reg_write(r,v)
  u.emu_start(entry,end,count=3000);count=width*480//4;ptr=0xc86000+(layer-1)*0x19200;bulk,tail=divmod(count,8192)
  assert requests==[[ptr,8192,bulk,8192],[ptr+bulk*8192,tail,1,8192]],requests
  assert len(waits)==2 and sum(bool(v) for v in waits)==int(failure!=0)
  assert u.reg_read(UC_ARM_REG_PC)==end and u.reg_read(UC_ARM_REG_SP)==sp and u.reg_read(UC_ARM_REG_R0)==0 and not rd(0)&1
  rows.append([width,layer,index,failure,requests,waits])
 reports.append(rows)
assert reports[0]==reports[1];report=dict(firmware=meta['candidate'],pairs=len(rows),failed_waits=sum(bool(r[3]) for r in rows),trace=sha(json.dumps(rows).encode()),examples=rows[:3]+rows[96:99],scope='RAM-backed registers, mocked cache, clock and waits; submission does not imply completion');print('pairs',len(rows),'injected failed waits',report['failed_waits']);(q/'display-engine31.json').write_text(json.dumps(report,indent=2))
