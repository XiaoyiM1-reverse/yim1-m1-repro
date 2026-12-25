"""The flashed file 3.2-f2 in the simulator with our module M1PLUS.BIN on the card (loaded by the loader of 3.2-f2).
camsim.py SCENARIO [name=value ...]; every check prints ok or FAIL."""
import struct, hashlib, time, traceback
import os, sys; ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); os.chdir(ROOT); os.makedirs('work/test', exist_ok=True); sys.dont_write_bytecode = True
sys.path[:0] = [os.path.join(ROOT, d) for d in ('sim', 'tests', 'tools')]
from sndcam import *
from cardread import ExFatReader
import build_module
OPT = {}
MOD = None
def module():
    global MOD
    if MOD is None: MOD = build_module.cached(OPT.get('defines'))
    return MOD
class Cam(SoundCam):
    """+ the live view stands still from FE91C (off) to FE834 (on) + RESTART ms; the module on the card"""
    RESTART = 80
    def __init__(self, mod=True, file='build/3_live/firmware.bin', **kw):
        super().__init__(file=file, verbose=OPT.get('v', 0) > 0, **kw)
        self.hold = None; self.holdn = 0; self.lvlog = []; self.marks = []; self.T = 0
        base = self.io_read
        def io(a, sz):
            if a == 0x301803E8 and self.lv_on and self.hold is not None: return self.hold
            return base(a, sz)
        self.io_read = io
        ic = self.hooks[0x2D40]
        self.hooks[0x2D40] = lambda m: (m.dcache.clear(), ic(m))[1]              # icache_flush: forget decoded instructions
        def off(m):
            if m.hold is None: m.hold = (m.frame() - 1) % 4
            m.holdn += 1; m.lvlog.append((m.ms(), 'off')); m.mark('live view off')
        def on(m):
            n = m.holdn = m.holdn + 1; m.lvlog.append((m.ms(), 'on')); m.mark('live view on')
            def go(mm):
                if mm.holdn == n: mm.hold = None
            m.after(m.RESTART, go)
        self.code_hooks[0xFE91C] = off; self.code_hooks[0xFE834] = on
        self.mod = None
        if mod:
            self.mod, self.o = module()
            fs = self.fs; cl = fs.addfile(fs.root, 'M1PLUS.BIN', len(self.mod)); fs.flush([fs.root] + list(self.dirs.values())); n = fs.spc * 512
            for i, k in enumerate(cl): fs.d.put(fs.c2l(k), self.mod[i * n:(i + 1) * n])
        self.drawn = []
        def osd(m):                                                              # the screen task needs the display interrupt: note who asks, do not draw
            m.drawn.append((round(m.ms()), hex(m.r32(m.r[0])), m.who())); m.r[0] = 0
            if self.mod: self.w32(self.o.sym['drawn'] & 0x0FFFFFFF | 0x40000000, self.look())
            return True
        self.replace(0x56984, osd, 'request to the screen task: noted, not drawn')
        self.overlap = []; self.exps = []
        self.code_hooks[0x11DA14] = lambda m: (m.exps.append(m.ms()), m.mark('exposure (record taken)'))
        self.code_hooks[0x121E3C] = lambda m: m.mark('photo file is created')
        self.code_hooks[0x121EB8] = lambda m: m.mark('photo file is closed: %d' % m.r[0])
        self.code_hooks[0xF06D0] = lambda m: m.mark('file_open mode %d by %s' % (m.r[2], m.who()))
        self.code_hooks[0x1AC3C] = lambda m: m.mark('file_close by %s' % m.who())
        for a in (0x2C4448,): self._ovl(a)
    def _ovl(self, a):
        f = self.hooks[a]
        def g(m):
            r = f(m)
            e = [v['who'] for v in m.engines.values() if v]
            if len(e) > 1 and len(set(e)) > 1: m.overlap.append((round(m.ms()), e))
            return r
        self.hooks[a] = g
    def mark(self, s): self.marks.append((self.ms(), s))
    def sy(self, n): return self.o.sym[n]
    def var(self, n, i=0): return self.r32((self.o.sym[n] & 0x0FFFFFFF | 0x40000000) + 4 * i)
    def clips(self):
        a = self.o.sym['clips']; return [[self.r32(a + 72 * k + 4 * i) for i in range(8)] for k in range(4)]
    def photo_page(self): self.w32(0xC09BBF58 + 0x184, 0xC09B8088)
    def look(self):
        n = 1 if self.r32(0xC1411084) == 0x46464F4C else 2 + any(k[0] and k[5] for k in self.clips())
        if 'signs' in self.o.sym: n |= 0x20 if self.r32(0xC141108C) == 0x45544144 else 0x10      # two labels: LIVE and DATE
        return n
    def shown(self):                                                             # what the official redraw asks: icons are on the screen
        self.w32(0xC15147B4, 0); self.w8(0xC1514787, 0); self.w32(0xC15147C0, 0); self.w32(0xC09C306C, 1)
    def idle(self): return self.r32(0xC1513908) == 0 or self.r32(0xC1513908) >> 31
