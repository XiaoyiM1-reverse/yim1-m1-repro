#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""colour_probe.py - what does the colour mode of the YI M1 (firmware 3.2-cn) change in the image pipeline?

Differential emulation: the firmware's own functions are run once per colour mode in tools/armemu.py and the
memory they read and the registers they write are compared.  Nothing is written to any firmware file.
Needs only tools/armemu.py, tools/m1img.py and img/.

  python tools/colour_probe.py [COMMAND] [options]

  all        (default) map, select, still, lv, hooks, share, combine, scene; takes 2-3 minutes
  map        menu value in the settings store -> enum in the camera context (runs 0x41464), which mode-dial slots
             the menu setter fills (0x15A7E0) and what a change of the mode dial does (0x41A78)
  select     shadow bank, strategy row and table profile of every pipeline id    (runs 0x3D8D10 0x3D609C 0x3D613C)
  still      still capture, end to end: menu value -> store -> shot struct (0xF6088) -> G (0x3580E4)
             -> acquisition set-up 0x355AEC(1) and RAW-to-JPEG development 0x355C40/CCC/C58/C88(1)
  lv         live view (id 0), movie (id 3) and record set-up (id 1), end to end: menu value -> store -> 0x81F04(id)
  hooks      the four per-mode override functions: parameter block before/after, and for every changed word the
             instruction, literal or table it comes from
  share      which mode reads which table, and every pointer in the image to those tables
  combine    what combines with the mode: colour management, ISO, HDR, the unused level fields
  scene      scene programs, end to end: mode dial + scene index -> luma curve and gain word that replace or join the mode
  whatif     two branch changes in the emulator's private copy of the code, to see what the B/W slots would then get
  json FILE  write the table list to FILE

  --text F --rodata F --data F   run on other segment files (for checking a patched build off-line)
