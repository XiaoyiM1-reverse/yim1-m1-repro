"""Synthetic settings page, actual installed dispatch and queued OSD draws."""
from jobs31 import *
if not __debug__:raise RuntimeError('assertions required')
def settings(u,events,late=False):
 jobs(u,events)
 def rd(a):return int.from_bytes(u.mem_read(a,4),'little')
 fb=0x1800000;size=720*480;blank=b'\x18'*size;guard=b'\xa5'*64
 page=0x1d00000;msg=page+128;outer=msg+64;inner=outer+32
 u.mem_write(fb-64,guard+blank+guard);u.lab_ms=2000
 for a,x in [(0xc09bc0dc,page),(page,0xb00),(0x416d5b40,0x32),(0x416d6b24,5),(0x416d6acc,3),(0x416d6ad0,fb+0x40000000)]:u.mem_write(a,pack(x))
 hooks={sym['plane_word']:'plane',mapped(0x4b5b8):'flush',sym['osd_request']:'request',0x15f8798:'ui-enabled',0x15ed2d0:'background',rd(sym['g_orig_global_msg']):'fallthrough'}
 queue=[];calls=[];trace=deque(maxlen=10)
 def intercept(u,pc,n,_):
  name=hooks[pc];a=u.reg_read(UC_ARM_REG_R0);calls.append(name);ret=0
  if name=='plane':assert a==3;ret=fb//4
  if name=='request':queue.append((rd(a),rd(a+4)))
  if name=='ui-enabled':ret=1
  if name=='background':u.mem_write(fb,blank)
  if name=='fallthrough':ret=1
  u.reg_write(UC_ARM_REG_R0,ret);u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))
 for h in hooks:u.hook_add(uc.UC_HOOK_CODE,intercept,begin=h,end=h)
 u.hook_add(uc.UC_HOOK_BLOCK,lambda u,a,n,_:trace.append(hex(a)))
 def invoke(a,*args):
  for i,v in enumerate(args):u.reg_write(UC_ARM_REG_R0+i,v)
  u.reg_write(UC_ARM_REG_LR,0x1f10000)
  try:u.emu_start(a,0x1f10000,count=6000000);assert u.reg_read(UC_ARM_REG_PC)==0x1f10000 and u.reg_read(UC_ARM_REG_SP)==0x1f00000
  except Exception:print(hex(a),list(trace),calls[-5:]);raise
  assert u.mem_read(fb-64,64)==u.mem_read(fb+size,64)==guard
 def render():
  assert queue==[(sym['ext_osd_draw_cb'],15)],queue
  invoke(*queue.pop());assert not queue
  return bytes(u.mem_read(fb,size))
 def tap(x,y):
  u.lab_ms+=500
  for code in (0x400d0,0x400d1):
   u.mem_write(msg,struct.pack('<4I',0,0,code,outer));u.mem_write(outer+4,pack(inner));u.mem_write(inner+4,pack((y<<16)|x));invoke(rd(0xc09bbfd0),0,msg)
 assert rd(0xc09bbfd0)==sym['ext_global_msg']
 # Nonzero decoy at old 3.2 field catches accidental writes to the old mask.
 u.mem_write(0xc14e1250,pack(0x12345678));u.mem_write(0xc14e1244,pack(0xffffffff))
 invoke(sym['ext_tick']);assert rd(0xc14e1244)==0 and rd(0xc14e1250)==0x12345678
 entry=render();assert entry[408*720+214]==0x30 and rd(sym['g_in_settings'])==1
 assert entry[:340*720]==blank[:340*720] and entry[410*720:]==blank[410*720:]
 tap(400,375);panel=render();assert rd(sym['g_panel_open'])==1 and panel!=entry
 assert all(panel[i:i+176]==blank[i:i+176] for i in range(0,size,720))
 tap(240,30);restored=render();assert rd(sym['g_panel_open'])==rd(sym['g_need_full_restore'])==0 and restored==entry
 assert calls.count('background')==1 and 'fallthrough' not in calls
 if late:
  results=[]
  for pid in [0xa00,0x4004,None]:
   for phase in ['open','restore']:
    tap(400,375);assert rd(sym['g_panel_open'])==1
    if phase=='restore':
     assert render()==panel
     tap(240,30);assert rd(sym['g_need_full_restore'])==1
    if pid is None:u.mem_write(0xc09bc0dc,pack(0))
    else:u.mem_write(page,pack(pid))
    sentinel=bytes([0x73])*size;u.mem_write(fb,sentinel);first=len(calls)
    assert render()==sentinel and rd(sym['g_need_full_restore'])==0
    assert not set(calls[first:])&{'background','plane','flush'}
    invoke(sym['ext_tick']);assert not queue and all(rd(sym[k])==0 for k in ['g_in_settings','g_panel_open','g_need_full_restore'])
    assert bytes(u.mem_read(fb,size))==sentinel
    u.mem_write(fb,blank);u.mem_write(page,pack(0xb00));u.mem_write(0xc09bc0dc,pack(page));u.lab_ms+=500
    invoke(sym['ext_tick']);assert render()==entry
    results.append([pid,phase,'skipped stale draw and restored entry'])
  print('delayed draws',len(results));(d/'delayed-draw31.json').write_text(json.dumps(dict(module=sha(trial),cases=results,scope='ordered transitions only, mocked display'),indent=2));return
 report=dict(entry=sha(entry),panel=sha(panel),restored=sha(restored),mocks=list(hooks.values()),flushes=calls.count('flush'))
 print(report);(d/'settings31.json').write_text(json.dumps(report,indent=2))
if __name__=='__main__':test('valid',settings)
