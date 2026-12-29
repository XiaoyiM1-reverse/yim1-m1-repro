"""Bounded ARM task-entry dataflow. Do not infer global reachability from local snapshots."""
from task_sources31 import report,cs,p,struct,json,collections
from capstone.arm import *
if not __debug__:raise RuntimeError('checks required')
allrows={}
for ver in ['31','32']:
 sections=[(a,(p/(k+ver+'.raw')).read_bytes()) for k,a in [('text',8192),('rodata',0x43f800),('data',0xc09b0000)]]
 def word(h):
  for a,b in sections:
   if a<=h<=a+len(b)-4:return struct.unpack_from('<I',b,h-a)[0]
 def ins(h):return next(cs.disasm(struct.pack('<I',word(h)),h,count=1),None)
 def trace(row):
  if row['kind'] in ('literal','wrapper-known-caller'):
   h=int(row['value'],16)+8;return (word(h),h,'descriptor')
  if row['kind']!='stack':return None
  site=int(row['site'],16);sp=0x2000000;mem={};regs={ARM_REG_SP:(sp,0,'sp')};volatile=set(range(ARM_REG_R0,ARM_REG_R3+1))|{ARM_REG_R12,ARM_REG_LR}
  def process(i,inline=True):
   nonlocal regs,mem
   if not i or i.id in (ARM_INS_B,ARM_INS_BX,ARM_INS_PUSH,ARM_INS_POP) or ARM_REG_SP in i.regs_access()[1]:
    regs={ARM_REG_SP:(sp,0,'sp')};mem={};return
   args=i.operands;before=regs.copy()
   if i.id in (ARM_INS_BL,ARM_INS_BLX):
    if inline and i.id==ARM_INS_BL and i.cc==ARM_CC_AL:
     h=args[0].imm;seq=[]
     for j in range(h,h+32,4):
      if word(j)==0xe1a0f00e:
       for op in seq:process(op,False)
       return
      op=ins(j)
      if not op or op.id in (ARM_INS_B,ARM_INS_BL,ARM_INS_BLX,ARM_INS_BX,ARM_INS_PUSH,ARM_INS_POP) or op.cc!=ARM_CC_AL:break
      seq.append(op)
    for reg in volatile:regs.pop(reg,None)
    return
   for reg in i.regs_access()[1]:regs.pop(reg,None)
   if not args or i.cc!=ARM_CC_AL:return
   reg=args[0].reg
   if i.id==ARM_INS_MOV and args[1].type==ARM_OP_REG and not args[1].shift.value and args[1].reg in before:regs[reg]=before[args[1].reg]
   if i.id==ARM_INS_ADD and args[1].reg in before and args[2].type==ARM_OP_IMM:
    regs[reg]=(before[args[1].reg][0]+args[2].imm,i.address,'add')
   if i.id in (ARM_INS_LDR,ARM_INS_STR) and len(args)==2 and not args[1].mem.index and not i.writeback:
    m=args[1].mem
    if m.base==ARM_REG_PC and i.id==ARM_INS_LDR:
     h=i.address+8+m.disp;v=word(h)
     if v is not None:regs[reg]=(v,h,'pool')
    elif m.base in before:
     h=before[m.base][0]+m.disp
     if i.id==ARM_INS_STR:mem[h]=before.get(reg)
     elif mem.get(h):regs[reg]=mem[h]
   if i.id==ARM_INS_STM and reg in before:
    for j,arg in enumerate(args[1:]):mem[before[reg][0]+4*j]=before.get(arg.reg)
  for h in range(site-96,site,4):process(ins(h))
  return mem.get(sp+row['value']+8)
 def load(h,reg):
  op=ins(h);assert op.id==ARM_INS_LDR and op.operands[0].reg==reg and op.operands[1].mem.base==ARM_REG_PC
  pool=h+8+op.operands[1].mem.disp;return word(pool),pool,'reviewed-load'
 rows=[];shift=0 if ver=='31' else 1
 for r in report[ver]:
  t=trace(r);h=int(r['site'],16)
  if not t:
   if h==0x1f984+shift*76:
    assert ins(h-8).op_str=='sp, {r6, r7, sl, ip}';t=load(h-16,ARM_REG_R7)
   elif h==0xee694+shift*48:
    assert ins(h-20).op_str=='ip, {r0, r1, r2, r3}';t=load(h-40,ARM_REG_R1)
   elif h==0x11cebc+shift*44:
    assert ins(h-8).operands[0].imm==0x18db50+60*shift
    table=load(h-16,ARM_REG_R1)[0];t=word(table+8),table+8,'template'
   elif h==0x3515d0+shift*92:
    assert ins(h-60).op_str=='r0, [sp, #0x14]';t=load(h-68,ARM_REG_R0)
   elif r['kind']=='stack-array':
    vals=[load(h-off,ARM_REG_R1) for off in [104,84]]
    assert all(8192<=a<0x43f438 and a%4==0 and a not in (0x434928+40*shift,0x431994+40*shift) for a,_,_ in vals)
    rows.append(dict(call=r['site'],entry=[hex(a) for a,_,_ in vals],origin=[hex(slot) for _,slot,_ in vals],kind='array'));continue
  entry=t[0] if t else None
  if entry is not None:assert 8192<=entry<0x43f438 and entry%4==0, (r,entry)
  if entry is not None:assert entry not in (0x434928+(40 if ver=='32' else 0),0x431994+(40 if ver=='32' else 0))
  rows.append(dict(call=r['site'],entry=hex(entry) if t else None,origin=hex(t[1]) if t else None,kind=t[2] if t else 'unknown'))
 print(ver,collections.Counter(t['kind'] for t in rows),'missing',[r['call'] for r in rows if not r['entry']]);allrows[ver]=rows
(p/'task-entries31.json').write_text(json.dumps(dict(versions=allrows,scope='local candidates, not global proof; unmodeled stores and intervening calls may affect stack'),indent=2))
