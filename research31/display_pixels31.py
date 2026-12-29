"""Execute the native multi-row CPU rectangle path and compare full guarded planes."""
from overlay_callers31 import a,b,mapped,q,p,meta,sha,json
import sys,struct,itertools
sys.path.insert(0,str(q.parents[1]/'py31'))
import unicorn as uc
import ctypes
from unicorn.arm_const import *
if not __debug__:raise RuntimeError('checks required')
end=0x2001800;sp=0x2001000;plane=0x43218000;size=0x64800;reports=[]
assert struct.unpack_from('<II',(p/'data31.raw').read_bytes(),0x20628)==(640,480)
for buf,entry in [(a,0x14c108),(mapped[:len(b)],0x14c0c4)]:
 u=uc.Uc(uc.UC_ARCH_ARM,uc.UC_MODE_ARM);u.ctl_set_cpu_model(UC_CPU_ARM_946)
 u.mem_map(0,0x440000,5);u.mem_write(8192,buf);u.mem_map(0x2000000,8192);u.mem_map(0xc1417000,4096);u.mem_map(0xc150b000,4096);u.mem_map(0xc09d0000,4096);arena=ctypes.create_string_buffer(8*size+8192)
 for alias in (0,0x80000000):u.mem_map_ptr(plane+alias-4096,len(arena),uc.UC_PROT_READ|uc.UC_PROT_WRITE,ctypes.addressof(arena))
 u.hook_add(uc.UC_HOOK_MEM_INVALID,lambda u,t,a,n,v,_:print('missing',hex(u.reg_read(UC_ARM_REG_PC)),hex(a),width,layer,x,y,w,h) or False)
 u.mem_write(0xc1417dc8,struct.pack('<I',255));rows=[];sync=[]
 def barrier(u,pc,n,_):sync.append(pc);u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))
 u.hook_add(uc.UC_HOOK_CODE,barrier,begin=0x2bf0,end=0x2bf0)
 for width,layer in itertools.product([640,720],range(1,9)):
  base=plane+(layer-1)*size;u.mem_write(0xc09d0628,struct.pack('<II',width,480))
  for x,y,w,h in [(0,0,4,2),(1,1,3,3),(2,4,11,3),(3,7,45,5),(width-14,478,14,2),(width-14,478,15,2),(4,479,8,2),(0,0,width,4)]:
   sync.clear();pattern=bytes(range(256))*((size+8192)//256);expected=bytearray(pattern);u.mem_write(base-4096,pattern)
   u.mem_write(sp,struct.pack('<II',h,0xea));u.reg_write(UC_ARM_REG_SP,sp);u.reg_write(UC_ARM_REG_LR,end)
   for j,v in enumerate((layer,x,y,w)):u.reg_write(UC_ARM_REG_R0+j,v)
   u.emu_start(entry,end,count=20000);valid=x+w<=width and y+h<=480
   assert u.reg_read(UC_ARM_REG_PC)==end and u.reg_read(UC_ARM_REG_SP)==sp and u.reg_read(UC_ARM_REG_R0)==(0 if valid else 0xffffffff),(layer,x,y,w,h,hex(u.reg_read(UC_ARM_REG_PC)))
   if valid:
    for line in range(y,y+h):
     start=4096+line*width+x;expected[start:start+w]=b'\xfe'*w
   got=u.mem_read(base-4096,len(pattern));assert got==expected,(width,layer,x,y,w,h,next(i-4096 for i,(l,r) in enumerate(zip(got,expected)) if l!=r))
   rows.append([width,layer,x,y,w,h,valid,sha(got),len(sync)])
 reports.append(rows)
assert reports[0]==reports[1];print('pairs',len(rows),'drawn',sum(r[6] for r in rows));(q/'display-pixels31.json').write_text(json.dumps(dict(firmware=meta['candidate'],rows=rows,scope='CPU multi-row rectangles in synthetic RAM; 640 and 720 widths injected; barrier stub; no physical display'),indent=2))
