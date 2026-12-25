"""official "reset all settings" (43710) and full wipe (2F910): all our switches are back at their start values, at once and after the next start; the last roll stays known.
python tests/reset.py reset|wipe"""
import os, sys; ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); os.chdir(ROOT); os.makedirs('work/test', exist_ok=True); sys.dont_write_bytecode = True
sys.path[:0] = [os.path.join(ROOT, d) for d in ('sim', 'tests', 'tools')]
from common import *
from tap import *
W = dict(LIVE=(0xC1411084, 0x46464F4C, 0x8200001D), LOOK=(0xC1411088, 0x4C4F4B32, 0x8200001E), DATE=(0xC141108C, 0x45544144, 0x8200001F), SETUP=(0xC141107C, 0x5807A321, 0x8200001B),
         ROLL=(0xC1411090, 0x52240A40, 0x82000020), FIRST=(0xC1411098, 0x6B2C0A00, 0x83000003), LAST=(0xC14110A0, 0x025E0123, 0x83000005))
KEEP = ('ROLL', 'FIRST', 'LAST'); bad = 0; lk = built(); SY = lk[1].sym
def say(ok, *t):
    global bad; bad += not ok; print('  ok  ' if ok else '  FAIL', *t, flush=True)
def cam(img=None):
    e = new('CHS'); ready(e); start(e, img); put(e); e.call(SY['look_install']); return e
def words(e): return {n: e.r32(a) for n, (a, _, _) in W.items()}
def show(d): return ' '.join('%s %08x' % x for x in d.items())
e = cam(); [e.w32(a, v) for a, v, _ in W.values()]; [e.call(0xA8D08, 1, i) for _, _, i in W.values()]; e.call(0x2F8A0); img = e.flash
a = cam(img); say(words(a) == {n: v for n, (_, v, _) in W.items()}, 'all seven words come back after switching off and on:', show(words(a)))
a.max_insn = 60_000_000; a.log.clear(); a.call({'reset': 0x43710, 'wipe': 0x2F910}[sys.argv[1]], 0); w = words(a); print('   at once   ', show(w)); a.call(0x2F8A0); q = words(cam(a.flash)); print('   next start', show(q))
say(all(w[n] == 0 and q[n] == 0 for n in W if n not in KEEP), 'live photo, look, date, effects, 2 in 1: start values')
say(q == w, 'the same after the next start'); say(sys.argv[1] == 'wipe' or all(q[n] == W[n][1] for n in KEEP), 'the last roll is still known')
print('RESULT reset', sys.argv[1], 'FAIL %d' % bad if bad else 'all ok')
