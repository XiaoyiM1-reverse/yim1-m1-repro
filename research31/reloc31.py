"""Plan relocation of visited author references; never infer missing destinations."""
import os,csv,collections,struct
os.environ['M1_TABLES31']='1'
os.environ['M1_CALLBACKS31']='1'
import indirect31 as ind
import map31 as mapper
from refs31 import d,m,base
if not __debug__:raise RuntimeError('checks required')
assert not ind.f.overlap and not ind.f.bad and not ind.f.pool.intersection(ind.f.occupied)
lookup={}
for filename,i,j in [('callback-edgecheck31.csv',0,1),('edgecheck31.csv',0,1),('source31.csv',0,1),('link31.csv',1,2),('tables31.csv',2,4),('map.csv',2,3)]:
 with (d/filename).open(encoding='utf-8-sig') as f:
  for row in list(csv.reader(f))[1:]:
   if row[j]:
    a,b=int(row[i],16),int(row[j],16);assert lookup.setdefault(a,b)==b

def mapped(h):
 if h not in lookup:
  assert 8192<=h<0x43f438 and not h%4,hex(h)
  idx,why=mapper.lookup(h-8192)
  if idx is not None:lookup[h]=idx+8192
 return lookup.get(h)

entries=[];writes={};arith={}
def plan(pc,h,via):
 target=mapped(h);addr=pc;before=after=None
 if via.startswith('literal:'):
  addr=int(via.split(':')[1],16);assert addr in ind.f.pool
  before=ind.f.word(addr);assert before==h;after=target
 elif via.startswith('calc:'):
  addr=int(via.split(':')[1],16);i=ind.insns[addr];reg=i.operands[-2].reg
  old=ind.abi[addr].get(reg);arith[addr]=(h,target,old)
 else:
  before=ind.f.word(pc);assert before&0x0e000000==0x0a000000 and pc+8+4*((before&0x7fffff)-(before&0x800000))==h
  if target is not None:
   diff=target-pc-8;assert diff%4==0 and -0x2000000<=diff<0x2000000
   after=(before&0xff000000)|((diff//4)&0xffffff)
   assert pc+8+4*((after&0x7fffff)-(after&0x800000))==target
 if after is not None:assert writes.setdefault(addr,(before,after))==(before,after)
 entries.append([hex(pc),via,hex(h),hex(target) if target else '',hex(addr),hex(before) if before is not None else '',hex(after) if after is not None else ''])
for pc,mode,h,via in sorted(ind.f.external):plan(pc,h,via)
for pc,mode,via,status,value,origin in ind.rows:
 if not value or int(value,16)>=base:continue
 plan(int(pc,16),int(value,16),('calc:' if 'arithmetic' in status else 'literal:')+origin)
with (d/'relocation-plan.csv').open('w',newline='') as f:
 w=csv.writer(f);w.writerow(['pc','via','source32','candidate31','location','before','after']);w.writerows(entries)
print('references',len(entries),'slots',len(writes),'unmatched',[r[2] for r in entries if not r[3]])
for addr,(h,target,old) in arith.items():
 print(hex(addr),hex(h),hex(target or 0),[hex(w) for w in old] if old else '?',hex(mapped(old[0]) or 0) if old and 8192<=old[0]<0x43f438 and old[0]%4==0 else '-')
# Verify address formation in RAM only. Do not package partial main.
import sys
sys.path.insert(0,str(d.parent/'py31'))
import unicorn as uc
from unicorn.arm_const import UC_ARM_REG_R0,UC_CPU_ARM_946
enc={}
for rot in range(0,32,2):
 for imm in range(256):enc.setdefault(((imm>>rot)|(imm<<(32-rot)))&0xffffffff,(rot//2)*256+imm)
def schedule(addr,old,new):
 assert ind.f.word(addr)==old
 assert writes.setdefault(addr,(old,new))==(old,new)
values={};proof=[]
for addr,(h,target,(value,source)) in sorted(arith.items()):
 assert target is not None
 ins=ind.insns[addr];reg=int(ins.operands[0].reg-ind.ARM_REG_R0);src=int(ins.operands[-2].reg-ind.ARM_REG_R0)
 assert 0<=reg<=12 and 0<=src<=12
 start=addr&~1;last=start+ins.size
 if source in ind.f.pool:
  revised=mapped(value);assert revised is not None
  schedule(source,value,revised)
 elif source in values:
  revised=values[source]
 else:
  assert ins.id==ind.ARM_INS_ORR and not addr%4 and source<addr and reg==src
  mov=ind.f.word(source);orr=ind.f.word(addr)
  assert mov>>12==0xe3a00+reg and orr>>12==0xe3800+reg*17
  for a in range(source+4,addr+1,4):
   assert ind.pred[a]=={a-4}
   if a!=addr:
    rr,ww=ind.insns[a].regs_access();assert ins.operands[0].reg not in rr+ww
  split=next((q for q in enc if q&target==q and target^q in enc),None);assert split is not None
  schedule(source,mov,(mov&~4095)|enc[split]);schedule(addr,orr,(orr&~4095)|enc[target^split]);start=source;revised=0
 for trial in (False,True):
  snippet=bytearray(m[start-base:last-base]);
  if trial:
   for a in range(start,last,4):
    if a in writes:struct.pack_into('<I',snippet,a-start,writes[a][1])
  u=uc.Uc(uc.UC_ARCH_ARM,uc.UC_MODE_ARM);u.ctl_set_cpu_model(UC_CPU_ARM_946);u.mem_map(start&~4095,8192);u.mem_write(start,bytes(snippet));u.reg_write(UC_ARM_REG_R0+src,revised if trial else value)
  u.emu_start(start|(addr&1),last,count=16)
  assert u.reg_read(UC_ARM_REG_R0+reg)==(target if trial else h),hex(addr)
 values[addr]=target;proof.append([hex(addr),hex(h),hex(target)])
assert len(proof)==21 and len(ind.f.external)==715 and all(t[3] for t in entries)
print('verified original and candidate arithmetic fragments',len(proof),'unique planned words',len(writes))
with (d/'arithmetic31.csv').open('w',newline='') as f:
 w=csv.writer(f);w.writerow(['site','original','trial']);w.writerows(proof)
