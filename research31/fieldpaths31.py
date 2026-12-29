"""Identify indirect RAM field candidates beyond a straight-line 24-instruction window.
Linear sweeps crossing branches are leads, never treated as proof.
"""
import numpy as np,capstone as cs,collections,struct,json
from capstone.arm import *
from pathlib import Path
p=Path(__file__).resolve().parents[1]/'build/lab31'
fields=[0xc151477e,0xc1514890,0xc150bd5c,0xc150bdb8,0xc1559754]
engine=cs.Cs(cs.CS_ARCH_ARM,cs.CS_MODE_ARM);engine.detail=True

def scan(v):
 buf=(p/f'text{v}.raw').read_bytes();x=np.frombuffer(buf[:len(buf)//4*4],'<u4');i=np.where((x&0xff7f0003)==0xe51f0000)[0];op=x[i];j=i+2+np.where(op&0x800000,1,-1)*((op&4095)//4);ok=(j>=0)&(j<len(x));i=i[ok];j=j[ok]
 selected=np.zeros(len(i),dtype=bool);delta=12 if v=='31' else 0
 for h in fields:selected|=(x[j]>=h-4096)&(x[j]<=h)
 hits=collections.defaultdict(list)
 for n,q in zip(i[selected],j[selected]):
  start=int(n)*4;val=int(x[q]);reg=ARM_REG_R0+int((x[n]>>12)&15);branches=0
  for instr in engine.disasm(buf[start+4:start+4+0x480],start+8196):
   args=instr.operands
   if len(args)==2 and args[1].type==ARM_OP_MEM and args[1].mem.base==reg and not args[1].mem.index and not instr.writeback:
    h=val+args[1].mem.disp+delta
    if h in fields:hits[hex(h)].append([hex(start+8192),hex(val),hex(instr.address),instr.mnemonic+' '+instr.op_str,branches])
   if reg in instr.regs_access()[1]:break
   if instr.id in (ARM_INS_BL,ARM_INS_BLX) and reg not in range(ARM_REG_R4,ARM_REG_R11+1):break
   if instr.id==ARM_INS_BX or (instr.id==ARM_INS_POP and ARM_REG_PC in instr.regs_access()[1] and instr.cc==ARM_CC_AL):break
   if ARM_REG_PC in instr.regs_access()[1] or instr.id in (ARM_INS_BL,ARM_INS_BLX):branches+=1
 return hits
if __name__=='__main__':
 results={v:scan(v) for v in ['32','31']}
 for v,items in results.items():
  for h,rows in items.items():print(v,h,len(rows),sorted(rows,key=lambda r:r[-1])[:2])
 (p/'fieldpaths31.json').write_text(json.dumps(results,indent=2))
