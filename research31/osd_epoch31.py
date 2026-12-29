"""Single-flight epoch control on stock OSD queue, synthetic kernel and UI boundary."""
from osd_contract31 import b,uc,p,meta,pack,slot,mask,sem,end,hashlib,json,sys
from unicorn.arm_const import *
src=p.parents[2]/'research31';sys.path.insert(0,str(src.parent/'tools'));import cc
if not __debug__:raise RuntimeError('checks required')
state=0x2003000;deliver=0x2000800
obj=cc.build([str(src/'osd_epoch31.c')],base=0x164e800,symbols={'request31':0x5692c,'deliver31':deliver,'take31':0x198e8c,'give31':0x198d04},ram=state,ram_size=64,keep=['enter31','leave31','submit31','draw31','reconcile31'])
assert obj.bss==(state,16)
rows=[]
for cut in [0,0x5a45c,obj.sym['draw31'],deliver,0x5a464,0x5a480,0x5a4fc]:
 for arg in [1,15]:
  u=uc.Uc(uc.UC_ARCH_ARM,uc.UC_MODE_ARM);u.ctl_set_cpu_model(UC_CPU_ARM_946)
  u.mem_map(0,0xa00000,5);u.mem_write(8192,b);u.mem_map(0xc1400000,0x20000);u.mem_map(0x2000000,0x4000);u.mem_map(0x164e000,4096,5);u.mem_write(obj.base,obj.data)
  u.mem_map(0xc150e000,4096);u.mem_write(sem,pack(33));held=False;armed=False;paint=[];planes=[];blocked=False
  fail_release=False
  def rd(h):return int.from_bytes(u.mem_read(h,4),'little')
  def hook(u,pc,n,_):
   global held,armed,blocked
   if armed and pc==cut:armed=False;u.emu_stop();return
   if pc==cut and pc not in services:return
   a=u.reg_read(UC_ARM_REG_R0)
   if pc==0x198e8c:
    assert a==33 and u.reg_read(UC_ARM_REG_R1)==1
    if held and u.reg_read(UC_ARM_REG_R2)==0:
     u.reg_write(UC_ARM_REG_R0,0xffffffce);u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR));return
    if held:blocked=True;u.emu_stop();return
    held=True
   elif pc==0x198d04:
    assert a==33 and held
    if fail_release:
     u.reg_write(UC_ARM_REG_R0,0xffffffff);u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR));return
    held=False
   elif pc==deliver:assert held and a==rd(mask);paint.append(a)
   elif pc==0x5a320:assert held and a==rd(mask);planes.append(a)
   elif pc==0x28620:assert not held and a==1
   u.reg_write(UC_ARM_REG_R0,0);u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))
  services={0x198e8c,0x198d04,0x28620,0x5a320,0x321ff0,deliver}
  for pc in services|({cut} if cut else set()):u.hook_add(uc.UC_HOOK_CODE,hook,begin=pc,end=pc)
  def invoke(name,a=0):
   addr=obj.sym[name] if isinstance(name,str) else name
   u.reg_write(UC_ARM_REG_R0,a);u.reg_write(UC_ARM_REG_LR,end);u.reg_write(UC_ARM_REG_SP,0x2001000 if isinstance(name,str) else 0x2002800)
   u.emu_start(addr,end,count=500);return u.reg_read(UC_ARM_REG_R0)
  assert invoke('enter31')==1 and invoke('submit31',arg)==1
  assert rd(slot)==obj.sym['draw31'] and rd(slot+4)==arg and u.mem_read(slot+8,1)==bytes(1)
  if cut:
   armed=True;invoke(0x5a42c);assert not armed and held and u.reg_read(UC_ARM_REG_PC)==cut
   old=u.context_save();assert invoke('reconcile31')==0 and held and not blocked
  drained=invoke('leave31');assert drained==int(cut!=deliver)
  if drained:
   assert invoke('enter31')==2
   invoke('submit31',15);assert blocked==(cut in [0x5a464,0x5a480,0x5a4fc])
   if blocked:sender=u.context_save()
   else:assert u.reg_read(UC_ARM_REG_R0)==0
  else:assert invoke('enter31')==0
  if cut:u.context_restore(old);u.emu_start(cut,end,count=500)
  else:invoke(0x5a42c)
  assert not held and rd(slot)==0 and planes==[arg] and u.reg_read(UC_ARM_REG_PC)==end
  assert paint==([arg] if cut in (deliver,0x5a464,0x5a480,0x5a4fc) else [])
  if not drained:assert invoke('leave31') and invoke('enter31')==2
  if blocked:u.context_restore(sender);u.emu_start(0x198e8c,end,count=500)
  else:assert invoke('submit31',15)==1
  paint.clear();invoke(0x5a42c);assert paint==[15] and planes==[arg,15] and not held and rd(slot)==0
  assert invoke('submit31',arg)==1 and invoke('reconcile31')==0 and not held
  q=0x2000100;foreign=0x2000900;u.mem_write(q,pack(foreign)+pack(3)+pack(0))
  assert invoke(0x5692c,q)==1 and rd(slot)==foreign and not held
  snapshot=bytes(u.mem_read(slot,12));u.mem_write(slot+12,pack(obj.sym['draw31']))
  assert invoke('reconcile31')==0 and invoke('submit31',15)==0
  u.mem_write(slot+12,pack(0));held=True
  assert invoke('reconcile31')==0 and held and invoke('submit31',15)==0
  held=False;fail_release=True
  assert invoke('reconcile31')==0 and held and invoke('submit31',15)==0
  fail_release=False # simulated external lock recovery
  held=False;assert invoke('reconcile31')==1 and not held and invoke('reconcile31')==0
  assert u.mem_read(slot,12)==snapshot
  u.hook_add(uc.UC_HOOK_CODE,hook,begin=foreign,end=foreign);invoke(0x5a42c)
  assert planes[-1]==3 and rd(slot)==0 and not held
  paint.clear();assert invoke('submit31',arg)==1;invoke(0x5a42c);assert paint==[arg] and planes[-1]==arg and not held
  rows.append(dict(cut=hex(cut),arg=arg,blocked=blocked,drained=drained,reclaimed=True))
print('cases',len(rows),'blocked',sum(r['blocked'] for r in rows));(p/'osd-epoch31.json').write_text(json.dumps(dict(firmware=meta['candidate'],code=hashlib.sha256(obj.data).hexdigest(),cases=rows,scope='manual lock handoff and external lock recovery, single UI producer, explicit reconciliation after overwrite'),indent=2))
