"""Exhaust status selector, then continue wrapper to next unknown MMIO in isolated ARM RAM."""
from overlay_callers31 import p,q,a,b,mapped,meta,sha,json
import sys,collections,itertools,struct
sys.path.insert(0,str(p.parent/'py31'))
import unicorn as uc
from unicorn.arm_const import *
if not __debug__:raise RuntimeError('checks required')
follow='--follow' in sys.argv
sp=0x2001000;end=0x2001800;obj=0x2002100;reports=[]
for v,text,entry,selector in [('31',mapped[:len(b)],0x37fcc,0x21bb48),('32',a,0x38014,0x21bb88)]:
 u=uc.Uc(uc.UC_ARCH_ARM,uc.UC_MODE_ARM);u.ctl_set_cpu_model(UC_CPU_ARM_946);u.mem_map(0,0xa00000,5);u.mem_write(8192,text);u.mem_map(0x2000000,0x3000);u.mem_map(0xc0900000,0xd00000);u.mem_write(0xc09b0000,(p/('data'+v+'.raw')).read_bytes()[:0x52e50]);rows=[]
 def read(u,off,n,_):
  if off!=4 or n!=4:stop.append(('read',hex(0x30190000+off),n));u.emu_stop();return 0
  reads.append(off);return word
 def invalid(u,t,h,n,val,_):stop.append(('unmapped',hex(h),n));return False
 def write(u,t,h,n,val,_):
  if not (sp-2048<=h<h+n<=sp or obj<=h<h+n<=obj+160):
   if follow and h in (0xc09b0608,0xc14010f4) and n==4:
    assert len(history)<32
    history.append((hex(h),val));restore.append((h,bytes(u.mem_read(h,n))));return
   if not follow:assert h in (0xc09b0608,0xc14010f4) and n==4
   restore.append((h,bytes(u.mem_read(h,n))));stop.append(('write',hex(h),n,val));u.emu_stop()
 u.mmio_map(0x30190000,4096,read,None,None,None);u.hook_add(uc.UC_HOOK_MEM_INVALID,invalid);u.hook_add(uc.UC_HOOK_MEM_WRITE,write)
 for prior,code,extra in itertools.product((0,100),range(8),range(2)):
  u.mem_write(0xc14010f4,struct.pack('<I',prior))
  history=[];restore=[];word=code<<12|extra<<21;stop=[];reads=[];u.reg_write(UC_ARM_REG_SP,sp);u.reg_write(UC_ARM_REG_LR,end)
  u.emu_start(selector,end,count=32);expected=(1+extra if code==3 else code if code in (0,4) else 3)
  assert u.reg_read(UC_ARM_REG_PC)==end and u.reg_read(UC_ARM_REG_R0)==expected and len(reads)==1+(code==3) and not stop
  reads.clear();u.mem_write(obj-32,b'\xa5'*224);u.mem_write(sp-2048,bytes(2048));u.reg_write(UC_ARM_REG_LR,end)
  for j,x in enumerate([obj,4,1,1]+[0]*9):u.reg_write(UC_ARM_REG_R0+j,x)
  divides=[];return_pc=0x18e974 if v=='31' else 0x18e9b0
  def divzero(u,pc,n,_):
   assert u.reg_read(UC_ARM_REG_R0)==0
   divides.append((u.reg_read(UC_ARM_REG_LR),u.reg_read(UC_ARM_REG_R1)))
  def caller(u,pc,n,_):
   if not code and not extra and not prior:print('division origin',v,hex(u.reg_read(UC_ARM_REG_LR)),u.reg_read(UC_ARM_REG_R0),u.reg_read(UC_ARM_REG_R1))
  calltoken=u.hook_add(uc.UC_HOOK_CODE,caller,begin=return_pc-8,end=return_pc-8)
  tok=u.hook_add(uc.UC_HOOK_CODE,divzero,begin=0xf6ac,end=0xf6ac)
  try:u.emu_start(entry,end,count=50000)
  except uc.UcError as exc:
   if not stop or stop[0][0]!='unmapped' or exc.errno not in (uc.UC_ERR_READ_UNMAPPED,uc.UC_ERR_WRITE_UNMAPPED):raise
  pc=u.reg_read(UC_ARM_REG_PC);assert (pc==end and not stop) or len(stop)==1,(v,word,hex(pc))
  assert u.mem_read(obj-32,32)==u.mem_read(obj+160,32)==b'\xa5'*32
  for addr,value in reversed(restore):u.mem_write(addr,value)
  u.hook_del(tok);u.hook_del(calltoken)
  if follow:
   assert history and reads and pc==0xf6d4 and len(divides)==1 and divides[0][0]==return_pc
   assert stop==[('write','0xc14e06ec',4,return_pc)] and u.mem_read(u.reg_read(UC_ARM_REG_SP),4)==struct.pack('<I',return_pc)
   stop=[('divide-zero','0xc14e06ec',4,divides[0][1])]
   if not code and not extra:print(v,prior,history,stop,hex(pc))
  else:
   assert stop and stop[0][0]=='write' and reads
   assert stop[0][1]==('0xc09b0608' if prior else '0xc14010f4')
  rows.append(dict(prior=prior,word=word,selector=expected,reads=len(reads),stop=stop,depth=sp-u.reg_read(UC_ARM_REG_SP),result=u.reg_read(UC_ARM_REG_R0) if pc==end else None,digest=sha(u.mem_read(obj,160))))
  if follow:rows[-1]['history']=history
 reports.append(rows);print(v,collections.Counter(str((r['stop'],r['depth'],r['result'])) for r in rows))
assert reports[0]==reports[1],[(l,r) for l,r in zip(*reports) if l!=r][:1]
(q/('service-follow31.json' if follow else 'service-mmio31.json')).write_text(json.dumps(dict(firmware=meta['candidate'],rows=reports[0],scope='synthetic stable status; stops before unmodeled service or RAM write; not device verification'),indent=2))
