"""Isolated negative control for incompatible overlay; never a complete M1PLUS."""
from paired_guards31 import paired,trial,folder,syms,segments,pack,test,json,sha,image,offset,check,combined,exercise,results,pos,code
from guard_test31 import cc,src
from joint31 import uc
from unicorn.arm_const import UC_ARM_REG_PC
if not __debug__:raise RuntimeError('assertions required')
obj=cc.build([str(src/name) for name in ('compat_worker31.c','guard_worker31.c','compare_overlay31.c')],base=0x15da000+pos,defines={'M1_ADRP_PENDING_REVIEW':'1'},keep=['compatibility_worker','checked_worker','overlay_equal'])
assert not obj.bss[1] and pos+len(obj.data)<=offset-64 and paired[pos:pos+len(code.data)]==code.data
buf=bytearray(paired);buf[pos:offset]=obj.data.ljust(offset-pos,b'\0');job=obj.sym['compatibility_worker'];buf[0x1d864:0x1d868]=pack(job)
buf[20:24]=bytes(4);buf[20:24]=pack(-check(buf)&0xffffffff);buf=bytes(buf)
assert check(buf)==0 and buf[offset:]==trial[offset:] and len(buf)==len(trial)
mixed=buf[:offset]+combined[offset:];assert check(mixed)==0 and mixed[:32]==buf[:32]
scenarios=[('matching',buf,7),('different',bytes(trial),3),('mixed',mixed,5),('retry',buf,7)]
results.clear();active=0x416d6d64;reads=[];entries=[]
def observe(u,events):
 def stale(u,pc,n,_):u.mem_write(active,pack(1));entries.append(pc)
 def read(u,t,a,n,v,_):
  if 0x55f0000<=a<0x55f0028:raise AssertionError(('overlay access',hex(a)))
  assert u.mem_read(active,4)==bytes(4);reads.append(hex(a))
 u.hook_add(uc.UC_HOOK_CODE,stale,begin=0x15f781c,end=0x15f781c)
 u.hook_add(uc.UC_HOOK_MEM_READ,read,begin=0x55f0000,end=0x55f0027)
 u.hook_add(uc.UC_HOOK_MEM_READ,read,begin=0x416a58e0,end=0x416a58e3)
 exercise(u,events,resident=buf,posted=job,scenarios=scenarios)
 assert u.mem_read(active,8)==pack(0)+pack(7)
# Hook handler distinguishes resident data from low overlay addresses.
test('valid',observe,module=buf,decoded=segments,loader_symbols=syms)
assert len(entries)==4 and len(reads)==2
for key,_,status in scenarios:
 row=results[key];assert row['boundaries']==['0x26ca4'] and row['status'][-1]==status and 0 not in row['status']
print('compat veto',[(k,v['status'][-1]) for k,v in results.items()]);(folder/'compat-veto31.json').write_text(json.dumps(dict(firmware=sha(image),module=sha(buf),overlay=sha(buf[offset:]),cases=results,scope='negative control only; blocks rather than migrates ADRP, HOLD'),indent=2))
