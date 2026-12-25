"""several special cases on the screen and with keys: python tests/review1.py lens|movie|dial|keys|start"""
import os, sys; ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); os.chdir(ROOT); os.makedirs('work/test', exist_ok=True); sys.dont_write_bytecode = True
sys.path[:0] = [os.path.join(ROOT, d) for d in ('sim', 'tests', 'tools')]
from pump import *
W = sys.argv[1]; bad = 0
def ck(ok, *w):
    global bad
    print('  ok  ' if ok else '  FAIL', *w, flush=True); bad += not ok
s = P('CHS'); e = s.e; e.max_insn = 12000000; one = struct.pack('<4I', 1, 0, 0, 0)
def var(n): return e.r32(s.S[n] & 0x0FFFFFFF | 0x40000000)
def setvar(n, v): e.w32(s.S[n] & 0x0FFFFFFF | 0x40000000, v)
def word(taken, st): return 0x52 << 24 | 36 << 16 | taken << 8 | 1 << 6 | 8 | st
def fresh(w=0):
    """official photo page, roll word as given"""
    e.w32(ROLL, 0); s.slot = 1; e.w32(0xC09C3038, 1); s.props = {}; s.files.clear()
    for i in (0x1A00, 0): e.call(0x14930C, CTX, i); s.run()
    for v in ('finished', 'tapped', 'half', 'full', 'asking', 'since', 'dialled', 'owed', 'hidden', 'boxed', 'posted', 'dirty'): setvar(v, 0)
    s.ready(); e.w8(0xC09B7EE8, 1); e.w32(0xC15147C8, 0); e.w32(0xC1513908, 0); s.tick(); s.pump(0x33); s.tick(); e.w32(ROLL, w); e.call(s.S['take_over'], 1) if w and 'take_over' in s.S else None; s.tick(100, 3); s.jobs.clear(); s.store.clear(); s.log.clear()
def pic(n): im = s.shot(None); im.save('work/test/rv_%s_%s.png' % (W, n)); return im.tobytes()
def names(l): return [t[0] + (' ' + str(t[1]) if t[0] in ('JOB', 'OPEN') else '') + (' ' + str(t[2]) if t[0] == 'OPEN' and len(t) > 2 else '') for t in l]
if W == 'lens':
    fresh(); a0 = pic('photo'); s.pump(0x800E3, one); s.tick(100, 3); official = pic('official_locked'); s.pump(0x800E0, one); s.tick(100, 3)
    fresh(word(3, 1)); r0 = pic('roll'); l = s.pump(0x800E3, one); s.tick(100, 3); x = pic('roll_locked'); print('   msg', s.state()['msg']); ck(x == official, 'lens locked in a roll: the official message is seen')
    s.pump(0x800E0, one); s.tick(100, 3); ck(pic('roll_unlocked') == r0, 'unlocked: the roll screen as before')
    fresh(); s.swipedown(); s.tick(); ck(s.page() == 0x4000, 'swiped down'); e.w32(0xC15147B4, 1); s.ptap(360, 400); s.work(); s.tick(100, 3); ck(s.page() == 0 and s.rw()['state'] == 'READY', 'START with the lens locked', s.state()['msg'], s.rw()['state'])
    x = pic('start_locked'); e.w32(0xC15147B4, 0); s.tick(100, 3); y = pic('start_unlocked'); ck(x != y, 'message first, then the roll screen')
if W == 'movie':
    fresh(word(36, 3)); s.tick(100, 3); ck(s.page() == 0x4001, 'finished'); s.live_start(); ck(s.rw()['state'] == 'OFF' and s.view[4:] == (40, 0, 640, 480), 'the roll has ended with our page, whole picture behind it', s.rw()['state'], s.view)
    l = s.pump(0x10042); s.tick(100, 2); print('   ', show(l)); ck(s.page() == 0x2000 and s.view[4:] == (40, 0, 640, 480), 'movie page: whole picture at once', hex(s.page()), s.view); s.live_start(); ck(s.view[4:] == (40, 0, 640, 480), 'and with every packet', s.view)
