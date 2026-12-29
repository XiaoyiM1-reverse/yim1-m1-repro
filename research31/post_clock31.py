"""Extend the RAM-only initialization trace through the next service veneer."""
from retry_sealed31 import p,segments,ram,sha,json,image
from overlay_cache31 import run,test,uc,offset
from unicorn.arm_const import *
import extensionboot31
if not __debug__:raise RuntimeError('checks required')
folder=p/'post-clock';folder.mkdir(exist_ok=True);extensionboot31.d=folder
(folder/'init31.json').write_bytes((p.parent/'init31.json').read_bytes())
syms=json.loads((p/'symbols.json').read_text());out={};prefix={}
def trace(u,stack,hardware,writes):
 src=0x45545000;length=0x4000;work=0x45670000
 u.mem_map(src,length,uc.UC_PROT_READ);u.mem_write(src,bytes(range(256))*64)
 reads=[];hits=[];depth=[];before=len(writes)
 def read(u,t,a,n,v,_):reads.append((a-src,n))
 def call(u,pc,n,_):hits.append(u.reg_read(UC_ARM_REG_LR))
 def stack_write(u,t,a,n,v,_):depth.append(stack-a)
 u.hook_add(uc.UC_HOOK_MEM_READ,read,begin=src,end=src+length-1)
 u.hook_add(uc.UC_HOOK_CODE,call,begin=0x55f67c0,end=0x55f67c0)
 u.hook_add(uc.UC_HOOK_MEM_WRITE,stack_write,begin=stack-3584,end=stack-1)
 try:u.emu_start(0x55f6310,0x37fcc,count=9000000)
 finally:print('post-clock',hex(u.reg_read(UC_ARM_REG_PC)),len(reads),len(hits),len(hardware),len(writes)-before,max(depth,default=0))
 assert u.reg_read(UC_ARM_REG_PC)==0x37fcc and u.reg_read(UC_ARM_REG_LR)==0x55f63a4 and u.reg_read(UC_ARM_REG_SP)==stack-232
 assert reads==[(base+off,4) for base in range(0,length,64) for off in (0,16,32,48,60)]
 assert hardware==[0x54]*257 and len(writes)-before==258*8 and max(depth)==480
 assert len({addr for addr,n,v in writes[before:]})==8 and all(n==4 for addr,n,v in writes[before:])
 assert hits==[0x55f6328,0x55f634c]+[0x55f637c]*256
 assert [u.reg_read(UC_ARM_REG_R0+i) for i in range(4)]==[stack-232+36,4,1,1]
 assert u.mem_read(work-4096,4096)==u.mem_read(work+65536,4096)==b'\xa5'*4096
 assert u.mem_read(0x55f0000,len(ram)-offset)==ram[offset:]
 out.update(reads=len(reads),calls=len(hits),mmio_reads=len(hardware),workspace_writes=len(writes)-before,stack_depth=max(depth),stop='0x37fcc')
 if '--service' in __import__('sys').argv:compare_service(u,stack)
def compare_service(u,stack):
 ref=json.loads((p/'service-complete31.json').read_bytes());assert ref['firmware']==sha(image) and len(ref['rows'])==16
 handoffs=[];ctx=u.context_save();obj=stack-196;sp=stack-232;initial=bytes(u.mem_read(stack-3584,3584));records=[];address=0xc14010f4;prior=bytes(u.mem_read(address,4))
 assert prior==bytes(4)
 def permitted(addr,n,value):
  if addr==address and n==4:
   globals_written.append([hex(addr),n,value]);return True
  if 0x30190000<=addr<0x30191000 and n==4:return True
  return False
 def read_reg(u,o,n,_):
  assert n==4;v=regs.get(o,0);io.append(['r',hex(o),v]);return v
 def write_reg(u,o,n,v,_):
  assert n==4;regs[o]=v;io.append(['w',hex(o),v])
 u.mmio_map(0x30190000,4096,read_reg,None,write_reg,None);u.lab_service_write=permitted
 for row in ref['rows']:
  u.context_restore(ctx);u.mem_write(stack-3584,initial);u.mem_write(address,prior);globals_written=[];io=[];regs={4:row['word']}
  def halt(u,pc,n,_):u.emu_stop()
  token=u.hook_add(uc.UC_HOOK_CODE,halt,begin=0x55f63a4,end=0x55f63a4)
  u.emu_start(0x37fcc,0x55f63a4,count=50000);u.hook_del(token)
  assert u.reg_read(UC_ARM_REG_PC)==0x55f63a4 and u.reg_read(UC_ARM_REG_SP)==sp and u.reg_read(UC_ARM_REG_R0)==row['rc']==0
  assert io==row['trace'] and globals_written==row['writes'],(row['word'],len(io),globals_written)
  assert sha(u.mem_read(obj,160))==row['digest']
  assert u.mem_read(sp,36)==initial[-232:-196] and u.mem_read(obj+160,36)==initial[-36:]
  records.append([row['word'],len(io),row['digest']])
  if '--handoff' in __import__('sys').argv:
   import struct
   original=bytes(u.mem_read(obj,160));token=u.hook_add(uc.UC_HOOK_CODE,halt,begin=0x215eb0,end=0x215eb0)
   u.emu_start(0x55f63a4,0x215eb0,count=24);u.hook_del(token)
   assert u.reg_read(UC_ARM_REG_PC)==0x215eb0 and u.reg_read(UC_ARM_REG_LR)==0x55f63c4 and u.reg_read(UC_ARM_REG_R0)==obj
   desc=bytes(u.mem_read(obj,160));assert desc==struct.pack('<4I',*[0x18ef800]*4)+original[16:]
   handoffs.append(dict(word=row['word'],descriptor=desc.hex()))
 if handoffs:
  assert len(handoffs)==16
  (folder/'handoff.json').write_text(json.dumps(dict(firmware=sha(image),module=sha(ram),rows=handoffs,stop='0x215eb0'),indent=2))
 del u.lab_service_write
 print('joint service returns',len(records));(folder/'service.json').write_text(json.dumps(dict(firmware=sha(image),module=sha(ram),records=records,stop='0x55f63a4',scope='same-machine continuation, synthetic register echo, restored stack and context per case'),indent=2))
def observe(u,events):run(u,events,resident=ram,firmware=image,output=prefix,after_clock=trace)
test('valid',observe,module=ram,decoded=segments,loader_symbols=syms)
assert prefix['module']==sha(ram) and prefix['firmware']==sha(image)
(folder/'trace.json').write_text(json.dumps(dict(prefix=prefix,extended=out,scope='simulated model only; synthetic RAM and MMIO; stopped before next service, not radio verification'),indent=2))