def chk(ok, *what):
    print(' ', 'ok  ' if ok else 'FAIL', *what, flush=True)
    if not ok: OPT['bad'] = OPT.get('bad', 0) + 1
    return ok
s32 = lambda v: v - (v >> 31 << 32)
def index(d):
    if len(d) < 2048: return None
    x = struct.unpack('<256I', d[-1024:])
    if x[0] != 0x564C314D or x[254] != 0x564C314D or x[255] != 0xD9FF0000: return None
    if x[1] == 1: return {'ver': 1, 'n': x[2], 'photo': x[5]}
    n = x[2] & 255; p = x[5] + (-x[5] & 511); pics = []
    for i in range(n):
        pics.append((s32(x[9 + 2 * i]), d[p:p + x[8 + 2 * i]])); p += x[8 + 2 * i] + 511 & ~511
    r = dict(ver=x[1], n=n, flag=x[2] >> 16, w=x[3], h=x[4], photo=x[5], pics=pics, okpics=p == x[5] + (-x[5] & 511) + x[6], snd=d[p:p + x[7]], rate=x[200], ch=x[201], sndms=s32(x[202]), x=x,
             ok=p + x[7] + 1024 == len(d) and x[5] + x[253] == len(d))
    r['meas'] = dict(zip('fresh good bad full polite spent longest quality encwaits ring stored over back cut closed begun took breaks'.split(), map(s32, x[210:228])))
    r['mic'] = dict(zip('starts yields caller taken lost late wild phase lmin lmax rmin rmax'.split(), map(s32, x[230:242])))
    return r
def files(c):
    r = ExFatReader(c.disk); t = r.tree(); return r, t
