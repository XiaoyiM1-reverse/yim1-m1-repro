"""Run original full-plane descriptor setup and teardown, stopping at device submission."""
from overlay_callers31 import a,b,mapped,q,meta,sha,json
import sys,struct,itertools
sys.path.insert(0,str(q.parents[1]/'py31'))
import unicorn as uc
from unicorn.arm_const import *
if not __debug__:raise RuntimeError('checks required')
sp=0x2001000;end=0x2001800;sem=0xc1459b00;reg=0x300022a4;reports=[]
for buf,entry,delta in [(a,0x14d730,64),(mapped[:len(b)],0x14d6ec,0)]:
 u=uc.Uc(uc.UC_ARCH_ARM,uc.UC_MODE_ARM);u.ctl_set_cpu_model(UC_CPU_ARM_946);u.mem_map(0,0x440000,5);u.mem_write(8192,buf);u.mem_map(0x2000000,8192)
 for h in [sem,reg,0xc150b2b0,0xc09d0628]:u.mem_map(h&~4095,4096)
 pack=lambda n:struct.pack('<I',n);rd=lambda h:int.from_bytes(u.mem_read(h,4),'little');u.mem_write(sem,pack(37));rows=[]
 def hook(u,pc,n,k):
  x,y,z=[u.reg_read(UC_ARM_REG_R0+j) for j in range(3)];rc=0;log.append(k)
  if k=='lock':assert (x,y,z)==(37,1,0xffffffff);rc=int(case=='lock-error')
  if k=='clock':assert (x,y)==(36,int(len(log)==3)) and rd(reg)==original
  if k=='submit':
   assert rd(reg)==original|256;ptr=0xc86000+(layer-1)*0x19200;size=width*480//4;color=((index+20)&255)*0x1010101
   desc=struct.unpack('<10I',u.mem_read(x,40));assert desc==(ptr,size,color,ptr,0,size,1,size,color,color),desc
   assert size<=0x19200 and x==u.reg_read(UC_ARM_REG_SP);rc=0xffffffff if case=='device-error' else 0
  if k=='release':assert (x,y)==(37,1) and rd(reg)==original;rc=int(case=='release-error')
  u.reg_write(UC_ARM_REG_R0,rc);u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))
 for k,h in [('cache',0x2bf0),('clock',0x5cb0),('lock',0x198e8c+delta),('release',0x198d04+delta),('submit',0x211b94+delta)]:u.hook_add(uc.UC_HOOK_CODE,hook,k,begin=h,end=h)
 u.hook_add(uc.UC_HOOK_CODE,lambda u,pc,n,_:inner.append(u.reg_read(UC_ARM_REG_R0)),begin=0x5768,end=0x5768)
 for width,layer,index,case in itertools.product([640,720],range(1,9),[0,235,236,255],['normal','lock-error','device-error','release-error']):
  original=0x55aa0025;inner=[];log=[];u.mem_write(reg,pack(original));u.mem_write(0xc09d0628,pack(width)+pack(480));u.mem_write(sp-256,b'\xa5'*256)
  for r,v in [(UC_ARM_REG_SP,sp),(UC_ARM_REG_LR,end),(UC_ARM_REG_R0,layer),(UC_ARM_REG_R1,index)]:u.reg_write(r,v)
  u.emu_start(entry,end,count=2000);ret=u.reg_read(UC_ARM_REG_R0)
  assert u.reg_read(UC_ARM_REG_PC)==end and u.reg_read(UC_ARM_REG_SP)==sp and u.mem_read(sp-256,48)==b'\xa5'*48
  assert log==['cache','lock']+([] if case=='lock-error' else ['clock','submit','clock','release']) and rd(reg)==original,log
  assert inner==[0xffffffff if case in ('lock-error','device-error') else 0] and ret==0,(case,inner,ret)
  rows.append([width,layer,index,case,ret,log,inner[0]])
 reports.append(rows)
assert reports[0]==reports[1];report=dict(firmware=meta['candidate'],pairs=len(rows),trace=sha(json.dumps(rows).encode()),release_failure_outer=rows[3][4],scope='synthetic cache, lock, clock, status register and submission endpoint; no DMA executed');print(report);(q/'display-submit31.json').write_text(json.dumps(report,indent=2))
