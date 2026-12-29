"""Measure the original author version check against independently supplied images."""
import sys,struct,json
from pathlib import Path
d=Path(__file__).resolve().parents[1]/'build/lab31';root=d.parents[1]
sys.path[:0]=[str(d.parent/'py31'),str(root/'tools')]
import unicorn as uc,m1codec as mc
from unicorn.arm_const import *
from refs31 import base,m
if not __debug__:raise RuntimeError('assertions required')
stock32=(d/'text32.raw').read_bytes()[:0x43d438].ljust(0x43f800-8192,b'\0')+(d/'rodata32.raw').read_bytes()
f2=mc.Firmware((root/'out/4_Live图版/firmware.bin').read_bytes());assert all(a==b for _,a,b in f2.check())
old=mc.decode(mc.parse(f2.stream('text'))[0])[:0x43d438].ljust(0x43f800-8192,b'\0')+mc.decode(mc.parse(f2.stream('rodata'))[0])
start=0x1610b8c;off=start-base;records=[]
while True:
 h,n=struct.unpack_from('<II',m,off)
 if not h:break
 assert n in [1,2,38,127,130]
 size=n*4;j=(h&~3)-8192
 assert stock32[j:j+size]==m[off+8:off+8+size]
 assert old[j:j+size]==m[off+8+size:off+8+2*size]
 records.append((off,h,n));off+=8+size*2
assert base+off==0x1611654 and len(records)==26

def check(buf,main):
 u=uc.Uc(uc.UC_ARCH_ARM,uc.UC_MODE_ARM);u.ctl_set_cpu_model(UC_CPU_ARM_946)
 u.mem_map(0x40000000,0x2000000);u.mem_map(base,0x59000);u.mem_write(base,bytes(main));u.mem_write(0x40000000+base,bytes(main));u.mem_write(0x40002000,bytes(buf));u.reg_write(UC_ARM_REG_LR,base);u.reg_write(UC_ARM_REG_SP,0x41ff0000)
 u.emu_start(0x15dc848,base,count=15000);assert u.reg_read(UC_ARM_REG_PC)==base and u.reg_read(UC_ARM_REG_SP)==0x41ff0000
 return u.reg_read(UC_ARM_REG_R0)
if __name__=='__main__':
 trials={'32':stock32,'f2':old,'31':(d/'stock.arm').read_bytes(),'l1':(d/'trial.arm').read_bytes()}
 results={name:check(b,m) for name,b in trials.items()}
 print('records',len(records),'words',sum(t[2] for t in records),'original check',results)
 assert results=={'32':1,'f2':1,'31':0,'l1':0}
 (d/'baseline-check.json').write_text(json.dumps(results))
