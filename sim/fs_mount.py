import os, sys; ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); os.chdir(ROOT); os.makedirs('work/test', exist_ok=True); sys.dont_write_bytecode = True
sys.path[:0] = [os.path.join(ROOT, d) for d in ('sim', 'tests', 'tools')]
import vdisk, fsemu
from fsemu import *
DRV=0xB
def boot(kind='exfat', verbose=False, **kw):
    fs,dirs,files=vdisk.example_card(kind, **kw)
    m=FS(fs.d,verbose=verbose); m.fs=fs; m.dirs=dirs; m.files=files
    e=m.e
    e.w32(0xC1401074+0x5C,1)
    m.call(0x3131BC,0x5F3B5C00,0x200)
    m.take(); i0=e.icount
    r=m.call(0xF02CC,DRV)
    m.mount_ret=r; m.mount_insn=e.icount-i0
    return m
if __name__=='__main__':
    for kind in ('exfat','fat32'):
        m=boot(kind, verbose='-v' in sys.argv)
        print(kind,'mount ->',hex(m.mount_ret&0xffffffff),'insn',m.mount_insn,'delays',m.delays,'sem',m.sems)
        for k,v in summary(m.take()).items(): print('   ',k,'cmds',v[0],'sectors',v[1])
