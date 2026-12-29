"""Exercise actual linked extension with in-memory log sink and explicit queue."""
from resume31 import *
if not __debug__:raise RuntimeError('assertions required')
def check(u,events,timeout=False):
 resume(u,events)
 queued=u.lab_queue
 assert queued==[u.lab_loader['plus_load']]
 trace=deque(maxlen=15);files={};delays=[];writes=[]
 def block(u,pc,size,_):
  if not trace or trace[-1]!=hex(pc):trace.append(hex(pc))
 def log(u,pc,size,_):
  args=[u.reg_read(UC_ARM_REG_R0+i) for i in range(3)]
  if pc==sym['whole_file']:
   path=bytes(u.mem_read(args[0],64)).split(b'\0')[0].decode('ascii');assert args[2]<=65536
   files[path]=bytes(u.mem_read(args[1],args[2])).decode('ascii','replace')
  else:
   delays.append(args[0])
   if hasattr(u,'lab_delay_observer'):u.lab_delay_observer(args[0])
  u.reg_write(UC_ARM_REG_R0,int(pc==sym['whole_file']));u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))
 def record(u,access,addr,size,v,_):
  if addr&0x3fffffff<0x9b0000:writes.append((hex(addr&0x3fffffff),size,hex(v)))
 for k in ['whole_file','dly_tsk']:u.hook_add(uc.UC_HOOK_CODE,log,begin=sym[k],end=sym[k])
 u.hook_add(uc.UC_HOOK_BLOCK,block);u.hook_add(uc.UC_HOOK_MEM_WRITE,record)
 tick=0x262ac
 def target():
  op=int.from_bytes(u.mem_read(tick,4),'little');assert op>>24==0xeb
  return tick+8+4*((op&0x7fffff)-(op&0x800000))
 print('author tick',hex(target()),'LR',hex(u.reg_read(UC_ARM_REG_LR)))
 assert target()==0x15da36c
 def invoke(start):
  try:u.emu_start(start,0x1f10000,count=200000)
  finally:print('stopped',hex(u.reg_read(UC_ARM_REG_PC)),'queue',list(map(hex,queued)),'writes',len(writes),'trace',list(trace),'logs',list(files),'delays',delays[:5])
  assert u.reg_read(UC_ARM_REG_PC)==0x1f10000 and u.reg_read(UC_ARM_REG_SP)==0x1f00000
 u.lab_files=files
 invoke(sym['ext_begin'])
 assert queued==[u.lab_loader['plus_load'],sym['ext_wait_worker']]
 assert len(writes)==45 and len(set(a for a,_,_ in writes))==45
 assert {r[1] for r in json.loads((d/'init31.json').read_text())}<={a for a,_,_ in writes}
 u.reg_write(UC_ARM_REG_LR,0x1f10000);u.reg_write(UC_ARM_REG_R0,0x1e00000)
 def rd(a):return int.from_bytes(u.mem_read(a,4),'little')
 def branch(a):
  op=rd(a);assert op>>24==0xea
  return a+8+4*((op&0x7fffff)-(op&0x800000))
 original_msg=rd(0xc09bbfd0);original_pmsg=branch(0x132d64)
 assert original_msg==0x15ffb5c and rd(0x14f56c)==0xe5940008
 if timeout:u.mem_write(tick,pack(0xeb003629))
 invoke(queued[1]);print(files.get('\\EXTBOOT.LOG'))
 if timeout:
  assert len(writes)==45 and delays==[200]*50 and '[3] TIMEOUT' in files['\\EXTBOOT.LOG']
  assert rd(tick)==0xeb003629 and rd(0xc09bbfd0)==original_msg and branch(0x132d64)==original_pmsg and rd(0x14f56c)==0xe5940008
  (d/'extension-timeout31.json').write_text(json.dumps(dict(files=files,delays=delays),indent=2));return
 assert len(writes)==48 and all(rd(int(a,16))==int(v,16) and size==4 for a,size,v in writes)
 assert branch(0x132d64)==sym['ext_pmsg_v'] and branch(0x14f56c)==sym['ext_web_v']
 assert rd(sym['g_orig_global_msg'])==original_msg and rd(0xc09bbfd0)==sym['ext_global_msg']
 assert rd(sym['g_orig_pmsg'])==original_pmsg and rd(sym['g_orig_web'])==0
 assert target()==sym['ext_tick_v'] and delays==[300] and '[4] HOOKS_INSTALLED' in files['\\EXTBOOT.LOG']
 (d/'extensionboot31.json').write_text(json.dumps(dict(files=files,writes=writes,queue=queued,delays=delays),indent=2))
if __name__=='__main__':
 test('valid',check)
 test('valid',lambda u,e:check(u,e,True))