def sound_check(c, x, texp):
    """value of the samples against their time; texp = time of the exposure on the virtual clock"""
    v = struct.unpack('<%dh' % (len(x['snd']) // 2), x['snd']); t0 = texp + x['sndms']; err = []; zero = 0; runs = []
    for i in range(0, len(v), 96):
        if v[i] == 0:
            zero += 1
            if not runs or runs[-1][1] != i - 96: runs.append([i, i])
            else: runs[-1][1] = i
            continue
        n0 = int((t0 + i / 48) * 48); best = None
        for dn in range(-3000, 3001):
            n = n0 + dn
            if ((n & 0x7FFF) + ((n >> 15) & 0x7FFF)) >> 1 == v[i] and (best is None or abs(dn) < abs(best)): best = dn
        err.append(best)
    e = [q for q in err if q is not None]
    return dict(ms=round(len(v) / 48), start=x['sndms'], end=round(x['sndms'] + len(v) / 48), lost=err.count(None), err_ms=(round(min(e) / 48, 1), round(max(e) / 48, 1)) if e else None,
                silent=[(round(a / 48 + x['sndms']), round(b / 48 + x['sndms'])) for a, b in runs])
def look(c, old, want=None, sound=True):
    """all new files of the card; want = list: does the k-th JPG have a clip"""
    r, t = files(c); out = []
    print('card problems', r.problems[:4], '| errors', c.errors[:4], '| forced', {hex(k): v for k, v in c.forced.items()})
    chk(not r.problems and not c.errors, 'card and program without faults')
    chk(all(p in t and t[p]['size'] == s for p, s in old.items()), 'old files unchanged')
    new = [p for p in sorted(t) if p not in old]; k = 0
    for p in new:
        d = r.read(t[p]); x = index(d); n = x['photo'] if x else len(d)
        print('%s %d bytes, photo %d %s' % (p, len(d), n, hashlib.sha256(d[:n]).hexdigest()[:12]))
        out.append((p, d, x))
        if not p.endswith('JPG'): continue
        if want is not None: chk(bool(x) == bool(want[k]), 'clip' if want[k] else 'no clip', 'expected')
        k += 1
        if not x or x['ver'] != 2: continue
        by = {q[3]: q for q in c.jpgs}; tm = [a for a, _ in x['pics']]; made = [by.get(b) for _, b in x['pics']]
        chk(x['ok'] and x['okpics'] and x['flag'] == 1, 'index fits the file: %d pictures, %dx%d' % (x['n'], x['w'], x['h']))
        chk(all(made), 'every picture is one the hardware made'); 
        nf = [m[0] for m in made if m]; chk(nf == sorted(set(nf)), 'in the right order, none twice')
        texp = min(c.exps, key=lambda e: abs(e - (made[0][1] - tm[0]))) if made[0] else 0
        d1 = [round(m[1] - texp - a, 1) for m, a in zip(made, tm) if m]; print('    made minus time in the index: %s..%s ms' % (min(d1), max(d1)))
        gap = max((b - a, a, b) for a, b in zip(tm, tm[1:]))
        print('    pictures from %d to %d ms, hole %d..%d, %d before, %d after' % (tm[0], tm[-1], gap[1], gap[2], sum(a <= 0 for a in tm), sum(a > 0 for a in tm)))
        chk(tm[-1] <= 0 and tm[0] >= -1500 and gap[0] < OPT.get('hole', 120), 'pictures only from the 1.5 s before the exposure, none missing', tm[0], tm[-1], gap)
        c.film = getattr(c, 'film', []) + [(tm[0], tm[-1], len(tm), x['x'][6], x['x'][7])]
        print('    measured', x['meas']); print('    sound unit', x['mic'])
        if sound:
            if chk(len(x['snd']) > 0, 'there is sound'): 
                q = sound_check(c, x, texp); print('    sound', q)
                chk(q['lost'] == 0 and (max(map(abs, q['err_ms'])) < 6 if q['err_ms'] else OPT.get('quiet', 0)), 'every sample belongs to its time' + ('' if q['err_ms'] else ' (silence: a clip has waited too long)'))
                chk(q['end'] <= 1 and q['end'] > -40 and abs(q['start'] - tm[0]) < 12, 'sound as long as the pictures')
    return out
def begin(**kw):
    c = Cam(**kw); old = {p: f['size'] for p, f in files(c)[1].items()}
    c.boot(); c.settings(); c.card_in(); c.call_gui(0x2EF7EC); c.photo_page(); c.shown(); c.liveview(); c.run(300); c.T = c.ms()
    if OPT.get('date'):                                                          # date printed into the photos, clock set to 2026-12-22 21:34:56
        c.w32(0xC141108C, 0x45544144); c.hooks[0x109EE8] = lambda m: (m.r.__setitem__(0, 1797975296), True)[1]
        c.nstamp = []; c.code_hooks[c.o.sym['stamp_photo']] = lambda m: c.nstamp.append(round(m.ms()))
    return c, old
half = lambda c: c.gui(0x7D09C, c.block(0, 0, 0))
press = lambda c: c.gui(0x7D14C, c.block(0, 0, 0, 0))
release = lambda c: (c.gui(0x7D198, c.block(0, 0, 0, 0)), c.gui(0x7D0FC, c.block(0, 0, 0)))
def photo(c, limit=20000):
    n = len(c.exps); press(c); c.run_until(lambda m: len(m.exps) > n, limit); c.after(100, lambda m: release(m))
def settle(c, limit=12000):
    """until every exposure has its closed file and no clip is open"""
    c.run_until(lambda m: sum(s.startswith('photo file is closed') for _, s in m.marks) >= len(m.exps) * OPT.get('files', 1) and not any(k[0] for k in m.clips()), limit); c.run(150)
def show(c, a=0):
    t0 = c.exps[0] if c.exps else c.T
    for t, s in c.marks:
        if t >= a: print('  %8.0f  %s' % (t - t0, s))
def finish(c, t0):
    chk(not c.overlap, 'JPEG hardware never used by the photo and by us at the same time', c.overlap[:3])
    if c.mod and 'o' in c.__dict__:
        a, n = 0x415DA000, 32 + len(c.o.data)       # the lower part stays where it was read to, the upper part has moved to 16BC000
        d = c.read_bytes(a, n) + (c.read_bytes(0x416BC000, len(c.mod) - n) if n < len(c.mod) else b''); chk(d == c.mod, 'module in memory unchanged', n, len(c.mod))
    print('  requests to the screen task', len(c.drawn), sorted({d[2] for d in c.drawn}), c.drawn[:4])
    st = c.stacks(); print('  stacks', {hex(e): v for e, v in st.items() if e in (0x121D34, 0x121930, 0x7E294, 0x26A64, c.sym.get('live_task'))})
    chk(all(u < s * 0.9 for u, s in st.values()), 'stacks: at most 90 % used')
    if OPT.get('date'): print('  dates printed at', c.nstamp, 'exposures', [round(t) for t in c.exps])
    print('RESULT', sys.argv[1:], 'FAIL %d' % OPT['bad'] if OPT.get('bad') else 'all ok', '%.0f s' % (time.time() - t0), flush=True)
def single(c, old):
    half(c); c.run(OPT.get('wait', 2200)); photo(c); settle(c); show(c); return look(c, old, [1])
def none(c, old):
    c.mod = None; half(c); c.run(2200); press(c); c.run_until(lambda m: len(m.exps) > 0, 9000); release(c); c.run(3500); show(c); return look(c, old, [1], sound=False)
def quick(c, old):
    """pressed through at once: the module is loaded while the first photo is taken; then a normal one"""
    half(c); c.run(OPT.get('wait', 60)); photo(c); settle(c); c.run(1500); photo(c); settle(c); show(c); return look(c, old, None)
def rapid(c, old):
    half(c); c.run(2200)
    for k in range(OPT.get('n', 3)):
        photo(c); c.run_until(lambda m: m.lvlog and m.lvlog[-1][1] == 'on', 9000); c.run(OPT.get('gap', 300))
        if OPT.get('half', 1): half(c)
    settle(c); show(c); return look(c, old, None)
def burst(c, old):
    if OPT.get('snd'): c.w8(0xC14C7B07, 1); c.code_hooks[0x16448] = lambda m: m.mark('burst sound command %d by %s' % (m.r[0], m.who()))
    c.w8(UI + 0xBF, 1); half(c); c.run(2200); press(c); c.run(OPT.get('hold', 1500)); release(c); settle(c); show(c); return look(c, old, None)
def after(c, old):
    """burst, finger off, a normal photo OPT gap ms later: it must have its pictures before the exposure"""
    c.w8(UI + 0xBF, 1); half(c); c.run(2200); press(c); c.run(OPT.get('hold', 1000)); release(c)
    c.run_until(lambda m: m.lvlog and m.lvlog[-1][1] == 'on', 9000); c.w8(UI + 0xBF, 0); c.run(OPT.get('gap', 2400)); half(c); c.run(300); photo(c); settle(c); show(c); return look(c, old, None)
def raw(c, old):
    c.w8(CAM + 0x24, OPT.get('mode', 2)); half(c); c.run(2200); photo(c); settle(c); show(c)
    chk(not any(k[0] for k in c.clips()), 'no clip is left open'); return look(c, old, None)
def flush(c, old):
    half(c); c.run(2200); photo(c); c.run_until(lambda m: m.lvlog and m.lvlog[-1][1] == 'on', 9000); c.run(OPT.get('wait', 700))
    a = c.ms(); c.call_gui(0x33164, limit=20000); print('finish message (playback, menu) took %.0f ms' % (c.ms() - a)); c.run(500); show(c); return look(c, old, [1])
def again(c, old):
    """photo, playback (finish message ends the save task), back, next photo with a normal half press"""
    half(c); c.run(2200); photo(c); settle(c); c.call_gui(0x33164, limit=20000); c.run(300)
    print('  after the finish message: states', {hex(e): st for _, e, st, _, _ in c.tasks() if e in (0x120D0C, 0x121930, 0x121D34)}); c.run(1800)
    half(c); c.run(300); photo(c); settle(c); show(c); return look(c, old, [1, 1])
def off(c, old):
    """LIVE switched off"""
    c.w32(0xC1411084, 0x46464F4C); half(c); c.run(2200); n = len(c.jpgs); photo(c); settle(c); c.run(1500); show(c)
    chk(len(c.jpgs) == n, 'recorder does nothing'); chk(not any('rec' in str(q) for q in c.slog), 'microphone is not used'); return look(c, old, [0])
def restart(c, old):
    """photo, switched off (memory kept) and on again, photo pressed through at once without a half press before"""
    import camera
    half(c); c.run(2200); photo(c); settle(c); c.call_gui(0x33164, limit=20000); c.run(200); show(c)
    ids = c.r32(0x415D8000 + 4 * 13); n1 = c.var('good'); print('  first session: task id %d, pictures %d' % (ids, n1))
    c.stacks(); c.painted.clear()                                                     # new tasks get new, unpainted memory
    c.write_bytes(0xC09B0000, camera.from_file('build/3_live/firmware.bin')[0]['data']); c.lv_on = False; c.jobs.clear(); c.gui_lr = None; c.engines = {1: None, 2: None}
    c.boot(); c.settings(); c.card_in(); c.call_gui(0x2EF7EC); c.photo_page(); c.shown(); c.liveview(); c.run(300)
    chk(c.var('good') == n1 or c.var('good') == 0, 'nothing of ours runs before the photo screen is drawn', c.var('good'))
    c.call_gui(c.sy('start_soon')); c.run(OPT.get('wait', 2200)); print('  second session: pictures', c.var('good'), 'our task', c.r32(0x415D8000 + 4 * 13), [t for t in c.tasks() if t[1] == c.sym.get('live_task')])
    c.exps.clear(); c.marks.clear(); half(c); photo(c); settle(c); show(c); c.exps[:0] = [-1e9]
    return look(c, old, [1, 1], sound=False)
def movie(c, old):
    """movie button while we record: the official wait returns, nothing of ours runs during the movie, afterwards all as before"""
    half(c); c.run(900); a = c.ms(); c.call_gui(0x16498, limit=3000); print('  the wait before a movie took %.1f ms' % (c.ms() - a)); c.w8(0xC1401123, 1); c.run(100)
    n = len(c.jpgs), len(c.slog); c.run(700); chk(n == (len(c.jpgs), len(c.slog)), 'nothing of ours runs during the movie'); c.w8(0xC1401123, 0)
    c.run(1000); chk(len(c.jpgs) > n[0] + 15, 'recording goes on', len(c.jpgs) - n[0]); chk(c.r32(0x01600000 | 0x40000000) != 9 and any('rec' in str(q) for q in c.slog[n[1]:]) or OPT.get('nosnd'), 'the microphone too', c.slog[n[1]:][:3])
    c.exps.append(c.ms()); show(c); c.exps.clear()
def lapse(c, old):
    """time lapse: exposures outside the photo job while the recorder is off; the first photo afterwards has sound before and after"""
    half(c); c.run(900); c.call_gui(0x16498, limit=3000); c.w8(0xC1401123, 1); c.run(300)
    for _ in range(3): c.call_gui(c.sy('exposure')); c.run(300)                       # as 93518 -> 11DA14 does; these pictures are stored by the time lapse itself
    c.w8(0xC1401123, 0); c.run(2500); print('  after the time lapse: phase', c.r32(c.sy('S') + 0) if 'S' in c.sym else '?'); c.exps.clear()
    photo(c); settle(c); show(c); return look(c, old, [1])
def timer(c, old):
    """self timer 2 s: the press only starts the countdown, its end posts the photo job (7D850)"""
    c.w8(UI + 0x9E, OPT.get('t', 2)); half(c); c.run(700); press(c); a = c.ms(); c.run(1900); c.gui(0x7D850); c.run_until(lambda m: len(m.exps) > 0, 6000)
    print('  exposure %.0f ms after the press' % (c.exps[0] - a)); c.after(100, lambda m: release(m)); settle(c); show(c); return look(c, old, [1])
def review(c, old):
    """"auto playback": the photo stays on the screen for some time, photo_job does not switch the live view on, somebody else does later"""
    v = OPT.get('v', 1); ms = {1: 500, 2: 1000, 3: 2000, 4: 3000, 6: 5000}[v]; c.w8(UI + 0xC0, v)
    half(c); c.run(2200); n = len(c.lvlog); photo(c); c.run_until(lambda m: m.var('dark') != 0, 9000); over = c.ms(); g = len(c.jpgs)
    chk(not any(k == 'on' for _, k in c.lvlog[n:]), 'the program leaves the live view off'); c.run(ms); chk(len(c.jpgs) == g, 'no pictures of ours meanwhile', len(c.jpgs) - g)
    c.call_gui(0xFE834, limit=9000); print('  over %.0f ms, live view on %.0f ms after the exposure' % (over - c.exps[0], c.ms() - c.exps[0])); settle(c, 20000); show(c)
    r = look(c, old, [1]); return r
def full(c, old):
    """hardly any room on the card (the official number of free KB): photos stay plain"""
    half(c); c.run(2200); f = c.o.sym; c.code_hooks[0xF3DCC] = lambda m: m.w32(0xC14010E4, 300000); c.code_hooks[0xF06D0] = lambda m: m.mark('file_open mode %d, free KB %d' % (m.r[2], m.r32(0xC14010E4)))
    c.code_hooks[0x121EE8] = lambda m: m.mark('free KB after the photo %d' % m.r32(0xC14010E4)); c.dcache.clear(); photo(c); settle(c); show(c); return look(c, old, [0])
def pull(c, old):
    """card pulled at the n-th write of the append"""
    half(c); c.run(2200); st = {'on': 0, 'n': 0}; c.code_hooks[0xF06D0] = lambda m: (st.__setitem__('on', st['on'] or m.r[2] == 3), m.mark('file_open mode %d' % m.r[2]))
    def bad(f):
        def g(m):
            if st['on']:
                st['n'] += 1
                if st['n'] >= OPT.get('n', 5):
                    if st['n'] == OPT.get('n', 5): m.w32(0xC14010D0, 0); m.mark('card is gone at access %d' % st['n'])
                    m.r[0] = 0; return True
            return f(m)
        return g
    c.hooks[0x232A94] = bad(c.hooks[0x232A94]); c.hooks[0x2329BC] = bad(c.hooks[0x2329BC]); was = {}
    def closed(m):                                                               # the photo as the official program has left it
        m.mark('photo file is closed: %d' % m.r[0]); r, t = files(m); was.update({p: r.read(t[p]) for p in t if p not in old and p not in was})
    c.code_hooks[0x121EB8] = closed
    photo(c); settle(c, 20000); c.run(500); show(c); r, t = files(c); new = [p for p in t if p not in old]; print('  card', new, r.problems[:3], 'errors', c.errors[:3])
    for p in new:
        d = r.read(t[p]); n = len(was.get(p, b'')); chk(n > 1 << 20 and d[:n] == was[p], 'photo intact', p, n, 'of', len(d))
    a = c.ms(); c.call_gui(0x33164, limit=20000); print('  finish message afterwards: %.0f ms' % (c.ms() - a)); c.run(1500); chk(not any(k[0] for k in c.clips()), 'no clip is left open')
def cut(c, old):
    """power cut at every single sector write of the append"""
    import vdisk, collections
    half(c); c.run(2200); rec = []; snap = {}; w0 = c.disk.write
    def closed(m):
        if not snap: snap.update(m.disk.sec); snap['ok'] = 1; m.disk.write = lambda lba, data: (rec.append((lba, bytes(data))), w0(lba, data))[1]
    c.code_hooks[0x121EB8] = lambda m: (m.mark('photo file is closed: %d' % m.r[0]), closed(m)); photo(c); settle(c); show(c); out = look(c, old, [1]); whole = out[0][1]; ref = whole[:4275172]
    sec = {k: v for k, v in snap.items() if k != 'ok'}; res = collections.Counter(); last = None; steps = []
    for lba, d in rec:                                                                # one step = one sector; look only when something else than file contents has changed, or now and then
        for i in range(0, len(d), 512): steps.append((lba + i // 512, d[i:i + 512]))
    print('  %d writes, %d sectors after the close' % (len(rec), len(steps)))
    every = max(1, len(steps) // OPT.get('looks', 60)); meta = [i for i, (l, _) in enumerate(steps) if c.disk.what(l)[0] != c.disk.what(steps[len(steps) // 2][0])[0]]
    mark = set(range(0, len(steps), every)) | {i for i in meta} | {i - 1 for i in meta} | {len(steps) - 1}
    print('  %d sectors of tables and directories, %d looks' % (len(meta), len(mark)))
    for i, (l, d) in enumerate(steps):
        sec[l] = d
        if i not in mark: continue
        k = vdisk.Disk(c.disk.total); k.sec = sec; r = ExFatReader(k)
        try: t = r.tree(); new = [p for p in t if p not in old]
        except Exception as e: res['UNREADABLE %r' % e] += 1; continue
        if len(new) != 1 or any(p not in t or t[p]['size'] != s for p, s in old.items()): res['FILES %s' % new] += 1; continue
        b = r.read(t[new[0]]); res['photo %s, %s' % ('ok' if b[:len(ref)] == ref else 'DAMAGED', 'whole clip' if index(b) else 'no clip' if len(b) == len(ref) else 'part of a clip')] += 1
    print('  ', dict(res)); chk(not any(k.split()[0].isupper() or 'DAMAGED' in k for k in res), 'photo and card are whole at every moment'); return out
if __name__ == '__main__':
    for a in sys.argv[2:]:
        k, v = a.split('='); OPT[k] = int(v)
    t0 = time.time(); kw = {}
    if sys.argv[1] == 'none': kw['mod'] = False
    if 'fps' in OPT: kw['fps'] = OPT['fps']
    c, old = begin(**kw)
    try: globals()[sys.argv[1]](c, old)
    except Exception as e:
        traceback.print_exc(limit=2); print('pc %x lr %x' % (c.pc, c.r[14]), c.who(), [hex(x) for x in c.back()]); show(c); OPT['bad'] = OPT.get('bad', 0) + 1
        try: c.ps()
        except Exception: pass
    finish(c, t0)
