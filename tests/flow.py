"""film roll in the whole module: official dispatcher, page switch, screen task.   python tests/flow.py CHS|ENG 1|2|3|4  -> work/test/<LANG>_*.png"""
import os, sys; ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); os.chdir(ROOT); os.makedirs('work/test', exist_ok=True); sys.dont_write_bytecode = True
sys.path[:0] = [os.path.join(ROOT, d) for d in ('sim', 'tests', 'tools')]
from modscr import *
from PIL import ImageDraw
L = sys.argv[1] if len(sys.argv) > 1 else 'CHS'; PART = int(sys.argv[2]) if len(sys.argv) > 2 else 1; bad = 0; OUT = 'work/test/%s_' % L
def chk(ok, *w):
    global bad
    print('  ok  ' if ok else '  FAIL', *w, flush=True); bad += not ok
def scene():
    im = Image.new('RGB', (640, 480)); d = ImageDraw.Draw(im)
    for y in range(480): d.line((0, y, 640, y), (96 + y // 6, 140 + y // 8, 190 - y // 8) if y < 300 else (70, 92 - (y - 300) // 6, 58))
    d.polygon([(0, 300), (130, 170), (240, 260), (350, 120), (500, 270), (640, 200), (640, 300)], fill=(84, 104, 120)); d.ellipse((380, 60, 440, 120), fill=(250, 226, 170)); d.rectangle((290, 260, 356, 420), fill=(150, 60, 50)); d.polygon([(280, 260), (323, 215), (366, 260)], fill=(90, 40, 36))
    return im.resize((720, 480), Image.LANCZOS)                                 # the live picture's pixels: 720 columns for the whole width
SC = scene(); s = Mod(L); e = s.e
def below():
    x, y, w, h, X, Y, W, H = s.view; im = Image.new('RGB', (720, 480), (0, 0, 0))
    if e.r32(e.r32(CTX + 0x184)) == 0: im.paste(SC.crop((x, y, x + w, y + h)).resize((W, H), Image.LANCZOS), (X, Y))
    return im
def pic(n): s.shot(below()).save(OUT + n + '.png')
shots = []; e.code_hooks[0x15EC04] = lambda m: shots.append(1)
half = lambda: s.ev(0x10030); off = lambda: s.ev(0x10031); full = lambda: s.ev(0x10032); up = lambda: s.ev(0x10033)
opened = lambda l: [t[2] for t in l if t[0] == 'OPEN']; jobs = lambda l: [t[1] for t in l if t[0] == 'JOB']
for i in (0x1A00, 0): e.call(0x14930C, CTX, i); s.run()
s.tick(); base = s.shot(SC); base.save(OUT + '0_official.png')
S = lambda: e.r32(SETUP)
def fresh_state():
    S0 = 0xC151475C
    for a, v in ((0xC15147B4, 0), (0xC15147B8, 0), (0xC15147C0, 0), (0xC09C306C, 1), (0xC09B84E0, 1), (0xC09B7EE4, 1), (S0, 0), (S0 + 0xB0, 0)): e.w32(a, v)
    e.w8(0xC09B7EE4 + 5, 1); e.w32(0xC09B7EE4 + 0x18, 1); e.w8(S0 + 0x22, 0); e.w8(0xC1514787, 0)
def photo(n):
    s.expose(); s.tick(30); s.closed(n); s.tick(); e.w8(0xC09B7EE8, 1)                          # the camera's message 5 does this after every photo
n = len(s.jobs)
if PART == 1:
    e.w32(0xC09B7EE4, 0); s.swipe(360, 120, 360, 360); chk(s.page() == 0, 'page not ready: swipe down opens nothing'); e.w32(0xC09B7EE4, 1)
    l = s.swipe(360, 120, 360, 360); chk(s.page() == 0x4000 and opened(l) == ['4000'] and not [t for t in l if t[0] == 'SETPROP'], 'swipe down opens our page, no focus point is set', l); s.tick(); pic('1_start'); print('      drawing: %d instructions' % s.last)
    s.tap(600, 160); chk(S() >> 24 == 0x58 and S() & 3 == 3, 'tap on the fourth box', hex(S())); s.tap(290, 300); chk(S() >> 2 & 3 == 2, 'tap on 72'); s.tap(400, 300); chk(S() & 0x10, 'date on'); s.tap(620, 300); chk(S() & 0x40, 'upright on'); pic('1b_start_other'); w = [x for x in s.work() if '_' in x]; chk(w and all(x.startswith('save_job') for x in w) and s.store[-1] == 'COMMIT', 'the choice is stored', set(w), len(s.store))
    s.swipe(120, 160, 440, 160); chk(S() & 3 == 3, 'a finger that slides from one box to another changes nothing')
    s.tap(280, 160); s.tap(100, 300); s.tap(400, 300); s.tap(620, 300); chk(S() & 0x7F == 0x21, 'back to Portra 400, 36, finder', hex(S())); s.work()
    for k, n in ((0x10030, 'half press'), (0x10054, 'Q')): l = s.ev(k); s.ev(k + 1); chk(s.page() == 0, n + ' on our page: back to the photo screen', opened(l)); s.swipe(360, 120, 360, 360)
    l = s.swipe(360, 360, 360, 100); chk(s.page() == 0, 'swipe up closes our page', opened(l)); s.swipe(360, 120, 360, 360); s.tap(670, 30); chk(s.page() == 0, 'x closes our page'); s.swipe(360, 120, 360, 360)
    # reasons
    for name, on, undo in (('no card', lambda: setattr(s, 'card', 2), lambda: setattr(s, 'card', 1)), ('scene', lambda: setattr(s, 'slot', 6), lambda: setattr(s, 'slot', 1)), ('raw', lambda: e.w8(FORMAT, 1), lambda: e.w8(FORMAT, 0)), ('burst', lambda: s.props.__setitem__(0x64, 1), lambda: s.props.clear()),
                           ('phone', lambda: setattr(s, 'net', 1), lambda: setattr(s, 'net', 0)), ('full', lambda: e.w32(0xC1424AFC, 0), lambda: e.w32(0xC1424AFC, 500)), ('upright 3:2', lambda: (s.aspect(1), e.w32(SETUP, S() | 0x40)), lambda: (s.aspect(0), e.w32(SETUP, S() & ~0x40)))):
        on(); s.tap(360, 400); chk(s.page() == 0x4000 and not s.rw()['magic'], 'START refused:', name); pic('r_' + name.replace(' ', '_').replace(':', '')); undo()
if PART == 2:
    s.swipe(360, 120, 360, 360)
    l = s.tap(360, 400); chk(s.page() == 0 and s.rw() == dict(magic='R', size=36, taken=0, film=1, up=0, finder=1, date=0, state='READY'), 'START', s.rw(), l[-6:]); j = s.work(); chk('begin_job' in j and s.store[-1] == 'COMMIT' and e.r32(FIRST) == s.clock, 'number of the roll, stored', j); s.live_start(); s.tick(); pic('2_roll_0'); print('      drawing: %d instructions, view' % s.last, s.view)
    a = s.shot(SC).tobytes()
    for f in (0x12A3EC, 0x12CB4C, 0x12AAB8, 0x12C8D8, 0x12B500, 0x12BC28): s.draw(f, 0xF)
    chk(s.shot(SC).tobytes() == a, 'six official drawing functions of the photo page: nothing changes on the screen')
    n = len(s.jobs); l = half(); chk('7d548' in jobs(l), 'half press reaches the official focus job', jobs(l)); l = off(); print('      let go:', jobs(l)); chk(s.shot(SC).tobytes() == a, '  and draws nothing')
    for k in (0x10040, 0x10041, 0x10042, 0x10050, 0x10051, 0x10054, 0x10055): l = s.ev(k); chk(s.page() == 0 and not l, 'key %x is dead during the roll' % k)
    l = s.swipe(200, 240, 500, 240) + s.swipe(500, 240, 200, 240) + s.swipe(360, 100, 360, 300) + s.tap(300, 200) + s.tap(360, 20); chk(s.page() == 0 and not l, 'menu, colour page, our page, focus tap, labels are dead', l)
    fresh_state(); l = half(); s.evd(3, 1); l += full(); chk('7d548' in jobs(l) and len(shots) == 1, 'half and full press reach the official program', jobs(l), len(shots)); s.expose(); s.tick(30); chk(s.rw()['state'] == 'EXPOSED' and s.rw()['taken'] == 1, 'counted at the exposure', s.rw()); up(); off(); s.closed(12); chk(e.r32(LAST) == 604 << 16 | 12 and list(s.files.values()) == [b'604YICAM\\P0000012.JPG 01/36   \r\n'], 'list on the card', s.files); s.tick(); pic('3_not_wound')
    l = half() + full() + up() + off(); chk(not l and len(shots) == 1, 'not wound: shutter key does nothing', l)
    l = s.ev(0x200C1); chk(s.rw()['state'] == 'READY' and not [t for t in l if t[0] == 'SETPROP'], 'dial winds on', l); l = s.ev(0x200C1); chk(s.rw()['state'] == 'READY' and not l, 'further clicks do nothing'); s.tick(); pic('4_wound')
    for k in range(11): photo(13 + k); s.ev(0x200C1)
    s.tick(); chk(s.rw()['taken'] == 12, '12 photos', s.rw()); pic('4b_12')
    s.double(450, 300); chk(s.rw()['state'] == 'READY' and s.page() == 0, 'double tap asks, its own release answers nothing'); s.tick(); pic('5_question'); s.tap(230, 310); s.tick(); chk(s.shot(SC).tobytes() != a and s.rw()['state'] == 'READY', 'keep shooting')
    s.double(450, 300); half(); off(); s.tick(); chk(s.rw()['state'] == 'READY', 'half press also closes the question'); pic('5b_after')
    s.slot = 6; s.tick(); pic('6_dial'); l = half() + full(); chk(not l and len(shots) == 1, 'scene mode: no shutter'); s.slot = 5; l = s.ev(0x200C0) + s.ev(0x29); chk(s.page() == 0 and not l, 'dial on movie: the page stays', l); s.slot = 1; l = s.ev(0x200C0); s.tick(); chk(s.page() == 0, 'dial back')
if PART == 3:
    s.swipe(360, 120, 360, 360); s.tap(360, 400); s.work(); s.live_start(); s.tick(); e.w32(ROLL, e.r32(ROLL) | 12 << 8)
    # RAW + JPEG, failed photo, two photos under way
    s.expose(); s.closed(30, kind=b'DNG'); s.closed(30); s.tick(); chk(s.rw()['taken'] == 13, 'RAW + JPEG counts once', s.rw()); s.ev(0x200C1)
    s.expose(); s.closed(31, ok=0); s.tick(); chk(s.rw()['taken'] == 13 and s.rw()['state'] == 'READY', 'photo that did not reach the card: film still there', s.rw())
    s.expose(); s.ev(0x200C1); s.expose(); s.closed(31); s.closed(32); s.tick(); chk(s.rw()['taken'] == 15 and list(s.files.values())[0][-32:] == b'604YICAM\\P0000032.JPG 15/36   \r\n', 'two under way', list(s.files.values())[0][-64:])
    s.ev(0x200C1)
    # switching off and on: official data come back, time starts again
    for k, v in ((0x41C, 0x12A3EC), (0x420, 0x12CB4C), (0x424, 0x12AAB8)): e.w32(PHOTO + k, v)
    for k in range(0xDC, 0x100): e.w32(0xC150B9EC + 4 * k, e.r32(0xC150B9EC + 4 * 0xF3))
    s.now = 300; s.draw(0x12A3EC, 0xF); s.tick(); s.tick(); chk(s.rw()['taken'] == 15 and s.rw()['state'] == 'READY', 'switched off and on: roll goes on'); pic('7_after_restart')
    while s.rw()['taken'] < 35: photo(40 + s.rw()['taken']); s.ev(0x200C1)
    s.expose(); s.tick(30); chk(s.page() == 0 and s.rw()['state'] == 'FULL', 'last photo is on its way: the page stays'); pic('8_last'); s.closed(90); s.tick(); chk(s.page() == 0x4001, 'roll finished -> page 4001', s.rw()); pic('9_finished')
    f = list(s.files.values())[0]; chk(len(f) == 24 * 32, 'list has a line for each of the 24 photos', len(f))
    l = s.tap(380, 350); chk(s.page() == 0x4000 and s.rw()['state'] == 'OFF' and s.rw()['taken'] == 36, 'new roll -> start page', s.rw()); s.work(); chk(s.store[-1] == 'COMMIT', 'the end is stored'); pic('10_start_again')
    s.tap(545, 30); chk(s.page() == 0x4001, 'last roll'); pic('11_last'); s.tap(570, 350); chk(s.page() == 0, 'done'); s.live_start()
    b = [e.r32(PHOTO + k) for k in (0x41C, 0x420, 0x424)]; chk(b == [0x12A3EC, 0x12CB4C, 0x12AAB8], 'official drawing functions are back', [hex(x) for x in b]); s.tick(); s.shot(SC).save(OUT + '12_official_again.png')
    chk(s.shot(SC).tobytes() == base.tobytes(), 'the photo screen looks as before'); chk(s.view == (0, 0, 720, 480, 40, 0, 640, 480), 'whole live picture', s.view)
if PART == 4:
    # cancel; upright; without finder
    s.swipe(360, 120, 360, 360); s.tap(620, 300); s.tap(400, 300); s.tap(360, 400); s.work(); s.live_start(); s.tick(); pic('13_upright'); chk(s.rw()['up'] and s.view[2] == 404, 'upright finder', s.view); s.double(450, 300); s.tap(480, 310); chk(s.page() == 0 and s.rw()['state'] == 'OFF', 'cancelled', s.rw()); s.tick(); chk(s.shot(SC).tobytes() == base.tobytes(), 'photo screen as before after cancelling')
    s.swipe(360, 120, 360, 360); s.tap(500, 300); s.tap(440, 160); s.tap(290, 300); s.tap(360, 400); s.work(); s.tick(); [(photo(200 + k), s.ev(0x200C1)) for k in range(5)]; s.tick(); pic('14_no_finder'); chk(s.rw()['film'] == 2 and s.rw()['size'] == 72 and not s.rw()['finder'], 'UltraMax, 72, no finder', s.rw()); s.double(450, 300); s.tap(480, 310); s.tick()
    chk(s.shot(SC).tobytes() == base.tobytes(), 'photo screen as before')
print('RESULT flow', L, PART, 'FAIL %d' % bad if bad else 'all ok')