"""
import argparse
import json
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from armemu import Emu, EmuError  # noqa: E402
from m1img import Image           # noqa: E402

# ---------------------------------------------------------------------------------------------- addresses
UI = 0xC1401074            # camera context; +0x18 = colour enum, +0xA7 = adj_pic
UI2 = 0xC140116C           # +0x12 = edge, +0x13 = colour level
STORE = 0xC1415EDC         # u32 current[prop][8]
COPY = 0xC1414E3C          # second copy of the same array, written first by the setters
PROP = 0x69                # internal property number of the colour mode
G = 0xC1469694             # imaging globals; +0x94 = cam_color_mode
CTX = 0xC146F5D8           # ctx used by the firmware itself for single-block updates; +0x44 = colour mode
DISPATCH = 0x3D7FA0        # (id, ctx)
MENU = ['Standard', 'Vivid', 'Portrait', 'NaturalBW', 'HContrastBW']
ENUM = [0x00, 0x18, 0x27, 0x01, 0x26]
SLOTS = ['Auto', 'P', 'A', 'S', 'M', 'video', 'scene', 'template']      # slot = mode dial byte [UI+0xA9] - 1
SCENES = ['Portrait', 'Landscape', 'Sport', 'Night+Portrait', 'Candle', 'Sunset', 'Fireworks', 'Beach', 'Snow']  # property 0x67
CURVES = {0x8773F6: 'Portrait', 0x87747E: 'Vivid', 0x8774E6: 'level -4', 0x877746: 'level +2', 0x8777C2: 'level +3'}
IDS = {0: 'live view', 3: 'movie', 1: 'still / record'}
HOOKS = {0x3E5C18: ('RGBLMAT', 0x54), 0x3E5C8C: ('YCMAT', 0x30), 0x3E5B6C: ('CUV', 0x114), 0x3E664C: ('CEQ', 0x534)}
# YUVHMF 0x30116010 receives an uninitialised stack word while its enable bit is 0; it is not a colour-mode effect
ARTEFACT = {0x30116010}

# real register ranges -> name printed by the firmware's own register dumper (0x269E00..0x26B0xx; name comes first)
BLOCKS = [
    (0x30110000, 0x301104FF, 'global enables'), (0x30113480, 0x301134F4, 'WHITE BALANCE'),
    (0x30114000, 0x301149DC, 'PRE_TOP'), (0x30114C00, 0x30114C1C, 'PSTAPKNEE'), (0x30114D00, 0x30114D1C, 'RGBIIR'),
    (0x30115000, 0x3011503C, 'IGAMMA'), (0x30115100, 0x3011513C, 'RGBLMAT'), (0x30115200, 0x30115234, 'PSTIGAM'),
    (0x30115804, 0x3011583C, 'GAMDEC'), (0x30115900, 0x30115984, 'GAM_BAS'), (0x30115A00, 0x30115A2C, 'YCMAT'),
    (0x30115B00, 0x30115B10, 'GAMMA TABLE'), (0x30115B14, 0x30115B2C, 'SBUS GAMMA'),
    (0x30115B80, 0x30115BA0, 'RGBMAT_PL'), (0x30115BB0, 0x30115BB0, 'GAMINT'), (0x30115E00, 0x30115E4C, 'Y_GAMMA'),
    (0x30116000, 0x3011601C, 'YUVHMF'), (0x30116100, 0x3011619C, 'YUVIIR'), (0x30116400, 0x30116440, 'YSHD_C'),
    (0x30116500, 0x3011654C, 'APSUP'), (0x30116580, 0x301165AC, 'DITHER/SHOOT_G'),
    (0x30116600, 0x30116640, 'CARE_SEL'), (0x30116700, 0x3011671C, 'CUVCONT'), (0x30116800, 0x30116904, 'CSUP/ECSUP'),
    (0x30116A00, 0x30116A1C, 'CKNEE'), (0x30116B00, 0x30116B10, 'CUVLPF'), (0x30117000, 0x30117A3C, 'BLT/MLNR/YMED'),
    (0x30117B00, 0x30117B5C, 'C_SAT_C'), (0x30118000, 0x30118488, 'CONTRAST/DOPT'),
    (0x30119000, 0x30119290, 'FIR_TOP'), (0x30119400, 0x30119B70, 'PSF/MT2'), (0x3011A000, 0x3011A1F8, 'ZOOM'),
    (0x3011D000, 0x3011D014, 'CEQ'), (0x3011D020, 0x3011D0DC, 'CEQ_ORG'), (0x3011D0E0, 0x3011D1BC, 'CEQ_TGT'),
    (0x3011D500, 0x3011D55C, 'CEQ24_ORG'), (0x3011D560, 0x3011D5BC, 'CEQ24_TGT'), (0x3011D600, 0x3011D644, 'CEQ_YGAM'),
    (0x3011D64C, 0x3011D6FC, 'CEQ_KNEE/CORING/OFFSET'), (0x3011D700, 0x3011D7F8, 'CEQ_CLIP'),
    (0x3011E004, 0x3011E024, 'YUV_PACK'), (0x3011F000, 0x3011F1FC, 'HDR')]

# parameter block layout: field -> (offsets of its words, register of each word, lowest bit in the register)
def _ceq(o1, r1, o2, r2):
    return ([o1 + 4 * i for i in range(16)] + [o2 + 4 * i for i in range(8)],
            [(r1 + 4 * i, 0) for i in range(16)] + [(r2 + 4 * i, 0) for i in range(8)])


def _ygam():
    off = [0x278 + 4 * i for i in range(34)]
    reg = [(0x3011D600, 0), (0x3011D600, 16)]
    reg += [(0x3011D604 + 4 * (i // 2), 16 * (i & 1)) for i in range(15)]
    reg += [(0x3011D624 + 4 * (i // 2), 16 * (i & 1)) for i in range(17)]
    return off, reg


_MR = [(0, 0), (4, 0), (4, 16), (8, 0), (0xC, 0), (0xC, 16), (0x10, 0), (0x14, 0), (0x14, 16)]
LAYOUT = {
    'RGBLMAT': {'M1 luma matrix': ([4 * i for i in range(9)], [(0x30115100 + a, b) for a, b in _MR]),
                'M2 chroma matrix': ([0x24 + 4 * i for i in range(9)], [(0x30115118 + a, b) for a, b in _MR])},
    'YCMAT': {'Y row (R,G,B)': ([0, 4, 8], [(0x30115A00, 0), (0x30115A04, 0), (0x30115A08, 0)]),
              'C rows (Cb_R,Cb_B,Cr_R,Cr_B)': ([0x10, 0x14, 0x18, 0x1C],
                                               [(0x30115A14, 0), (0x30115A14, 16), (0x30115A18, 0), (0x30115A18, 16)])},
    'CUV': {'CUVCONT': ([0xE4, 0xE8, 0xEC], [(0x30116704, 0), (0x30116704, 12), (0x30116704, 24)]),
            'mode-independent words set by the hook': (
                [0x04, 0x08, 0x24, 0x28, 0x40, 0xC4],
                [(0x30116520, 0), (0x30116520, 16), (0x30116600, 0), (0x30116600, 16), (0x3011660C, 8), (0x30116640, 0)])},
    'CEQ': {'ORG L': _ceq(0x01C, 0x3011D020, 0x1B8, 0x3011D500), 'ORG C': _ceq(0x05C, 0x3011D060, 0x1D8, 0x3011D520),
            'ORG H': _ceq(0x09C, 0x3011D0A0, 0x1F8, 0x3011D540), 'TGT L': _ceq(0x0DC, 0x3011D0E0, 0x218, 0x3011D560),
            'TGT C': _ceq(0x11C, 0x3011D120, 0x238, 0x3011D580), 'TGT H': _ceq(0x15C, 0x3011D160, 0x258, 0x3011D5A0),
            'YGAM (enable, y0..y15, slope0..16)': _ygam()}}
# width of the register field, where the writer masks it (parameter value & mask == register field)
WIDTH = {'RGBLMAT': 11, 'CUVCONT': 9}

OV = {}


def image():
    global _IM
    try:
        return _IM
    except NameError:
        _IM = Image(OV or None)
        return _IM


def newemu():
    e = Emu(image())
    e.max_insn = 8_000_000
    e.hooks[0x150] = lambda em: True      # busy wait on a hardware timer
    e.hooks[0x80] = lambda em: True       # delay
    return e


def s32(v):
    return v - (1 << 32) if v >> 31 & 1 else v


# ------------------------------------------------------------------------------- shadow -> real register map
_SM = {}


def shadowmap(bank):
    """0x2ADBD8(bank) builds the load list (real register, words, shadow address); 0x2AF604 adds one entry"""
    if bank not in _SM:
        e = newemu()
        L = []
        e.code_hooks[0x2AF604] = lambda em: L.append((em.r[1], em.r[2], em.r[3]))
        e.call(0x2ADBD8, bank)
        _SM[bank] = L
    return _SM[bank]


def real(a):
    for b in (0, 1):
        for r, n, s in shadowmap(b):
            if s <= a < s + 4 * n:
                return r + (a - s)
    return a


def block(r):
    for a, b, n in BLOCKS:
        if a <= r <= b + 3:
            return n
    return '?%08x' % r


def regs(W):
    """last value of every register written, keyed by real register address"""
    d = {}
    for a, s, v, pc in W:
        d[real(a)] = v
    return d


def diff(a, b):
    return sorted(k for k in set(a) | set(b) if a.get(k) != b.get(k) and k not in ARTEFACT)


def group(ks):
    g = {}
    for k in ks:
        g.setdefault(block(k), []).append(k)
    return ', '.join('%s %d' % (n, len(v)) for n, v in g.items()) or 'none'


# --------------------------------------------------------------------------------------------- the runs
def set_menu(e, menu):
    idx = e.call(0x40A28)
    e.w32(STORE + (PROP * 8 + idx) * 4, menu)
    e.call(0x41464, PROP, idx)
    return e.r32(UI + 0x18)


def logger(e, W, R=None):
    def lw(a, s, v, pc):
        if a >> 28 in (2, 3):
            W.append((a, s, v, pc))

    def lr(a, s, v, pc):
        if 0x43F800 <= a < 0x9B0000 or 0xC09B0000 <= a < 0xC0A02E50:
            for i in range(s):
                R.add(a + i)
    e.log_w = lw
    e.log_r = lr if R is not None else None


def run_lv(pid, menu):
    """menu value -> 0x81F04(id): live view / movie / record set-up"""
    e = newemu()
    enum = set_menu(e, menu)
    W, R, cap = [], set(), {}

    def at(em):
        cap.update(id=em.r[0], mode=em.r32(em.r[1] + 0x44), bank=em.r32(em.r[1] + 0x148))
    e.code_hooks[DISPATCH] = at
    logger(e, W, R)
    e.call(0x81F04, pid)
    e.log_r = e.log_w = None
    return dict(e=e, enum=enum, G94=e.r32(G + 0x94), calls=[cap], W=[W], R=[R])


def run_still(menu):
    """menu value -> shot parameter struct 0xF6088 -> 0x3580E4 -> acquisition 0x355AEC(1), then development"""
    e = newemu()
    enum = set_menu(e, menu)
    sp, p1, p2, x = e.alloc(0x400), e.alloc(0x40), e.alloc(0x40), e.alloc(0x400)
    e.w32(sp + 0x20C, p1)
    e.w32(p1 + 0x10, p2)
    e.call(0xF6088, sp, x)
    sp88 = e.r32(sp + 0x88)
    e.w32(G + 0x94, 0xEE)                 # must be overwritten by 0x3580E4
    e.call(0x3580E4, sp)
    out = dict(e=e, enum=enum, SP88=sp88, G94=e.r32(G + 0x94), calls=[], W=[], R=[])
    for stage in (0, 1):
        W, R, cap = [], set(), {}

        def at(em, cap=cap):
            cap.update(id=em.r[0], mode=em.r32(em.r[1] + 0x44), bank=em.r32(em.r[1] + 0x148))
        e.code_hooks[DISPATCH] = at
        if stage == 0:
            logger(e, W, R)
            e.call(0x355AEC, 1)
        else:
            ctx = e.alloc(0x180)
            e.call(0x355C40, ctx)         # build the per-shot ctx
            e.call(0x355CCC, 1, ctx)
            e.call(0x355C58, ctx)         # 0x11FFC0 in the development function
            logger(e, W, R)
            e.call(0x355C88, 1, ctx)      # 0x11FFCC
        e.log_r = e.log_w = None
        out['calls'].append(cap)
        out['W'].append(W)
        out['R'].append(R)
    return out


def run_ctx(pid, enum, setup=None, patch=None, hook=None):
    """dispatcher alone: G -> ctx (0x3D8D3C, 0x3D913C) -> 0x3D7FA0(id, ctx)"""
    e = newemu()
    if patch:
        patch(e)
    e.w32(G + 0x94, enum)
    if setup:
        setup(e)
    e.call(0x3D8D04)
    e.call(0x3D8D3C, pid, CTX)
    e.call(0x3D913C, pid, CTX)
    W, R = [], set()
    if hook:
        hook(e)
    logger(e, W, R)
    e.call(DISPATCH, pid, CTX)
    e.log_r = e.log_w = None
    return e, regs(W), R


def run_dial(pid, dial, scene, menu):
    """mode dial byte, scene index and colour mode through the firmware's converters, then still (id 1) or live view / movie"""
    e = newemu()
    e.w8(UI + 0xA9, dial)
    slot = e.call(0x40A28)
    for prop, v in ((0x67, scene), (PROP, menu)):
        for n in range(8):
            e.w32(STORE + 4 * (prop * 8 + n), v)
    e.call(0x41174, 0x0F, slot)               # exposure program -> s8 [UI+0xB7]
    e.call(0x413C0, 0x67, slot)               # scene index -> [0xC150B5A8]
    e.call(0x41464, PROP, slot)               # colour enum -> [UI+0x18]
    e.call(0x40C84, slot)                     # scene code from table 0x52A52C -> [0xC14C7D5D]
    e.call(0x40D24, slot)
    e.call(0xAD830)                           # scene code -> u8 [UI+0xB9]
    W, cap = [], {}

    def at(em):
        cap.update(program=em.r32(em.r[1] + 0x10), code=em.r32(em.r[1] + 0x14), mode=em.r32(em.r[1] + 0x44))
    e.code_hooks[DISPATCH] = at
    if pid == 1:
        sp, p1, p2, x = e.alloc(0x400), e.alloc(0x40), e.alloc(0x40), e.alloc(0x400)
        e.w32(sp + 0x20C, p1)
        e.w32(p1 + 0x10, p2)
        e.call(0xF6088, sp, x)
        e.call(0x3580E4, sp)
        logger(e, W)
        e.call(0x355AEC, 1)
    else:
        e.w32(G + 0x4C, e.r8(UI + 0xB7))      # done in the camera by 0x86728 -> 0x3544C8 from [UI+0xB7]
        logger(e, W)
        e.call(0x81F04, pid)
    e.log_w = None
    return cap, regs(W)


