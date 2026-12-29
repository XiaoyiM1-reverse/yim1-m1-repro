"""Conditional alias test; forcing the local driver entry does not prove it runs on boot."""
from pathlib import Path
import struct,json,sys,hashlib
import numpy as np
p=Path(__file__).resolve().parents[1]/'build/lab31';sys.path.insert(0,str(p.parent/'py31'))
import unicorn as uc
from unicorn.arm_const import *
if not __debug__:raise RuntimeError('assertions required')
state=0xc14c21dc;task=0xc0a02dfc;results={}
for ver,shift in [('31',0),('32',40)]:
 text=(p/('text'+ver+'.raw')).read_bytes();data=(p/('data'+ver+'.raw')).read_bytes();entry=struct.unpack_from('<I',data,task-0xc09b0000)[0];assert entry==0x434928+shift
 text=text[:0x43d410+shift];assert len(text)==0x43d410+shift
 x=np.frombuffer(text,'<u4');i=np.where((x&0xe000000)==0xa000000)[0];dst=i*4+8200+((x[i]<<8).view('<i4')>>6)
 assert list(i[dst==0x433a94+shift]*4+8192)==[entry+20] and not np.any(dst==entry)
 refs=[]
 for k,a in [('text',8192),('data',0xc09b0000),('rodata',0x43f800)]:
  w=np.fromfile(p/(k+ver+'.raw'),'<u4');refs.extend([hex(a+int(j)*4) for j in np.flatnonzero((w>=task-8)&(w<=task))])
 u=uc.Uc(uc.UC_ARCH_ARM,uc.UC_MODE_ARM);u.ctl_set_cpu_model(UC_CPU_ARM_946);u.mem_map(8192,0x440000,uc.UC_PROT_READ|uc.UC_PROT_EXEC);u.mem_write(8192,text);u.mem_map(0x2000000,8192);u.mem_map(0xc14c1000,0x3000);u.reg_write(UC_ARM_REG_SP,0x2001000)
 u.mem_write(state,struct.pack('<II',1,1));writes=[]
 u.hook_add(uc.UC_HOOK_MEM_WRITE,lambda u,t,a,n,v,_:writes.append([hex(a),n,hex(v)]),begin=state,end=state+7)
 end=0x433b64+shift;u.emu_start(entry,end,count=100000)
 assert u.reg_read(UC_ARM_REG_PC)==end and u.mem_read(state,8)==struct.pack('<II',state+0x210,0)
 for j in range(8):assert u.mem_read(state+j*0x210,4)==struct.pack('<I',state+(j+1)*0x210 if j<7 else 0)
 results[ver]=dict(entry=hex(entry),aligned_descriptor_refs=refs,writes=writes,code=hashlib.sha256(text).hexdigest());print(ver,refs,writes)
assert results['31']['writes']==results['32']['writes']
(p/'ownership31.json').write_text(json.dumps(dict(results=results,scope='forced driver path only; no boot reachability proof'),indent=2))
