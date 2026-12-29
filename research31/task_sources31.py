"""Classify local descriptor pointer producers, not the task entry fields or global reachability."""
import numpy as np,capstone as c,collections,json,struct
from capstone.arm import *
from pathlib import Path
p=Path(__file__).resolve().parents[1]/'build/lab31';cs=c.Cs(0,0);cs.detail=True
if not __debug__:raise RuntimeError('checks required')
report={}
for ver in ('31','32'):
 b=(p/('text'+ver+'.raw')).read_bytes();x=np.frombuffer(b[:len(b)//4*4],'<u4');idx=np.flatnonzero((x&0xe000000)==0xa000000);dest=idx*4+8200+((x[idx]<<8).view('<i4')>>6)
 calls=[int(j)*4+8192 for j in idx[dest==0x2eac]];assert len(calls)==115
 def inst(h):return next(cs.disasm(b[h-8192:h-8188],h))
 def classify(h):
  reg=ARM_REG_R0;trail=[];helper=False
  pc=h-4
  for _ in range(16):
   i=inst(pc);trail.append([hex(pc),i.mnemonic,i.op_str]);args=i.operands
   if i.id==ARM_INS_BL and pc==h-4:
    entry=args[0].imm;end=entry
    while end<entry+32 and struct.unpack_from('<I',b,end-8192)[0]!=0xe1a0f00e:end+=4
    if end==entry+32:break
    helper=True;pc=end-4;continue
   if i.cc!=ARM_CC_AL or i.id in (ARM_INS_B,ARM_INS_BL,ARM_INS_BLX,ARM_INS_BX):break
   if reg in i.regs_access()[1]:
    if i.id==ARM_INS_MOV and args[1].type==ARM_OP_REG and not args[1].shift.value:
     reg=args[1].reg
     if reg==ARM_REG_SP:return 'stack',0,trail
    elif i.id==ARM_INS_ADD and args[1].reg==ARM_REG_SP and args[2].type==ARM_OP_IMM:
     return 'stack',args[2].imm,trail
    elif i.id==ARM_INS_LDR and args[1].mem.base==ARM_REG_PC and not args[1].mem.index:
     ptr=struct.unpack_from('<I',b,pc+8+args[1].mem.disp-8192)[0];return 'literal',hex(ptr),trail
    else:break
   pc-=4
  return 'unknown',None,trail
 rows=[]
 for h in calls:
  assert inst(h).mnemonic=='bl';kind,val,t=classify(h)
  if kind=='literal':assert not 0xc0a02db4<=int(val,16)<0xc0a02e14
  if kind=='unknown' and h in (0x1989e4,0x198a24):
   entry=h-0xc4
   assert list(idx[dest==entry]*4+8192)==[0x5310]
   assert inst(entry+4).op_str=='r4, r0' and inst(h-4).op_str=='r0, r4'
   assert inst(0x530c).op_str=='r0, [pc, #8]'
   val=hex(struct.unpack_from('<I',b,0x531c-8192)[0]);kind='wrapper-known-caller'
   assert val=='0x43f914'
  if kind=='unknown' and h in (0x352fb4,0x353010):
   assert inst(h-0x6c).op_str=='r7, sp, #4' and inst(h-0x38).op_str=='r4, r7, r6, lsl #5'
   assert inst(h-0x40).op_str=='r6, #0' and inst(h+0x40).op_str=='r6, r6, #1' and inst(h+0x44).op_str=='r6, #2'
   assert inst(h+0x48).operands[0].imm==h-0x3c
   kind='stack-array';val=[4,36]
  rows.append(dict(site=hex(h),kind=kind,value=val,trace=t))
 print(ver,collections.Counter(t['kind'] for t in rows),[(t['site'],t['value']) for t in rows if t['kind']!='stack'])
 report[ver]=rows
assert [(t['kind'],t['value']) for t in report['31']]==[(t['kind'],t['value']) for t in report['32']]
(p/'task-sources31.json').write_text(json.dumps(dict(versions=report,scope='bounded linear backward slices only; stack fields and indirect invocations not established'),indent=2))
