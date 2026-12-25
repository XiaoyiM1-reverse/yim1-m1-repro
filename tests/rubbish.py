"""odd values in the stored words: the camera must behave as if there were no roll, or offer a way out"""
import os, sys; ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); os.chdir(ROOT); os.makedirs('work/test', exist_ok=True); sys.dont_write_bytecode = True
sys.path[:0] = [os.path.join(ROOT, d) for d in ('sim', 'tests', 'tools')]
from modscr import *
bad = 0; I = int(sys.argv[1]); WORDS = (0, 0xFFFFFFFF, 0x52000001, 0x52240002, 0x52FF0001, 0x52242401, 0x52242503, 0x52240005, 0x00240001, 0x52480003, 0x52244803, 0x52244801, 0x52364001, 0x523609F9)
for w in WORDS[I::7]:
    s = Mod('CHS', {ROLL: w, SETUP: 0xA5A5A5A5 if w & 1 else 0xFFFFFFFF, FIRST: 0xFFFFFFFF, LAST: 0xFFFFFFFF}); e = s.e
    for i in (0x1A00, 0): e.call(0x14930C, CTX, i); s.run()
    s.tick(); on = e.call(s.S['roll_on']); r = s.rw(); p = s.page()
    if on:                                               # a roll: the way out
        if r['state'] == 'FULL': s.closed(9); s.tick(31000); s.tick(); out = s.page() == 0x4001; s.tap(570, 350); s.tick()
        else: s.double(450, 300); s.tick(); s.tap(480, 310); s.tick(); out = True
        ok = out and not e.call(s.S['roll_on'])
    elif p == 0x4001: s.tap(570, 350); s.tick(); ok = w >> 24 == 0x52 and w & 3 == 3 and s.page() == 0          # a full roll: ended, and its page is shown once
    else: ok = p == 0
    l = s.swipe(360, 120, 360, 360); ok = ok and s.page() == 0x4000
    print('  ok  ' if ok else '  FAIL', hex(w), 'roll' if on else 'no roll', r, '->', s.rw()['state'], hex(s.page())); bad += not ok
print('RESULT rubbish', 'FAIL %d' % bad if bad else 'all ok')
