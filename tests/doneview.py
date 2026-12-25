"""the page of a finished roll in every state of the contact sheet, its taps, and the tab 2 in 1: python tests/doneview.py CHS|ENG|CHT"""
import os, sys; ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); os.chdir(ROOT); os.makedirs('work/test', exist_ok=True); sys.dont_write_bytecode = True
sys.path[:0] = [os.path.join(ROOT, d) for d in ('sim', 'tests', 'tools')]
L = sys.argv[1]
src = open('tests/review1.py', encoding='utf-8').read(); src = src[:src.index("if W == 'lens':")].replace("P('CHS')", "P('%s')" % L)
sys.argv = ['x', 'dv']; exec(compile(src, 'rv', 'exec'))
from PIL import Image
A = s.S['sheet'] & 0x0FFFFFFF | 0x40000000; get = lambda: [e.r32(A + 4 * i) for i in range(5)]
def put(*v): [e.w32(A + 4 * i, x) for i, x in enumerate(v)]
im = []; g = lambda: im.append(s.shot(None).convert('RGB').resize((720, 480)))
def finished(): fresh(word(36, 3)); s.tick(100, 3); s.jobs.clear(); return s.page() == 0x4001
ck(finished(), 'finished'); g()
JOB = s.S['sheet_job']; started = lambda: any(j[0] & ~1 == JOB & ~1 for j in s.jobs)
s.ptap(478, 246); s.tick(100, 2); ck(get()[0] == 1 and started(), 'button: the sheet is made', get()); put(1, 10, 36, 0, 0); s.tick(100, 2); g()
s.ptap(590, 350); s.tick(100, 2); ck(s.page() == 0x4001 and get()[4] == 1, 'at work: only STOP, right half', get(), hex(s.page())); put(1, 10, 36, 0, 0); s.ptap(300, 350); ck(s.page() == 0x4001 and get()[4] == 1, 'at work: only STOP, left half', get())
put(1, 10, 36, 0, 0); s.ptap(478, 246); ck(get()[4] == 0 and get()[0] == 1, 'at work: a tap above does nothing', get())
put(0, 10, 36, 0, 1); s.jobs.clear(); s.tick(100, 2); s.ptap(478, 246); s.tick(100, 2); ck(get()[0] == 1 and get()[4] == 0 and started(), 'stopped: it can be made again', get())
put(2, 36, 36, 0, 0); s.tick(100, 2); g(); s.jobs.clear(); s.ptap(478, 246); s.tick(100, 2); ck(get()[0] == 2 and not started(), 'done: no second sheet', get())
put(2, 36, 36, 3, 0); s.tick(100, 2); e.w32(s.S['drawn_sheet'] & 0x0FFFFFFF | 0x40000000, 0); s.tick(100, 2); g()
put(3, 0, 36, 0, 0); s.tick(100, 2); g(); s.jobs.clear(); s.ptap(478, 246); s.tick(100, 2); ck(get()[0] == 1 and started(), 'failed: a tap tries again', get())
put(3, 36, 36, 36, 0); s.tick(100, 2); g(); put(0, 0, 0, 0, 0)
l = s.ptap(590, 350); ck(s.page() == 0 and s.rw()['state'] == 'OFF', 'OK leads to the photo page', hex(s.page()))
s.swipedown(); s.tick(); s.ptap(545, 30) if False else None
finished(); s.ptap(350, 350); s.tick(100, 2); ck(s.page() == 0x4000, 'new roll', hex(s.page())); s.ptap(170, 30); s.tick(100, 2); g()
o = Image.new('RGB', (4 * 485 + 10, 2 * 330 + 10), (60, 60, 60)); [o.paste(x.resize((480, 320)), (5 + 485 * (i % 4), 5 + 330 * (i // 4))) for i, x in enumerate(im)]; o.save('work/test/doneview_%s.png' % L)
print('RESULT doneview', L, 'FAIL %d' % bad if bad else 'all ok')
