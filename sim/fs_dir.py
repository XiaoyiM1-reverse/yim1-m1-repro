"""counts for: change directory, list a directory, open/seek/read of pictures"""
import os, sys; ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); os.chdir(ROOT); os.makedirs('work/test', exist_ok=True); sys.dont_write_bytecode = True
sys.path[:0] = [os.path.join(ROOT, d) for d in ('sim', 'tests', 'tools')]
from fs_mount import *
def path(e, s, typ=2, attr=0):
    p=e.alloc(256); e.write_bytes(p, s.encode()+b'\0')
    st=e.alloc(32); e.write_bytes(st, bytes(32)); e.w32(st,p); e.w8(st+4,attr); e.w8(st+5,typ)
    return st
def show(m, tag, ret, i0):
    s=summary(m.take())
    print('%-46s ret %-6s insn %8d  %s' % (tag, ret, m.e.icount-i0, '; '.join('%s %s: %d cmd %d sect'%(k[0],k[1],v[0],v[1]) for k,v in s.items())))
if __name__=='__main__':
    m=boot(sys.argv[1] if len(sys.argv)>1 else 'exfat'); e=m.e; m.take()
    err=e.alloc(16)
    for d in ('\\DCIM','\\DCIM\\100CAM_A','\\DCIM\\603YICAM','\\DCIM\\602CAM_B','\\DCIM\\101CAM_A'):
        i0=e.icount; r=m.call(0x315BE4, DRV, path(e,d), err); show(m,'chdir '+d,r,i0)
        arr=e.alloc(20*20010); cnt=e.alloc(64)
        i0=e.icount; r=s32(e.call(0x315E8C, DRV, cnt, arr, 0, err)); show(m,'list '+d,r,i0)
        n=0
        while e.r8(arr+20*n): n+=1
        print('    entries',n, e.read_bytes(arr,20), e.read_bytes(arr+20*(n-1),20), 'err',e.r32(err),s32(e.r32(err+4)))
