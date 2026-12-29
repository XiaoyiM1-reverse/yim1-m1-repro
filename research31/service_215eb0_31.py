"""Compare 3.1 service 0x215EB0 against 3.2 0x215EF0 on all 16 handoff descriptors."""
from overlay_callers31 import p,q,a,b,mapped,meta,sha,json
import sys,struct,collections
sys.path.insert(0,str(p.parent/'py31'))
import unicorn as uc
from unicorn.arm_const import *
if not __debug__:raise RuntimeError('checks required')
handoff=json.loads((q/'post-clock/handoff.json').read_bytes())
ref37=json.loads((q/'service-complete31.json').read_bytes())
assert handoff['firmware']==ref37['firmware']==meta['candidate'] and len(handoff['rows'])==len(ref37['rows'])==16
sp=0x2002000;end=0x2002800;obj=0x2003000;reports=[]
MMIO_PAGES=(0x30001000,0x30002000,0x30100000,0x30190000,0x30191000,0x30192000)
def probe(text,ro,data,entry,desc_bytes,word,prior_trace):
 u=uc.Uc(uc.UC_ARCH_ARM,uc.UC_MODE_ARM);u.ctl_set_cpu_model(UC_CPU_ARM_946)
 u.mem_map(0,0xa00000,5);u.mem_write(8192,text);u.mem_write(0x43f800,ro)
 u.mem_map(0x01800000,0x200000);u.mem_map(0x2000000,0x4000)
 u.mem_map(0xc0900000,0xd00000);u.mem_write(0xc09b0000,data)
 trace=[];writes=[];regs={0x30190004:word}
 for op,off_hex,val in prior_trace:
  if op=='w':regs[0x30190000+int(off_hex,16)]=val
 def mk_mmio(base):
  def mr(u,o,n,_):
   addr=base+o;v=regs.get(addr,0);trace.append(['r',hex(addr),n,v]);return v
  def mw(u,o,n,v,_):
   addr=base+o;regs[addr]=v;trace.append(['w',hex(addr),n,v])
  return mr,mw
 for mb in MMIO_PAGES:
  mr,mw=mk_mmio(mb);u.mmio_map(mb,4096,mr,None,mw,None)
 def watch(u,t,h,n,val,_):
  if h>=0xc0000000 or h<0x2000000:writes.append([h,n,val])
 u.hook_add(uc.UC_HOOK_MEM_WRITE,watch)
 u.mem_write(obj-32,b'\xa5'*32+desc_bytes+b'\xa5'*32)
 u.reg_write(UC_ARM_REG_SP,sp);u.reg_write(UC_ARM_REG_LR,end);u.reg_write(UC_ARM_REG_R0,obj)
 u.emu_start(entry,end,count=200000)
 assert u.reg_read(UC_ARM_REG_PC)==end and u.reg_read(UC_ARM_REG_SP)==sp and u.reg_read(UC_ARM_REG_R0)==0
 assert u.mem_read(obj-32,32)==u.mem_read(obj+160,32)==b'\xa5'*32
 assert bytes(u.mem_read(obj,160))==desc_bytes
 return dict(word=word,rc=0,trace=trace,writes=[[hex(h),n,v] for h,n,v in writes],write_digest=sha(json.dumps([[n,v] for _,n,v in writes]).encode()))
for v,text,entry in [('31',mapped[:len(b)],0x215eb0),('32',a,0x215ef0)]:
 ro=mapped[0x43d800:] if v=='31' else (p/'rodata32.raw').read_bytes()[:0x570618]
 data=(p/('data'+v+'.raw')).read_bytes()[:0x52e50]
 rows=[probe(text,ro,data,entry,bytes.fromhex(r['descriptor']),r['word'],s['trace']) for r,s in zip(handoff['rows'],ref37['rows'])]
 reports.append(rows);print(v,collections.Counter(len(row['trace']) for row in rows),collections.Counter(len(row['writes']) for row in rows))
deltas=set()
for r1,r2 in zip(reports[0],reports[1]):
 assert r1['word']==r2['word'] and r1['rc']==r2['rc']==0 and r1['trace']==r2['trace'] and r1['write_digest']==r2['write_digest']
 for (a1,n1,v1),(a2,n2,v2) in zip(r1['writes'],r2['writes']):
  h1,h2=int(a1,16),int(a2,16);assert n1==n2 and v1==v2;deltas.add((hex(h1>>16),hex(h2-h1)))
assert deltas=={('0xc09c','0x0'),('0xc14c','0x0'),('0xc157','0xc')},deltas
(q/'service-215eb0-31.json').write_text(json.dumps(dict(firmware=meta['candidate'],handoff=sha((q/'post-clock/handoff.json').read_bytes()),rows=reports[0],address_deltas=sorted(deltas),scope='stable synthetic MMIO and register echo, isolated ARM service 0x215EB0 vs 0x215EF0'),indent=2))
print('service-215eb0-31 verified',sorted(deltas))
