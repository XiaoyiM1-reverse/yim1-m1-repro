"""Compare CPU1 resource copy orders in one memory model. Stop before hardware start."""
from guard_test31 import ram
from joint31 import test,uc,sha,d,json,image,pack
from extensionboot31 import check
from unicorn.arm_const import *
if not __debug__:raise RuntimeError('checks required')
ref=json.loads((d/'cpu2-runtime31.json').read_text());assert sha(ram)==ref['model'] and sha(image)==ref['firmware']
source=0x440e00;dst=0xdfc90000;size=0xe6e00;desc=0xc0a020f0;stop=0x1f10000
cases={}
def experiment(u,events):
 def rd(a):return int.from_bytes(u.mem_read(a,4),'little')
 assert rd(desc+12)==dst and rd(desc+16)==0 and rd(0xc159d1b0)==0
 u.mem_map(dst-4096,0xe9000,uc.UC_PROT_READ|uc.UC_PROT_WRITE);u.mem_write(dst-32,b'Z'*(size+64))
 log=[];copies=[];handles=[]
 def service(u,pc,n,_):
  if pc==0x18db50:
   copies.append([u.reg_read(UC_ARM_REG_R0+i) for i in range(3)]);return
  if pc not in (0x5384,0x5394):assert u.reg_read(UC_ARM_REG_R0)==1
  log.append(hex(pc));u.reg_write(UC_ARM_REG_R0,0);u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))
 def attach():
  for pc in [0x42ec18,0x42cca0,0x42d2fc,0x5384,0x5394,0x18db50]:handles.append(u.hook_add(uc.UC_HOOK_CODE,service,begin=pc,end=pc))
 def detach():
  while handles:u.hook_del(handles.pop())
 def invoke(pc,end):
  ctx=u.context_save();u.reg_write(UC_ARM_REG_SP,0x1e90000);u.reg_write(UC_ARM_REG_LR,stop)
  u.emu_start(pc,end,count=1500000);assert u.reg_read(UC_ARM_REG_PC)==end,hex(u.reg_read(UC_ARM_REG_PC))
  if end==stop:assert u.reg_read(UC_ARM_REG_SP)==0x1e90000
  u.context_restore(ctx)
 assert sha(u.mem_read(source,size))==ref['original']
 if early:
  attach();invoke(0x34f7e4,0x42ebc4);detach();assert sha(u.mem_read(dst,size))==ref['original']
 check(u,events);assert sha(u.mem_read(source,size))==ref['runtime']
 attach()
 if not early:invoke(0x34f7e4,0x42ebc4)
 assert rd(desc+16)==1 and copies==[[desc+20,0x440c00,44],[dst,source,size]]
 assert log[:3]==['0x42ec18','0x42cca0','0x42d2fc']
 invoke(0x42eb68,stop);assert len(copies)==2
 digest=sha(u.mem_read(dst,size));assert digest==ref['original' if early else 'runtime']
 assert u.mem_read(dst-32,32)==u.mem_read(dst+size,32)==b'Z'*32
 detach();cases['before-init' if early else 'after-init']=dict(target=digest,source=ref['runtime'],copies=copies,services=log)
for early in (True,False):test('valid',experiment,module=ram)
assert cases['before-init']['target']!=cases['after-init']['target']
print('different targets',[(k,v['target'][:12]) for k,v in cases.items()]);(d/'cpu2-order31.json').write_text(json.dumps(dict(module=sha(ram),cases=cases,scope='two forced CPU1 orders; three configuration services and interrupt state simulated; hardware start excluded'),indent=2))
