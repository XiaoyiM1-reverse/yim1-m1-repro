"""Check two short ARM wrappers using exact non-call words and simulated callees."""
from caller_gaps31 import *
import sys,struct
sys.path.insert(0,str(p.parent/'py31'))
import unicorn as uc
from unicorn.arm_const import *
if not __debug__:raise RuntimeError('checks required')
checks=[];stop=0x1000800;data=0x1000100
for pc32,pc31,which,saved in [(0x16b5f0,0x16b5a0,1,6),(0x146920,0x146908,2,4)]:
 gap,=[g for g in gaps if g['pc32']==hex(pc32)];assert not gap['mutual'] and gap['pc31']==hex(pc31)
 pair,=[r for r in rows if r['new']==gap['target']];records=[];template=None
 for index_,buf,call,dest in [(old,a,pc32,int(pair['old'],16)),(new,mapped,pc31,int(pair['new'],16))]:
  entry=call-4*which;raw=np.frombuffer(buf[:len(index_[0])*4],'<u4');idx=(entry-8192)//4
  words=raw[idx:idx+4].copy();assert words[which]>>24==235;words[which]=0
  if template is None:template=words
  assert np.array_equal(template,words)
  hits=[va(j) for j in callsites(index_,dest) if all(raw[j-which+t]==words[t] for t in range(4) if t!=which)]
  assert hits==[call],hits
  u=uc.Uc(uc.UC_ARCH_ARM,uc.UC_MODE_ARM);u.ctl_set_cpu_model(UC_CPU_ARM_946);u.mem_map(0,0xa00000,5);u.mem_write(8192,buf);u.mem_map(0x1000000,4096)
  trace=[];writes=[];u.hook_add(uc.UC_HOOK_MEM_WRITE,lambda u,t,a,n,v,_:writes.append(a))
  for i in range(256):
   u.mem_write(data,bytes((i,0xa5,255-i)));u.reg_write(UC_ARM_REG_R5,data);u.reg_write(UC_ARM_REG_R0,0x12000000+i);u.reg_write(UC_ARM_REG_LR,stop);u.reg_write(UC_ARM_REG_SP,0x1000f00)
   u.emu_start(entry,dest,count=5);arg=u.reg_read(UC_ARM_REG_R0)
   assert u.reg_read(UC_ARM_REG_PC)==dest and u.reg_read(UC_ARM_REG_LR)==call+4 and u.reg_read(UC_ARM_REG_R0+saved)==stop
   assert arg==(0x12000000+i if which==1 else i)
   for reg in (0,1,2,3,12):u.reg_write(UC_ARM_REG_R0+reg,0xbeef0000+reg+i)
   u.emu_start(call+4,stop,count=4);ret=u.reg_read(UC_ARM_REG_R0)
   assert u.reg_read(UC_ARM_REG_PC)==stop and u.reg_read(UC_ARM_REG_SP)==0x1000f00 and ret==(255-i if which==1 else 0xbeef0000+i) and not writes
   trace.append([arg,ret])
  records.append(trace)
 assert records[0]==records[1];checks.append(dict(pc32=hex(pc32),pc31=hex(pc31),callee31=hex(dest),pairs=len(trace),trace_sha=sha(json.dumps(trace).encode())))
assert len(checks)==2;print('leaf pairs',sum(t['pairs'] for t in checks));(q/'caller-leaf31.json').write_text(json.dumps(dict(firmware=meta['candidate'],checks=checks,scope='wrapper only; synthetic clobbered registers, no callee body execution'),indent=2))
