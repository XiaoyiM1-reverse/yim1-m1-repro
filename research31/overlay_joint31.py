"""Paired RAM-only loader tests. Never export or overwrite the baseline overlay."""
from overlay_load31 import exercise,offset,word,trial,d,sha,json,struct,uc,UC_ARM_REG_R0,UC_ARM_REG_SP,UC_ARM_REG_PC,UC_ARM_REG_LR,UC_CPU_ARM_946
from overlay_model31 import model,b,base
if not __debug__:raise RuntimeError('checks required')
def check(x):return sum(w for w, in struct.iter_unpack('<I',x))&0xffffffff
assert trial[offset:]==b and check(trial)==check(b)==0 and model[:40]==b[:40]
revised=bytearray(model);revised[8:12]=bytes(4);revised[8:12]=word(-check(revised)&0xffffffff)
combined=bytes(trial[:offset])+bytes(revised)
assert check(combined)==check(revised)==0 and combined[:offset]==trial[:offset]
assert revised[:8]==b[:8] and revised[12:40]==b[12:40]
results={}
def prefix(buf,entry):
 assert sha(buf)==sha(current[offset:]) and entry==0x55f61e4
 u=uc.Uc(uc.UC_ARCH_ARM,uc.UC_MODE_ARM);u.ctl_set_cpu_model(UC_CPU_ARM_946)
 u.mem_map(base,0x56000);u.mem_write(base,buf);u.mem_protect(base,0x56000,uc.UC_PROT_READ|uc.UC_PROT_EXEC)
 u.mem_map(0x4566f000,0x12000);u.mem_write(0x4566f000,b'\xa5'*0x12000)
 u.mem_map(0x2000000,0x2000);u.reg_write(UC_ARM_REG_SP,0x2001000);u.reg_write(UC_ARM_REG_LR,0x15f7841)
 u.mem_map(0x2000,4096,uc.UC_PROT_READ|uc.UC_PROT_EXEC)
 stores=[]
 def record(u,access,a,n,v,_):
  assert (0x45670000<=a and a+n<=0x45680000) or (0x2000f18<=a and a+n<=0x2001000),(hex(a),n)
  if a>=0x45670000:stores.append((a,n,v))
 u.hook_add(uc.UC_HOOK_MEM_WRITE,record)
 u.emu_start(entry,0x2ce8,count=50000)
 assert u.reg_read(UC_ARM_REG_PC)==0x2ce8 and u.reg_read(UC_ARM_REG_LR)==0x55f6290 and u.reg_read(UC_ARM_REG_SP)==0x2000f18
 assert stores[:16384]==[(h,4,0) for h in range(0x45670000,0x45680000,4)] and len(stores)==16392
 assert u.mem_read(0x4566f000,4096)==u.mem_read(0x45680000,4096)==b'\xa5'*4096
 args=[u.reg_read(UC_ARM_REG_R0+i) for i in [0,1]];assert args==[0xc5680000,0xc5680fff]
 results[label]['prefix']=dict(cache=args,workspace=sha(u.mem_read(0x45670000,65536)),stores=len(stores))
for label,current in [('original',trial),('model',combined)]:
 results[label]=dict(module=sha(current),overlay=sha(current[offset:]))
 results[label]['cases']={k:exercise(k,True,trial=current,inspect_loaded=prefix if k=='valid' else None) for k in ('not-ready','missing','truncated','header','short','tail','magic','size','valid')}
assert results['original']['cases']==results['model']['cases'] and results['original']['prefix']==results['model']['prefix']
assert trial[offset:]==b and check(trial)==0
# Outer headers coincide when only a self-summed overlay changes. Verify actual behavior.
for ram,sd in [(trial,combined),(combined,trial)]:
 observed=[]
 res=exercise('valid',True,trial=ram,sd_image=sd,inspect_loaded=lambda buf,pc:observed.append(sha(buf)))
 assert res['status']==0 and observed==[sha(sd[offset:])] and observed!=[sha(ram[offset:])]
results['identity_gap']='alternate same-header overlay accepted in both directions; HOLD'
print('paired worker cases',18,'prefix',results['model']['prefix']);(d/'overlay-joint31.json').write_text(json.dumps(dict(results=results,scope='RAM-only paired fixture; first cache call only, no device I/O, no release'),indent=2))
