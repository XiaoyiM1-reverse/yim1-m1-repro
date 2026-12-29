"""Differential execution of the ARM caller where pseudocode drops a conditional block."""
import json,sys,hashlib,struct
from pathlib import Path
p=Path(__file__).resolve().parents[1]/'build/lab31';sys.path.insert(0,str(p.parent/'py31'))
import unicorn as uc
from unicorn.arm_const import *
if not __debug__:raise RuntimeError('checks required')
meta=json.loads((p/'mapped.json').read_text());sym=json.loads((p/'symbols.json').read_text())
sp=0x2001000;obj=0x2001800;pack=lambda v:struct.pack('<I',v)
flags=[0,0x80000000,0x70000000,0xf8000000];masks=[0,1,2,8,9,0xffffffff];result={}
for name in ('stock','trial'):
 code=(p/(name+'.arm')).read_bytes();assert hashlib.sha256(code).hexdigest()==meta[name+'_mapped_sha256']
 u=uc.Uc(uc.UC_ARCH_ARM,uc.UC_MODE_ARM);u.ctl_set_cpu_model(UC_CPU_ARM_946);u.mem_map(0,0xa00000);u.mem_write(8192,code);u.mem_protect(0,0xa00000,uc.UC_PROT_READ|uc.UC_PROT_EXEC)
 for a,n in [(0xc09c1000,4096),(0xc1401000,0x9000),(0xc14c2000,4096),(0x2000000,8192)]:u.mem_map(a,n)
 def hook(u,pc,n,_):
  if pc==0x3055f8:
   assert u.reg_read(UC_ARM_REG_LR)==0x2628c;trace.append('return');return
  if pc==0x2629c:trace.append('conditional');return
  if pc==0x26c40:
   assert u.reg_read(UC_ARM_REG_R0)==sym['plus_load'] and u.reg_read(UC_ARM_REG_R2)==4
   posts.append(pc)
   # Force caller-saved registers and condition flags to vary across the OS call.
   for j in (1,2,3,12):u.reg_write(UC_ARM_REG_R0+j,0xdead0000+j)
   u.reg_write(UC_ARM_REG_CPSR,u.reg_read(UC_ARM_REG_CPSR)^0xf8000000)
   u.reg_write(UC_ARM_REG_R0,int(mode=='post-error'))
  elif pc==0x195974:
   regs=[u.reg_read(UC_ARM_REG_R0+i) for i in range(13)]
   assert regs==[0xabc,0xffffffff,1,sp+4,obj,*range(5,13)] and u.reg_read(UC_ARM_REG_SP)==sp
   assert u.reg_read(UC_ARM_REG_CPSR)&0xf8000000==flag
   trace.append('wait');u.mem_write(sp+4,pack(mask))
  elif pc==0x25f8c:trace.append('event')
  elif pc==0x1958c8:
   assert u.reg_read(UC_ARM_REG_R0)==0xabc and u.reg_read(UC_ARM_REG_R1)==0xfffffff6;trace.append('ack')
  u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))
 for pc in (0x3055f8,0x2629c,0x26c40,0x195974,0x25f8c,0x1958c8):u.hook_add(uc.UC_HOOK_CODE,hook,begin=pc,end=pc)
 cases=[]
 for mode in ['not-ready','ready','post-error','already-posted']:
  for flag in flags:
   for mask in masks:
    trace=[];posts=[];u.mem_write(obj,pack(0xabc));u.mem_write(sp,pack(100)+pack(0));u.mem_write(0xc14c21dc,pack(int(mode=='already-posted'))+pack(0))
    for a in (0xc14010cc,0xc14010d0,0xc1409898):u.mem_write(a,pack(int(mode!='not-ready')))
    u.reg_write(UC_ARM_REG_SP,sp);u.reg_write(UC_ARM_REG_CPSR,(u.reg_read(UC_ARM_REG_CPSR)&0x07ffffff)|flag)
    for i,v in enumerate([100,0xffffffff,0x99,sp+4,obj,*range(5,13)]):u.reg_write(UC_ARM_REG_R0+i,v)
    u.emu_start(0x26288,0x262ac,count=2000)
    assert u.reg_read(UC_ARM_REG_PC)==0x262ac and u.reg_read(UC_ARM_REG_SP)==sp
    assert trace==['return','wait']+(['conditional','event','ack'] if mask&9 else [])
    assert len(posts)==int(name=='trial' and mode in ('ready','post-error'))
    assert u.mem_read(0xc14c21dc,4)==pack(int(mode=='already-posted' or (name=='trial' and mode=='ready')))
    cases.append([mode,flag,mask,trace])
 result[name]=cases
assert result['stock']==result['trial'];print('pairs',len(cases),'conditional',sum('event' in row[-1] for row in cases))
(p/'caller-check31.json').write_text(json.dumps(dict(stock=meta['base'],trial=meta['candidate'],cases=cases,scope='injected wait result; conditional block reachability only, services mocked'),indent=2))
