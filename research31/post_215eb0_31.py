"""Continue the joint RAM machine through 0x215EB0 and ADRP task creation to 0x55F6728."""
from retry_sealed31 import p,segments,ram,sha,json,image
from overlay_cache31 import run,test,uc,offset
from unicorn.arm_const import *
import extensionboot31,struct
if not __debug__:raise RuntimeError('checks required')
folder=p/'post-clock';folder.mkdir(exist_ok=True);extensionboot31.d=folder
(folder/'init31.json').write_bytes((p.parent/'init31.json').read_bytes())
syms=json.loads((p/'symbols.json').read_text())
ref37=json.loads((p/'service-complete31.json').read_bytes())
ref21=json.loads((p/'service-215eb0-31.json').read_bytes())
assert ref37['firmware']==ref21['firmware']==sha(image) and len(ref37['rows'])==len(ref21['rows'])==16
MMIO_PAGES=(0x30001000,0x30002000,0x30100000,0x30190000,0x30191000,0x30192000)
ALLOWED_21=((0xc09cffcc,0xc09cffcf),(0xc14c4db6,0xc14c4db9),(0xc15719a8,0xc15719b3),(0xc15719e0,0xc15719e3),(0xc15736b0,0xc157374f),(0xc1573aac,0xc1573ad7))
FB_BASE=0x463be000;FB_SIZE=0x158000
prefix={};results=[]
def in_ranges(addr,n,ranges):return any(lo<=addr and addr+n-1<=hi for lo,hi in ranges)
def trace(u,stack,hardware,writes):
 src=0x45545000;length=0x4000
 u.mem_map(src,length,uc.UC_PROT_READ);u.mem_write(src,bytes(range(256))*64)
 u.mem_map(FB_BASE,FB_SIZE);u.mem_write(FB_BASE,bytes(FB_SIZE))
 u.emu_start(0x55f6310,0x37fcc,count=9000000)
 assert u.reg_read(UC_ARM_REG_PC)==0x37fcc and u.reg_read(UC_ARM_REG_LR)==0x55f63a4 and u.reg_read(UC_ARM_REG_SP)==stack-232
 ctx=u.context_save();obj=stack-196;sp=stack-232;initial=bytes(u.mem_read(stack-3584,3584))
 addr37=0xc14010f4;prior37=bytes(u.mem_read(addr37,4));assert prior37==bytes(4)
 phase=['init'];regs={};io=[];writes37=[];writes21=[];fb_writes=[0];kernel_calls=[]
 def mk_mmio(base):
  def mr(u,o,n,_):
   a=base+o;v=regs.get(a,0);io.append(['r',hex(a),n,v]);return v
  def mw(u,o,n,v,_):
   a=base+o;regs[a]=v;io.append(['w',hex(a),n,v])
  return mr,mw
 for mb in MMIO_PAGES:
  mr,mw=mk_mmio(mb);u.mmio_map(mb,4096,mr,None,mw,None)
 def permitted(addr,n,value):
  if phase[0]=='37fcc':
   if addr==addr37 and n==4:writes37.append([hex(addr),n,value]);return True
   if 0x30190000<=addr<0x30191000 and n==4:return True
   return False
  if phase[0]=='215eb0':
   if any(mb<=addr<mb+4096 for mb in MMIO_PAGES):return True
   if in_ranges(addr,n,ALLOWED_21):writes21.append([hex(addr),n,value]);return True
   return False
  if phase[0]=='post215':
   if FB_BASE<=addr and addr+n<=FB_BASE+FB_SIZE:fb_writes[0]+=1;return True
   return False
  return False
 u.lab_service_write=permitted
 saved_21={lo:bytes(u.mem_read(lo,hi-lo+1)) for lo,hi in ALLOWED_21}
 def halt(u,pc,n,_):u.emu_stop()
 for r37,r21 in zip(ref37['rows'],ref21['rows']):
  assert r37['word']==r21['word']
  u.context_restore(ctx);u.mem_write(stack-3584,initial);u.mem_write(addr37,prior37)
  for lo,buf in saved_21.items():u.mem_write(lo,buf)
  u.mem_write(FB_BASE,bytes(FB_SIZE))
  regs.clear();regs[0x30190004]=r37['word'];io.clear();writes37.clear();writes21.clear();fb_writes[0]=0;kernel_calls.clear()
  # Step 1: 0x37FCC -> 0x55F63A4
  phase[0]='37fcc'
  tk=u.hook_add(uc.UC_HOOK_CODE,halt,begin=0x55f63a4,end=0x55f63a4)
  u.emu_start(0x37fcc,0x55f63a4,count=50000);u.hook_del(tk)
  assert u.reg_read(UC_ARM_REG_PC)==0x55f63a4 and u.reg_read(UC_ARM_REG_SP)==sp and u.reg_read(UC_ARM_REG_R0)==0
  assert [[k,hex(int(a,16)-0x30190000),v] for k,a,_,v in io]==r37['trace'] and writes37==r37['writes']
  # Step 2: 0x55F63A4 -> 0x215EB0
  phase[0]='handoff'
  original=bytes(u.mem_read(obj,160))
  tk=u.hook_add(uc.UC_HOOK_CODE,halt,begin=0x215eb0,end=0x215eb0)
  u.emu_start(0x55f63a4,0x215eb0,count=24);u.hook_del(tk)
  assert u.reg_read(UC_ARM_REG_PC)==0x215eb0 and u.reg_read(UC_ARM_REG_LR)==0x55f63c4 and u.reg_read(UC_ARM_REG_R0)==obj
  desc=bytes(u.mem_read(obj,160));assert desc==struct.pack('<4I',*[0x18ef800]*4)+original[16:]
  # Step 3: 0x215EB0 -> 0x55F63C4
  phase[0]='215eb0';io.clear()
  tk=u.hook_add(uc.UC_HOOK_CODE,halt,begin=0x55f63c4,end=0x55f63c4)
  u.emu_start(0x215eb0,0x55f63c4,count=200000);u.hook_del(tk)
  assert u.reg_read(UC_ARM_REG_PC)==0x55f63c4 and u.reg_read(UC_ARM_REG_SP)==sp and u.reg_read(UC_ARM_REG_R0)==0
  assert io==r21['trace'] and writes21==r21['writes'] and bytes(u.mem_read(obj,160))==desc
  # Step 4: 0x55F63C4 -> 0x55F6728 (joint31.py already emulates µITRON 0x2EAC/0x312C!)
  phase[0]='post215'
  def watch_k(u,pc,n,_):
   r0,r1=u.reg_read(UC_ARM_REG_R0),u.reg_read(UC_ARM_REG_R1)
   if pc==0x55f6618 or pc==0x55f6664 or pc==0x55f66a4:
    entry_fn=struct.unpack('<I',u.mem_read(r0+8,4))[0]
    pri=struct.unpack('<I',u.mem_read(r0+12,4))[0]
    stksz=struct.unpack('<I',u.mem_read(r0+16,4))[0]
    kernel_calls.append(['cre_tsk',hex(entry_fn),pri,stksz])
   elif pc==0x55f6700 or pc==0x55f6710 or pc==0x55f671c:
    kernel_calls.append(['sta_tsk',r0,r1])
  kh=[u.hook_add(uc.UC_HOOK_CODE,watch_k,begin=a,end=a) for a in (0x55f6618,0x55f6664,0x55f66a4,0x55f6700,0x55f6710,0x55f671c)]
  tk=u.hook_add(uc.UC_HOOK_CODE,halt,begin=0x55f6728,end=0x55f6728)
  u.emu_start(0x55f63c4,0x55f6728,count=20000000)
  u.hook_del(tk)
  for h in kh:u.hook_del(h)
  assert u.reg_read(UC_ARM_REG_PC)==0x55f6728 and u.reg_read(UC_ARM_REG_SP)==stack-36 and u.reg_read(UC_ARM_REG_R0)==0,(hex(u.reg_read(UC_ARM_REG_PC)),hex(u.reg_read(UC_ARM_REG_SP)),hex(stack-36),u.reg_read(UC_ARM_REG_R0),kernel_calls)
  assert [c[:2] for c in kernel_calls[:3]]==[['cre_tsk','0x55f1068'],['cre_tsk','0x55f14b8'],['cre_tsk','0x55f2e7c']],kernel_calls
  assert len(kernel_calls)==6 and all(c[0]=='sta_tsk' and c[1]>0 and c[2]==0 for c in kernel_calls[3:]),kernel_calls
  results.append(dict(word=r37['word'],mmio215=len(io),writes215=len(writes21),fb_writes=fb_writes[0],kernel_calls=kernel_calls))
 del u.lab_service_write
 assert len(results)==16
 print('post-215eb0 complete',len(results),'fb_writes',results[0]['fb_writes'],'kernel_calls',len(results[0]['kernel_calls']))
 (folder/'post215eb0.json').write_text(json.dumps(dict(firmware=sha(image),module=sha(ram),rows=results,stop='0x55f6728',scope='joint continuation through 0x37FCC + 0x215EB0 + UI framebuffer fill + 3 cre_tsk/cre_flg/sta_tsk; simulated model only'),indent=2))
def observe(u,events):run(u,events,resident=ram,firmware=image,output=prefix,after_clock=trace)
test('valid',observe,module=ram,decoded=segments,loader_symbols=syms)
assert prefix['module']==sha(ram) and prefix['firmware']==sha(image)
