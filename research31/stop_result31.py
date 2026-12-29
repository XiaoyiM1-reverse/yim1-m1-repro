"""Differential stop service test, RAM-only, no change to firmware or module."""
from usb_dispatch31 import *
sys.path.insert(0,str(p.parents[1]/'tools'))
import cc
syms=dict(stop_msc31=0x30f8d8,mode_release31=0x3eae70,stream_release31=0x309ccc,ptp_cleanup31=0x2ffc40,dispatch_stop31=0x3eafb0)
obj=cc.build([str(p.parents[1]/'research31/stop_result31.c')],base=0x164e400,symbols=syms,keep=['stop_result31'])
assert not obj.bss[1] and len(obj.data)<1024
summary=[]
for mode in (4,5,8,13,18):
 for scenario in ('normal','full','transient'):
  paired=[]
  for stock in (True,False):
   u=uc.Uc(uc.UC_ARCH_ARM,uc.UC_MODE_ARM);u.ctl_set_cpu_model(UC_CPU_ARM_946)
   u.mem_map(0,0xa00000,5);u.mem_write(8192,b);u.mem_map(0xc0900000,0xd00000);u.mem_write(0xc09b0000,(p/'data31.raw').read_bytes());u.mem_map(0x2000000,8192);u.mem_map(0x164e000,4096,5);u.mem_write(obj.base,obj.data)
   for a,v in [(cur,mode),(0xc09b0624,17),(cur+8,1),(cur+12,33),(0xc159c74c,2),(0xc159c750,8 if scenario=='full' else 7)]:u.mem_write(a,pack(v))
   u.mem_write(sp-1024,b'\xaa'*1024);u.reg_write(UC_ARM_REG_R0,mode);u.reg_write(UC_ARM_REG_SP,sp);u.reg_write(UC_ARM_REG_LR,stop)
   for j in range(4,12):u.reg_write(UC_ARM_REG_R0+j,0x55550000+j)
   events=[];writes=[];rc=[]
   def hook(u,pc,n,_):
    arg=u.reg_read(UC_ARM_REG_R0)
    if pc==0x2fe6ec:
     if scenario=='transient':u.mem_write(0xc159c750,bytes([8]))
     return
    if pc==0x2fe844:
     rc.append(arg)
     if scenario=='transient':u.mem_write(0xc159c750,bytes([7]))
     return
    if pc==0x2ffc40:assert arg==2 and u.mem_read(u.reg_read(UC_ARM_REG_R1),32)==bytes(32)
    if pc in (0x3eae70,0x3eafb0,0x109bac):assert arg==mode
    events.append(hex(pc))
    if pc in (0x3eae70,0x3eafb0,0x109bac):return
    u.reg_write(UC_ARM_REG_R0,17 if pc==0x367c else 0);u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))
   for h in set(syms.values())|{0x2fe6ec,0x2fe844,0x109bac,0x42c648,0x367c,0x198e8c,0x198d04,0xa5358}:u.hook_add(uc.UC_HOOK_CODE,hook,begin=h,end=h)
   u.hook_add(uc.UC_HOOK_MEM_WRITE,lambda u,t,a,n,v,_:writes.append([hex(a),n,v]),begin=0xc0900000,end=0xc15fffff)
   u.emu_start(0x2fe16c if stock else obj.sym['stop_result31'],stop,count=5000)
   assert u.reg_read(UC_ARM_REG_PC)==stop and u.reg_read(UC_ARM_REG_SP)==sp
   assert all(u.reg_read(UC_ARM_REG_R0+j)==0x55550000+j for j in range(4,12))
   assert rc==[0 if scenario=='normal' else 0xffffffff] and events.count('0x109bac')==int(scenario=='normal')
   assert u.reg_read(UC_ARM_REG_R0)==(0 if stock else rc[0])
   paired.append(dict(mode=mode,scenario=scenario,events=events,writes=writes,inner=rc[0]))
  assert paired[0]==paired[1],paired
  summary.append(paired[0])
print('matched',len(summary),'pairs',len(obj.data),'bytes');(p/'stop-result31.json').write_text(json.dumps(dict(code=hashlib.sha256(obj.data).hexdigest(),input=hashlib.sha256(b).hexdigest(),tests=summary,scope='isolated adapter; synchronous and full dispatch only; lower service mocks'),indent=2))
