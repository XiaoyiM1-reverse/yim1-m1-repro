"""a walk through the simulated camera of simulator.py: every way between the pages, photos, dials, labels, a film roll.   python tests/window_walk.py CHS|CHT|ENG [nomodule]
Nothing may stop the program ("trouble"), and each step must end on the right page.  Pictures of all steps: work/test/walk_LANG.png"""
import os, sys; ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); os.chdir(ROOT); sys.dont_write_bytecode = True
sys.path[:0] = [os.path.join(ROOT, d) for d in ('sim', 'tests', 'tools')]
from window import *
LANG = sys.argv[1] if len(sys.argv) > 1 else 'CHS'; MOD = 'nomodule' not in sys.argv; c = Camera(LANG, MOD); e = c.e; bad = 0; seen = []
def ck(ok, *t):
    global bad; bad += not ok; print('  ok  ' if ok else '  FAIL', *t, flush=True)
def wait(n=3): [c.step(100) for _ in range(n)]
def go(what, page, *do, look=True):
    for d in do:
        if isinstance(d, tuple): c.tap(*d)
        elif isinstance(d, int): wait(d)
        elif d in ('left', 'right', 'up', 'down'): c.flick(d); wait(2)
        else: c.press(d); wait(2)
    wait(4); p = c.page(); ck(p == page and not c.trouble, what, '-> page %X' % p, *c.trouble[:2]); c.trouble.clear()
    if look: seen.append((what, c.picture()))
def photo(): [(c.press(k), wait(3)) for k in ('half', 'full', 'full_up', 'half_up')]; wait(8)
ck(c.page() == 0 and not c.trouble, 'start', c.trouble[:2]); seen.append(('start', c.picture()))
go('swipe right: menu', 0xB00, 'right'); go('swipe up: next part of the menu', 0xB00, 'up'); go('and the last one', 0xB00, 'up'); go('swipe left: photo screen', 0, 'left')
go('swipe left: colour page', 0x1A00, 'left'); w = e.r32(0xC14110C0) if False else None; go('swipe right: photo screen', 0, 'right')
go('colour page, tap on a picture', 0, 'left', (240, 240))
a = c.view; photo(); photo(); ck(c.shots == 2, 'two photos', c.shots); go('photo screen after them', 0)
go('tap on the picture: focus there', 0, (300, 200), 8); go('PLAYBACK: no pictures on the card', 0xA00, 'play'); go('half press: back', 0, 'half', 'half_up')
go('REC', 0x2000, 'rec'); go('REC again', 0, 'rec')
for n, name in enumerate(('Auto', 'P', 'A', 'S', 'M')): c.mode(n); go('dial to ' + name, 0)
c.mode(3); wait(); s = e.r32(0xC09C3038); c.dial(1); wait(); c.dial(1); go('S: other shutter speeds', 0)
c.mode(5); go('dial to panorama', 0x2100); c.mode(6); go('dial to scenes', 0); go('scenes: swipe left', 0x1E00, 'left'); go('scene page: half press', 0, 'half', 'half_up'); c.mode(7); go('dial to C', 0); go('C: swipe left', 0x2300, 'left')
go('back', 0, 'half', 'half_up'); c.mode(1); go('dial to P', 0)
if MOD:
    for name, x, at in (('LIVE', 370, 0xC1411084), ('DATE', 270, 0xC141108C)):
        a = e.r32(at); c.tap(x, 20); wait(8); b = e.r32(at); c.tap(x, 20); wait(8); ck(a != b and not c.trouble, 'label %s: %08X -> %08X -> %08X' % (name, a, b, e.r32(at)))
    go('swipe down: our page', 0x4000, 'down'); go('START: the roll', 0, 5, (360, 400), 5)
    for k in range(3):
        photo(); n = e.r32(ROLL) >> 8 & 0xFF; ck(c.shots == 3 + k and not c.trouble, 'photo %d of the roll, word %08X' % (k + 1, e.r32(ROLL)), c.trouble[:2]); seen.append(('roll %d' % (k + 1), c.picture()))
        photo(); ck(c.shots == 3 + k, 'not wound on: no photo'); [(c.dial(1), wait(2)) for _ in range(4)]; wait(4)
else: go('swipe down: nothing', 0, 'down')
W = 5; im = Image.new('RGB', (W * 368, (len(seen) + W - 1) // W * 266), (255, 255, 255)); d = ImageDraw.Draw(im)
for i, (t, p) in enumerate(seen): im.paste(p.resize((360, 240), Image.LANCZOS), (i % W * 368 + 4, i // W * 266 + 20)); d.text((i % W * 368 + 6, i // W * 266 + 5), t, fill=(0, 0, 0))
os.makedirs('work/test', exist_ok=True); im.save('work/test/walk_%s%s.png' % (LANG, '' if MOD else '_nomodule'))
print('RESULT walk', LANG, 'FAIL %d' % bad if bad else 'all ok'); sys.exit(1 if bad else 0)
