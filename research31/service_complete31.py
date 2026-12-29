"""Run real service with complete sections and synthetic register readback."""
from overlay_callers31 import p,q,a,b,mapped,meta,sha,json
import sys,struct,collections,itertools
sys.path.insert(0,str(p.parent/'py31'))
import unicorn as uc
from unicorn.arm_const import *
if not __debug__:raise RuntimeError('checks required')
sp=0x2001000;end=0x2001800;obj=0x2002100;reports=[]
def probe(text,ro,data,entry,gcd,word):
 u=uc.Uc(uc.UC_ARCH_ARM,uc.UC_MODE_ARM);u.ctl_set_cpu_model(UC_CPU_ARM_946);u.mem_map(0,0xa00000,5);u.mem_write(8192,text);u.mem_write(0x43f800,ro);u.mem_map(0x2000000,0x3000);u.mem_map(0xc0900000,0xd00000);u.mem_write(0xc09b0000,data)
 trace=[];args=[];writes=[];recent=collections.deque(maxlen=8);regs={4:word}
 def read(u,o,n,_):
  assert n==4 and o%4==0;val=regs.get(o,0);trace.append(['r',hex(o),val]);return val
 def write(u,o,n,val,_):
  assert n==4 and o%4==0;trace.append(['w',hex(o),val]);regs[o]=val
 def watch(u,t,h,n,val,_):
  if h>=0xc0000000:writes.append([hex(h),n,val])
 def capture(u,pc,n,_):args.append([u.reg_read(UC_ARM_REG_R0),u.reg_read(UC_ARM_REG_R1)])
 u.mmio_map(0x30190000,4096,read,None,write,None);u.hook_add(uc.UC_HOOK_MEM_WRITE,watch);u.hook_add(uc.UC_HOOK_CODE,capture,begin=gcd,end=gcd);u.hook_add(uc.UC_HOOK_BLOCK,lambda u,h,n,_:recent.append(hex(h)))
 u.hook_add(uc.UC_HOOK_MEM_INVALID,lambda u,t,h,n,val,_:print('fault',hex(h),hex(u.reg_read(UC_ARM_REG_PC)),recent,trace[-4:],args,writes[-4:]) or False)
 u.mem_write(obj-32,b'\xa5'*224);u.reg_write(UC_ARM_REG_SP,sp);u.reg_write(UC_ARM_REG_LR,end)
 for j,x in enumerate([obj,4,1,1]):u.reg_write(UC_ARM_REG_R0+j,x)
 u.emu_start(entry,end,count=50000);pc=u.reg_read(UC_ARM_REG_PC);assert pc==end,(hex(pc),recent,trace[-4:],args,writes[-4:])
 assert u.reg_read(UC_ARM_REG_SP)==sp and u.mem_read(obj-32,32)==u.mem_read(obj+160,32)==b'\xa5'*32
 assert u.reg_read(UC_ARM_REG_R0)==0 and not args and writes==[['0xc14010f4',4,100]]
 assert struct.unpack('<HH',u.mem_read(obj+122,4))==(640,480)
 return dict(word=word,rc=u.reg_read(UC_ARM_REG_R0),args=args,trace=trace,writes=writes,digest=sha(u.mem_read(obj,160)))
for v,text,entry,gcd in [('31',mapped[:len(b)],0x37fcc,0x76384),('32',a,0x38014,0x763d8)]:
 ro=mapped[0x43d800:] if v=='31' else (p/'rodata32.raw').read_bytes()[:0x570618];data=(p/('data'+v+'.raw')).read_bytes()[:0x52e50]
 rows=[probe(text,ro,data,entry,gcd,code<<12|extra<<21) for code,extra in itertools.product(range(8),range(2))];reports.append(rows);print(v,collections.Counter(len(row['trace']) for row in rows))
assert reports[0]==reports[1]
(q/'service-complete31.json').write_text(json.dumps(dict(firmware=meta['candidate'],rows=rows,scope='stable synthetic MMIO and register echo, isolated ARM service'),indent=2))
