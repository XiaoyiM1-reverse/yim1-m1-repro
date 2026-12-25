"""whole message pump of the user interface task (14E3BC) instead of the page dispatcher alone; module with and without a roll"""
import struct
import os, sys; ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); os.chdir(ROOT); os.makedirs('work/test', exist_ok=True); sys.dont_write_bytecode = True
sys.path[:0] = [os.path.join(ROOT, d) for d in ('sim', 'tests', 'tools')]
from modscr import *
S0 = 0xC151475C; LV = 0xC09B8088; UISTATE = 0xC09C1C54
class P(Mod):
    def __init__(self, lang='ENG', words=None, module=True):
        super().__init__(lang, words, module); e = self.e
        self.opens = []; self.under = []
        for a, n in ((0x12E4EC, 'SHOT?'), (0x15EC04, 'SHOT!'), (0x13D734, 'MOVIE'), (0x15EDE8, 'LVSTOP'), (0x15EFC4, 'LVSTART?'), (0x15ED80, 'LVBACK'), (0x15EB24, 'LVFLAG')):
            e.code_hooks[a] = (lambda n: lambda m: self.log.append((n, '%x' % m.r[14])))(n)
    def ready(self):
        e = self.e; S = S0
        for a, v in ((0xC15147B4, 0), (0xC15147B8, 0), (0xC15147C0, 0), (0xC09C306C, 1), (0xC09B84E0, 1), (0xC09B7EE4, 1), (S, 0), (S + 0xB0, 0), (0xC1424AF0 + 0xC, 500), (0xC14010D0, 1)): e.w32(a, v)
        e.w8(0xC09B7EE4 + 5, 1); e.w32(0xC09B7EE4 + 0x18, 1); e.w8(S + 0x22, 0); e.w8(0xC1514787, 0); e.w32(CTX + 0x184, LV); e.w32(CTX + 0x180, 0xFFFFFFFF)
    def pump(self, ev, data=b'', keep=False):
        """what the user interface task does with one message: official 14E3BC"""
        e = self.e; m, d = e.alloc(0x40), e.alloc(0x80)
        if isinstance(data, int): data = struct.pack('<I', data)
        e.write_bytes(d, data + bytes(0x40 - min(0x40, len(data)))); e.w32(m, ev); e.w32(m + 4, d)
        if not keep: self.log.clear()
        e.call(0x14E3BC, m); self.run(); return list(self.log)
    def t(self, ev, x, y): return self.pump(ev, struct.pack('<Ihhhhhh', 1, x, y, -1, -1, -1, -1))
    def swipedown(self): self.later(); return self.t(D0, 360, 120) + self.t(D3, 360, 240) + self.t(DN, 360, 360) + self.t(D1, 360, 360)
    def ptap(self, x, y): self.later(); return self.t(D0, x, y) + self.t(D1, x, y)
    def pdouble(self, x, y): self.later(); return self.t(D0, x, y) + self.t(D1, x, y) + self.t(D0, x, y) + self.t(D2, x, y) + self.t(D1, x, y)
    def state(self):
        e = self.e
        return dict(page=hex(self.page()), roll=self.rw()['state'], draws=[hex(e.r32(PHOTO + k)) for k in (0x41C, 0x420, 0x424)], usb=e.r8(0xC1514787), msg=e.r32(0xC15147B4), spec=e.r32(0xC15147C0), lv=e.r32(0xC09C306C), ready=e.r32(0xC09B7EE4), view=self.view, req=hex(e.r32(S0)), stack=e.r32(CTX + 0x180), forb=e.r32(0xC1514A2C), fl=e.read_bytes(UISTATE, 0x18).hex())
def show(l): return '; '.join(' '.join(str(x) for x in t) for t in l)[:420]
