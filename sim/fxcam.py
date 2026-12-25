"""for the whole simulated camera: the module's fx_photo done by the same source on the PC, then `slow` ms of processor time with the module's kind of pauses.
attach(c, slow) ; c.fxs = list of what was asked for ; real=1: nothing is replaced, the camera's own code calculates (small pictures only)"""
import struct
import os, sys; ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); os.chdir(ROOT); os.makedirs('work/test', exist_ok=True); sys.dont_write_bytecode = True
sys.path[:0] = [os.path.join(ROOT, d) for d in ('sim', 'tests', 'tools')]
import numpy as np
import fxpic as F
IPUS = 150
def attach(c, slow=1200, real=0):
    c.fxs = []; y = c.o.sym['fx_photo']; W = lambda m, a, n: [m.r32(a + 4 * i) for i in range(n)]
    a = c.alloc(0x80) + 15 & ~15; loop = a + 8; st = {}
    #  push {r4,lr}  mov r4,r0  subs r4,#1  popeq {r4,pc}  tst r4,#15  bne loop  mov r0,#1  ldr r12,[pc,#8]  mov lr,pc  bx r12  b loop  dly_tsk
    if not real: c.load(a, struct.pack('<12I', 0xE92D4010, 0xE1A04000, 0xE2544001, 0x08BD8010, 0xE314000F, 0x1AFFFFFB, 0xE3A00001, 0xE59FC008, 0xE1A0E00F, 0xE12FFF1C, 0xEAFFFFF6, 0x1967EC))
    def turn(m): m.icount += IPUS * 500                                          # one turn = 0.5 ms of processor time; interrupts and higher tasks run in between
    def start(m):
        k, s, p, v = m.r[:4]; sp = m.r[13]; th, tw, hh = W(m, sp, 3); o = {n: m.r32(s + 4 * i) for i, (n, _) in enumerate(F.Set._fields_)}; at, w, h, line = W(m, p, 4); va, vw, vh, vl = W(m, v, 4)
        c.fxs.append(dict(o, w=w, h=h, line=line, at=at, view=(vw, vh), thumb=(tw, hh), t=m.ms())); m.mark('effects begin: %s %dx%d of lines of %d words, preview %dx%d, thumbnail %dx%d' % (' '.join('%s=%d' % q for q in o.items() if q[1]), w, h, line, vw, vh, tw, hh)); st['t'] = m.ms()
        if real: st['lr'] = m.r[14]; st['n'] = m.icount; c.code_hooks[m.r[14] & ~1] = done; return False
        n = (h - 1) * line + w // 2; q = np.zeros(h * line, '<u4'); q[:n] = np.frombuffer(m.read_bytes(at, 4 * n), '<u4'); q = q.reshape(h, line); z = np.frombuffer(m.read_bytes(va, 4 * vl * vh), '<u4').reshape(vh, vl).copy(); t = np.frombuffer(m.read_bytes(th, 38400), '<u4').reshape(120, 80).copy()
        F.run(q, z, t, tw, hh, crop=(0, 0, w, h), **o); m.write_bytes(at, q.tobytes()[:4 * n]); m.write_bytes(va, z.tobytes()); m.write_bytes(th, t.tobytes())
        for i in range(0, 0x98000, 0x1000): m.w32(k + i, m.r32(k + i) + 0x9E3779B1 & 0xFFFFFFFF)          # the work memory is another one afterwards
        m.r[0] = slow * 2; m.t = 0; m.r[15] = a; return False
    def done(m):
        if 't' in st: m.mark('effects end after %.0f ms%s' % (m.ms() - st.pop('t'), ', %.1f M instructions' % ((m.icount - st['n']) / 1e6) if real else ''))
    c.hooks[y] = start
    ex = c.o.sym['fx_exposed']; c.code_hooks[ex] = lambda m: m.mark('photo is planned: %d taken in the roll, setting %x' % (m.r32(0xC1411090) >> 8 & 255, m.r32(0xC141107C) >> 12 & 0x7F))
    if real: ru = c.run_until; c.run_until = lambda cond, limit, r=85: ru(cond, limit, 400)
    if not real: c.code_hooks[loop] = turn; c.code_hooks[a + 12] = lambda m: m.r[4] == 0 and done(m)
