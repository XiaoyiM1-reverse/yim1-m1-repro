"""Compare stock CPU1 request guards, never executing setup services or CPU2."""
from pathlib import Path
import sys,json,struct,hashlib,itertools
p=Path(__file__).resolve().parents[1]/'build/lab31';sys.path.insert(0,str(p.parent/'py31'))
import unicorn as uc
from unicorn.arm_const import *
if not __debug__:raise RuntimeError('checks required')
state=0xc159d1a0;sp=0x2001000;cases={};inputs={}
for version,delta in [('31',0),('32',0x5c)]:
 text=(p/('text'+version+'.raw')).read_bytes();inputs[version]=hashlib.sha256(text).hexdigest()
 if version=='31':assert (p/'trial.arm').read_bytes()[:len(text)][0x34f7e4-8192:0x350094-8192]==text[0x34f7e4-8192:0x350094-8192]
 boundaries={0x34f924+delta:'already active',0x34f91c+delta:'reference held',0x34f86c+delta:'setup present',0x34f7fc+delta:'request setup'}
 rows=[]
 for enabled,refs,ready in itertools.product([0,1],[0,1,2],[0,1]):
  u=uc.Uc(uc.UC_ARCH_ARM,uc.UC_MODE_ARM);u.ctl_set_cpu_model(UC_CPU_ARM_946)
  u.mem_map(8192,0x440000,uc.UC_PROT_READ|uc.UC_PROT_EXEC);u.mem_write(8192,text)
  u.mem_map(state&~4095,4096);u.mem_map(0x2000000,8192);u.reg_write(UC_ARM_REG_SP,sp)
  u.mem_write(state+16,struct.pack('<I',ready)+bytes([enabled,refs]));writes=[];reads=[]
  u.hook_add(uc.UC_HOOK_MEM_WRITE,lambda u,t,a,n,v,_:writes.append([a,n,v]),begin=state,end=state+31)
  u.hook_add(uc.UC_HOOK_MEM_READ,lambda u,t,a,n,v,_:reads.append([a,n]),begin=state,end=state+31)
  def stop(u,a,n,_):u.emu_stop()
  for pc in boundaries:u.hook_add(uc.UC_HOOK_CODE,stop,begin=pc,end=pc)
  u.emu_start(0x350334+delta,0x2001800,count=100)
  actual=boundaries[u.reg_read(UC_ARM_REG_PC)]
  expected='already active' if enabled else 'reference held' if refs else 'setup present' if ready else 'request setup'
  assert actual==expected,(version,actual,expected)
  assert writes==([] if enabled else [[state+21,1,refs+1]])
  assert reads==[[state+20,1]]+([] if enabled else [[state+21,1]])+([[state+16,4]] if not enabled and not refs else [])
  rows.append([enabled,refs,ready,actual])
 cases[version]=rows
assert cases['31']==cases['32']
print('matched',len(rows),'request gate combinations per image')
(p/'cpu2-request31.json').write_text(json.dumps(dict(text=inputs,rows=rows,scope='synthetic state; stopped at branch boundaries, no physical ordering conclusion'),indent=2))
