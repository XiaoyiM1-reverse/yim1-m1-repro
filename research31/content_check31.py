"""Offline-only ARM consistency experiment; no changes to the camera worker or binaries."""
from overlay_joint31 import trial,combined,offset,sha,struct,word,d,json,check,exercise
import sys
sys.path.insert(0,str(d.parents[1]/'tools'))
import cc,unicorn as uc
from unicorn.arm_const import *
if not __debug__:raise RuntimeError('assertions required')
source=d.parents[1]/'research31/compare_overlay31.c';code=cc.build([str(source)],base=0x100000,keep=['overlay_equal'])
a=0x415da000+offset;b=0x455f0000;size=len(combined)-offset;stop=0x100800
assert size==350692 and a+size==0x416a58e4 and not code.bss[1] and len(code.data)<2048
u=uc.Uc(uc.UC_ARCH_ARM,uc.UC_MODE_ARM);u.ctl_set_cpu_model(UC_CPU_ARM_946)
u.mem_map(0x100000,4096);u.mem_write(0x100000,code.data);u.mem_protect(0x100000,4096,uc.UC_PROT_READ|uc.UC_PROT_EXEC)
u.mem_map(0x200000,4096);u.mem_map(a&~4095,0x57000,uc.UC_PROT_READ);u.mem_map(b,0x56000,uc.UC_PROT_READ)
for buf in [a,b]:
 def guard(u,access,addr,n,val,_):raise AssertionError(('overread',hex(addr)))
 u.hook_add(uc.UC_HOOK_MEM_READ,guard,begin=buf+size,end=buf+size+27)
results={}
def compare(label,expected,left=a,right=b,n=size):
 for reg,v in [(UC_ARM_REG_R0,left),(UC_ARM_REG_R1,right),(UC_ARM_REG_R2,n),(UC_ARM_REG_LR,stop),(UC_ARM_REG_SP,0x200f00)]:u.reg_write(reg,v)
 u.emu_start(code.sym['overlay_equal'],stop,count=1600000)
 assert u.reg_read(UC_ARM_REG_PC)==stop and u.reg_read(UC_ARM_REG_SP)==0x200f00
 actual=u.reg_read(UC_ARM_REG_R0);assert actual==expected,(label,actual);results[label]=actual
for label,ram,card in [('old',trial,trial),('new',combined,combined),('old-new',trial,combined),('new-old',combined,trial)]:
 u.mem_write(a,bytes(ram[offset:]))
 def inspect(payload,entry):
  assert entry==0x55f61e4 and payload==card[offset:];u.mem_write(b,payload);compare(label,int(ram==card))
 assert exercise('valid',True,trial=ram,sd_image=card,inspect_loaded=inspect)['status']==0
assert len(results)==4
for j in [0,16,0x2132c,size//8*4,size-4]:
 data=bytearray(combined[offset:]);data[j]^=1;data[8:12]=bytes(4);data[8:12]=word((-check(data))&0xffffffff);assert check(data)==0
 u.mem_write(b,bytes(data));compare('changed-'+hex(j),0)
u.mem_write(b,combined[offset:]);compare('exact',1);compare('short',0,n=size-4);compare('long',0,n=size+4);compare('alias',0,right=a);compare('unaligned',0,left=a+1);compare('null',0,right=0)
assert len(results)==15
report=dict(cases=results,code=sha(code.data),size=len(code.data),trial=sha(trial),simulation=sha(combined),scope='separate ARM function; resident data provided by test; not integrated or a release')
print(report);(d/'content-check31.json').write_text(json.dumps(report,indent=2))
