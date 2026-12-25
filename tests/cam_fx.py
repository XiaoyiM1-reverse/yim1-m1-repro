"""scenarios of tests/camsim.py (Live Photos with sound, quick shots, bursts, time lapse ...) with the film effects on:
python tests/cam_fx.py SCENARIO [fx=0x7A] [slow=1500] [name=..] [other options of camsim.py]    also: leave (finish message right after a photo), guard (somebody writes into the work memory)"""
import os, sys, time, traceback
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); os.chdir(ROOT); os.makedirs('work/test', exist_ok=True); sys.dont_write_bytecode = True
sys.path[:0] = [os.path.join(ROOT, d) for d in ('sim', 'tests', 'tools')]
import camsim as S
from camsim import *
import fxcam
OPT = S.OPT; NM = next((a[5:] for a in sys.argv if a.startswith('name=')), sys.argv[1]); sys.argv = [a for a in sys.argv if not a.startswith('name=')]
for a in sys.argv[2:]: k, v = a.split('='); OPT[k] = int(v, 0)
OPT.setdefault('date', 1); OPT.setdefault('hole', 450);          # with effects the photo before is still being packed (0.3 s of the JPEG hardware) when the next one is taken quickly
_st = S.settle; S.settle = lambda c, limit=0: _st(c, 60000); settle = S.settle; t0 = time.time()
V = lambda c, n: c.r32(c.o.sym[n] & 0x0FFFFFFF | 0x40000000)
def attach(c): c.w32(0xC141107C, 0x58 << 24 | 0x21 | OPT.get('fx', 0x7A) << 12); fxcam.attach(c, OPT.get('slow', 1500))
def leave(c, old):
    """photo, then at once the message that playback, menu and switching off send first (33164)"""
    half(c); c.run(2200); photo(c); c.run_until(lambda m: m.lvlog and m.lvlog[-1][1] == 'on', 20000); c.run(OPT.get('wait', 100))
    a = c.ms(); c.call_gui(0x33164, limit=40000); print('finish message (playback, menu, off) took %.0f ms' % (c.ms() - a)); c.run(500); show(c); return look(c, old, None)
def guard(c, old):
    n = []
    for k in range(4):
        half(c); c.run(2200); photo(c); settle(c); n.append(len(c.fxs))
        if k == 1: c.w32(0xC1B40000 + 0x5000 * 4, 0x12345678)
        if k == 2: rest = c.call_gui(c.o.sym['fx_shown']) if 'fx_shown' in c.o.sym else -1; c.w32(c.o.sym['known'], 0); c.w32(c.o.sym['stolen'], 0) if 'stolen' in c.o.sym else 0
    print('sign "filters" while somebody else uses the memory:', rest); ck = n == [1, 2, 2, 3] and V(c, 'fx_foreign') == 1 and rest == 0; print('  ok  ' if ck else '  FAIL', 'effects after each photo', n, 'foreign', V(c, 'fx_foreign')); OPT['bad'] = OPT.get('bad', 0) + (not ck); show(c); return look(c, old, None)
def second(c, old):
    """second photo after the start (the camera waits until the first one is stored, 11E5E0): pressed half 0.3 s after the live view is back, through 0.2 s later; hold=1: the finger stays until the shutter opens.
    Pauses of the pass as breathe() makes them: every 8 ms, every 4 ms while the key is half pressed (C15147C8 = 1, 3)"""
    a = next(k for k in c.code_hooks if c.code_hooks[k].__name__ == 'turn') - 8; c.code_hooks[a + 0x14] = lambda m: setattr(m, 'z', int(m.r[4] & (7 if m.r32(0xC15147C8) & 1 else 15) == 0))
    half(c); c.run(2200); photo(c); c.run_until(lambda m: m.lvlog and m.lvlog[-1][1] == 'on', 9000); c.run(300); half(c); c.w32(0xC15147C8, 1); c.run(200); n = len(c.exps); t = c.ms(); press(c); c.w32(0xC15147C8, 2); c.mark('SHUTTER PRESSED AGAIN')
    if not OPT.get('hold'): c.after(150, lambda m: (release(m), m.w32(0xC15147C8, 4)))
    c.run_until(lambda m: len(m.exps) > n, 30000); print('SHUTTER OPENS %.0f ms after the second press' % (c.exps[-1] - t))
    if OPT.get('hold'): c.after(100, lambda m: (release(m), m.w32(0xC15147C8, 4)))
    settle(c, 30000); show(c); return look(c, old, None)
c, old = begin(); attach(c)
fn = globals().get(sys.argv[1]) or getattr(S, sys.argv[1])
try: fn(c, old)
except Exception as x:
    traceback.print_exc(limit=2); print('pc %x lr %x' % (c.pc, c.r[14]), c.who(), [hex(q) for q in c.back()]); show(c); OPT['bad'] = OPT.get('bad', 0) + 1
print('effects', len(c.fxs), 'exposures', len(c.exps), 'longest', V(c, 'fx_longest'), 'foreign', V(c, 'fx_foreign'), 'begun', [round(f['t'] - c.exps[0]) for f in c.fxs], 'exposures at', [round(x - c.exps[0]) for x in c.exps])
finish(c, t0)
