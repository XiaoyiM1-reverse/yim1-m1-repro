"""Single-machine test: L1 -> extension -> real page -> guarded file worker.
Stop at the overlay dispatch boundary. No target hardware, wireless or persistent images.
"""
from guard_test31 import ram,worker,trial,offset
from joint31 import test,uc,pack,sym,sha,d,json,image
from extensionboot31 import check
from unicorn.arm_const import *
if not __debug__:raise RuntimeError('checks required')
results={}
def exercise(u,events,*,resident=ram,posted=worker,scenarios=None):
 check(u,events)
 low=0x55f0000;view=low+0x40000000;state=0x416d6d68;end=0x1f10000
 expected=bytes(resident[offset:]);length=len(expected)
 assert u.mem_read(0x4164ff00,length)==expected and u.mem_read(0x15f7864,4)==pack(posted)
 u.mem_map(view,0x56000,uc.UC_PROT_READ|uc.UC_PROT_WRITE);u.mem_map(low,0x56000,uc.UC_PROT_READ)
 u.mem_write(view+length,b'Z'*32)
 marks=[];st=[];calls=[];cursor=0
 def io(name,a,b,c):
  nonlocal cursor
  calls.append(name)
  if name=='file_open':assert u.mem_read(b,12)==b'\\M1PLUS.BIN\0' and c==0;cursor=0
  elif name=='file_size':return len(sd)
  elif name=='file_read':
   assert b==view and (cursor,c) in ((0,32),(offset,length))
   u.mem_write(b,sd[cursor:cursor+c]);cursor+=c;u.mem_write(a+12,pack(c))
  elif name!='file_close':raise AssertionError(name)
  return 0
 u.overlay_io=io
 def pause(u,pc,n,_):marks.append(pc);u.emu_stop()
 def seek(u,pc,n,_):
  nonlocal cursor
  cursor=int.from_bytes(u.mem_read(u.reg_read(UC_ARM_REG_R0)+4,4),'little');assert cursor==offset
  calls.append('seek');u.mem_write(u.reg_read(UC_ARM_REG_R2),pack(0));u.reg_write(UC_ARM_REG_R0,0);u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))
 u.hook_add(uc.UC_HOOK_CODE,seek,begin=sym['file_seek'],end=sym['file_seek'])
 for pc in (0x26ca4,0x15f783e):boundary_hook=u.hook_add(uc.UC_HOOK_CODE,pause,begin=pc,end=pc)
 u.hook_add(uc.UC_HOOK_MEM_WRITE,lambda u,t,a,n,v,_:st.append(v),begin=state,end=state+3)
 # Exercise failures and retry without resetting page RAM or the resident module.
 if scenarios is None:scenarios=[('old-header',bytes(trial),3),('mixed',bytes(ram[:offset]+trial[offset:]),5),('retry',bytes(ram),0)]
 for case,sd,want in scenarios:
  marks.clear();st.clear();calls.clear();u.reg_write(UC_ARM_REG_LR,end)
  u.emu_start(0x15f781d,end,count=200)
  assert marks==[0x26ca4] and u.reg_read(UC_ARM_REG_R0)==posted and u.reg_read(UC_ARM_REG_LR)==0x15f7835
  ctx=u.context_save();u.reg_write(UC_ARM_REG_SP,0x1ec0000);u.reg_write(UC_ARM_REG_LR,end)
  u.emu_start(posted,end,count=1800000)
  assert u.reg_read(UC_ARM_REG_PC)==end and u.reg_read(UC_ARM_REG_SP)==0x1ec0000
  assert u.mem_read(state,4)==pack(want) and (0 not in st if want else st.count(0)==1 and st[-1]==0),(case,st)
  assert calls.count('file_close')==1 and calls.count('file_read')==(1 if want==3 else 2)
  u.mem_write(low,bytes(u.mem_read(view,length)));u.context_restore(ctx);u.reg_write(UC_ARM_REG_R0,0)
  u.emu_start(0x15f7835,end,count=100)
  if want:assert marks==[0x26ca4] and u.reg_read(UC_ARM_REG_PC)==end and u.reg_read(UC_ARM_REG_SP)==0x1f00000
  else:assert marks==[0x26ca4,0x15f783e] and u.reg_read(UC_ARM_REG_R0)==0x55f61e4 and u.mem_read(low,length)==sd[offset:]
  assert u.mem_read(view+length,32)==b'Z'*32 and u.mem_read(0x4164ff00,length)==expected
  results[case]=dict(status=st.copy(),calls=calls.copy(),boundaries=list(map(hex,marks)))
 u.hook_del(boundary_hook)
if __name__=='__main__':
 test('valid',exercise,module=ram)
 print('joint retry',results)
 (d/'guard-joint31.json').write_text(json.dumps(dict(model=sha(ram),firmware=sha(image),scope='single machine, simulated scheduler and file I/O, stop before overlay',cases=results),indent=2))
