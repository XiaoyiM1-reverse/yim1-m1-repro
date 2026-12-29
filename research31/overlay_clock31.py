"""Cross-version clock ABI. Mock the snapshot and runtime scaling, not the wrappers or division."""
from pathlib import Path
import sys,struct,json,hashlib
p=Path(__file__).resolve().parents[1]/'build/lab31';sys.path.insert(0,str(p.parent/'py31'))
import unicorn as uc
from unicorn.arm_const import *
if not __debug__:raise RuntimeError('assertions required')
pack=lambda x:struct.pack('<I',x)
report={};vectors=[(0,0),(1,0),(1,123456),(100,11999999),(4294,11607552),(4295,0),(4294968,0),(0xffffffff,6000000)]
for version,us,ms,snap in [('32',0x191c10,0x191bf0,0x191ac8),('31',0x191bd4,0x191bb4,0x191a8c)]:
 code=(p/('text'+version+'.raw')).read_bytes();data=(p/('data'+version+'.raw')).read_bytes()
 assert struct.unpack_from('<3I',data,0x1f064)==(12000000,1,1)
 u=uc.Uc(uc.UC_ARCH_ARM,uc.UC_MODE_ARM);u.ctl_set_cpu_model(UC_CPU_ARM_946)
 u.mem_map(0x2000,0x440000,uc.UC_PROT_READ|uc.UC_PROT_EXEC);u.mem_write(0x2000,code)
 u.mem_map(0xc09b0000,0x53000,uc.UC_PROT_READ);u.mem_write(0xc09b0000,data)
 u.mem_map(0x2000000,0x2000);sp=0x2001000;stop=0x2001800
 def capture(u,pc,n,_):
  assert u.reg_read(UC_ARM_REG_R0)==sp-12
  hits.append(pc);u.mem_write(sp-12,pack(ticks)+pack(sec));u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))
 u.hook_add(uc.UC_HOOK_CODE,capture,begin=snap,end=snap)
 results=[]
 for freq in [12000000,24000000]:
  u.mem_write(0xc09cf064,pack(freq)+pack(freq//1000)+pack(freq//10000))
  for sec,ticks in vectors:
   for entry,scale in [(ms,1000),(us,1000000)]:
    hits=[];u.reg_write(UC_ARM_REG_SP,sp);u.reg_write(UC_ARM_REG_LR,stop)
    for j in range(1,12):u.reg_write(UC_ARM_REG_R0+j,0x51000000+j)
    u.emu_start(entry,stop,count=3000);got=u.reg_read(UC_ARM_REG_R0);want=(sec*scale+ticks*scale//freq)&0xffffffff
    assert got==want and hits==[snap] and u.reg_read(UC_ARM_REG_SP)==sp and u.reg_read(UC_ARM_REG_PC)==stop,(version,sec,ticks,scale,got,want)
    # r1 and r2 are caller-saved; the wrapper uses both stack slots as the snapshot output.
    assert [u.reg_read(UC_ARM_REG_R0+j) for j in [1,2]]==[ticks,sec]
    assert all(u.reg_read(UC_ARM_REG_R0+j)==0x51000000+j for j in range(4,12))
    results.append([freq,sec,ticks,scale,got])
 report[version]=dict(code=hashlib.sha256(code).hexdigest(),cases=results)
assert report['31']['cases']==report['32']['cases']
print('clock cases',len(results)*2,'matched');(p/'overlay-clock31.json').write_text(json.dumps(dict(versions=report,scope='injected snapshots and calibrated divisors, no physical oscillator test'),indent=2))
