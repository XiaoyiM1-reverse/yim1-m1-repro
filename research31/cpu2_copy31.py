"""Exercise stock CPU1 header and copy path. Destination is non-executable; no CPU2 start."""
from pathlib import Path
import sys,struct,json,hashlib
p=Path(__file__).resolve().parents[1]/'build/lab31';sys.path.insert(0,str(p.parent/'py31'))
import unicorn as uc
from unicorn.arm_const import *
if not __debug__:raise RuntimeError('checks required')
sha=lambda b:hashlib.sha256(b).hexdigest();report=json.loads((p/'cpu2-runtime31.json').read_text());records=(p.parents[1]/'out/7_3.2+增强版/M1PLUS.BIN').read_bytes();dst=0xdfc90000;size=0xe6e00;desc=0xc0a020f0
results={}
for v,shift in [('31',0),('32',40)]:
 data=(p/('data'+v+'.raw')).read_bytes();ro=(p/('rodata'+v+'.raw')).read_bytes();text=(p/('text'+v+'.raw')).read_bytes()
 if v=='31':
  mapped=(p/'trial.arm').read_bytes();assert sha(mapped)==json.loads((p/'mapped.json').read_text())['trial_mapped_sha256'];text=mapped[:0x43d410];ro=mapped[0x43f800-8192:]
 for case in ['stock','initialized','bad-header','already-loaded']:
  u=uc.Uc(uc.UC_ARCH_ARM,uc.UC_MODE_ARM);u.ctl_set_cpu_model(UC_CPU_ARM_946)
  for start,length,perm in [(0x2000,0x43e000,5),(0x440000,0x130000,1),(0xc09b0000,0x53000,3),(dst-4096,0xe9000,3),(0x2000000,0x2000,3)]:u.mem_map(start,length,perm)
  u.mem_write(8192,text);u.mem_write(0x440000,ro[0x800:0x128400]);u.mem_write(0xc09b0000,data)
  assert u.mem_read(0x440c00,4)==b'@PDI' and sha(u.mem_read(0x440e00,size))==report['original']
  if case=='initialized':
   for j in range(42):
    addr,old,mask,new=struct.unpack_from('<4I',records,0x1610344-0x15da000+j*16)
    assert u.mem_read(addr,4)==struct.pack('<I',old);u.mem_write(addr,struct.pack('<I',new))
  if case=='bad-header':u.mem_write(0x440c00,b'!')
  if case=='already-loaded':u.mem_write(desc+16,b'\x01')
  u.mem_write(dst-32,b'Z'*(size+64));sp=0x2001000;ret=0x2001800
  u.reg_write(UC_ARM_REG_SP,sp);u.reg_write(UC_ARM_REG_LR,ret);calls=[]
  def record(u,h,n,_):calls.append([u.reg_read(UC_ARM_REG_R0+i) for i in range(3)])
  copy=0x18db50+(0x3c if shift else 0);u.hook_add(uc.UC_HOOK_CODE,record,begin=copy,end=copy)
  def lock(u,h,n,_):u.reg_write(UC_ARM_REG_R0,0);u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))
  for h in (0x5384,0x5394):u.hook_add(uc.UC_HOOK_CODE,lock,begin=h,end=h)
  ok=case in ('stock','initialized');stop=0x42ebc4+shift if ok else ret
  u.emu_start(0x42eb68+shift,stop,count=1500000);assert u.reg_read(UC_ARM_REG_PC)==stop
  assert u.mem_read(dst-32,32)==u.mem_read(dst+size,32)==b'Z'*32
  assert calls==([] if case=='already-loaded' else [[desc+20,0x440c00,44]]+([[dst,0x440e00,size]] if ok else [])),calls
  payload=u.mem_read(dst,size)
  if ok:assert payload==u.mem_read(0x440e00,size) and sha(payload)==report['runtime' if case=='initialized' else 'original']
  else:assert payload==b'Z'*size and u.reg_read(UC_ARM_REG_R0)==int(case=='bad-header') and u.reg_read(UC_ARM_REG_SP)==sp
  results[v+case]=dict(calls=calls,hash=sha(payload),stop=hex(stop))
print('passed',len(results),'copies',sum(len(t['calls'])==2 for t in results.values()))
(p/'cpu2-copy31.json').write_text(json.dumps(dict(results=results,scope='simulated CPU1, interrupt stubs, no CPU2 execution, no assertion of actual boot order'),indent=2))