def curve_name(r):
    """which stored curve is in CEQ_YGAM"""
    h = []
    for i in range(9):
        w = r.get(0x3011D600 + 4 * i, 0)
        h += [w & 0xFFFF, w >> 16]
    if not h[0]:
        return 'off'
    im = image()
    for t, n in CURVES.items():
        if [im.u32(t + 4 + 4 * i) for i in range(16)] == h[1:17]:
            return '%s (%06X)' % (n, t)
    return 'other %s' % h[1:17]


# ------------------------------------------------------------------- parameter blocks and constant sources
HOOK_CODE = [(0x3E5B6C, 0x3E5BC0), (0x3E5C18, 0x3E5CB4), (0x3E664C, 0x3E6A24)]
FRAGMENTS = [(0x3E6EC8, 0x3E6EDC), (0x3E6EF8, 0x3E6F08), (0x3E6F1C, 0x3E6F28), (0x3E6F38, 0x3E6F48),
             (0x3E6F54, 0x3E6F80), (0xE1954, 0xE1960)]
MEMCPY, MEMZERO = 0x18DB8C, 0x18DFDC


class Origins:
    """follows where every word stored by the hooks comes from: ('imm',va) ('lit',literal va) ('tab',va) ('zero',va)"""

    def __init__(self, e):
        self.e, self.org, self.mem, self.log = e, {}, {}, []
        for lo, hi in HOOK_CODE + FRAGMENTS:
            for va in range(lo, hi, 4):
                e.code_hooks[va] = self.mk(va)
        e.code_hooks[MEMCPY] = self.memcpy
        e.code_hooks[MEMZERO] = self.memzero

    def memcpy(self, e):
        d, s, n = e.r[0], e.r[1], e.r[2]
        src = self.org.get(1, [])
        for i in range(0, n, 4):
            self.mem[d + i] = [('tab', s + i)] + [o for o in src if o[0] == 'lit']
        for r in (0, 1, 2, 3, 12):
            self.org[r] = []

    def memzero(self, e):
        d, n = e.r[0], e.r[1]
        for i in range(0, n, 4):
            self.mem[d + i] = [('zero', e.r[14] - 4)]
        for r in (0, 1, 2, 3, 12):
            self.org[r] = []

    def mk(self, va):
        w = struct.unpack('<I', self.e.read_bytes(va, 4))[0]

        def step(e):
            c = w >> 28
            if c != 14 and not e._cond(c):
                return
            o = self.org
            rn, rd, rm = w >> 16 & 15, w >> 12 & 15, w & 15
            k = w >> 25 & 7
            if k in (0, 1):
                op, imm = w >> 21 & 15, k == 1
                if not imm and (w & 0x90) == 0x90:
                    o[rn] = o[rd] = []
                    return
                if op in (8, 9, 10, 11):
                    return
                if op in (13, 15):
                    o[rd] = [('imm', va)] if imm else (list(o.get(rm, [])) if not w & 0xFF0 else o.get(rm, []) + [('op', va)])
                else:
                    o[rd] = o.get(rn, []) + ([('imm', va)] if imm else o.get(rm, []) + [('op', va)])
            elif k in (2, 3):
                off = w & 0xFFF if k == 2 else e.r[rm]
                base = va + 8 if rn == 15 else e.r[rn]
                addr = base + (off if w >> 23 & 1 else -off) if w >> 24 & 1 else base
                if w >> 20 & 1:
                    o[rd] = [('lit', addr)] if rn == 15 else self.mem.get(addr, [])
                else:
                    self.mem[addr] = o.get(rd, [])
            elif k == 4:
                L = [r for r in range(16) if w >> r & 1]
                up, pre = w >> 23 & 1, w >> 24 & 1
                a = e.r[rn] if up else e.r[rn] - 4 * len(L)
                a += 4 * (pre if up else 1 - pre)
                for r in L:
                    if w >> 20 & 1:
                        o[r] = self.mem.get(a, [])
                    else:
                        self.mem[a] = o.get(r, [])
                    a += 4
        return step