if W == 'movie2':
    fresh(word(36, 3)); s.tick(100, 3); s.slot = 5; s.pump(0x200C0, 5); l = s.pump(0x10030); s.tick(100, 2); s.live_start(); print('    dial to movie on the page "finished", half press:', names(l), hex(s.page()), s.view)
    if s.page() == 0: l = s.pump(0x10031); s.tick(100, 2); print('    let go:', names(l), hex(s.page()))
    ck(s.page() == 0x2100 and s.view[4:] == (40, 0, 640, 480), 'movie page, whole picture', hex(s.page()), s.view); s.slot = 1; l = s.pump(0x200C0, 1); print('    dial back:', names(l), hex(s.page())); s.tick(100, 3); s.live_start(); ck(s.page() == 0 and s.rw()['state'] == 'OFF', 'back on the photo page: the roll is over', hex(s.page()), s.rw()['state']); ck(s.view[4:] == (40, 0, 640, 480), 'whole picture', s.view)
    fresh(word(3, 1)); e.call(0x14930C, CTX, 0x2100); s.run(); s.tick(100, 2); s.live_start(); ck(s.view[4:] == (40, 0, 640, 480), 'switched on with the dial on movie: whole picture', s.view)
if W == 'dial':
    R = {}
    for b in (3, 2, 0):
        fresh(); s.slot = b; R[1, b] = names(s.pump(0x200C0, b)); print('   official, 1 ->', b, R[1, b], hex(s.page()))
    fresh(); s.slot = 5; ref = names(s.pump(0x200C0, 5)); print('   official way:', ref); ck(s.page() == 0x2100, 'official: movie page')
    fresh(word(3, 1)); s.slot = 5; l = s.pump(0x200C0, 5); ck(s.page() == 0 and not names(l), 'roll, dial to movie: nothing', names(l)); s.tick(); s.pdouble(450, 300); s.tick(); l = s.ptap(490, 310); print('   cancel:', names(l)); ck(s.page() == 0x2100, 'cancelled: movie page', hex(s.page()))
    ck([x for x in ref if x.startswith('JOB')] == [x for x in names(l) if x.startswith('JOB') and x not in ('JOB %x' % s.S['save_job'],)][-len([x for x in ref if x.startswith('JOB')]):], 'the same jobs as the official way')
    fresh(); s.swipedown(); s.tick(); s.slot = 5; s.pump(0x200C0, 5); s.tick(); ck(s.page() == 0x4000, 'dial on our page: it stays'); l = s.t(D0, 360, 360) + s.t(D3, 360, 200) + s.t(0x400D6, 360, 120) + s.t(D1, 360, 120); ck(s.page() == 0x2100, 'closed: movie page', hex(s.page()), names(l))
    fresh(); s.swipedown(); s.tick(); s.slot = 3; s.pump(0x200C0, 3); l = s.t(D0, 360, 360) + s.t(D3, 360, 200) + s.t(0x400D6, 360, 120) + s.t(D1, 360, 120); ck(s.page() == 0 and names(l)[-len(R[1, 3]):] == R[1, 3], 'dial to S on our page, closed: the camera is told as at a turn on the photo page', names(l))
    fresh(); s.swipedown(); s.tick(); s.slot = 3; s.pump(0x200C0, 3); l = s.pump(0x10030); ck(s.page() == 0, 'half press leads to the photo page', names(l)); l = s.pump(0x10031); ck(names(l)[:len(R[1, 3])] == R[1, 3], 'with the next key the camera is told as at a turn on the photo page', names(l)); l = s.pump(0x10030); ck(not [x for x in names(l) if '7d528' in x], 'only once', names(l))
    fresh(word(3, 1)); T = []; e.code_hooks[s.S['photo_msg']] = lambda m: T.append(('photo_msg', hex(m.r32(m.r[1] + 8)))); e.code_hooks[s.S['official_msg']] = lambda m: T.append(('official', hex(m.r32(m.r[1] + 8))))
    s.slot = 5; s.pump(0x200C0, 5); s.slot = 2; l = s.pump(0x200C0, 2); print('   ', T, 'state', s.state()); fresh(word(3, 1)); T.clear(); s.slot = 2; print('    in a roll 1 -> 2:', names(s.pump(0x200C0, 2)), T); s.slot = 3; print('    in a roll 2 -> 3:', names(s.pump(0x200C0, 3)), T)
    fresh(word(3, 1)); s.slot = 5; s.pump(0x200C0, 5); s.slot = 2; l = s.pump(0x200C0, 2); ck(T[-1] == ('official', '0x200c0') and s.page() == 0 and not var('dialled'), 'dial to movie and back in a roll: the official page hears of it', names(l), T[-2:])
