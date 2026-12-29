"""Playback UI harness after 3.1 joint boot; no radios, physical media or real OS threads."""
from jobs31 import *
if not __debug__:raise RuntimeError('assertions required')
def playback(u,events):
 jobs(u,events)
 u.lab_ms=2000;u.mem_write(sym['dev_usb_mode'],pack(0))
 def rd(a):return int.from_bytes(u.mem_read(a,4),'little')
 plane=0x1800000;size=720*480;clear=b'\x18'*size;guard=b'\xa5'*32
 u.mem_write(plane-32,guard+clear+guard)
 page=0x1d00000;msg=page+128;outer=msg+64;inner=outer+32
 u.mem_write(0xc09bc0dc,pack(page));u.mem_write(page,pack(0x4004));u.mem_write(0xc14038d4,b'100YICAM')
 hooks={mapped(0x51e28):'plane',mapped(0x4b5b8):'flush',mapped(0x14d730):'show',0x15e75ac:'prepare',mapped(0x56984):'request',mapped(0x15fb60):'name',0x160b500:'switch',0x160b510:'ack',sym['mta_start_scan']:'scan',sym['mta_stop']:'stop',0x15f781c:'enter',0x15f7874:'draw',0x15f78f8:'msg',0x15f7988:'exit'}
 assert None not in hooks and len(hooks)==14
 depth=0;calls=[];queue=[];trace=deque(maxlen=10)
 def intercept(u,pc,n,data):
  nonlocal depth
  a,b=u.reg_read(UC_ARM_REG_R0),u.reg_read(UC_ARM_REG_R1);name=hooks[pc]
  if name=='request' and getattr(u,'lab_native_request',False):return
  calls.append([name,a,b]);ret=0
  if hasattr(u,'lab_transfer_observer'):u.lab_transfer_observer(name)
  if name=='plane':assert a==1;ret=plane//4
  if name=='flush':depth+=1 if a else -1;assert depth>=0
  if name=='request':queue.append((rd(a),rd(a+4)))
  if name=='name':u.mem_write(a,b'P8190030.JPG\0')
  u.reg_write(UC_ARM_REG_R0,ret);u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))
 for h in hooks:u.hook_add(uc.UC_HOOK_CODE,intercept,begin=h,end=h)
 u.hook_add(uc.UC_HOOK_BLOCK,lambda u,a,n,_:trace.append(hex(a)))
 def invoke(a,*args):
  for k,arg in enumerate(args):u.reg_write(UC_ARM_REG_R0+k,arg)
  u.reg_write(UC_ARM_REG_LR,0x1f10000)
  try:u.emu_start(a,0x1f10000,count=6000000);assert u.reg_read(UC_ARM_REG_PC)==0x1f10000 and u.reg_read(UC_ARM_REG_SP)==0x1f00000 and depth==0
  except Exception:print(hex(a),list(trace),calls[-6:]);raise
  assert u.mem_read(plane-32,32)==u.mem_read(plane+size,32)==guard
 enter,draw,message,leave=[rd(h) for h in [0x15dc7fc,0x15dc7f4,0x15dc7f8,0x15dc800]]
 def tap(code,x,y):
  u.mem_write(msg,struct.pack('<4I',0,0,code,outer));u.mem_write(outer+4,pack(inner));u.mem_write(inner+4,pack(y<<16|x));u.mem_write(0xc142459c,pack(1));u.mem_write(0xc1424624,pack(y<<16|x));invoke(message,0,msg)
 invoke(enter);assert rd(sym['g_pb_mode'])==1 and rd(0x416d6d64)==0 and not any(c[0]=='enter' for c in calls)
 invoke(draw,15);chooser=bytes(u.mem_read(plane,size));assert chooser[:276*720]==clear[:276*720] and size-chooser.count(24)>50000
 if hasattr(u,'lab_native_epoch'):u.lab_native_epoch(invoke,draw,plane,size)
 u.lab_ms+=500;queue.clear();tap(0x400d0,380,390);tap(0x400d1,380,390)
 if hasattr(u,'lab_retry_tap'):u.lab_retry_tap('scan',tap,380)
 print('scan',rd(sym['g_pb_mode']),calls[-5:],queue)
 assert rd(sym['g_pb_mode'])==2 and any(c[0]=='scan' for c in calls)
 if hasattr(u,'lab_epoch_transition'):u.lab_epoch_transition('scan',invoke,tap,enter,leave,draw)
 if hasattr(u,'lab_native_epoch'):u.lab_consume('scan',invoke)
 else:assert any(a==draw for a,b in queue)
 if hasattr(u,'lab_osd_probe'):u.lab_osd_probe(invoke,draw,plane,size)
 for a,b in list(queue):invoke(a,b)
 picker=bytes(u.mem_read(plane,size));assert picker!=chooser and picker!=clear
 u.lab_ms+=500;tap(0x400d1,530,430)
 assert any(c[0]=='switch' and c[2]==0xa00 for c in calls) and bytes(u.mem_read(plane,size))==clear
 invoke(leave);assert rd(sym['g_pb_mode'])==0
 u.lab_ms+=500;calls.clear();queue.clear();invoke(enter);invoke(draw,15)
 u.lab_ms+=500;tap(0x400d1,140,390)
 if hasattr(u,'lab_retry_tap'):u.lab_retry_tap('enter',tap,140)
 assert rd(sym['g_pb_mode'])==3 and any(c[0]=='enter' for c in calls)
 if hasattr(u,'lab_epoch_transition'):u.lab_epoch_transition('enter',invoke,tap,enter,leave,draw)
 if hasattr(u,'lab_native_epoch'):u.lab_consume('enter',invoke)
 for a,b in list(queue):invoke(a,b)
 assert any(c[0]=='draw' for c in calls)
 invoke(leave);assert any(c[0]=='exit' for c in calls) and rd(sym['g_pb_mode'])==0
 report=dict(overlay_dispatch=[c[0] for c in calls if c[0] in ('enter','draw','exit')],chooser_pixels=size-chooser.count(24),picker_pixels=size-picker.count(24),chooser=sha(chooser),picker=sha(picker),depth=depth,mocks=list(hooks.values()))
 print(report);(d/'playback31.json').write_text(json.dumps(report,indent=2))
if __name__=='__main__':test('valid',playback)
