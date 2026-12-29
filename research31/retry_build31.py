"""Compile a RAM-only alternative; do not regenerate or modify the sealed lab image."""
from pathlib import Path
import sys,hashlib,json
src=Path(__file__).resolve().parent;lab=src.parent/'build/lab31'
sys.path[:0]=[str(src.parent/'tools'),str(src.parent/'build/py31')]
import cc
if not __debug__:raise RuntimeError('checks required')
base=0x91b864;syms=json.loads((lab/'symbols.json').read_text());orig= {k:v for k,v in syms.items() if k not in ('loader_v','hook_tick','plus_load')}
s=(lab/'loader31.c').read_text(encoding='utf8');assert '0x314C3133' in s
s=s[:s.index('void hook_tick(void)\n{')]+(src/'retry_tick31.inc').read_text()+s[s.index('void plus_load(u32 *unused)\n{'):]
s=s.replace('if (loaded || !ready())\n        return;', 'if (loaded || !(posted & BUSY31)) return;\n    if (!ready()) { retry31(); return; }')
s=s.replace('0u) != 0)\n        return;', '0u) != 0) { retry31(); return; }')
s=s.replace('if (bad || h[3] != n)\n        return;', 'if (bad || h[3] != n) { retry31(); return; }')
s=s.replace('        file_close(h);\n        return;', '        file_close(h);\n        posted = 4u; return;')
# Keep BUSY set through every validation read. Only a rejected module publishes
# terminal state 4; a successful worker publishes loaded before releasing BUSY.
start=s.index('    if (p[0] != PLUS_MARK');end=s.index('    loaded = 1u;',start)
checks=s[start:end];assert checks.count('return;')==3
s=s[:start]+checks.replace('return;', '{ posted = 4u; return; }')+s[end:].replace('    loaded = 1u;', '    loaded = 1u;\n    posted = 4u;')
assert s.count('retry31();')==4
path=lab/'retry-test31.c';path.write_text(s,encoding='utf8')
obj=cc.build([str(path)],base=base,symbols=orig,ram=0xc14c21dc,ram_size=8,keep=['loader_v','hook_tick','plus_load'])
assert obj.sym['loader_v']==base and obj.bss==(0xc14c21dc,8) and len(obj.data)<=1024
print('RAM only',len(obj.data),hashlib.sha256(obj.data).hexdigest())
