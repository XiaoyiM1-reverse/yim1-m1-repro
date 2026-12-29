"""Run original display wrappers through mask dispatch and rectangle conversion."""
from overlay_callers31 import a,b,mapped,q,meta,sha,json
import sys,struct,itertools
sys.path.insert(0,str(q.parents[1]/'py31'))
import unicorn as uc
from unicorn.arm_const import *
if not __debug__:raise RuntimeError('assertions required')
sp=0x2001000;end=0x2001800;mask=0xc1417dc8;reports=[]
for buf,show,rect,plane in [(a,0x14d730,0x14c108,0x51e28),(mapped[:len(b)],0x14d6ec,0x14c0c4,0x51ddc)]:
 u=uc.Uc(uc.UC_ARCH_ARM,uc.UC_MODE_ARM);u.ctl_set_cpu_model(UC_CPU_ARM_946);u.mem_map(0,0x440000,5);u.mem_write(8192,buf);u.mem_map(0x2000000,8192);u.mem_map(mask&~4095,4096)
 flag=struct.unpack_from('<I',buf,0x3451c-8192+(0x48 if plane==0x51e28 else 0))[0]
 assert flag==(0xc150b2bc if plane==0x51e28 else 0xc150b2b0),hex(flag)
 reads=[];u.hook_add(uc.UC_HOOK_MEM_READ,lambda u,t,a,n,v,_:reads.append((a,n)),begin=0xc150b000,end=0xc150bfff)
 u.mem_map(flag&~4095,4096);rows=[];calls=[]
 for value,layer in itertools.product((0,1,255),range(10)):
  u.mem_write(flag,bytes([value]));u.reg_write(UC_ARM_REG_SP,sp);u.reg_write(UC_ARM_REG_LR,end);u.reg_write(UC_ARM_REG_R0,layer)
  reads.clear();u.emu_start(plane,end,count=64)
  assert reads==([(flag,1)] if 1<=layer<=8 else [])
  assert u.reg_read(UC_ARM_REG_PC)==end and u.reg_read(UC_ARM_REG_SP)==sp
  assert u.reg_read(UC_ARM_REG_R0)==(0xc86000+(layer-1)*0x19200 if 1<=layer<=8 else 0)
  assert u.mem_read(flag,1)==bytes([value])
 def hook(u,pc,n,_):
  x,y,z=[u.reg_read(UC_ARM_REG_R0+j) for j in range(3)]
  if pc==plane:calls.append(('plane',x));return
  elif pc==0x10870:calls.append(('rect',*struct.unpack('<4H',u.mem_read(x,8)),y,z));ret=result
  else:calls.append(('show',x,y));ret=result
  u.reg_write(UC_ARM_REG_R0,ret);u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))
 for h in (plane,0x10870,0x1086c):u.hook_add(uc.UC_HOOK_CODE,hook,begin=h,end=h)
 u.ctl_flush_tb() # selector ran before code hooks were installed
 def run(entry,layer,x,y,w,h,color,bits):
  calls.clear();u.mem_write(mask,struct.pack('<I',bits));u.mem_write(sp-128,b'\xa5'*128+struct.pack('<II',h,color));u.reg_write(UC_ARM_REG_SP,sp);u.reg_write(UC_ARM_REG_LR,end)
  for j,v in enumerate((layer,x,y,w,0x1234,0x5678)):u.reg_write(UC_ARM_REG_R0+j,v)
  u.emu_start(entry,end,count=1000);ret=u.reg_read(UC_ARM_REG_R0)
  assert u.reg_read(UC_ARM_REG_PC)==end and u.reg_read(UC_ARM_REG_SP)==sp and u.reg_read(UC_ARM_REG_R4)==0x1234 and u.reg_read(UC_ARM_REG_R5)==0x5678
  assert u.mem_read(sp-128,48)==b'\xa5'*48 and u.mem_read(mask,4)==struct.pack('<I',bits)
  valid=1<=layer<=8;enabled=valid and bool(bits&(1<<(layer-1)))
  if entry==show:
   want=[('plane',layer),('show',(x+20)&255,0xc86000+(layer-1)*0x19200)] if valid else []
  else:
   want=[('plane',layer),('rect',x,y,(x+w-1)&65535,(y+h-1)&65535,(color+20)&255,0xc86000+(layer-1)*0x19200)] if enabled else []
  assert calls==want,(hex(entry),layer,bits,calls,want)
  # Disabled rectangle layers return success without issuing a display command.
  assert ret==(0 if (want and result!=0xffffffff) or (entry==rect and not want) else 0xffffffff),(layer,bits,calls,result,ret)
  rows.append((layer,bits,result,ret,calls.copy()))
 for layer,bits,result in itertools.product(range(10),(0,1,2,4,8,16,32,64,128,255),(0,1,0xffffffff)):
  for color in (0,235,236,255):run(show,layer,color,0,0,0,0,bits)
  for x,y,w,h,color in [(0,0,1,1,235),(719,479,2,2,236),(0,0,0,0,255),(65535,0,0xffff,0x8000,0)]:run(rect,layer,x,y,w,h,color,bits)
 reports.append(rows)
assert reports[0]==reports[1];report=dict(firmware=meta['candidate'],pairs=len(rows),service_calls=sum(bool(r[-1]) for r in rows),trace=sha(json.dumps(rows).encode()),lookup_pairs=30,scope='ARM stock wrappers including plane lookup; final display primitives mocked; no hardware or clipping claims');print(report);(q/'display-layers31.json').write_text(json.dumps(report,indent=2))
