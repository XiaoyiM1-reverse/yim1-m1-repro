"""Isolated ARM adapter calls linked ext_4004_draw. Stock request and consumer, UI services mocked."""
from retry_sealed31 import p,segments,trial,sha,json,image
import playback31,extensionboot31,jobs31,tick31,firstboot31,resume31
from joint31 import test,sym,pack,uc
from guard_test31 import cc,src
import hashlib
from unicorn.arm_const import *
if not __debug__:raise RuntimeError('checks required')
paired_mode='--paired' in __import__('sys').argv[2:]
if paired_mode:
 from paired_guards31 import paired as resident,code,pos
 assert 0x15da000+pos+len(code.data)<=0x164f000
else:resident=trial
folder=p/('osd-paired' if paired_mode else 'osd-link');folder.mkdir(exist_ok=True);(folder/'init31.json').write_bytes((p.parent/'init31.json').read_bytes())
for unit in (playback31,extensionboot31,jobs31,tick31,firstboot31,resume31):unit.d=folder
syms=json.loads((p/'symbols.json').read_text());slot=0xc1417dcc;lock=0xc140e558;mask=slot-4;state=0x416a7760
assert state+16<=0x416a7800 and state>=0x416a5900+7740
obj=cc.build([str(src/'osd_epoch31.c')],base=0x164f000,symbols={'request31':sym['osd_request'],'deliver31':sym['ext_4004_draw'],'take31':0x198e8c,'give31':0x198d04},ram=state,ram_size=16,keep=['enter31','leave31','submit31','draw31','reconcile31'])
assert obj.bss==(state,16) and obj.base+len(obj.data)<0x164ff00 and obj.base>sym['ext_end']
embedded=bytearray(resident);where=obj.base-0x15da000
assert not any(embedded[where:where+len(obj.data)])
embedded[where:where+len(obj.data)]=obj.data;embedded[20:24]=bytes(4)
from guard_test31 import check
embedded[20:24]=pack(-check(embedded)&0xffffffff)
assert check(embedded)==0 and embedded[0x75f00:]==trial[0x75f00:]
rows=[]
def run(u,events):
 def probe(invoke,draw,plane,size):
  assert draw==sym['ext_4004_draw'] and u.mem_read(state,16)==bytes(16) and u.mem_read(obj.base,len(obj.data))==obj.data
  assert u.mem_read(0x15dc300,4)==pack(0x22810054)
  def clock(u,off,n,_):assert off==0x54 and n==4;return 0
  u.mmio_map(0x22810000,4096,clock,None,None,None)
  u.mem_write(lock,pack(33));u.mem_write(slot,bytes(24));held=False;calls=[];tokens=[]
  def observe(u,pc,n,_):
   nonlocal held
   arg=u.reg_read(UC_ARM_REG_R0)
   if pc in (obj.sym['draw31'],0x15daf14,0x5a464,0x5a468):calls.append(hex(pc));return
   if pc==draw:assert held and arg==15;calls.append('paint');return
   if pc==0x198e8c:assert not held and arg==33;held=True
   if pc==0x198d04:assert held and arg==33;held=False
   if pc==0x5a320:assert held and arg==15;calls.append('mask')
   if pc==0x1923a0:
    idx=len(copies)%4;dst=0x40000000+arg*4;source=0x40000000+u.reg_read(UC_ARM_REG_R1)*4
    assert (dst,source,u.reg_read(UC_ARM_REG_R2))==(lo+idx*2*length,origin+idx*length,length//4)
    copies.append([hex(dst),hex(source),length]);calls.append('plane-copy');return
   if pc==0x28620:assert not held and arg==1
   u.reg_write(UC_ARM_REG_R0,0);u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))
  for pc in (draw,obj.sym['draw31'],0x15daf14,0x5a464,0x5a468,0x1923a0,0x198e8c,0x198d04,0x5a320,0x321ff0,0x28620):tokens.append(u.hook_add(uc.UC_HOOK_CODE,observe,begin=pc,end=pc))
  def missing(u,t,a,n,v,_):print('unmapped',hex(u.reg_read(UC_ARM_REG_PC)),hex(a),n,calls[-4:]);return False
  u.hook_add(uc.UC_HOOK_MEM_READ_UNMAPPED,missing)
  lo=0x42ef4000;origin=0x43218000;length=0x64800;copies=[];patterns=[]
  assert lo+8*length==origin and length==102912*4
  start=lo-4096;total=12*length+8192;u.mem_map(start,total)
  def seed(turn):
   expected=bytearray(b'\xa5'*total)
   u.mem_write(start,bytes(expected))
   for i in range(4):
    pattern=hashlib.shake_128(bytes([turn,i])).digest(length)
    u.mem_write(origin+i*length,pattern)
    for at in (lo+2*i*length,origin+i*length):expected[at-start:at-start+length]=pattern
   return expected
  def verify(expected):
   got=u.mem_read(start,total);assert got==expected,next((hex(start+j) for j,(a,b) in enumerate(zip(got,expected)) if a!=b),None)
   patterns.append(sha(got))
  u.lab_native_request=True
  def call(k,a=0):
   invoke(obj.sym[k] if isinstance(k,str) else k,a);assert not held;return u.reg_read(UC_ARM_REG_R0)
  assert call('enter31')==1 and call('submit31',15)==1
  assert u.mem_read(slot,8)==pack(obj.sym['draw31'])+pack(15)
  before=sha(u.mem_read(plane,size));assert call('leave31')==1 and call('enter31')==2
  expected=seed(1);call(0x5a42c);verify(expected);print('first-pass',calls,sha(u.mem_read(plane,size))==before);assert 'paint' not in calls and hex(obj.sym['draw31']) in calls and sha(u.mem_read(plane,size))==before
  expected=seed(2);assert call('submit31',15)==1;call(0x5a42c);verify(expected);after=sha(u.mem_read(plane,size))
  print('second-pass',calls,u.mem_read(slot,8).hex(),u.mem_read(mask,4).hex());assert calls.count('paint')==1 and after!=before and u.mem_read(slot,8)==bytes(8) and u.mem_read(mask,4)==pack(15)
  assert call('leave31')==1
  u.lab_native_request=False
  for token in tokens:u.hook_del(token)
  assert len(copies)==8 and len(set(patterns))==2
  rows.append(dict(before=before,after=after,calls=calls,copies=copies,arena_hashes=patterns))
 u.lab_osd_probe=probe;playback31.playback(u,events)
test('valid',run,module=embedded,decoded=segments,loader_symbols=syms)
assert len(rows)==1 and rows[0]['after']==json.loads((p/'baseline/playback31.json').read_text())['picker']
print(rows);(folder/'result.json').write_text(json.dumps(dict(firmware=sha(image),module=sha(embedded),parent=sha(resident),adapter=sha(obj.data),rows=rows,scope='embedded RAM-only adapter, explicit submit, stock copy executed on synthetic planes; OS and display helpers mocked'),indent=2))
