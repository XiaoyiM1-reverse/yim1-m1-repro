"""Check disabled audio entries after actual sealed-image startup on all three CPU views."""
from retry_sealed31 import p,segments,trial,ram,sha,json,image
from joint31 import test,pack,uc
from extensionboot31 import check
import extensionboot31
# Do not overwrite baseline queue evidence with the retry loader's address.
folder=p/'audio-test';folder.mkdir(exist_ok=True)
(folder/'init31.json').write_bytes((p.parent/'init31.json').read_bytes())
extensionboot31.d=folder
from unicorn.arm_const import *
if not __debug__:raise RuntimeError('assertions required')
entries=(0x15dfa84,0x15e053c);aliases=(0,0x40000000,0xc0000000);start=0x1641200;length=0x6ec00
assert start+length==0x16afe00
sym=json.loads((p/'symbols.json').read_text());reports={}
def disabled(buf):return all(buf[pc-0x15da000:pc-0x15da000+4]==pack(0xe12fff1e) for pc in entries)
def observe(u,events):
 check(u,events);before=sha(u.mem_read(start,length));writes=[];rows=[]
 def store(u,t,a,n,v,_):writes.append([hex(a),n])
 u.hook_add(uc.UC_HOOK_MEM_WRITE,store)
 ctx=u.context_save()
 for pc in entries:
  for view in aliases:
   assert u.mem_read(view+pc,4)==pack(0xe12fff1e)
   for thumb in [0,1]:
    u.context_restore(ctx);ret=0x1ef0000|thumb
    for j in range(13):u.reg_write(UC_ARM_REG_R0+j,0x41000000+j*4)
    u.reg_write(UC_ARM_REG_LR,ret);sp=u.reg_read(UC_ARM_REG_SP)
    u.emu_start(view+pc,0x1ef0000,count=1)
    assert u.reg_read(UC_ARM_REG_PC)==0x1ef0000 and (u.reg_read(UC_ARM_REG_CPSR)>>5)&1==thumb
    assert u.reg_read(UC_ARM_REG_SP)==sp and u.reg_read(UC_ARM_REG_LR)==ret and not writes
    assert all(u.reg_read(UC_ARM_REG_R0+j)==0x41000000+j*4 for j in range(13))
    rows.append([hex(view+pc),thumb])
 assert all(sha(u.mem_read(a+start,length))==before for a in aliases)
 reports[label]=dict(module=sha(module),returns=rows,writes=writes,protected_sha=before)
for label,module in [('baseline',trial),('model',ram)]:
 assert disabled(module)
 for pc in entries:
  bad=bytearray(module);bad[pc-0x15da000]^=1;assert not disabled(bad)
 test('valid',observe,module=module,decoded=segments,loader_symbols=sym)
assert len(reports['baseline']['returns'])==12 and reports['baseline']['returns']==reports['model']['returns']
print('24 no-write returns; 4 mutation negatives');(p/'audio-exclusion31.json').write_text(json.dumps(dict(firmware=sha(image),results=reports,scope='post-init entry checks only, no DMA, no proof about other writers'),indent=2))
