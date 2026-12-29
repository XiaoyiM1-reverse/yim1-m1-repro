"""Record each worker status publication and when comparison reaches its last word."""
from guard_test31 import ram,trial,offset,exercise,worker,d,sha,json
import unicorn as uc
from unicorn.arm_const import UC_ARM_REG_PC
if not __debug__:raise RuntimeError('assertions required')
def observe(u):
 def store(u,t,a,n,v,_):
  assert n==4 and a==0x416d6d68
  timeline.append([hex(u.reg_read(UC_ARM_REG_PC)),v])
 def read(u,t,a,n,v,_):timeline.append(['compared-through',hex(a)])
 u.hook_add(uc.UC_HOOK_MEM_WRITE,store,begin=0x416d6d68,end=0x416d6d6b)
 for a in (0x4164ff00,0x416a58e0,0x455f0000+len(ram)-offset-4):u.hook_add(uc.UC_HOOK_MEM_READ,read,begin=a,end=a)
results={}
for case,sd in [('content-mismatch',ram[:offset]+trial[offset:]),('valid',ram),('short',None)]:
 timeline=[];r=exercise(case,True,trial=ram,worker=worker,sd_image=sd,observe=observe)
 early=[i for i,x in enumerate(timeline) if x[1]==0];last=[i for i,x in enumerate(timeline) if x==['compared-through','0x416a58e0']]
 premature=bool(early and (not last or min(early)<max(last)))
 states=[v for _,v in timeline if isinstance(v,int)]
 assert not premature and states==[5,1,2,3,4]+{'short':[],'content-mismatch':[6,5],'valid':[6,0]}[case],timeline
 if case=='valid':assert len(last)==1 and timeline[-2]==['compared-through','0x456459e0'] and timeline[-1][1]==0
 print(case,timeline,premature);results[case]=dict(trace=timeline,premature=premature,final=r['status'])
(d/'status-trace31.json').write_text(json.dumps(dict(module=sha(ram),cases=results),indent=2))