if W == 'keys':
    def key(*k): r = []; [r.extend(s.pump(x, y) if y is not None else s.pump(x)) for x, y in k]; return names(r)
    H, F1, F0, H0, FOC = (0x10030, None), (0x10032, None), (0x10033, None), (0x10031, None), (3, 1); ended = []
    e.code_hooks[0x7D254] = lambda m: ended.append(1)
    for speed, name in ((0x4D, 'TIME'), (0x48, 'BULB'), (0x20, '1/60')):
        for taken in (3, 35):
            fresh(word(taken, 1)); s.props = {0x13: speed}; s.slot = 4; ended.clear(); l = key(H, FOC, F1); ck('JOB 7d650' in l, name, taken + 1, 'press: a photo', l)
            if name != 'BULB': key(F0, H0)
            s.expose(); st = s.rw()['state']; s.tick(100, 400); ck(s.page() == 0 and not ended and s.rw()['state'] == st, '  40 s later: still the photo page', hex(s.page()), st)
            if name == 'BULB': l = key(F0); ck(s.page() == 0, '  let go: goes to the official page', l); l = key(H0); print('     ', l)
            else:
                l = key(H, F1); ck((len(ended) == 1) == (name == 'TIME') and not [x for x in l if '7d650' in x], '  pressed again: ends it' if name == 'TIME' else '  pressed again: nothing', l); key(F0, H0)
            s.pump(5, 0); s.closed(36); s.tick(100, 2); print('      photo over:', hex(s.page()), s.rw()['state'], 'flag', e.r8(0xC09B7EE8)); ck((s.page() == 0x4001) == (taken == 35), '  the page "finished" comes now' if taken == 35 else '  photo page')
            if taken == 3: l = key(H, FOC, F1, F0, H0); ck(not [x for x in l if x.startswith('JOB')], '  not wound on: no shutter', l); s.pump(0x200C1, 1); e.w32(0xC09B7EE4, 1); l = key(H, FOC, F1); ck('JOB 7d650' in l, '  wound on: the next photo', l)
    # the module comes during a press
    base = {p: bytes(g) for p, g in e.pages.items()}
    for name, before, after, want in (('let go, pressed again', [H, FOC], [H0, (4, 0), H, FOC, F1], ['JOB 7d5fc', 'JOB 7d548', 'JOB 7d650']), ('pressed through at once', [H, FOC], [F1], ['JOB 7d650']), ('nothing pressed', [], [H, FOC, F1], ['JOB 7d548', 'JOB 7d650'])):
        fresh(); e.w32(ROLL, 0)
        for p_ in s.o.patches: e.w32(p_[0], p_[1])
        for i in (54, 55): e.w32(0x61BB10 + 4 * i, 0); e.w32(0x4061BB10 + 4 * i, 0)
        setvar('installed', 0); e.dcache.clear(); l = key(*before); e.w32(ROLL, word(3, 1)); e.call(s.S['begin']); e.dcache.clear(); bad_ = [hex(p_[0]) for p_ in s.o.patches if e.r32(p_[0]) == p_[1]]; ck(not bad_, 'all words changed', bad_); ck(var('installed') == 1, 'module comes:', name, l); s.tick(); l = key(*after); ck([x for x in l if x.startswith('JOB')] == want, '  jobs', l)
if W == 'start':
    fresh(); e.w32(0xC15147B8, 1); s.swipedown(); s.tick(); ck(s.page() == 0, 'self-timer counts: no page'); e.w32(0xC15147B8, 0); s.swipedown(); s.tick(); ck(s.page() == 0x4000, 'swiped down'); a = pic('choose')
    setvar('job', 1); s.tick(100, 2); b = pic('still_saving'); r = e.call(s.S['roll_refused']); ck(r == 8 and a != b, 'photos on their way: refused', r); s.ptap(360, 400); ck(s.page() == 0x4000 and s.rw()['state'] == 'OFF', 'START does nothing'); setvar('job', 0); s.tick(100, 2); ck(pic('again') == a, 'stored: START is back by itself')
    for p in (0x6A, 0x6B):
        s.props = {p: 1}; s.tick(100, 2); r = e.call(s.S['roll_refused']); ck(r == 12, 'bracketing %x refused' % p, r); s.props = {}
    s.tick(100, 2); s.ptap(360, 400); s.work(); s.tick(100, 2); ck(s.page() == 0 and s.rw()['state'] == 'READY', 'started'); s.props = {0x6A: 1}; s.tick(100, 2); l = names(s.pump(0x10030)); ck(not l, 'bracketing set in a roll: no shutter', l); pic('bracketing')
print('RESULT', W, 'FAIL %d' % bad if bad else 'all ok')
