"""the two labels LIVE and DATE in the screen emulator, official page code around them.   python tests/t_labels.py PART (0 display, 1..4 gestures)"""
import os, sys; ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); os.chdir(ROOT); os.makedirs('work/test', exist_ok=True); sys.dont_write_bytecode = True
sys.path[:0] = [os.path.join(ROOT, d) for d in ('sim', 'tests', 'tools')]
from disp import *
import collections, build_module as BP
part = int(sys.argv[1]); t0 = time.time(); bad = 0
DW, DON = 0xC141108C, 0x45544144
def chk(ok, *w):
    global bad
    print('  ok  ' if ok else '  FAIL', *w, flush=True); bad += not ok
def show_state(e):
    for a, v in ((0xC15147B4, 0), (0xC15147C0, 0), (0xC09C306C, 1), (0xC09BBF58 + 0x184, 0xC09B8088)): e.w32(a, v)
    e.w8(0xC1514787, 0)
COL = {'white': {0xCE, 0xDB}, 'green': {0x7C, 0x9E}, 'grey': {0xA9, 0xC9}}
BOX = {'LIVE': (318, 399), 'DATE': (224, 312)}
def colour(d, k):
    x0 = BOX[k][0]; h = collections.Counter(d[720 * y + x] for y in range(4, 34) for x in range(x0, x0 + 26)); return max(COL, key=lambda c: sum(h[v] for v in COL[c])) if any(h[v] for c in COL for v in COL[c]) else 'nothing'
