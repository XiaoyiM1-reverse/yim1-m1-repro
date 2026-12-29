"""Differential execution to the next display service, including real parameter helpers."""
from overlay_callers31 import a,b,mapped,q,meta,sha,json
import sys,struct,itertools
sys.path.insert(0,str(q.parents[1]/'py31'))
import unicorn as uc
from unicorn.arm_const import *
if not __debug__:raise RuntimeError('checks required')
sp=0x2001000;end=0x2001800;checks={}
for name,inputs in [('show',itertools.product((0,1,3,4,255,256),(0,1,2,255,256),(0,), (0,1,2,0xffffffff))),('rect',itertools.product((0,2,3,4,5,254,255),(0,719,720,65535),(0,479,480,481,959,960,1440,65535),(0,1,2,0xffffffff)))]:
 cases=list(inputs);paired=[]
 for buf,entry,service in [(a,0x14d730,0x56900),(mapped[:len(b)],0x14d6ec,0x568a8)] if name=='show' else [(a,0x14c108,0x568c4),(mapped[:len(b)],0x14c0c4,0x5686c)]:
  u=uc.Uc(uc.UC_ARCH_ARM,uc.UC_MODE_ARM);u.ctl_set_cpu_model(UC_CPU_ARM_946);u.mem_map(0,0x440000,5);u.mem_write(8192,buf);u.mem_map(0x2000000,8192);trace=[]
  def mock(u,pc,n,_):
   addr=u.reg_read(UC_ARM_REG_R0);assert addr==u.reg_read(UC_ARM_REG_SP)
   if name=='show':record=list(u.mem_read(addr,2))
   else:
    ptr=int.from_bytes(u.mem_read(addr+4,4),'little');assert ptr==addr+12
    record=[u.mem_read(addr,1)[0],*struct.unpack('<4H',u.mem_read(ptr,8)),*u.mem_read(addr+8,3)]
   trace.append(record);u.reg_write(UC_ARM_REG_R0,rc);u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))
  u.hook_add(uc.UC_HOOK_CODE,mock,begin=service,end=service)
  for plane,x,y,rc in cases:
   u.mem_write(sp-64,b'\xa5'*64+struct.pack('<II',0x12340123,0x123400ea));u.reg_write(UC_ARM_REG_SP,sp);u.reg_write(UC_ARM_REG_LR,end)
   for i,v in enumerate([plane,x,y,0x345,0x55aa]):u.reg_write(UC_ARM_REG_R0+i,v)
   before=len(trace);u.emu_start(entry,end,count=2000)
   assert u.reg_read(UC_ARM_REG_PC)==end and u.reg_read(UC_ARM_REG_SP)==sp and u.reg_read(UC_ARM_REG_R4)==0x55aa and u.reg_read(UC_ARM_REG_R0)==(0 if rc==1 else 0xffffffff)
   assert u.mem_read(sp-64,24)==b'\xa5'*24 and len(trace)==before+1
   if name=='show':expected=[plane&255,x&255]
   else:
    out=plane
    if plane>=3 and y>=480:out=(max(4,plane)+y//480)&255;y%=480
    expected=[out,x,y,0x345,0x123,0,0,0xea]
   assert trace[-1]==expected,(plane,x,y,trace[-1],expected)
  paired.append(trace)
 assert paired[0]==paired[1];checks[name]=dict(pairs=len(cases),digest=sha(json.dumps(paired[0]).encode()))
print(checks);(q/'caller-body31.json').write_text(json.dumps(dict(firmware=meta['candidate'],checks=checks,scope='original ARM wrappers through descriptor construction and return; lower display services mocked'),indent=2))
