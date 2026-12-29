"""Run loader through both entry veneers on shared memory. No device access."""
from trial31 import trial,d,sym,sha,struct,json
import unicorn as uc,ctypes
from unicorn.arm_const import *
import sys
sys.path.insert(0,str(d.parents[1]/'tools'))
import m1codec as mc
if not __debug__:raise RuntimeError('assertions required')
image=(d/'31-l1.NOT-FOR-FLASH.img').read_bytes();assert sha(image)=='da94bd50708924e014e32751cc217bc75e28a5fc983f23b4c92f334de479b15b'
fw=mc.Firmware(image);symbols=json.loads((d/'symbols.json').read_text())
segments=[]
for va,off,n,sz in [(8192,8192,0x2f91f7,0x43d410),(0x43f800,0x2fb800,0x3eef86,0x57061c),(0x9b0000,0x6ea800,0x1c830,0x52e50)]:
 segments.append((va,mc.decode(mc.parse(fw.rec('MAIN').body[off:off+n])[0],limit=sz)))
pack=lambda n:struct.pack('<I',n)
def test(case,continuation=None,*,module=None,prepare=None,decoded=None,loader_symbols=None):
 assert (decoded is None)==(loader_symbols is None)
 active=symbols if loader_symbols is None else loader_symbols
 assert all(active[k]==v for k,v in symbols.items() if k not in ('hook_tick','plus_load'))
 assert set(active)==set(symbols)
 buf=ctypes.create_string_buffer(0x2000000);u=uc.Uc(uc.UC_ARCH_ARM,uc.UC_MODE_ARM);u.ctl_set_cpu_model(UC_CPU_ARM_946)
 for start in [0,0x40000000,0xc0000000]:u.mem_map_ptr(start,len(buf),uc.UC_PROT_ALL,ctypes.addressof(buf))
 for a,b in (segments if decoded is None else decoded):u.mem_write(a,b)
 u.lab_loader=active
 if prepare is not None:prepare(u)
 for a in [0xc14010cc,0xc14010d0,0xc1409898]:u.mem_write(a,pack(1))
 u.mem_write(0xc09c1c55,b'\0');u.reg_write(UC_ARM_REG_SP,0x1f00000);u.reg_write(UC_ARM_REG_R4,0x1e00000);u.mem_write(0x1e00000,pack(123))
 pending=[];events=[];file=bytearray(trial if module is None else module)
 assert len(file)==len(trial)
 if case=='tail-corrupt':file[-1]^=1
 if case=='old':file[24:28]=b'2-f2';file[20:24]=bytes(4);file[20:24]=pack(-sum(i for i, in struct.iter_unpack('<I',file))&0xffffffff)
 stubs={a:n for n,a in symbols.items() if n.startswith(('file_','dcache_','icache_','work_'))}
 def trap(u,pc,size,_):
  a=pc&0x3fffffff
  if a in (0x1632604,0x15da024,0x160b12c,0x15dc848,0x160b19c):
   events.append(hex(pc))
   if a==0x160b19c:
    assert u.mem_read(0x416b0000,0x21a50)==file[0x1610b8c-0x15da000:0x1610b8c-0x15da000+0x21a50]
    assert u.mem_read(0x416d3000,0x4000)==bytes(0x4000)
    if events.count(hex(pc))==1:u.emu_stop()
   return
  k=stubs[a];events.append(k);args=[u.reg_read(UC_ARM_REG_R0+j) for j in range(3)];ret=0
  if k=='work_post':pending.append(args[0]);assert args[2]==4
  if k.startswith('file_') and hasattr(u,'overlay_io'):
   ret=u.overlay_io(k,*args)
   u.reg_write(UC_ARM_REG_R0,ret);u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR));return
  if k=='file_open':
   name=bytes(u.mem_read(args[1],32)).split(b'\0')[0]
   if name==b'\\EXT.LOG':
    assert args[2]==3 and hasattr(u,'lab_sd');ret=int(u.lab_sd is None)
    if not ret:u.lab_log_handle=args[0]
   else:assert name==b'\\M1PLUS.BIN' and args[2]==0
  if k=='file_size':ret=len(u.lab_sd) if args[0]==getattr(u,'lab_log_handle',None) else len(file)
  if k=='file_close' and args[0]==getattr(u,'lab_log_handle',None):u.lab_log_handle=None
  if k=='file_read':
   assert args[1:]==[0x415da000,len(file)];u.mem_write(args[1],bytes(file));u.mem_write(args[0]+12,pack(len(file)))
  u.reg_write(UC_ARM_REG_R0,ret);u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))
 u.mem_write(0x416d3000,b'\xa5'*0x4000)
 for a in list(stubs)+[0x1632604,0x15da024,0x160b12c,0x15dc848,0x160b19c]:
  for alias in [0,0xc0000000]:u.hook_add(uc.UC_HOOK_CODE,trap,begin=a+alias,end=a+alias)
 u.emu_start(0x26288,0x2628c,count=2000);assert pending==[active['plus_load']] and u.reg_read(UC_ARM_REG_R0)==123
 u.reg_write(UC_ARM_REG_LR,0x1f10000);u.emu_start(pending[0],0x1f10000,count=3000000);pc=u.reg_read(UC_ARM_REG_PC)
 print(case,hex(pc),events)
 assert u.mem_read(0xc15da000,len(file))==file
 assert pc==(0x160b19c if case=='valid' else 0x1f10000)
 assert (u.mem_read(0x26288,4)==pack(0xeb0b7cd8))==(case=='valid')
 if case=='valid':assert events[-8:]==['0xc1632604','dcache_drop','0xc15da024','dcache_drop','0x160b12c','0x15dc848','dcache_drop','0x160b19c']
 else:assert not any(k.startswith('0x') for k in events)
 if case=='valid' and continuation:
  u.lab_queue=pending
  continuation(u,events)
 return events
if __name__=='__main__':
 results={k:test(k) for k in ['old','tail-corrupt','valid']};(d/'joint31.json').write_text(json.dumps(results,indent=2))