if part == 0:
    e = fresh(); show_state(e); jobs = []
    def tick():
        got = []; e.hooks[0x56984] = lambda m: (got.append([m.r32(m.r[0] + 4 * i) for i in range(3)]), m.r.__setitem__(0, 0), True)[2]
        e.call(SYM['gui_tick'])
        for q in got: task(e, q[0], q[1], q[2] & 255)
        return len(got)
    R.clear(e, 0x18); full = e.r32(LV + 0x41C); task(e, full, 0xF); d0 = display(e, 3)
    chk((colour(d0, 'LIVE'), colour(d0, 'DATE')) == ('white', 'grey'), 'full redraw on a camera whose store has nothing: LIVE', colour(d0, 'LIVE'), 'DATE', colour(d0, 'DATE'))
    cols = [x for x in range(720) if any(d0[720 * y + x] in COL['grey'] | {0x26} for y in range(4, 34)) and 224 <= x < 318]; print('  DATE label covers x', min(cols), 'to', max(cols))
    chk(min(cols) >= 224 and max(cols) < 312, 'inside its own box')
    screen(e).save('work/test/screen_off.png')
    def step(name, live, date, changes=1, only=None):
        global d0
        n = tick(); d = display(e, 3); s = colour(d, 'LIVE'), colour(d, 'DATE'); out = [i for i, (a, b) in enumerate(zip(d0, d)) if a != b and not any(BOX[k][0] <= i % 720 < BOX[k][1] and i // 720 < 38 for k in ([only] if only else BOX))]
        chk(s == (live, date) and n == changes, name, '-> display shows LIVE', s[0], 'DATE', s[1], ', requests', n); chk(not out, 'nothing else on the display changes', len(out)); d0 = d
    step('nothing happens', 'white', 'grey', 0)
    e.w32(DW, DON); step('date on', 'white', 'white', only='DATE'); step('again', 'white', 'white', 0); screen(e).save('work/test/screen_on.png')
    e.w32(SW, OFF); step('live off', 'grey', 'white', only='LIVE'); e.w32(DW, 0); step('date off', 'grey', 'grey', only='DATE'); e.w32(DW, 0x12345678); step('strange word', 'grey', 'grey', 0)
    e.w32(DW, DON); e.w32(SW, 0); step('both on in one go', 'white', 'white')
    a = SYM['clips']; ID = 5; e.w32(0x415D8000 + 4 * 13, ID); e.w32(0x415D8000 + 4 * 28, 0x33664C50); tcb = 0xC15BC2B0 + 0x74 * ID
    e.w32(tcb + 0x14, BP.flashed()['live_task']); e.w8(tcb + 0x23, 2); chk(e.call(SYM['alive']) == 1, 'the recorder counts as alive')
    e.w32(a, 1); step('photo taken, live view not back yet', 'white', 'white', 0); e.w32(a + 20, 5); step('clip is being recorded', 'green', 'white', only='LIVE'); e.w32(a, 0); e.w32(a + 20, 0); step('clip stored', 'white', 'white', only='LIVE')
    e.w8(0xC1401190, 1); step('RAW files only', 'white', 'grey', only='DATE'); e.w8(0xC1401190, 2); step('RAW and JPEG', 'white', 'white', only='DATE'); e.w8(0xC1401190, 0); step('JPEG', 'white', 'white', 0)
    e.w8(0xC140112D, 0x31); step('HDR scene', 'grey', 'grey'); e.w8(0xC140112D, 0x7F); step('HDR off', 'white', 'white')
else:
    A, B = fresh(False), fresh(True)
    for e in (A, B): draw(e, log=False)
    snap = lambda e: {p: bytes(g) for p, g in e.pages.items()}
    def back(e, s):
        for p in list(e.pages):
            g = e.pages[p]; b = s[p] if p in s else bytes(len(g))
            if g != b: g[:] = b
    text = lambda l: ' '.join((t[0] + ':' + ','.join(map(str, t[1:])))[:60] if isinstance(t, tuple) else 'ERR ' + str(t)[:90] for t in l) or '-'
    sa, sb = snap(A), snap(B); print('ready %.0f s' % (time.time() - t0), flush=True)
    items = []; real = {}
    def run(e, s, evs, hdr=False):
        back(e, s); r = []; n = [0, 0]; w = [e.r32(SW), e.r32(DW)]
        if hdr == 'raw': e.w8(0xC1401190, 1)
        elif hdr: e.w8(0xC140112D, 0x31)
        for i, x, y in evs:
            l, err = ev(e, i, x, y); r += list(l) + ([err] if err else []); q = [e.r32(SW), e.r32(DW)]
            for k in (0, 1): n[k] += q[k] != w[k]
            w = q
        return r, n, w
    def case(name, evs, live, date, hdr=False):
        ra, _, _ = run(A, sa, evs, hdr); rb, n, w = run(B, sb, evs, hdr); r2 = [t for t in rb if not (isinstance(t, tuple) and t[0] == 'JOB')]
        chk(n == [live, date] and (live + date or text(ra) == text(rb)), name + ':', 'LIVE switched', n[0], 'DATE', n[1], '| official', text(ra), '| ours', text(rb))
        return w
    DN0, UP0, MV, HOLD, DBL, UPS, DNS, LFS, RTS = 0x400D0, 0x400D1, 0x400D3, 0x400D5, 0x400D2, 0x400D6, 0x400D7, 0x400D8, 0x400D9
    tap = lambda x, y=20: [(DN0, x, y), (UP0, x, y)]
    if part == 1:
        w = case('tap on DATE', tap(268), 0, 1); chk(w[1] == DON and w[0] == 0, 'the word says DATE', hex(w[1]))
        w = case('tap on DATE twice', tap(268) + tap(268), 0, 2); chk(w == [0, 0], 'and is empty again', w)
        case('left end', tap(222), 0, 1); case('right end', tap(314), 0, 1); case('first column of LIVE', tap(315), 1, 0); case('LIVE', tap(360), 1, 0)
    if part == 2:
        case('flash symbol', tap(217), 0, 0); case('ISO', tap(110), 0, 0); case('below the zone', tap(268, 45), 0, 0); case('last line of the zone', tap(268, 43), 0, 1); case('middle of the screen', tap(268, 240), 0, 0)
        case('pressed on DATE, lifted on LIVE', [(DN0, 300, 20), (MV, 330, 20), (UP0, 330, 20)], 0, 0); case('pressed on LIVE, lifted on DATE', [(DN0, 330, 20), (MV, 300, 20), (UP0, 300, 20)], 0, 0)
    if part == 3:
        case('swipe down from DATE', [(DN0, 268, 20), (MV, 268, 60), (DNS, 268, 200), (UP0, 268, 200)], 0, 0); case('swipe right over both', [(DN0, 240, 20), (MV, 330, 20), (RTS, 420, 20), (UP0, 420, 20)], 0, 0)
        case('drifts 12 pixels', [(DN0, 268, 20), (MV, 272, 32), (UP0, 272, 32)], 0, 1); case('lifted far below', [(DN0, 268, 20), (UP0, 268, 300)], 0, 0)
        case('RAW only: tap on DATE', tap(268), 0, 0, 'raw'); case('RAW only: tap on LIVE', tap(360), 1, 0, 'raw')
        case('HDR scene: tap on DATE', tap(268), 0, 0, True); case('HDR scene: tap on LIVE', tap(360), 0, 0, True)
    if part == 4:
        case('double tap on DATE', [(DN0, 268, 20), (UP0, 268, 20), (DN0, 268, 20), (DBL, 268, 20), (UP0, 268, 20)], 0, 2); case('held on DATE', [(DN0, 268, 20), (HOLD, 268, 20), (UP0, 268, 20)], 0, 1)
        # what the job stores: official 4475C is replaced by a direct call with our arguments
        for k, x, item in (('DATE', 268, 0x8200001F), ('LIVE', 360, 0x8200001D)):
            r, _, _ = run(B, sb, tap(x)); j = [t for t in r if isinstance(t, tuple) and t[0] == 'JOB']; chk(len(j) == 1 and int(j[0][1], 16) == SYM['save_job'] and text(j).endswith(struct.pack('<I', item).hex()), k + ': one job with its own item', text(j))
            got = []; keep = {a: B.hooks.get(a) for a in (0xA8D08, 0x2F8A0)}; B.hooks[0xA8D08] = lambda m: (got.append(('store', m.r[0], hex(m.r[1]))), True)[1]; B.hooks[0x2F8A0] = lambda m: (got.append(('commit',)), True)[1]
            B.w32(SW, OFF); B.w32(0x5FF00000, item); B.call(SYM['save_job'], 0x5FF00000); chk(got == [('store', 1, hex(item)), ('commit',)], k + ': the job stores this item and commits', got)
            for a, h in keep.items():
                if h: B.hooks[a] = h
                else: del B.hooks[a]
print('RESULT labels', part, 'FAIL %d' % bad if bad else 'all ok', '%.0f s' % (time.time() - t0))
