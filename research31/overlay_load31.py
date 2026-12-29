"""Run the migrated Thumb file worker only. Never execute overlay code or access a device."""
from trial31 import d,trial,sha,json,struct,sym
import unicorn as uc
from unicorn.arm_const import *
if not __debug__:raise RuntimeError('checks required')
word=lambda n:struct.pack('<I',n)
entry=struct.unpack_from('<I',trial,0x15f7864-0x15da000)[0];assert entry==0x15f7a35
base=0x455f0000;offset=struct.unpack_from('<I',trial,28)[0];assert offset==0x75f00
services={sym[k]:k for k in ('file_open','file_size','file_seek','file_read','file_close','dcache_drop','icache_flush')}
def exercise(case,through_page=False,*,trial=trial,inspect_loaded=None,sd_image=None,worker=entry,observe=None):
 # Optional in-memory worker must be the one posted by the page itself.
 assert struct.unpack_from('<I',trial,0x15f7864-0x15da000)[0]==worker
 assert len(trial)==offset+350692 and trial[28:32]==word(offset)
 u=uc.Uc(uc.UC_ARCH_ARM,uc.UC_MODE_ARM);u.ctl_set_cpu_model(UC_CPU_ARM_946)
 for addr,n in [(0,0x440000),(0x15da000,0x59000),(0x415da000,0x1000),(0x416d6000,0x1000),(base,0x80000),(0xc1401000,4096),(0x2000000,0x4000)]:u.mem_map(addr,n,uc.UC_PROT_READ|uc.UC_PROT_WRITE if addr==base else uc.UC_PROT_ALL)
 u.mem_write(0x15da000,bytes(trial[:0x58600]));u.mem_write(0x415da000,bytes(trial[:32]));u.mem_write(0xc14010d0,word(int(case!='not-ready')))
 u.mem_write(base+len(trial)-offset,b'Z'*64);u.reg_write(UC_ARM_REG_SP,0x2003000);u.reg_write(UC_ARM_REG_LR,0x2000100)
 file=bytearray(trial if sd_image is None else sd_image);calls=[];reads=[];state=[0]
 if worker!=entry:
  assert through_page and sym['ext_end']<=worker<0x164ff00
  u.mem_map(0x164e000,0x2000,uc.UC_PROT_READ|uc.UC_PROT_EXEC);u.mem_write(0x164e000,bytes(trial[0x74000:offset]))
  u.mem_map(0x4164f000,0x57000,uc.UC_PROT_READ);u.mem_write(0x4164ff00,bytes(trial[offset:]))
 if sd_image is not None:assert case in ('valid','version-mismatch','content-mismatch') and len(file)==len(trial)
 if case=='header':file[16]^=1
 if case=='tail':file[-1]^=1
 if case in ('magic','size'):
  file[offset+(0 if case=='magic' else 4)]^=1
  file[offset+8:offset+12]=bytes(4);file[offset+8:offset+12]=word(-sum(t[0] for t in struct.iter_unpack('<I',file[offset:]))&0xffffffff)
 def hook(u,pc,n,_):
  name=services[pc];calls.append(name);a,b,c=[u.reg_read(UC_ARM_REG_R0+i) for i in range(3)];ret=0
  if name=='file_open':assert bytes(u.mem_read(b,12))==b'\\M1PLUS.BIN\0' and c==0;ret=int(case=='missing')
  if name=='file_size':ret=len(file)-int(case=='truncated')
  if name=='file_seek':
   state[0]=int.from_bytes(u.mem_read(a+4,4),'little');assert state[0]==offset and b==0;u.mem_write(c,word(0))
  if name=='file_read':
   assert b==base and (state[0],c) in [(0,32),(offset,len(file)-offset)]
   length=c-int(case=='short' and state[0]==offset);reads.append((state[0],length));u.mem_write(b,bytes(file[state[0]:state[0]+length]));u.mem_write(a+12,word(length));state[0]+=length
  if name=='dcache_drop':assert a==0x55f0000 and b==a+len(file)-offset-1
  u.reg_write(UC_ARM_REG_R0,ret);u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))
 for addr in services:u.hook_add(uc.UC_HOOK_CODE,hook,begin=addr,end=addr)
 page_trace=[]
 if through_page:
  # Execute the original Thumb page entry. Stop before the overlay itself.
  u.mem_map(0x55f0000,0x80000,uc.UC_PROT_READ)
  def boundary(u,pc,n,_):
   page_trace.append(hex(pc))
   if pc==0x26ca4:
    assert u.reg_read(UC_ARM_REG_R0)==worker and u.reg_read(UC_ARM_REG_R2)==4
    assert u.mem_read(u.reg_read(UC_ARM_REG_R1),4)==bytes(4)
    u.emu_stop()
   elif pc==0x15f783e:
    assert case=='valid' and u.reg_read(UC_ARM_REG_R0)==0x55f61e4
    u.emu_stop()
  for h in (0x26ca4,0x15f783e):u.hook_add(uc.UC_HOOK_CODE,boundary,begin=h,end=h)
  u.emu_start(0x15f781d,0x2000100,count=100)
  assert u.reg_read(UC_ARM_REG_PC)==0x26ca4 and u.reg_read(UC_ARM_REG_LR)==0x15f7835
  context=u.context_save();u.reg_write(UC_ARM_REG_SP,0x2002000);u.reg_write(UC_ARM_REG_LR,0x2000100)
 if observe is not None:observe(u)
 u.emu_start(worker,0x2000100,count=1800000);assert u.reg_read(UC_ARM_REG_PC)==0x2000100 and u.reg_read(UC_ARM_REG_SP)==(0x2002000 if through_page else 0x2003000)
 status=int.from_bytes(u.mem_read(0x416d6d68,4),'little');expected={'not-ready':1,'missing':2,'truncated':3,'header':3,'version-mismatch':3,'content-mismatch':5,'valid':0}.get(case,4)
 assert status==expected,(case,status,calls);assert u.mem_read(base+len(file)-offset,64)==b'Z'*64
 assert calls.count('file_close')==int(case not in ('not-ready','missing'))
 assert calls.count('icache_flush')==calls.count('dcache_drop')==int(case in ('valid','content-mismatch'))
 if case=='valid':assert u.mem_read(base,len(file)-offset)==file[offset:]
 if through_page:
  # Synchronize the two simulated views after the worker returns.
  u.mem_write(0x55f0000,bytes(u.mem_read(base,len(file)-offset)))
  u.context_restore(context);u.reg_write(UC_ARM_REG_R0,0);u.emu_start(0x15f7835,0x2000100,count=100)
  assert u.mem_read(0x416d6d64,4)==bytes(4)
  if case=='valid':assert page_trace==['0x26ca4','0x15f783e'] and u.reg_read(UC_ARM_REG_PC)==0x15f783e
  else:assert page_trace==['0x26ca4'] and u.reg_read(UC_ARM_REG_PC)==0x2000100 and u.reg_read(UC_ARM_REG_SP)==0x2003000
 if inspect_loaded is not None:
  assert through_page and case=='valid' and status==0
  inspect_loaded(bytes(u.mem_read(0x55f0000,len(file)-offset)),u.reg_read(UC_ARM_REG_R0))
 return dict(status=status,calls=calls,reads=reads,page_trace=page_trace)
if __name__=='__main__':
 cases=('not-ready','missing','truncated','header','short','tail','magic','size','valid')
 results={k:exercise(k) for k in cases};page={k:exercise(k,True) for k in cases}
 assert all(results[k]['calls']==page[k]['calls'] and results[k]['reads']==page[k]['reads'] for k in cases)
 print({k:v['page_trace'] for k,v in page.items()});(d/'overlay-load31.json').write_text(json.dumps(dict(module=sha(trial),cases=results,page=page,scope='file and scheduler mocks, stop at overlay call before execution'),indent=2))
