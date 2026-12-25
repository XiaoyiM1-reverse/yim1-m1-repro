"""double taps on buttons that change the page, the power lever and all keys on page 4001 while the sheet is made, the refresh function after leaving, late drawing"""
import os, sys; ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); os.chdir(ROOT); os.makedirs('work/test', exist_ok=True); sys.dont_write_bytecode = True
sys.path[:0] = [os.path.join(ROOT, d) for d in ('sim', 'tests', 'tools')]
src = open('tests/review1.py', encoding='utf-8').read(); src = src[:src.index("if W == 'lens':")]
PART = sys.argv[1]; sys.argv = ['x', 'tp']; exec(compile(src, 'rv', 'exec'))
A = s.S['sheet'] & 0x0FFFFFFF | 0x40000000; get = lambda: [e.r32(A + 4 * i) for i in range(5)]
def put(*v): [e.w32(A + 4 * i, x) for i, x in enumerate(v)]
def finished(): fresh(word(36, 3)); s.tick(100, 3); s.jobs.clear(); return s.page() == 0x4001
if PART == 'taps':
    for y in (320, 345, 357, 370, 383):
        finished(); s.pdouble(350, y); s.tick(100, 2); ck(s.page() == 0x4000 and s.rw()['state'] == 'OFF', 'double tap on NEW ROLL, y %d' % y, hex(s.page()), s.rw()['state'])
    s.ptap(360, 400); s.tick(100, 2); ck(s.page() == 0 and s.rw()['state'] == 'READY', 'START a moment later')
    fresh(); s.swipedown(); s.tick(); s.pdouble(360, 400); s.tick(100, 2); ck(s.page() == 0 and s.rw()['state'] == 'READY' and not var('asking'), 'double tap on START: no question', hex(s.page()), s.rw()['state'], var('asking'))
    s.tick(100, 6); s.pdouble(450, 300); s.tick(); ck(var('asking') == 1, 'double tap later: the question'); s.ptap(230, 310); s.tick(); ck(not var('asking') and s.rw()['state'] == 'READY', 'go on')
    s.pdouble(450, 300); s.tick(); s.pdouble(490, 310); s.tick(100, 2); ck(s.rw()['state'] == 'OFF' and s.page() == 0, 'double tap on CANCEL ROLL: cancelled', s.rw()['state'])
    fresh(); s.swipedown(); s.tick(); l = s.pdouble(666, 30); s.tick(); ck(s.page() == 0 and 'SHOT!' not in names(l), 'double tap on X', names(l))
    fresh(); s.swipedown(); s.tick(); s.ptap(170, 30); s.tick(); s.pdouble(360, 400); s.work(); s.tick(100, 3); ck(s.page() == 0 and e.r32(SETUP) & 0x100, 'double tap on "2 in 1 on"', hex(e.r32(SETUP)))
    s.swipedown(); s.tick(); s.pdouble(360, 400); s.tick(100, 2); ck(s.page() == 0x4000 and not e.r32(SETUP) & 0x100, 'double tap on "2 in 1 off"', hex(e.r32(SETUP)))
if PART == 'keys':
    for ev in (0x10021, 0x10030, 0x10040, 0x10041, 0x10042, 0x10050, 0x10051, 0x10054, 0x10070, 0x10080, 0x200C0):
        finished(); put(1, 10, 36, 0, 0); s.pump(ev, 1); g = get(); ck(g[4] == 1, 'event %X while the sheet is made: stop at once, page %x' % (ev, s.page()), g); put(0, 0, 0, 0, 0)
if PART == 'refresh':
    for ev, n in ((0x10030, 'half press'), (0x10054, 'Q')):
        finished(); s.pump(ev); ck(e.r32(0xC15149E0) == 0x12AAB8 and s.page() == 0, 'refresh of the photo page after leaving with ' + n, hex(e.r32(0xC15149E0)), hex(s.page()))
        s.tick(100, 3); ck(e.r32(0xC15149E0) == 0x12AAB8, '  still after the tick', hex(e.r32(0xC15149E0)))
    finished(); s.ptap(590, 350); s.tick(100, 3); ck(e.r32(0xC15149E0) == 0x12AAB8, 'and with OK', hex(e.r32(0xC15149E0)))
    # late drawing: the request of the tick is served when the page has already changed
    fresh(); s.tick(100, 6); a = pic('photo')
    for f in ('shoot_draw', 'choose_draw', 'done_draw'): e.call(s.S[f], 0); ck(pic('x') == a, f + ' does nothing on the normal photo page')
print('RESULT taps2 ' + PART, 'FAIL %d' % bad if bad else 'all ok')