def capture(pid, enum, setup=None):
    """run the dispatcher and keep the parameter block of every hook, before and after, with the word origins"""
    cap = {}

    def install(e):
        tr = Origins(e)
        for h, (n, sz) in HOOKS.items():
            prev = e.code_hooks[h]

            def ent(em, n=n, sz=sz, prev=prev):
                p, lr = em.r[1], em.r[14]
                tr.mem.clear()
                tr.org.clear()
                cap[n] = dict(p=p, before=struct.unpack('<%di' % (sz // 4), em.read_bytes(p, sz)))

                def ex(em2, done=[0]):
                    if not done[0]:
                        done[0] = 1
                        cap[n]['after'] = struct.unpack('<%di' % (sz // 4), em2.read_bytes(p, sz))
                        cap[n]['src'] = {a - p: s for a, s in tr.mem.items() if 0 <= a - p < sz and s}
                em.code_hooks[lr] = ex
                prev(em)
            e.code_hooks[h] = ent
    e, R, T = run_ctx(pid, enum, setup, hook=install)
    return cap, R, T


def fmt_src(s):
    im = image()
    out = []
    for k, a in s:
        if k == 'imm':
            out.append('imm@%06X' % a)
        elif k == 'lit':
            out.append('lit@%06X' % a)
        elif k == 'tab':
            out.append('table@%06X' % a)
        elif k == 'zero':
            out.append('memzero@%06X' % a)
        else:
            out.append('op@%06X' % a)
    return '+'.join(out) or '?'


def signed(b, f, v):
    """the formatters store negative coefficients masked to the register width; show them signed"""
    if b == 'RGBLMAT':
        return [(x & 0x7FF) - (0x800 if x & 0x400 else 0) for x in v]
    if f.startswith('C rows'):
        return [(x & 0x3FF) - (0x400 if x & 0x200 else 0) if i in (0, 3) else x for i, x in enumerate(v)]
    return list(v)


def sources(src, off, pick):
    """compact text for the origins of the words pick (indices) of one field"""
    g = {}
    for i in pick:
        t = [a for k, a in src[off[i]] if k == 'tab']
        if t:
            lit = [a for k, a in src[off[i]] if k == 'lit']
            g.setdefault(('table', t[0] - 4 * i, tuple(lit)), []).append(i)
        else:
            g.setdefault(('code', fmt_src(src[off[i]])), []).append(i)
    out = []
    for k, L in g.items():
        ix = '%d-%d' % (L[0], L[-1]) if len(L) > 2 and L[-1] - L[0] == len(L) - 1 else ','.join(map(str, L))
        if k[0] == 'table':
            out.append('[%s] table %06X-%06X (literal %s)' % (ix, k[1] + 4 * L[0], k[1] + 4 * L[-1] + 3, ','.join('%06X' % a for a in k[2])))
        else:
            out.append('[%s] %s' % (ix, k[1]))
    return '; '.join(out)


def rle(v):
    out = []
    for x in v:
        if out and out[-1][0] == x:
            out[-1][1] += 1
        else:
            out.append([x, 1])
    return ' '.join('%s%s' % (x, '*%d' % n if n > 1 else '') for x, n in out)


# ------------------------------------------------------------------------------------------------ commands
OK = [True]


def check(cond, text):
    print(('  PASS  ' if cond else '  FAIL  ') + text)
    if not cond:
        OK[0] = False
    return cond


def cmd_map():
    print('\n== menu value -> stored value -> imaging enum  (0x41464, byte table 0x52A59A)')
    got = []
    for m in range(8):
        e = newemu()
        got.append(set_menu(e, m))
        print('  store[0x69*8+mode] = %d  %-12s -> [0xC140108C] = 0x%02X' % (m, MENU[m] if m < 5 else '(invalid)', got[-1]))
    check(got == ENUM + [0, 0, 0], 'mapping is 0,1,2,3,4 -> 00,18,27,01,26 and anything else -> 00')
    ok = True
    for v in (1, 2, 3, 4):
        e = newemu()
        e.call(0x15A7E0, PROP, v)
        fill = [e.r32(COPY + 4 * (PROP * 8 + n)) for n in range(8)]
        ok &= fill == [v] * 5 + [0] * 3
    print('  menu setter 0x15A7E0(0x69, 4) fills the slots ' + ', '.join('%s=%d' % x for x in zip(SLOTS, fill)))
    check(ok, 'the setter fills the slots Auto, P, A, S, M only; video and scene keep 0 = Standard')
    def normalise(start, patches=()):
        e = newemu()
        for a, w in patches:
            e.w32(a, w)
        for n in range(8):
            e.w32(COPY + 4 * (PROP * 8 + n), start[n])
        if patches:
            e.call(0x15A7E0, PROP, start[0])
        e.call(0x15C018)
        return [e.r32(COPY + 4 * (PROP * 8 + n)) for n in range(8)]
    check(normalise([4] * 8) == [4] * 5 + [0, 0, 4], 'the settings check 0x15C018 (called from 0x15D670 and 0x15D7E4) puts the video and scene slots back to 0')
    mask, both = [(0x15A818, 0xC3E010C0)], [(0x15A818, 0xC3E010C0), (0x15C03C, 0x1A000000)]
    im = image()
    if (im.u32(0x15A818), im.u32(0x15C03C)) == (0xC3E010E0, 0x8A000000):
        print('  what-if, emulator only, value 4 chosen in the menu, slots after setter and settings check:')
        print('     0x15A818 = C3E010C0                             %s' % normalise([4, 4, 4, 4, 4, 0, 3, 2], mask))
        print('     0x15A818 = C3E010C0 and 0x15C03C = 1A000000     %s  (video keeps the mode, scene is still reset)' % normalise([4, 4, 4, 4, 4, 0, 3, 2], both))
    vals, res = [0, 1, 2, 3, 4, 1, 2, 3], []

    class Stop(Exception):
        pass
    for dial in range(1, 9):
        e = newemu()
        for n in range(8):
            e.w32(STORE + 4 * (PROP * 8 + n), vals[n])
        e.w8(UI + 0xA9, dial)

        def lw(a, sz, v, pc):
            if a == UI + 0x18:
                res.append(v)
                raise Stop
        e.log_w = lw
        try:
            e.call(0x41A78, 0)
        except Stop:
            pass
    check(res == [ENUM[v] for v in vals], 'a change of the mode dial (0x41A78 -> 0x41960 -> table 0x52AF64) loads the enum of that slot again')


def cmd_select():
    print('\n== selection by pipeline id  (bank 0x3D8D10, strategy 0x3D609C, profile 0x3D613C)')
    im = image()
    rows = (('RGBLMAT', 0x1B0), ('YCMAT', 0x1D4), ('CUV', 0x90), ('CEQ', 0x5C4))
    for pid in (1, 0, 3, 0x15, 0x16, 0x17):
        e = newemu()
        c = e.alloc(0x180)
        bank, strat = e.call(0x3D8D10, pid), e.call(0x3D609C, pid, c)
        prof = []
        if pid == 3:
            for k in range(10):
                e.w32(c + 0x130, k)
                prof.append(e.call(0x3D613C, pid, c))
        elif pid == 1:
            for k in (0, 1):
                e.w32(c + 0x120, k)
                prof.append(e.call(0x3D613C, pid, c))
        else:
            prof.append(e.call(0x3D613C, pid, c))
        g = ' '.join('%s=%d' % (n, im.u32(0x877E30 + r + 4 * strat)) for n, r in rows)
        print('  id %02X %-15s bank %d strategy %d profile %-32s enabled: %s' % (pid, IDS.get(pid, ''), bank, strat, prof, g))
    print('  id 1: profile 1, or 2 when ctx+0x120 (mixed flash light) is 1;  id 3: by ctx+0x130 = 0..9')


def show(tag, base, res, n):
    for m in range(1, 5):
        d = diff(base, res[m])
        print('  %-28s %-12s %3d registers differ from Standard: %s' % (tag, MENU[m], len(d), group(d)))
        n.setdefault(m, set()).add(len(d))


COUNTS = {1: 84, 2: 18, 3: 6, 4: 81}


def cmd_still():
    print('\n== still capture, end to end')
    r = [run_still(m) for m in range(5)]
    for m in range(5):
        x = r[m]
        print('  %-12s enum %02X  shot struct +0x88 = %02X  G+0x94 = %02X  dispatcher calls (id, ctx+0x44, bank): %s' % (
            MENU[m], x['enum'], x['SP88'], x['G94'], ', '.join('(%d, %02X, %d)' % (c['id'], c['mode'], c['bank']) for c in x['calls'])))
    print('  copy of M2 made for the file information by 0x3562F8 (3x3, row-major, 256 = 1.0; shows the coefficient order):')
    for m in (0, 1, 3):
        e = r[m]['e']
        o = e.alloc(0x40)
        e.call(0x3562F8, o)
        v = [e.r16(o + 2 * i) & 0x3FF for i in range(9)]
        print('     %-12s %s' % (MENU[m], [x - 1024 if x & 0x200 else x for x in v]))
    n = {}
    for st, t in ((0, 'acquisition 0x355AEC'), (1, 'development 0x355C88')):
        show(t, regs(r[0]['W'][st]), [regs(r[m]['W'][st]) for m in range(5)], n)
    check(all(r[m]['SP88'] == r[m]['G94'] == ENUM[m] and all(c['mode'] == ENUM[m] for c in r[m]['calls']) for m in range(5)),
          'the enum arrives unchanged in the shot struct, in G and in both ctx copies')
    check(n == {k: {v} for k, v in COUNTS.items()}, 'counts are 84 / 18 / 6 / 81 in both stages')


def cmd_lv():
    print('\n== live view, movie and record set-up, end to end (0x81F04)')
    for pid in (0, 3, 1):
        r = [run_lv(pid, m) for m in range(5)]
        n = {}
        show('id %d %s' % (pid, IDS[pid]), regs(r[0]['W'][0]), [regs(r[m]['W'][0]) for m in range(5)], n)
        check(all(x['calls'][0]['mode'] == ENUM[m] == x['G94'] for m, x in enumerate(r)) and
              n == {k: {v} for k, v in COUNTS.items()}, 'id %d: ctx+0x44 = enum, bank %d, counts 84 / 18 / 6 / 81' % (pid, r[0]['calls'][0]['bank']))


def fields(cap):
    for b, lay in LAYOUT.items():
        for f, (off, reg) in lay.items():
            yield b, f, off, reg


def cmd_hooks(pid=1):
    print('\n== the four per-mode override functions, id %d; values after the hook, and where they come from' % pid)
    C = {}
    for m in range(5):
        C[m] = capture(pid, ENUM[m])
    bad = 0
    for b, f, off, reg in fields(C[0][0]):
        print('  -- %s: %s   params +0x%03X.. -> %08X..' % (b, f, off[0], reg[0][0]))
        for m in range(5):
            cap, R, T = C[m]
            v = [cap[b]['after'][o // 4] for o in off]
            print('     %-12s %s' % (MENU[m], rle(signed(b, f, v))))
            for o, (r, sh), x in zip(off, reg, v):
                w = 11 if b == 'RGBLMAT' else 9 if f == 'CUVCONT' and o != 0xEC else None
                if r in R:
                    fld = R[r] >> sh
                    fld &= (1 << w) - 1 if w else (0xFFFF if sh or f.startswith(('YGAM', 'C rows', 'CUV', 'mode')) else 0xFFFFF)
                    if f.startswith('mode-independent') or (f.startswith('C rows') and o in (0x10, 0x1C)) or o == 0xEC:
                        continue
                    if fld != x & ((1 << w) - 1 if w else 0xFFFFF):
                        bad += 1
                        print('       !! +0x%03X = %d but register %08X[%d..] = %d' % (o, x, r, sh, fld))
        for m in range(1, 5):
            cap = C[m][0]
            pick = [i for i, o in enumerate(off) if o in cap[b]['src'] and (
                cap[b]['after'][o // 4] != C[0][0][b]['after'][o // 4] or o not in C[0][0][b]['src'])]
            if pick:
                print('       %s gets %s' % (MENU[m], sources(cap[b]['src'], off, pick)))
    check(bad == 0, 'every parameter word is found in its register field')
    for q in (0, 3):
        same = all(capture(q, ENUM[m])[0][n]['after'] == C[m][0][n]['after'] for m in range(5) for n in ('RGBLMAT', 'YCMAT'))
        check(same, 'id %d gets the same matrices as id %d for every mode' % (q, pid))


def spans(s):
    out = []
    for a in sorted(s):
        if out and a == out[-1][1] + 1:
            out[-1][1] = a
        else:
            out.append([a, a])
    return out


def cmd_share():
    print('\n== table bytes read only by some modes (whole dispatcher, ids 1, 0, 3)')
    for pid in (1, 0, 3):
        T = {m: run_ctx(pid, ENUM[m])[2] for m in range(5)}
        for m in range(1, 5):
            print('  id %d %-12s reads in addition to Standard: %s' % (pid, MENU[m], ', '.join(
                '%06X-%06X (%d)' % (a, b, b - a + 1) for a, b in spans(T[m] - T[0])) or 'nothing'))
        check(all(not (T[0] - T[m]) for m in range(5)), 'id %d: every table Standard reads is read by all five modes' % pid)
    print('  -- every 32-bit word in the image (any alignment) that points into the tables of the CEQ hook')
    im = image()
    for lo, hi, t in ((0x877382, 0x877386, 'scene factors'), (0x877386, 0x8773B6, 'ORG H 4-15'), (0x8773B6, 0x8773F6, 'TGT H 0-15'),
                      (0x8773F6, 0x87747E, 'Portrait curve'), (0x87747E, 0x8774E6, 'Vivid/HContrastBW curve'),
                      (0x8774E6, 0x877746, 'scene 8 curve and unused curves'), (0x877746, 0x8777C2, 'scene 5 curve'),
                      (0x8777C2, 0x877846, 'scene 10 curve')):
        L = []
        for n, va, d in im.segs:
            for v in range(lo, hi):
                p = struct.pack('<I', v)
                i = d.find(p)
                while i >= 0:
                    L.append('%s %08X -> %06X' % (n, va + i, v))
                    i = d.find(p, i + 1)
        print('  %-32s %06X-%06X  %s' % (t, lo, hi - 1, '; '.join(L)))


def cmd_combine():
    print('\n== what else changes the same blocks (still, id 1)')
    base = {m: run_ctx(1, ENUM[m])[1] for m in range(5)}

    def var(t, setup, modes=range(5), pid=1):
        for m in modes:
            b = base[m] if pid == 1 else run_ctx(pid, ENUM[m])[1]
            d = diff(b, run_ctx(pid, ENUM[m], setup)[1])
            print('  %-34s %-12s %3d registers: %s' % (t, MENU[m], len(d), group(d)))
        return d
    unused = 0
    for t, off in (('colour level G+0x90', 0x90), ('adj_pic G+0x9C', 0x9C), ('edge G+0xA0', 0xA0)):
        for v in (0, 1, 3, 4, 8, 13):
            for m in (0, 1):
                unused += len(diff(base[m], run_ctx(1, ENUM[m], lambda e, o=off, v=v: e.w32(G + o, v))[1]))
    check(unused == 0, 'colour level, adj_pic and edge (values 0,1,3,4,8,13) change no register')
    colour = ('RGBLMAT', 'YCMAT', 'CUVCONT', 'CEQ', 'CEQ_ORG', 'CEQ_TGT', 'CEQ24_ORG', 'CEQ24_TGT', 'CEQ_YGAM', 'Y_GAMMA', 'C_SAT_C')

    def iso(n):
        def f(e):
            for a in (G + 0x70, G + 0x144, 0xC146F4D8):
                e.w32(a, n)
        return f
    for pid in (1, 0, 3):
        res = []
        for m in (0, 4):
            b = run_ctx(pid, ENUM[m], iso(100))[1]
            L = []
            for n in (400, 800, 1600, 3200, 6400, 12800, 25600):
                x = run_ctx(pid, ENUM[m], iso(n))[1]
                L.append((n, ' '.join('%08X=%X' % (k, x[k]) for k in diff(b, x) if block(k) in colour)))
            res.append(L)
        for n, t in res[0]:
            print('  id %d ISO %5d, colour blocks that differ from ISO 100: %s' % (pid, n, t or 'none'))
        check(res[0] == res[1], 'id %d: the ISO dependence is the same for Standard and HContrastBW and never touches matrices, CEQ or curves' % pid)
    for v in (1, 2):
        var('colour management G+0x32C = %d' % v, lambda e, v=v: e.w32(G + 0x32C, v))
    for m in range(5):
        cap = capture(1, ENUM[m], lambda e: e.w32(G + 0x32C, 1))[0]['CEQ']['after']
        o, t = [cap[x // 4] for x in LAYOUT['CEQ']['ORG C'][0]], [cap[x // 4] for x in LAYOUT['CEQ']['TGT C'][0]]
        print('     %-12s TGT C / ORG C at nodes 11-13 with colour management 1: %d / %d = %.3f' % (MENU[m], t[11], o[11], t[11] / o[11]))
    for pid in (1, 0, 3):
        d = []
        for m in range(5):
            x, y = run_ctx(pid, ENUM[m])[1], run_ctx(pid, ENUM[m], lambda e: e.w32(G + 0x50, 0x31))[1]
            d.append({k: y[k] for k in diff(x, y)})
        check(all(x == d[0] for x in d), 'id %d: HDR (scene code 0x31) changes the same %d registers in all five modes: %s' % (
            pid, len(d[0]), ' '.join('%08X' % k for k in sorted(d[0])) or 'none'))


def cmd_scene():
    print('\n== scene programs, end to end: mode dial on scene, scene index 0..8 (the colour-mode slot of the scene position is 0 in the')
    print('   camera, so the first result is what the camera does; the second shows a colour mode forced into that slot)')
    want = {1: 'level +2 (877746)', 3: 'level -4 (8774E6)', 6: 'level +3 (8777C2)'}
    gain = {4: 115, 5: 141, 7: 147, 8: 147}
    for pid in (1, 0):
        ok = True
        for n in range(9):
            c, r = run_dial(pid, 7, n, 0)
            c2, r2 = run_dial(pid, 7, n, 1)
            print('  %-10s %-15s program %d code %02X | Standard: curve %-18s gain %3d, 3011D014 = %d | Vivid: curve %-18s gain %3d' % (
                'still' if pid == 1 else 'live view', SCENES[n], c['program'], c['code'], curve_name(r), r[0x3011D7F8], r[0x3011D014], curve_name(r2), r2[0x3011D7F8]))
            ok &= curve_name(r) == want.get(n, 'off') and curve_name(r2) == want.get(n, 'Vivid (87747E)')
            ok &= r[0x3011D7F8] == r2[0x3011D7F8] == gain.get(n, 128) and c['program'] == 5
        check(ok, 'Landscape, Night+Portrait and Fireworks replace the luma curve of any mode; Candle, Sunset, Beach and Snow only change the gain word')


def cmd_whatif():
    print('\n== what-if, emulator only: branches of the RGBLMAT hook 0x3E5C18 changed in the private copy of the code')
    im = image()
    print('  original 3E5C28 = %08X (beq 3E5C3C), 3E5C38 = %08X (popne {r4, pc})' % (im.u32(0x3E5C28), im.u32(0x3E5C38)))
    std = run_ctx(1, 0)[1]

    def a(e):
        e.w32(0x3E5C38, 0xE8BD8010)

    def b(e):
        e.w32(0x3E5C28, 0x08BD8010)
    for t, p, m in (('3E5C38 = pop {r4, pc}', a, 4), ('3E5C28 = popeq {r4, pc}', b, 3)):
        d = diff(std, run_ctx(1, ENUM[m], patch=p)[1])
        print('  %-26s %-12s then differs from Standard in %d registers: %s' % (t, MENU[m], len(d), group(d)))
        for k in range(5):
            if k != m:
                check(not diff(run_ctx(1, ENUM[k])[1], run_ctx(1, ENUM[k], patch=p)[1]), '%s unchanged by it' % MENU[k])


# --------------------------------------------------------------------------------------------------- json
def fileoff(va):
    n, base, d = image().seg(va)
    return n, va - base


def u32s(va, n):
    return list(struct.unpack('<%dI' % n, image().read(va, 4 * n)))


def s16s(va, n):
    return list(struct.unpack('<%dh' % n, image().read(va, 2 * n)))


def u16s(va, n):
    return list(struct.unpack('<%dH' % n, image().read(va, 2 * n)))


def words_of(cap, b, f):
    return signed(b, f, [cap[b]['after'][o // 4] for o in LAYOUT[b][f][0]])


MAT = {'0,1': (0xC09E52A0, 0xC09E52B4), '2': (0xC09E57C8, 0xC09E57DC), '3': (0xC09E5CFC, 0xC09E5D10),
       '4,7,9': (0xC09E6854, 0xC09E6868), '5,8': (0xC09E62A8, 0xC09E62BC), '6': (0xC09E6E00, 0xC09E6E14)}
YCM = {'0,1,2': 0xC09E4850, '3': 0xC09E4D08, '4,7,9': 0xC09E4FC8, '5,8': 0xC09E4E68, '6': 0xC09E5128}
CEQT = {'0,1': 0xC09E7BAC, '2': 0xC09E8F10, '3': 0xC09EA274, '4,7,9': 0xC09EC80C, '5,8': 0xC09EB540, '6': 0xC09EDAD8}
PROFILE = {'0,1': 'still (id 1)', '0,1,2': 'still (id 1), also with mixed flash light', '2': 'still with mixed flash light (ctx+0x120 = 1)',
           '3': 'live view (id 0)', '4,7,9': 'movie (id 3), ctx+0x130 = 3, 5, 7 -> profiles 4, 9, 7',
           '5,8': 'movie (id 3), ctx+0x130 = 2, 6 -> profiles 5, 8', '6': 'movie (id 3), ctx+0x130 = 0, 1, 4, 8, 9'}


def base_tables_used():
    """which of the base tables does the dispatcher really read, per id and movie format"""
    out = {}
    runs = [('id 1', 1, None), ('id 1, mixed flash light', 1, lambda e: e.w8(G + 0x30D, 1)), ('id 0', 0, None)]
    for k in range(10):
        runs.append(('id 3, format %d' % k, 3, lambda e, k=k: e.w32(G + 0x31C, k)))
    for t, pid, su in runs:
        T = run_ctx(pid, 0, su)[2]
        for grp in (MAT, YCM, CEQT):
            for p, a in grp.items():
                for x in (a if isinstance(a, tuple) else (a,)):
                    if x in T:
                        out.setdefault(x, []).append(t)
    return out


def cmd_json(path):
    im = image()
    used = base_tables_used()
    C = {m: capture(1, ENUM[m])[0] for m in range(5)}
    J = {'firmware': 'YI M1 3.2-cn (C59Y1)', 'made_by': 'tools/colour_probe.py json', 'byte_order': 'little endian',
         'modes': [{'menu_value': i, 'name': MENU[i], 'imaging_enum': '0x%02X' % ENUM[i]} for i in range(5)],
         'segments': {n: {'va': '0x%X' % v, 'file': 'img/' + f, 'size': len(d)} for (n, v, d), f in zip(
             im.segs, ('vector_secinfo.bin', 'text.bin', 'rodata.bin', 'data.bin')) if n != 'vec'},
         'status_words': 'verified = read from the image and confirmed by emulating the consumer; inferred = interpretation',
         'setting': {'property': '0x69', 'store': 'u32 [0xC1415EDC + 4*(0x69*8 + slot)]', 'slots': SLOTS,
                     'slots_filled_by_the_menu': SLOTS[:5], 'camera_context': 'u32 [0xC140108C]', 'imaging_globals': 'u32 [0xC1469728] (cam_color_mode)', 'ctx_field': '+0x44',
                     'note': 'video and scene always run with slot value 0 = Standard: the menu setter 0x15A7E0 leaves them out (mask at 0x15A818 = C3E010E0) and the settings check 0x15C018 '
                             'resets them to 0 (branch at 0x15C03C = 8A000000). Changing only the first word has no effect; both words were tried in the emulator only'},
         'independent_of': 'ISO, white balance, shadow bank, colour level, adj_pic and edge: no table of the colour mode is indexed by them',
         'tables': [], 'effective_values': {}}

    def add(name, va, size, fmt, **k):
        n, o = fileoff(va)
        J['tables'].append(dict(name=name, va='0x%08X' % va, segment='.' + n, offset_in_segment_file='0x%X' % o, size_bytes=size,
                                element_format=fmt, **k))

    add('menu_to_enum', 0x52A59A, 5, 'u8[5]', values=list(im.read(0x52A59A, 5)), indexed_by=['menu value 0..4 (values above 4 give enum 0)'],
        consumer='0x41464 (literal at 0x41B80), stores to [0xC140108C]', destination='u8 -> u32 at camera context 0xC1401074+0x18',
        used_by_modes=MENU, sharing='one byte per mode', meaning='menu item -> imaging enum',
        evidence='0x41464 emulated with values 0..7', status='verified')
    add('portrait_ygam', 0x8773F6, 0x88, 'u32[34], not 4-byte aligned (address is 2 mod 4), copied with memcpy',
        values=dict(enable=u32s(0x8773F6, 1)[0], y0_y15=u32s(0x8773FA, 16), slope0_slope16=u32s(0x87743A, 17)),
        indexed_by=['nothing else: same table for still, live view and movie, all ISO, WB and profiles'],
        consumer='0x3E664C (literal 0x3E6C64, loaded at 0x3E6674, memcpy at 0x3E6680)', destination='params+0x278..0x2FC -> CEQ_YGAM 0x3011D600..0x3011D644',
        used_by_modes=['Portrait'], sharing='exclusive to Portrait: one pointer in the whole image, read only for enum 0x27',
        meaning='luma tone curve (brightening), 17 nodes, x step 256 on a 12-bit scale, end point 4095',
        evidence='register block is named CEQ_YGAM by the firmware dumper; y[i+1]-y[i] = slope[i]+slope[i+1] holds for all nodes, so the slopes are dy/dx*128',
        status='addresses, values and registers verified; luma-only action inferred from the block name and from HContrastBW using the same block')
    add('vivid_hcontrastbw_ygam', 0x87747E, 0x68, 'u32[26], not 4-byte aligned, copied with memcpy',
        values=dict(enable=u32s(0x87747E, 1)[0], y0_y15=u32s(0x877482, 16), slope0_slope8=u32s(0x8774C2, 9),
                    slope9_slope16_from_code=words_of(C[1], 'CEQ', 'YGAM (enable, y0..y15, slope0..16)')[26:]),
        indexed_by=['nothing else'], consumer='0x3E664C (literal 0x3E6C68, loaded at 0x3E6688, copied through fragment 0x3E6F60)',
        destination='params+0x278..0x2DC -> CEQ_YGAM 0x3011D600..0x3011D634 (low half)', used_by_modes=['Vivid', 'HContrastBW'],
        sharing='shared by Vivid and HContrastBW, by nothing else', meaning='luma tone curve (S shape, more contrast)',
        evidence='as portrait_ygam', status='addresses, values and registers verified; meaning as portrait_ygam',
        edit_note='the last 8 slopes are code immediates (entry vivid_hcontrastbw_ygam_tail); an edited curve must keep them or the code must change')
    add('vivid_hcontrastbw_org_hue_4_15', 0x877386, 0x30, 'u32[12], not 4-byte aligned, copied with memcpy', values=u32s(0x877386, 12),
        indexed_by=['CEQ node 4..15'], consumer='0x3E664C (literal 0x3E6C78, loaded at 0x3E671C)', destination='params+0xAC..0xD8 -> 0x3011D0B0..0x3011D0DC',
        used_by_modes=['Vivid', 'HContrastBW'], sharing='shared by these two modes only', meaning='source hue angle of the colour equaliser nodes, 65536 = 360 degrees',
        evidence='register block CEQ_ORG; strictly rising 16-bit angles', status='addresses and registers verified, meaning inferred')
    add('vivid_hcontrastbw_tgt_hue_0_15', 0x8773B6, 0x40, 'u32[16], not 4-byte aligned, copied with memcpy', values=u32s(0x8773B6, 16),
        indexed_by=['CEQ node 0..15'], consumer='0x3E664C (literal 0x3E6C8C, loaded at 0x3E682C, fragment 0x3E6F38)', destination='params+0x15C..0x198 -> 0x3011D160..0x3011D19C',
        used_by_modes=['Vivid', 'HContrastBW'], sharing='shared by these two modes only', meaning='target hue angle of the colour equaliser nodes',
        evidence='register block CEQ_TGT; equals the source hue except at a few nodes', status='addresses and registers verified, meaning inferred')

    def code(name, b, f, m, modes, meaning, note, sharing, idx=None):
        cap = C[m]
        off, reg = LAYOUT[b][f]
        ws = []
        for i, o in enumerate(off):
            if idx is not None and i not in idx or o not in cap[b]['src']:
                continue
            src = cap[b]['src'][o]
            if any(k == 'tab' for k, a in src):
                continue
            ws.append(dict(index=i, value=cap[b]['after'][o // 4], source=[dict(kind={'imm': 'instruction immediate', 'lit': 'literal pool word', 'zero': 'memzero call', 'op': 'instruction'}[k],
                           va='0x%08X' % a, word='0x%08X' % im.u32(a)) for k, a in src], params_offset='0x%03X' % o, register='0x%08X' % reg[i][0], low_bit=reg[i][1]))
        hook = [h for h, v in HOOKS.items() if v[0] == b][0]
        vas = sorted({x['va'] for w in ws for x in w['source']})
        J['tables'].append(dict(name=name, va=vas[0], va_list=vas, segment='.text', size_bytes=4 * len(vas), element_format='no table: instruction immediates and literal pool words, listed in words',
                                values=[w['value'] for w in ws], words=ws, indexed_by=['nothing else: same for still, live view, movie, every ISO, WB and profile'],
                                consumer='hook 0x%X' % hook, destination='%s..%s' % (ws[0]['register'], ws[-1]['register']), used_by_modes=modes, sharing=sharing,
                                meaning=meaning, edit_note=note, status='verified by origin tracking in the emulator'))
    code('vivid_rgblmat_m2', 'RGBLMAT', 'M2 chroma matrix', 1, ['Vivid'],
         'second 3x3 matrix, feeds chroma; order RR RG RB, GG GR GB, BB BR BG; 512 = 1.0; every row sums to 512',
         'literal words 0x3E61C4, 0x3E61C8, 0x3E61D0 are used here only; 0x3E61CC (0x1DA) is also loaded at 0x3E61A0 and 0x3E64C8 by other code, do not edit it',
         'Vivid only')
    code('bw_rgblmat_m2_zero', 'RGBLMAT', 'M2 chroma matrix', 3, ['NaturalBW', 'HContrastBW'], 'the second matrix is cleared, so chroma is zero',
         'reached by beq at 0x3E5C28 (enum 1) and by fall-through at 0x3E5C38 (enum 0x26)', 'both black-and-white modes, nothing else')
    code('vivid_ycmat_c', 'YCMAT', 'C rows (Cb_R,Cb_B,Cr_R,Cr_B)', 1, ['Vivid'],
         'chroma rows of the RGB to YCbCr matrix, acting on R-G and B-G, 512 = 1.0', 'literals 0x3E61D4 and 0x3E61D8 are used here only', 'Vivid only')
    code('cuvcont_vivid', 'CUV', 'CUVCONT', 1, ['Vivid'], 'CUVCONT 0x30116704; meaning not established (small chroma correction)', 'r3 = 0x10 at 0x3E5B70 is also stored to +0x04', 'Vivid only (0x3E5B70 and 0x3E5BB4 run for every mode)')
    code('cuvcont_others', 'CUV', 'CUVCONT', 0, ['Standard', 'Portrait', 'NaturalBW', 'HContrastBW'], 'CUVCONT for every mode except Vivid', 'one copy for four modes', 'shared by Standard, Portrait, NaturalBW and HContrastBW')
    for f, t in (('ORG L', 'source luma'), ('ORG C', 'source chroma'), ('ORG H', 'source hue'), ('TGT L', 'target luma'), ('TGT C', 'target chroma'), ('TGT H', 'target hue')):
        code('vivid_hcontrastbw_ceq_' + f.lower().replace(' ', '_'), 'CEQ', f, 1, ['Vivid', 'HContrastBW'],
             'colour equaliser nodes, %s; words that come from the two hue tables are listed there' % t,
             'the same registers are copied into many nodes, so single nodes cannot be edited independently', 'one copy for these two modes, nothing else')
    code('vivid_hcontrastbw_ygam_tail', 'CEQ', 'YGAM (enable, y0..y15, slope0..16)', 1, ['Vivid', 'HContrastBW'], 'slopes 9..16 of the S curve',
         'the immediates in fragment 0x3E6F60 also serve the (never taken) contrast level +1 path at 0x3E69A8', 'shared by Vivid and HContrastBW')
    cm = capture(1, 0, lambda e: e.w32(G + 0x32C, 1))[0]['CEQ']['src']
    cv = capture(1, 0x18, lambda e: e.w32(G + 0x32C, 1))[0]['CEQ']['src']
    J['tables'].append(dict(name='colour_management_green_nodes', va='0x003E6C98', segment='.text', size_bytes=8, element_format='two literal pool words',
                            values={'all modes except Vivid (0x3E6C98)': im.u32(0x3E6C98), 'Vivid (0x3E6C9C)': im.u32(0x3E6C9C)},
                            sources={'other modes': fmt_src(cm[0x148]), 'Vivid': fmt_src(cv[0x148])}, used_by_modes=MENU, consumer='0x3E664C (tail at 0x3E686C)',
                            sharing='first word shared by all modes except Vivid, second word Vivid only', indexed_by=['only when colour management (G+0x32C) is 1 or 2'], destination='params+0x148..0x150 = TGT C nodes 11-13 -> 0x3011D14C..0x3011D154',
                            meaning='chroma gain 1.370 at the green nodes (5612/4096 or 1403/1024)', status='verified',
                            edit_note='HContrastBW gets 5612 although its source chroma is 1024: gain 5.48 as soon as that slot carries colour'))
    for p, (a, b) in MAT.items():
        for x, t, dst in ((a, 'M1 (luma path)', '0x30115100..0x30115114'), (b, 'M2 (chroma path)', '0x30115118..0x3011512C')):
            add('base_rgblmat_%s_profile_%s' % (t[:2].lower(), p.replace(',', '_')), x, 0x12, 's16[9] (2 bytes padding follow)', values=s16s(x, 9), indexed_by=['profile ' + p + ': ' + PROFILE[p]],
                read_in_emulation=used.get(x, []), consumer='provider table 0xC09E3634[profile] -> formatter %s' % ('0x41C8A4' if x == a else '0x41CA14'), destination=dst,
                used_by_modes=MENU if x == a else ['Standard', 'Portrait'], sharing='one copy for all modes' if x == a else 'read for every mode, but Vivid, NaturalBW and HContrastBW overwrite it',
                meaning='3x3 RGB matrix, order RR RG RB, GG GR GB, BB BR BG, 512 = 1.0', status='verified; luma/chroma role inferred')
    for p, a in YCM.items():
        add('base_ycmat_profile_%s' % p.replace(',', '_'), a, 0x0E, 's16[7] (2 bytes padding follow): Y_R Y_G Y_B Cb_R Cb_B Cr_R Cr_B', values=s16s(a, 7), indexed_by=['profile ' + p + ': ' + PROFILE[p]],
            read_in_emulation=used.get(a, []), consumer='provider table 0xC09E365C[profile] -> formatters 0x41D1A4, 0x22EEF8', destination='0x30115A00..0x30115A18',
            used_by_modes=MENU, sharing='one copy for all modes; Vivid overwrites the four chroma values', meaning='RGB to YCbCr, Y row 4096 = 1.0, chroma rows on R-G and B-G with 512 = 1.0',
            evidence='the variant for id 0x17 (adjuster 0x3E52C8) is exactly BT.601: 1224 2403 469 -86 256 256 -41', status='verified, meaning strongly supported')
    names = ('ORG L', 'ORG C (register = value*4)', 'ORG H', 'TGT L', 'TGT C (register = value*4)', 'TGT H')
    for p, a in CEQT.items():
        add('base_ceq_nodes_profile_%s' % p.replace(',', '_'), a, 0x120, 'u16[6][24]', values={n: u16s(a + 48 * i, 24) for i, n in enumerate(names)}, indexed_by=['profile ' + p + ': ' + PROFILE[p], 'node 0..23'],
            read_in_emulation=used.get(a, []), consumer='provider table 0xC09E3724[profile] -> formatter 0x41D3A4', destination='0x3011D020..0x3011D19C and 0x3011D500..0x3011D5BC',
            used_by_modes=['Standard', 'Portrait', 'NaturalBW'], sharing='one copy for all modes; Vivid and HContrastBW overwrite it completely (invisible in NaturalBW, chroma is zero)',
            meaning='24-node colour equaliser: source and target luma, chroma and hue', evidence='registers CEQ_ORG / CEQ_TGT; colour management uses 5612 with source 4096 and 1403 with source 1024, the same ratio 1.370, so target/source is a gain', status='values verified, meaning inferred')
    for va, sz, tail, lv, t in ((0x877746, 0x7C, 3, '+2', 'landscape'), (0x8774E6, 0x70, 6, '-4', 'night_portrait'), (0x8777C2, 0x84, 1, '+3', 'fireworks')):
        add('scene_ygam_' + t, va, sz, 'u32[%d], not 4-byte aligned; %d more words are code immediates' % (sz // 4, tail), values=u32s(va, sz // 4),
            indexed_by=['scene program %s only: exposure program (ctx+0x10) = 5 and scene code (ctx+0x14) = %s' % (t, {'landscape': 5, 'night_portrait': 8, 'fireworks': '0x0A'}[t])],
            consumer='0x3E664C (contrast level %s)' % lv, destination='params+0x278.. -> CEQ_YGAM 0x3011D600..0x3011D644', used_by_modes=['scene program, all five colour modes'],
            sharing='replaces the curve of the colour mode while that scene is active; the scene position normally runs with Standard', meaning='luma tone curve of a scene, contrast level %s' % lv,
            evidence='mode dial and scene index emulated end to end (command scene)', status='verified')
    add('scene_gain', 0x877380, 6, 'u8[6], 128 = 1.0, level -2..+3 (pointer literal 0x3E6CBC holds the middle, 0x877382)', values=list(im.read(0x877380, 6)),
        indexed_by=['scene program: Candle -2 (115), Sunset +2 (141), Beach and Snow +3 (147), everything else 0 (128)'], consumer='0x3E664C at 0x3E69F8, only with exposure program 5',
        destination='params+0x4A8 = params+0x4A8 * value >> 7 -> 0x3011D7F8', used_by_modes=['scene program, all five colour modes'], sharing='joins the colour mode, does not depend on it',
        meaning='overall gain behind the colour equaliser, most likely saturation', evidence='Sunset, Beach and Snow raise it, Candle lowers it; registers of the CEQ block', status='values and path verified, meaning inferred')
    for va, sz, lv in ((0x877556, 0x84, '-3'), (0x8775DA, 0x84, '-2'), (0x87765E, 0x84, '-1'), (0x8776E2, 0x64, '+1')):
        add('unused_ygam_level_%s' % lv, va, sz, 'u32[%d], not 4-byte aligned' % (sz // 4), values=u32s(va, sz // 4), indexed_by=['contrast level %s, which nothing selects' % lv],
            consumer='branch in 0x3E664C that is never taken (the level register is only set to 0, 2, 3 or -4)', used_by_modes=[], sharing='not used by any mode or scene',
            meaning='luma tone curve, contrast level %s%s' % (lv, '; identical to the Vivid curve' if lv == '+1' else ''),
            evidence='exposure program 5 emulated with all scene codes 0x00..0x3F and 0x7F: never read; the only pointer is the literal of that branch', status='verified',
            edit_note='0x877556..0x877745 (496 bytes) could hold other data')
    for m in range(5):
        J['effective_values'][MENU[m]] = {b: {f: words_of(C[m], b, f) for f in lay} for b, lay in LAYOUT.items()}
    J['effective_values']['note'] = 'words in the parameter block after the hook, id 1, profile 1, colour management 0; id 0 and id 3 give the same values'
    with open(path, 'w', encoding='utf-8', newline='\n') as fp:
        json.dump(J, fp, indent=1, ensure_ascii=False)
    print('wrote %s: %d tables' % (path, len(J['tables'])))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('command', nargs='?', default='all')
    ap.add_argument('file', nargs='?')
    for s in ('text', 'rodata', 'data'):
        ap.add_argument('--' + s)
    a = ap.parse_args()
    for s in ('text', 'rodata', 'data'):
        if getattr(a, s):
            with open(getattr(a, s), 'rb') as fp:
                OV[s] = fp.read()
    cmds = dict(map=cmd_map, select=cmd_select, still=cmd_still, lv=cmd_lv, hooks=cmd_hooks, share=cmd_share, combine=cmd_combine, scene=cmd_scene,
                whatif=cmd_whatif)
    if a.command == 'json':
        if not a.file:
            ap.error('json needs a file name')
        cmd_json(a.file)
    elif a.command == 'all':
        for c in ('map', 'select', 'still', 'lv', 'hooks', 'share', 'combine', 'scene'):
            cmds[c]()
    elif a.command in cmds:
        cmds[a.command]()
    else:
        ap.error('unknown command ' + a.command)
    print('\nresult: %s' % ('all checks passed' if OK[0] else 'SOME CHECKS FAILED'))
    return 0 if OK[0] else 1


if __name__ == '__main__':
    sys.exit(main())
