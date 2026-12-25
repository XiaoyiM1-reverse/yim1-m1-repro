"""Camera of sim plus a model of the PCM block 30150000 (what the official code expects of it; the real block is NOT proven by this).
Model: run bit 30150040 bit 0 starts a DMA at 3015004C that wraps at 30150050 (both >>2), 192000 bytes per second; 301500C0 bit 0 = running,
301500C4 = place >>2, interrupt 26h with bit 24 of 30150080 after every 30150054 words.  Samples: left = low 15 bits, right = next 15 bits of the
absolute sample number of the virtual clock, so every copy can be checked for place AND time."""
import struct
import os, sys; ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); os.chdir(ROOT); os.makedirs('work/test', exist_ok=True); sys.dont_write_bytecode = True
sys.path[:0] = [os.path.join(ROOT, d) for d in ('sim', 'tests', 'tools')]
from camera import *
P = 0x30150000
class SoundCam(Camera):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.d = None; self.wlog = []; self.irqon = False; self.slog = []; self.gen = 0; self.logging = False; self.ratio = 1.0
        self.log_w = self._w; self.watch = dict(only=[(0x30000000, 0x30003000), (0x30150000, 0x30152000)])
        self.regs[P + 0xC0] = lambda m: 1 if m.d else 0
        self.regs[P + 0xC4] = lambda m: m._pos() >> 2
        self.code_hooks[0x5CB0] = lambda m: m._irq(m.r[0], m.r[1])
    def _irq(self, n, on):
        if n == 0x26: self.irqon = bool(on)
    def io(self, a): return struct.unpack('<I', self.read_bytes(a, 4))[0]
    def _pos(self):
        if not self.d: return self.lastpos if hasattr(self, 'lastpos') else 0
        self._fill(); d = self.d
        return d['s'] + d['n'] % d['len']
    def _fill(self):
        d = self.d
        n = int((self.now() - d['t']) * 0.048 * self.ratio) * 4
        if d['rec']:
            while d['n'] < n:                                   # write the samples that came since the last look
                o = d['n'] % d['len']; k = min(n - d['n'], d['len'] - o); a0 = d['n'] // 4
                b0 = int(d['t'] * 0.048)
                self.write_bytes(0x40000000 + d['s'] + o, b''.join(struct.pack('<HH', (b0 + a0 + i) & 0x7FFF, (b0 + a0 + i) >> 15 & 0x7FFF) for i in range(k // 4)))
                d['n'] += k
        d['n'] = n
    def _w(self, a, sz, v, pc):
        if a >> 12 != 0x30150: 
            if self.logging and a >> 12 in (0x30000, 0x30001, 0x30002, 0x30151): self.wlog.append((self.ms(), a, v, pc))
            return
        if self.logging: self.wlog.append((self.ms(), a, v, pc))
        if a == P + 0x40:
            if v & 1 and not self.d:
                s, e, st = (self.io(P + 0x4C) << 2, self.io(P + 0x50) << 2, self.io(P + 0x54) << 2)
                rec = self.io(P + 0x28) & 1
                self.d = dict(t=self.now(), s=s & 0x3FFFFFFF, len=e - s, step=st, n=0, rec=rec); self.gen += 1; g = self.gen
                self.slog.append((self.ms(), 'START', 'rec' if rec else 'play', hex(s), hex(e), hex(st), self.who(), hex(pc)))
                if e <= s: raise EmuError('DMA without a buffer')
                if st: self.at(self.now() + st / 192.0 * 1000, lambda m: m._block(g))
            elif not v & 1 and self.d:
                self._fill(); self.lastpos = self.d['s'] + self.d['n'] % self.d['len']
                self.slog.append((self.ms(), 'STOP', 'rec' if self.d['rec'] else 'play', 'after %d bytes' % self.d['n'], self.who(), hex(pc), [hex(x) for x in self.back(4)] if not self.in_irq else 'irq'))
                self.d = None
    def _block(self, g):
        if not self.d or g != self.gen: return
        self.at(self.now() + self.d['step'] / 192.0 * 1000, lambda m: m._block(g))
        self.w32(P + 0x80, self.io(P + 0x80) | 1 << 24)
        h = self.r32(0xC15CB2D8 + 4 * 0x26)
        if self.irqon and h: self.sub(h)
    def state(self): return 'run %d state(C159C688) %d codec up %d rate %d' % (1 if self.d else 0, self.r32(0xC159C688), self.r32(0xC15B19AC), self.r32(0xC15B19A0))
def boot(file='build/3_live/firmware.bin', verbose=False, lv=True, cls=SoundCam):
    c = cls(file=file, verbose=verbose)
    c.boot(); c.settings(); c.card_in()
    if lv: c.liveview()
    return c
