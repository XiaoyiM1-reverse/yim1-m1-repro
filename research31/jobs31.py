"""Run queued log task and installed USB selector; all storage is virtual."""
from tick31 import *
if not __debug__:raise RuntimeError('checks required')
def jobs(u,events):
 tick(u,events)
 def rd(key):return int.from_bytes(u.mem_read(sym[key],4),'little')
 assert u.lab_queue[2:]==[sym['ext_log_flush_worker']] and rd('g_extlog_flushing')==1
 storage=[]
 def io(u,pc,size,_):
  h,b,n,w=[u.reg_read(UC_ARM_REG_R0+i) for i in range(4)]
  assert h==u.lab_log_handle
  if pc==sym['file_seek']:
   assert b==0 and u.mem_read(h+4,4)==pack(len(u.lab_sd));u.mem_write(n,pack(0));storage.append('seek')
  else:
   assert 0<n<=4096 and storage[-1]=='seek';u.lab_sd+=bytes(u.mem_read(b,n));u.mem_write(w,pack(0)+pack(n));storage.append('write')
  u.reg_write(UC_ARM_REG_R0,0);u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))
 for key in ['file_seek','api_write']:
  h=sym[key];u.hook_add(uc.UC_HOOK_CODE,io,begin=h,end=h)
 def invoke(start,end=0x1f10000):
  u.reg_write(UC_ARM_REG_LR,end);u.reg_write(UC_ARM_REG_R0,0x1e00000);u.emu_start(start,end,count=120000)
  assert u.reg_read(UC_ARM_REG_PC)==end and u.reg_read(UC_ARM_REG_SP)==0x1f00000
 u.lab_sd=b'previous\r\n';invoke(u.lab_queue[2]);assert storage==['seek','write'] and not u.lab_log_handle
 assert u.lab_sd.startswith(b'previous\r\n') and len(u.lab_sd)-10==rd('g_extlog_flushed')==rd('g_extlog_len')
 assert all(rd(k)==0 for k in ('g_extlog_flushing','g_extlog_dirty','g_extlog_urgent'))
 assert all(tag in u.lab_sd for tag in [b'EXT_BEGIN',b'AUTHOR_READY',b'HOOKS_INSTALLED',b'EXT_TICK'])
 pc=mapped(0xb1958);op=int.from_bytes(u.mem_read(pc,4),'little');assert op>>24==0xeb and pc+8+(op&0xffffff)*4==sym['usb_sel_v']
 outputs=[]
 for orig in [0,4]:
  for mode,want in enumerate([orig,3,1,1]):
   u.mem_write(sym['dev_usb_mode'],pack(mode));u.mem_write(0x1e0000c,bytes([orig]));u.reg_write(UC_ARM_REG_R3,0x1e00000)
   invoke(pc,pc+4);got=u.reg_read(UC_ARM_REG_R0);assert got==want and u.reg_read(UC_ARM_REG_R3)==0x1e00000
   outputs.append([orig,mode,got])
 u.mem_write(sym['dev_usb_mode'],pack(0));assert rd('g_extlog_dirty')==1
 print('log bytes',len(u.lab_sd)-10,'selector',outputs)
 (d/'jobs31.json').write_text(json.dumps(dict(storage=storage,log=u.lab_sd.decode('ascii'),selector=outputs),indent=2))
if __name__=='__main__':test('valid',jobs)
