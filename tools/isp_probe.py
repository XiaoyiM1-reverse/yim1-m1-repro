#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""isp_probe.py - where tone and colour come from in YI M1 firmware 3.2-cn (offline, read only).

Decodes the tables that feed the image pipeline (main gamma, colour matrices, YC matrix, colour
equaliser, 17-point luma curves), runs the firmware's own provider / format / override functions in
the emulator, and checks the results as imaging data.  It changes no firmware file.

  python tools/isp_probe.py              report and checks
  python tools/isp_probe.py --json       also write work/isp_tables.json
  python tools/isp_probe.py --plot       also write work/isp_tone_curves.png
Exit code 0 when every check passes.  Uses only tools/m1img.py, tools/armemu.py, numpy and Pillow.
"""
import json
import math
import os
import random
import struct
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from armemu import Emu  # noqa: E402
from m1img import Image  # noqa: E402

im = Image()

# ------------------------------------------------------------------ addresses
GAMMA_PTRS = 0x877DC8                      # .rodata, 2 pointers
GAMMA_LOADER = 0x3E6D58                    # (kind, s16 *index, ctx)
GAMMA_SELECT = 0x3E5CE4                    # hook: (kind, s16 *index, ?, ctx)
GAMMA_STORE = 0xC1573F7C                   # .bss: what the loader leaves for the DMA writer
MODE_MAP = 0x52A59A                        # .rodata, 5 bytes, setting value -> cam_color_mode
MODE_MAP_FN = 0x41464                      # (prop, mode) -> u32 [0xC140108C]
SETTINGS = 0xC1415EDC                      # u32 current[prop][8]
MODES = [("Standard", 0x00), ("Vivid", 0x18), ("Portrait", 0x27), ("NaturalBW", 0x01), ("HContrastBW", 0x26)]
APPLY = 0x3D7FA0                           # (kind, ctx): the whole tone/colour configuration
BANK_FN = 0x3D8D10                         # kind -> bank
INDEX_FN = 0x3D613C                        # (kind, ctx) -> provider index
SLOT_FN = 0x3D609C                         # kind -> column of the enable table
DELAY_FN = 0x240C00                        # busy wait, skipped in the emulator
HOOK_MAT, HOOK_YC, HOOK_CEQ, HOOK_APSUP = 0x3E5C18, 0x3E5C8C, 0x3E664C, 0x3E5B6C
HOOK_CSAT = 0x3E5F0C
FMT_CEQ = 0x41D3A4                         # (flag, u16 table[6][24], struct)
FMT_CURVE = {"CEQ_YGAM": (0x41DFCC, 0x278), "Y_GAMMA": (0x41E7D4, 0), "CURVE_D800": (0x4240C4, 0x4AC)}
MEMCPY = (0x18DB8C, 0x191EE0)

PROVIDERS = {                              # .data, 10 function pointers each
    "RGBLMAT": 0xC09E3634, "YCMAT": 0xC09E365C, "CEQ": 0xC09E3724, "CEQ2": 0xC09E374C, "CEQ_YGAM": 0xC09E3774,
    "CURVE_D800": 0xC09E379C, "Y_GAMMA": 0xC09E360C, "GAMDEC": 0xC09E36AC, "C_SAT_C": 0xC09E35BC,
    "CONTRAST": 0xC09E36FC, "BLT_YUV": 0xC09E36D4, "YC_A24": 0xC09E3684, "PSF": 0xC09E37C4,
    "CSUP1": 0xC09E34F4, "CSUP2": 0xC09E351C, "CKNEE": 0xC09E3544, "CUVCONT": 0xC09E356C, "YUVHMF": 0xC09E3594,
    "APSUP": 0xC09E34A4, "APSUP2": 0xC09E34CC, "REG_7B60": 0xC09E35E4, "MLNR": 0xC09E383C, "LM": 0xC09E3864,
}
INDEX_USE = {0: "never returned by the index function", 1: "still capture (kind 1)", 2: "still capture with flag_mix_acq (ctx+0x120) = 1",
             3: "live view and every kind except 1 and 3", 4: "kind 3, ctx+0x130 = 3", 5: "kind 3, ctx+0x130 = 2",
             6: "kind 3, any other ctx+0x130", 7: "kind 3, ctx+0x130 = 7", 8: "kind 3, ctx+0x130 = 6", 9: "kind 3, ctx+0x130 = 5"}
MAT_A = {0: 0xC09E52A0, 1: 0xC09E52A0, 2: 0xC09E57C8, 3: 0xC09E5CFC, 4: 0xC09E6854, 5: 0xC09E62A8, 6: 0xC09E6E00,
         7: 0xC09E6854, 8: 0xC09E62A8, 9: 0xC09E6854}
MAT_B = {k: v + 0x14 for k, v in MAT_A.items()}
YCM = {0: 0xC09E4850, 1: 0xC09E4850, 2: 0xC09E4850, 3: 0xC09E4D08, 4: 0xC09E4FC8, 5: 0xC09E4E68, 6: 0xC09E5128,
       7: 0xC09E4FC8, 8: 0xC09E4E68, 9: 0xC09E4FC8}
CEQ = {0: 0xC09E7BAC, 1: 0xC09E7BAC, 2: 0xC09E8F10, 3: 0xC09EA274, 4: 0xC09EC80C, 5: 0xC09EB540, 6: 0xC09EDAD8,
       7: 0xC09EC80C, 8: 0xC09EB540, 9: 0xC09EC80C}
CURVE_BSS = {                              # .bss, 17 u16 points + 2 spare bytes, zero at boot, provider flag 0
    "CEQ_YGAM": {1: 0xC15A3A40, 2: 0xC15A41A4, 3: 0xC15A48FC, 4: 0xC15A56BC, 5: 0xC15A4FDC, 6: 0xC15A5D9C},
    "Y_GAMMA": {1: 0xC15A3A64, 2: 0xC15A41C8, 3: 0xC15A4920, 4: 0xC15A56E0, 5: 0xC15A5000, 6: 0xC15A5DC0},
    "CURVE_D800": {1: 0xC15A3ABC, 2: 0xC15A4220, 3: 0xC15A4978, 4: 0xC15A5738, 5: 0xC15A5058, 6: 0xC15A5E18},
}
FLAG_INSN = {"CEQ_YGAM": 0x3DDE20, "Y_GAMMA": 0x3DD628, "CURVE_D800": 0x3DDE30}  # "mov r0,#0" of providers 0/1

HOOK_Y = 0x3E52A8                          # (kind, u8 *flag, u16 points[17], ctx), before the Y_GAMMA formatter
OVERRIDES = [                              # call site, function, arguments, what the stock function does
    ("RGBLMAT", 0x3D751C, HOOK_MAT, "r0 kind, r1 struct (matrix A at +0, matrix B at +0x24, 9 u32 each), r2 ctx", "Vivid: matrix B from code constants; 0x01 and 0x26: matrix B = 0"),
    ("YCMAT", 0x3D7668, HOOK_YC, "r0 kind, r1 struct (YR YG YB at +0, c3..c6 at +0x10), r2 ctx", "Vivid: c3..c6 = -167, 793, 435, -108"),
    ("CEQ", 0x3D7920, HOOK_CEQ, "r0 kind, r1 struct (0x534 bytes, see ceq_words), r2 ctx", "Vivid, HContrastBW, Portrait, colour management, program 5"),
    ("Y_GAMMA", 0x3D742C, HOOK_Y, "r0 kind, r1 u8 flag*, r2 u16 points[17]*, r3 ctx", "turns the curve off for kind 0x17, otherwise nothing"),
    ("GAMMA_INDEX", 0x3D76FC, GAMMA_SELECT, "r0 kind, r1 s16 index*, r3 ctx", "index 1 for kind 1 with ctx+0x178 = 10"),
    ("GAMMA_LOADER", 0x3D7B60, GAMMA_LOADER, "r0 kind, r1 s16 index*, r2 ctx", "loads pointer table entry [index]"),
    ("APSUP", 0x3D6D94, HOOK_APSUP, "r0 kind, r1 struct, r2 ctx", "three words differ for Vivid"),
]
CLIP_FMT = 0x423058                        # (flag, u8 preset + u8 amount, CEQ struct)
CLIP_PARTS = {0: ((0x9182AC, 0x40), (0x91842C, 0x78)), 1: ((0x9182EC, 0x80), (0x9184A4, 0x3C)), 2: ((0x91836C, 0x80), (0x9184E0, 0x3C))}
CLIP_DATA = 0xC09E38B8                     # 8-byte provider records, one per table index group, 0x108 apart
EDGE = []
REAPPLY_YC, REAPPLY_CEQ = 0x3D810C, 0x3D8110   # same block functions and overrides as the full configuration
GAMMA_RELOAD = 0x3D7714                    # (kind, s16 *index, ctx): tail call to the loader unless kind is 0x17
APPLY_CALLERS = [                          # call site of 0x3D7FA0, enclosing function, kind, note
    (0x355B28, 0x355AEC, 1, "still capture path 0x3580E4"), (0x3E9B6C, 0x3E9A4C, 1, "still"),
    (0x356A60, 0x35696C, 0, "live"), (0x3573DC, 0x3572BC, 0, "live; gamma index 0 loaded again at 0x3573F0"),
    (0x358A50, 0x35894C, 0, "live, debug tag AFT:SetMonit; gamma index 0 loaded again at 0x358A98"),
    (0x35A8CC, 0x35A84C, 0, "live"), (0x36F390, 0x36F324, 0, "live"), (0x392270, 0x3921D8, 0, "live"), (0x3D9228, 0x3D91DC, 0, "live"),
    (0x358724, 0x358544, 3, "movie, debug tag AFT:AcqMov"), (0x358750, 0x358544, 3, "movie, debug tag AFT:AcqMov"),
    (0x3D8E0C, 0x3D8D9C, 0x15, "no tone or colour block enabled"), (0x3D8E2C, 0x3D8D9C, 0x16, "no tone or colour block enabled"),
    (0x355BE0, 0x355B38, None, "kind from the caller (imaging input structure)"), (0x355C2C, 0x355BEC, None, "kind from the caller"),
    (0x355CC0, 0x355C88, None, "kind from the caller"), (0x3CF550, 0x3CF3C4, None, "kind from the caller; gamma index 0 loaded before it at 0x3CF544"),
    (0x3D816C, 0x3D815C, None, "kind from the caller")]
LITERALS = [(0x41B80, MODE_MAP, "colour mode map; the range check is cmp r0,#4 at 0x41470"), (0x3E6DC4, GAMMA_PTRS, "gamma pointer table"),
            (0x3E6C64, 0x8773F6, "Portrait luma curve"), (0x3E6C68, 0x87747E, "Vivid luma curve"), (0x3E6CBC, 0x877382, "gain level 0")]
ENABLE = 0x877E30                          # .rodata: u32 [block][9 slots]
ENABLE_OFF = {"RGBLMAT": 0x1B0, "YCMAT": 0x1D4, "CSUP1": 0x264, "CSUP2": 0x288, "CKNEE": 0x2F4, "CUVCONT": 0x360, "GAMDEC": 0x3A8, "IGAMMA": 0x3CC,
              "PSTIGAM": 0x3F0, "main gamma": 0x414, "GAM_BAS": 0x510, "YUVHMF": 0x558, "BLT_YUV": 0x57C, "CONTRAST": 0x5A0, "CEQ": 0x5C4,
              "C_SAT_C": 0x60C, "Y_GAMMA": 0x6E4, "RGBMAT_PL": 0x708, "PSF": 0x72C}

# register -> shadow RAM (bank 0; bank 1 = +0x30000), only the blocks decoded here
SHADOW = [(0x30115000, 0x30210C54, 0x40), (0x30115100, 0x30210C94, 0x38), (0x30115200, 0x30210CD4, 0x38),
          (0x30115900, 0x30210D48, 0x88), (0x30115A00, 0x30210DD0, 0x28), (0x30115B80, 0x30210E24, 0x24),
          (0x30115BB0, 0x30210E48, 0x04), (0x30115E00, 0x30210E4C, 0x48), (0x30116000, 0x30210E9C, 0x18),
          (0x30116700, 0x30210FA8, 0x18), (0x3011D010, 0x30211D20, 0x08), (0x3011D020, 0x30211D28, 0x1A0),
          (0x3011D500, 0x30211EC8, 0xC0), (0x3011D600, 0x30211F88, 0x48), (0x3011D7F4, 0x30212164, 0x08),
          (0x3011D800, 0x3021216C, 0x48)]

CHECKS = []


def check(name, ok, detail=""):
    CHECKS.append((name, bool(ok), detail))
    print("  [%s] %s%s" % ("PASS" if ok else "FAIL", name, (" - " + detail) if detail else ""))
    return ok


# ------------------------------------------------------------------ small helpers
def s16(v):
    return v - 0x10000 if v & 0x8000 else v


def s32(v):
    return v - (1 << 32) if v & 0x80000000 else v


def sx(v, bits):
    v &= (1 << bits) - 1
    return v - (1 << bits) if v >> (bits - 1) else v


def arr16(va, n, signed=False):
    return list(struct.unpack("<%d%s" % (n, "h" if signed else "H"), im.read(va, 2 * n)))


def arr32(va, n):
    return list(struct.unpack("<%di" % n, im.read(va, 4 * n)))


def segment(va):
    if 0xC1400000 <= va < 0xC15BC1FC:
        return ".bss", None
    n, base, _ = im.seg(va)
    return "." + n, "img/%s.bin+0x%X" % (n, va - base)


def shadow(reg, bank=0):
    for r, s, n in SHADOW:
        if r <= reg < r + n:
            return s + (reg - r) + bank * 0x30000
    raise KeyError(hex(reg))


def emu():
    e = Emu(image=im)
    e.max_insn = 3_000_000
    e.hooks[DELAY_FN] = lambda e: True
    return e


def rgb_order(m):
    """Rows are stored own channel first: R:(R,G,B)  G:(G,R,B)  B:(B,R,G) -> normal R,G,B columns, 512 = 1.0."""
    return [[m[0] / 512, m[1] / 512, m[2] / 512], [m[4] / 512, m[3] / 512, m[5] / 512], [m[7] / 512, m[8] / 512, m[6] / 512]]


def yc_plain(c):
    """7 values -> 3x3 RGB to Y/Cb/Cr matrix (inferred formula, reproduces the JPEG matrix for the default)."""
    yr, yg, yb, c3, c4, c5, c6 = c[:7]
    return [[yr / 4096, yg / 4096, yb / 4096], [c3 / 512, -(c3 + c4) / 512, c4 / 512], [c5 / 512, -(c5 + c6) / 512, c6 / 512]]


def curve_eval(points, slopes, n=4096):
    """17-point curve: value and slope at x = 256*i; slope 128 = 1.0 and changes linearly inside a segment."""
    x = np.arange(n + 1)
    i = np.minimum(x // 256, 15)
    d = x - 256 * i
    y = np.array(list(points) + [points[15] + slopes[15] + slopes[16]], float)
    t = np.array(slopes, float)
    return y[i] + t[i] * d / 128.0 + (t[i + 1] - t[i]) * d * d / (2 * 256 * 128.0)


def curve_format(p):
    """What the three firmware formatters compute from any 17 points (12-bit).

    Slopes are clamped to 0..1023 and node values to 4095, so a falling piece becomes flat."""
    lim = lambda v: max(0, min(1023, v))                                                  # noqa: E731
    t = [lim((p[1] - p[0] + 1) >> 1)] + [lim((p[i + 1] - p[i - 1] + 2) >> 2) for i in range(1, 16)]
    y = [p[0]]
    for i in range(15):
        y.append(min(4095, y[i] + t[i] + t[i + 1]))
    t.append(lim(p[16] + 1 - y[15] - t[15]))
    return [1] + y + t


# ------------------------------------------------------------------ static decoding
def gamma(k):
    va = im.u32(GAMMA_PTRS + 4 * k)
    return va, arr16(va, 2048)


def ceq_table(va):
    a = arr16(va, 144)
    return [a[24 * k:24 * k + 24] for k in range(6)]


# ------------------------------------------------------------------ emulated functions
def ceq_words(e, st):
    """format struct -> six 24-entry arrays in register units, 17-point curve, global gain"""
    lo = [0x1C, 0x5C, 0x9C, 0xDC, 0x11C, 0x15C]
    hi = [0x1B8, 0x1D8, 0x1F8, 0x218, 0x238, 0x258]
    arrs = [[e.r32(st + a + 4 * i) for i in range(16)] + [e.r32(st + b + 4 * i) for i in range(8)] for a, b in zip(lo, hi)]
    cur = [s32(e.r32(st + 0x278 + 4 * i)) for i in range(34)]
    return {"arrays": arrs, "curve": cur, "gain": e.r32(st + 0x4A8), "ctl14": e.r32(st + 0x14)}


def run_ceq_hook(kind, cm, program=0, evmode=0, colour_management=0, level=None, gain=None, base=None):
    """Format the Standard table, then run the override hook.  level/gain force the two internal indices."""
    e = emu()
    st, ctx = e.alloc(0x800), e.alloc(0x200)
    e.call(FMT_CEQ, 1, base or CEQ[1], st)
    e.w32(st + 0x4A8, 128)
    for off, v in ((0x44, cm), (0x10, program), (0x14, evmode), (0x13C, colour_management)):
        e.w32(ctx + off, v)
    src = []

    def mc(e):
        src.append((e.r[0] - st, e.r[1], e.r[2]))
        return False
    e.hooks[0x18DB8C] = mc
    if level is not None or gain is not None:
        def force(e):
            e.r[10], e.r[11] = (level or 0) & 0xFFFFFFFF, (gain or 0) & 0xFFFFFFFF
        e.code_hooks[0x3E68FC] = force
    e.call(HOOK_CEQ, kind, st, ctx)
    d = ceq_words(e, st)
    d["sources"] = src
    return d


def run_matrix_hook(kind, cm):
    """RGBLMAT hook on a struct holding A at +0 and B at +0x24 (9 words each)."""
    e = emu()
    st, ctx = e.alloc(0x100), e.alloc(0x200)
    for i, v in enumerate(arr16(MAT_A[1], 9, True) + arr16(MAT_B[1], 9, True)):
        e.w32(st + 4 * i, v & 0xFFFFFFFF)
    e.w32(ctx + 0x44, cm)
    e.call(HOOK_MAT, kind, st, ctx)
    w = [s32(e.r32(st + 4 * i)) for i in range(18)]
    return w[:9], w[9:]


def run_yc_hook(kind, cm):
    """YCMAT hook; struct +0,+4,+8 = Y row, +0x10..+0x1C = c3..c6."""
    e = emu()
    st, ctx = e.alloc(0x100), e.alloc(0x200)
    c = arr16(YCM[1], 7, True)
    for off, v in zip((0, 4, 8, 0x10, 0x14, 0x18, 0x1C), c):
        e.w32(st + off, v & 0xFFFFFFFF)
    e.w32(ctx + 0x44, cm)
    e.call(HOOK_YC, kind, st, ctx)
    return [s32(e.r32(st + off)) for off in (0, 4, 8, 0x10, 0x14, 0x18, 0x1C)]


def provider_sources(name, index, iso=200):
    """Run one provider and return the (source, size) of every memcpy it makes from firmware tables."""
    e = emu()
    ctx, a, b = e.alloc(0x200), e.alloc(0x1000), e.alloc(0x1000)
    e.w32(ctx + 0x70, iso)
    src = []

    def mc(e):
        src.append((e.r[1], e.r[2]))
        return False
    for m in MEMCPY:
        e.hooks[m] = mc
    e.call(e.r32(PROVIDERS[name] + 4 * index), {1: 1, 2: 1, 3: 0xC}.get(index, 3), a, b, ctx)
    return [(s, n) for s, n in src if s < 0x9B0000 or 0xC09B0000 <= s < 0xC15BC1FC]


def full_apply(kind, cm, iso=200, extra=None, patch=None, hook=None, trash=None, fill=None, start=None):
    """Run the whole configuration for one kind and colour mode; return bank and {shadow address: last value}.

    hook = (address, python function) replaces a firmware function; trash = call site whose callee is followed
    by garbage in r0-r3, ip, lr and inverted flags, to show what a replacement may overwrite;
    fill = word pattern written over the unused stack first, to expose uninitialised data;
    start = another entry with the same arguments, such as a single-block re-apply."""
    e = emu()
    if fill is not None:
        e.write_bytes(e.r[13] - 0x4000, struct.pack("<I", fill) * 0x1000)
    if hook:
        e.hooks[hook[0]] = hook[1]
    if trash:
        site, callee = trash
        state = {"in": False, "n": 0}

        def entered(e):
            state["in"] = True

        def returned(e):
            if state["in"]:
                state["in"] = False
                state["n"] += 1
                for i in (0, 1, 2, 3, 12, 14):
                    e.r[i] = 0xDEAD0000 + i
                e.n, e.z, e.c, e.v = e.n ^ 1, e.z ^ 1, e.c ^ 1, e.v ^ 1
        e.code_hooks[callee], e.code_hooks[site + 4] = entered, returned
    for a, w in (patch or {}).items():
        e.w32(a, w)                          # emulator memory only
    p = e.alloc(0x200)
    bank = e.call(BANK_FN, kind)
    for off, v in {0x44: cm, 0x70: iso, 0x148: bank, **(extra or {})}.items():
        e.w32(p + off, v)
    w = {}

    def lw(a, s, v, pc):
        if 0x30200000 <= a < 0x30300000:
            w[a] = v
    e.log_w = lw
    e.call(start or APPLY, kind, p)
    base = GAMMA_STORE + (0x3C if bank else 0x0C)
    gam = [e.r32(base + 4 * i) << 2 for i in range(6)]
    if trash and not state["n"]:
        raise RuntimeError("call site 0x%X was not reached" % trash[0])
    return bank, w, gam, e.r32(GAMMA_STORE + (0 if bank else 4))


def decode_regs(bank, w):
    """Read the tone and colour blocks back from the shadow registers."""
    g = lambda r: w[shadow(r, bank)]                                                      # noqa: E731

    def mat(b):
        r = [g(b), g(b + 4), g(b + 8), g(b + 12), g(b + 16), g(b + 20)]
        return [sx(x, 11) for x in (r[0], r[1], r[1] >> 16, r[2], r[3], r[3] >> 16, r[4], r[5], r[5] >> 16)]

    def cur(b):
        o = []
        for i in range(18):
            v = g(b + 4 * i)
            o += [v & 0xFFFF] if i in (8, 17) else [v & 0xFFFF, v >> 16]
        return o
    a14, a18 = g(0x30115A14), g(0x30115A18)
    yc = [g(0x30115A00), g(0x30115A04), g(0x30115A08), sx(a14, 10), a14 >> 16 & 0x3FF, a18 & 0x3FF, sx(a18 >> 16, 10)]
    arrs = [[g(0x3011D020 + 0x40 * k + 4 * i) for i in range(16)] + [g(0x3011D500 + 0x20 * k + 4 * i) for i in range(8)]
            for k in range(6)]
    return {"mat_a": mat(0x30115100), "mat_b": mat(0x30115118), "yc": yc, "arrays": arrs, "curve": cur(0x3011D600),
            "y_gamma": cur(0x30115E00), "gain": g(0x3011D7F8)}


def gamut_clip(preset):
    """CEQ_CLIP: 16 nodes (luma, chroma, hue in register units) that the firmware builds from the preset byte."""
    e = emu()
    p, st = e.alloc(0x40), e.alloc(0x600)
    e.write_bytes(p, bytes([preset, 16, 0, 0, 0, 0, 0, 0]))
    e.call(CLIP_FMT, 1, p, st)
    v = [e.r32(st + 0x3A4 + 4 * i) for i in range(48)]
    return v[:16], v[16:32], v[32:]


def srgb_edge(hue):
    """Luma and chroma of the most saturated sRGB colour at a hue angle atan2(Cr, Cb), JPEG matrix."""
    if not EDGE:
        c = [(1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 1, 1), (0, 0, 1), (1, 0, 1), (1, 0, 0)]
        for a, b in zip(c, c[1:]):
            for k in range(2000):
                r, g, bl = (x + (y - x) * k / 2000 for x, y in zip(a, b))
                cb, cr = -.168736 * r - .331264 * g + .5 * bl, .5 * r - .418688 * g - .081312 * bl
                EDGE.append((math.degrees(math.atan2(cr, cb)) % 360, .299 * r + .587 * g + .114 * bl, math.hypot(cb, cr)))
    return min(EDGE, key=lambda e: abs((e[0] - hue + 180) % 360 - 180))[1:]


def dng_matrix(start):
    """ColorMatrix1/2 are nine signed rationals written by straight-line code; run it into a buffer."""
    e = emu()
    dst, obj = e.alloc(0x100), e.alloc(0x20)
    e.w32(obj + 8, dst)

    def pre(e):
        e.r[4] = obj
    e.code_hooks[start] = pre
    e.hooks[0x1AE2C] = lambda e: True
    try:
        e.call(start)
    except Exception:                        # the caller's epilogue has no matching stack frame here
        pass
    v = struct.unpack("<18i", e.read_bytes(dst, 72))
    return [[round(v[2 * (3 * r + c)] / v[2 * (3 * r + c) + 1], 4) for c in range(3)] for r in range(3)]


# ------------------------------------------------------------------ analysis and checks
def analyse():
    out = {}
    print("1. Main gamma")
    g = [gamma(0), gamma(1)]
    out["gamma"] = g
    check("pointer table 0x877DC8 holds the two gamma tables", [x[0] for x in g] == [0xC09EF75C, 0xC09F075C])
    for k, (va, t) in enumerate(g):
        up = all(b >= a for a, b in zip(t, t[1:]))
        full = t.index(8190)
        check("gamma table %d never decreases and ends at full scale" % k, up and max(t) == 8190 and t[-1] == 8190 and t[0] <= 1,
              "0x%08X: %d .. %d, full scale from index %d" % (va, t[0], t[-1], full))
    d = max(abs(g[1][1][2 * i] - g[0][1][i]) for i in range(646))
    check("table 1 is table 0 one stop later (T1[2i] = T0[i], i < 646)", d <= 2, "largest difference %d of 8190" % d)
    ok, seen = True, []
    for kind in range(0x18):
        for v in (0, 9, 10, 11):
            e = emu()
            i, ctx = e.alloc(8), e.alloc(0x200)
            e.w32(ctx + 0x178, v)
            e.call(GAMMA_SELECT, kind, i, 0, ctx)
            r = s16(e.r16(i))
            ok &= r == (1 if kind == 1 and v == 10 else 0)
    check("selector 0x3E5CE4 picks table 1 only for kind 1 with ctx+0x178 = 10", ok)
    ok = True
    for k in (0, 1):
        for bank in (0, 1):
            e = emu()
            i, ctx = e.alloc(8), e.alloc(0x200)
            e.w16(i, k)
            e.w32(ctx + 0x148, bank)
            e.call(GAMMA_LOADER, 1, i, ctx)
            p = [e.r32(GAMMA_STORE + (0x3C if bank else 0x0C) + 4 * n) for n in range(6)]
            seen.append((k, bank, [hex(x << 2) for x in p]))
            ok &= p == [g[k][0] >> 2, 0, 0, 0, 0, 0] and e.r32(GAMMA_STORE + (0 if bank else 4)) == 1
    check("loader 0x3E6D58 hands over one pointer (slot 0 of 6) and mode 1", ok)

    print("2. Colour mode numbers and table index")
    got = []
    for v in range(6):
        e = emu()
        e.w32(SETTINGS + 4 * (0xB * 8 + 0), v)
        e.call(MODE_MAP_FN, 0xB, 0)
        got.append(e.r32(0xC140108C))
    check("setting 0..4 -> cam_color_mode", got == [m for _, m in MODES] + [0], " ".join("%s=0x%02X" % m for m in MODES))
    out["index"] = {}
    ok = True
    for kind in range(0x18):
        e = emu()
        p = e.alloc(0x200)
        i0 = e.call(INDEX_FN, kind, p)
        e.w8(p + 0x120, 1)
        i1 = e.call(INDEX_FN, kind, p)
        out["index"][kind] = {"index": i0, "index_mix": i1, "bank": e.call(BANK_FN, kind), "slot": e.call(SLOT_FN, kind)}
        want = {1: (1, 2), 3: (6, 6)}.get(kind, (3, 3))
        ok &= (i0, i1) == want
    e = emu()
    p = e.alloc(0x200)
    k3 = {}
    for v in range(12):
        e.w32(p + 0x130, v)
        k3[v] = e.call(INDEX_FN, 3, p)
    out["index_kind3"] = k3
    check("table index: still 1 (2 with mix flag), kind 3 by ctx+0x130, all others 3", ok and k3 == {v: {2: 5, 3: 4, 5: 9, 6: 8, 7: 7}.get(v, 6) for v in range(12)})
    b1 = [k for k, v in out["index"].items() if v["bank"] == 1]
    check("bank 1 kinds", b1 == [1, 2, 6, 7, 0xF, 0x17], " ".join("%#x" % k for k in b1))

    print("3. Tables the providers really copy (emulated, ISO 200)")
    src_ok = True
    out["sources"] = {}
    for name in ("RGBLMAT", "YCMAT", "CEQ", "CEQ_YGAM", "Y_GAMMA", "CURVE_D800", "CSUP1", "CSUP2", "CKNEE", "GAMDEC", "CEQ2", "CONTRAST"):
        out["sources"][name] = {i: provider_sources(name, i) for i in range(10)}
    for i in range(10):
        s = out["sources"]
        src_ok &= [x[0] for x in s["RGBLMAT"][i]] == [MAT_A[i], MAT_B[i]] and [x[0] for x in s["YCMAT"][i]] == [YCM[i]]
        src_ok &= s["CEQ"][i] == [(CEQ[i], 0x120)]
    check("RGBLMAT, YCMAT and CEQ providers copy exactly the listed tables for all 10 indices", src_ok)
    mats = {k: (arr16(MAT_A[k], 9, True), arr16(MAT_B[k], 9, True)) for k in range(10)}
    check("all copies of matrix A and B are equal, every row sums to 512 (1.0)",
          len({(tuple(a), tuple(b)) for a, b in mats.values()}) == 1 and all(sum(m[r:r + 3]) == 512 for m in mats[1] for r in (0, 3, 6)))
    ycs = {k: arr16(YCM[k], 8, True) for k in range(10)}
    check("all copies of the YC matrix are equal, Y row sums to 4096 (1.0)", len({tuple(v) for v in ycs.values()}) == 1 and sum(ycs[1][:3]) == 4096)
    ceqs = {k: im.read(CEQ[k], 0x120) for k in range(10)}
    base = ceq_table(CEQ[1])
    check("all copies of the CEQ table are equal, origin hues increase", len(set(ceqs.values())) == 1 and all(b > a for a, b in zip(base[2], base[2][1:])))
    spare = [CEQ[i] + 0x120 * k + (0x98 if i == 1 else 0) for i in (1, 2, 3, 5, 4, 6) for k in range(1, 11)]
    spare = [a for a in spare]
    out["mat"], out["yc"], out["ceq"] = mats[1], ycs[1], base

    print("4. Default (init) structures")
    ycd = arr32(0xC09D302C, 8)
    print("    raw words of the default YC matrix:", ycd)
    yc7 = ycd[:3] + [sx(ycd[4], 10), ycd[5], ycd[6], sx(ycd[7], 10)]     # stored as raw 10-bit fields
    jp = [[.299, .587, .114], [-.168736, -.331264, .5], [.5, -.418688, -.081312]]
    err = np.abs(np.array(yc_plain(yc7)) - np.array(jp)).max()
    check("default YC matrix is BT.601 / JPEG", err < 0.0015, "largest coefficient error %.4f" % err)
    pl = [sx(v, 9) for v in arr32(0xC09D3060, 9)]                         # stored as raw 9-bit fields
    want = np.array([[1, 0, 1.402], [1, -.344136, -.714136], [1, 1.772, 0]])
    err = np.abs(np.array(pl).reshape(3, 3) / 128 - want).max()
    check("RGBMAT_PL default is the inverse (YCbCr to RGB, 128 = 1.0)", err < 0.004, "largest coefficient error %.4f" % err)
    ident = arr32(0xC09D7E74, 34)
    check("Y_GAMMA default is a straight line with slope 1.0", ident == [ident[0]] + [256 * i for i in range(16)] + [128] * 17, "first word (enable) %d" % ident[0])
    ig, pg = arr32(0xC09D2EB8, 27), arr32(0xC09D2F7C, 27)
    check("IGAMMA and PSTIGAM defaults never decrease", all(all(b >= a for a, b in zip(t, t[1:])) for t in (ig, pg)))
    rg = arr32(0xC09D2F24, 18)
    check("RGBLMAT default is the identity matrix (512 = 1.0) twice", rg == [512, 0, 0] * 6)
    out["defaults"] = {"yc": yc7, "rgbmat_pl": pl, "y_gamma": ident, "igamma": ig, "igamma_ctrl": arr32(0xC09D2EAC, 3), "pstigam": pg,
                       "rgblmat": rg, "gamdec": arr32(0xC09D2FE8, 4), "gam_bas_select": arr32(0xC09D7D70, 1)[0], "gamint": arr32(0xC09D3084, 3)}

    print("5. 17-point curve format")
    random.seed(20)
    cases = [sorted(random.randrange(4096) for _ in range(17)) for _ in range(25)] + [[min(256 * i, 4095) for i in range(17)]]
    cases += [[random.randrange(4096) for _ in range(17)] for _ in range(25)] + [[0] * 8 + [4095] * 9, [0] + [4000] * 16, [4095 - 255 * i for i in range(17)]]
    for name, (fn, off) in FMT_CURVE.items():
        bad = 0
        for c in cases:
            e = emu()
            p, st = e.alloc(0x40), e.alloc(0x600)
            for i, v in enumerate(c):
                e.w16(p + 2 * i, v)
            e.call(fn, 1, p, st)
            bad += [s32(e.r32(st + off + 4 * i)) for i in range(34)] != curve_format(c)
        check("%s formatter 0x%X equals curve_format()" % (name, fn), bad == 0, "%d curves (rising, random, steps, falling), %d differ" % (len(cases), bad))

    print("6. Overrides by colour mode (hook functions)")
    out["modes"] = {}
    for name, cm in MODES:
        a, b = run_matrix_hook(1, cm)
        out["modes"][name] = dict(run_ceq_hook(1, cm), mat_a=a, mat_b=b, yc=run_yc_hook(1, cm), cm=cm)
    m = out["modes"]
    check("matrix A is the same in every mode", all(v["mat_a"] == mats[1][0] for v in m.values()))
    check("matrix B: Vivid rows sum to 1.0, both BW modes are all zero, Portrait = Standard",
          all(sum(m["Vivid"]["mat_b"][r:r + 3]) == 512 for r in (0, 3, 6)) and not any(m["NaturalBW"]["mat_b"]) and not any(m["HContrastBW"]["mat_b"])
          and m["Portrait"]["mat_b"] == m["Standard"]["mat_b"] == mats[1][1])
    check("HContrastBW uses the Vivid equaliser and curve", m["HContrastBW"]["arrays"] == m["Vivid"]["arrays"] and m["HContrastBW"]["curve"] == m["Vivid"]["curve"])
    out["levels"] = {}
    for lv in range(-4, 4):
        out["levels"][lv] = run_ceq_hook(1, 0, program=5, level=lv, gain=0)
    curves = {"Vivid": m["Vivid"]["curve"], "Portrait": m["Portrait"]["curve"]}
    curves.update({"level %+d" % k: v["curve"] for k, v in out["levels"].items() if k})
    ok, det = True, []
    for n, c in curves.items():
        y, t = c[1:17], c[17:34]
        end = y[15] + t[15] + t[16]
        ok &= c[0] == 1 and y[0] == 0 and min(t) >= 0 and all(y[i + 1] - y[i] == t[i] + t[i + 1] for i in range(15)) and 4095 <= end <= 4107
        det.append("%s %d" % (n, end))
    check("all stored luma curves are on, rise from 0 and end at full scale", ok, "end values: " + ", ".join(det))
    check("contrast level +1 is the Vivid curve", out["levels"][1]["curve"] == m["Vivid"]["curve"])
    out["gains"] = {k: run_ceq_hook(1, 0, program=5, level=0, gain=k)["gain"] for k in range(-2, 4)}
    check("gain table 0x877380", list(out["gains"].values()) == [115, 122, 128, 134, 141, 147], str(out["gains"]))
    out["scene"] = {ev: run_ceq_hook(1, 0, program=5, evmode=ev) for ev in (5, 8, 10, 13, 15, 17)}

    print("7. Whole configuration (0x3D7FA0) read back from the shadow registers")
    ok, gok, n = True, True, 0
    for kind in (1, 0, 3, 0xC, 0xF):
        for name, cm in MODES:
            bank, w, gam, mode = full_apply(kind, cm)
            r = decode_regs(bank, w)
            want = m[name]
            cur = want["curve"] if want["curve"][0] else [0] * 34
            ok &= (r["mat_a"], r["mat_b"], r["arrays"], r["yc"], r["gain"]) == (want["mat_a"], want["mat_b"], want["arrays"], want["yc"], 128)
            ok &= (r["curve"] if r["curve"][0] else [0] * 34) == cur
            gok &= gam == [0xC09EF75C, 0, 0, 0, 0, 0] and mode == 1
            n += 1
    check("registers equal the hook results for kinds 1, 0, 3, 0xC, 0xF and all modes", ok, "%d runs" % n)
    check("the main gamma pointer is table 0 in every one of these runs", gok)
    bank, w, gam, mode = full_apply(1, 0, extra={0x178: 10})
    check("still with ctx+0x178 = 10 selects table 1", gam[0] == 0xC09F075C)
    ok, idle = True, set()
    for kind in (1, 0, 3):
        for name, cm in MODES:
            clean = full_apply(kind, cm)
            ygam = {shadow(0x3011D600, clean[0]) + 4 * i for i in range(18)}
            for pattern in (0xA5A5A5A5, 0xFFFFFFFF):
                dirty = full_apply(kind, cm, fill=pattern)
                diff = {a for a in set(clean[1]) | set(dirty[1]) if clean[1].get(a) != dirty[1].get(a)}
                ok &= clean[2:] == dirty[2:] and diff <= (set() if m[name]["curve"][0] else ygam)
                ok &= decode_regs(*dirty[:2])["curve"][0] == m[name]["curve"][0]
                if diff:
                    idle.add(name)
    check("garbage on the stack changes only the idle luma curve words (curve off); everything else is defined data", ok, "idle and undefined in " + ", ".join(sorted(idle)))
    ok = True
    for name, (fn, off) in FMT_CURVE.items():
        e = emu()
        p, st = e.alloc(0x40), e.alloc(0x600)
        for i in range(0x180):
            e.w32(st + 4 * i, 0xAAAAAAAA)
        e.call(fn, 0, p, st)
        ok &= [i for i in range(0x180) if e.r32(st + 4 * i) != 0xAAAAAAAA] == [off // 4] and e.r32(st + off) == 0
    check("with flag 0 the three curve formatters write only the enable word (0)", ok)
    ok = True
    for kind in (1, 0, 3):
        for name, cm in MODES:
            ref = full_apply(kind, cm)
            for fn, blocks in ((REAPPLY_YC, ("yc",)), (REAPPLY_CEQ, ("arrays", "gain"))):
                got = full_apply(kind, cm, start=fn)
                a = decode_regs(ref[0], {**dict.fromkeys(ref[1], 0), **got[1]})
                b = decode_regs(ref[0], ref[1])
                ok &= all(a[k] == b[k] for k in blocks) and (fn != REAPPLY_CEQ or not b["curve"][0] or a["curve"] == b["curve"])
    check("the single-block re-apply functions 0x3D810C (YCMAT) and 0x3D8110 (CEQ) give the same values as the full configuration", ok)
    pts = [160, 400, 640, 890, 1150, 1420, 1690, 1950, 2200, 2440, 2670, 2890, 3100, 3300, 3490, 3660, 3800]
    ok = True
    for name, reg in (("CEQ_YGAM", "curve"), ("Y_GAMMA", "y_gamma")):
        e = emu()
        insn = e.r32(FLAG_INSN[name])
        words = struct.unpack("<9I", struct.pack("<17H", *pts) + b"\0\0")
        patch = {CURVE_BSS[name][1] + 4 * i: x for i, x in enumerate(words)}
        patch[FLAG_INSN[name]] = 0xE3A00001
        bank, w, gam, mode = full_apply(1, 0, patch=patch)
        ok &= insn == 0xE3A00000 and decode_regs(bank, w)[reg] == curve_format(pts)
    check("emulator only: flag 1 plus 17 points in the .bss variable reach the curve registers", ok)

    def y_override(e):
        if e.r32(e.r[3] + 0x44) == 0x18:
            e.w8(e.r[1], 1)
            for i, v in enumerate(pts):
                e.w16(e.r[2] + 2 * i, v)
        return True
    ok = True
    for kind in (1, 0, 3):
        for cm in (0, 0x18):
            bank, w, gam, mode = full_apply(kind, cm, hook=(HOOK_Y, y_override))
            got = decode_regs(bank, w)["y_gamma"]
            ok &= got == curve_format(pts) if cm else not got[0]
    check("emulator only: a replacement of 0x3E52A8 sets a Y curve for one colour mode, for kinds 1, 0 and 3", ok)
    res = {}
    for how in ("selector", "loader"):
        def pick(e, how=how):
            if how == "selector":
                e.w16(e.r[1], 1 if e.r32(e.r[3] + 0x44) == 0x18 else 0)
                return True
            if e.r32(e.r[2] + 0x44) == 0x18:
                e.w16(e.r[1], 1)
            return False                     # continue with the stock loader
        e = emu()
        p, i = e.alloc(0x200), e.alloc(4)
        e.w32(p + 0x44, 0x18)
        e.hooks[GAMMA_SELECT if how == "selector" else GAMMA_LOADER] = pick
        e.call(APPLY, 0, p)
        first = e.r32(GAMMA_STORE + 0x0C) << 2
        e.w16(i, 0)
        e.call(GAMMA_RELOAD, 0xC, i, p)
        res[how] = (first, e.r32(GAMMA_STORE + 0x0C) << 2)
    t0, t1 = g[0][0], g[1][0]
    check("live view: the extra load of index 0 (0x3D7714) undoes a choice made in the selector but not one made in the loader",
          res == {"selector": (t1, t0), "loader": (t1, t1)}, "emulator only")
    ok = all(im.u32(a) == v for a, v, _ in LITERALS)
    check("literal-pool words of the patch points hold the expected addresses", ok, " ".join("0x%X" % a for a, _, _ in LITERALS))
    ok = True
    for name, site, fn, _, _ in OVERRIDES:
        w = im.u32(site)
        off = (w & 0xFFFFFF) - (0x1000000 if w & 0x800000 else 0)
        ok &= w >> 25 & 7 == 5 and site + 8 + 4 * off == fn
        for kind in (1, 0, 3):
            ok &= full_apply(kind, 0x18, trash=(site, fn)) == full_apply(kind, 0x18)
    check("a replacement of any override function may overwrite r0-r3, ip, lr and the flags", ok, "%d call sites, kinds 1, 0, 3" % len(OVERRIDES))

    out["clip"] = {k: gamut_clip(k) for k in CLIP_PARTS}
    lum, chro = [], []
    for y, c, h in zip(*out["clip"][0]):
        ey, ec = srgb_edge(h * 360 / 65536)
        lum.append(y / 4096 / ey)
        chro.append(c / 16384 / ec)
    out["clip_ratio"] = {"luma": [round(x, 3) for x in lum], "chroma": [round(x, 3) for x in chro]}
    check("gamut limit preset 0 is the edge of sRGB (luma 4096 = 1.0, chroma 16384 = 1.0)",
          max(abs(x - 1) for x in lum) < 0.01 and sorted(abs(x - 1) for x in chro)[-2] < 0.021, "luma within 1%%, chroma within 2%% except red %.2f" % min(chro))
    clip_ptrs = {CLIP_DATA + o for o in (0, 0x108, 0x210, 0x318, 0x420, 0x528)}
    check("all six providers of the gamut limit use preset 0", all(im.u8(a) == 0 and im.u8(a + 1) == 16 for a in clip_ptrs))

    print("8. DNG matrices (code constants)")
    out["dng"] = {"ColorMatrix1": dng_matrix(0xB8D2C), "ColorMatrix2": dng_matrix(0xB8DC8)}
    x = np.array([[.4124564, .3575761, .1804375], [.2126729, .7151522, .0721750], [.0193339, .1191920, .9503041]])
    p = np.array(out["dng"]["ColorMatrix2"]) @ x
    inv = np.linalg.inv(p / p.sum(1, keepdims=True))
    a = np.array(rgb_order(mats[1][0]))
    check("camera to sRGB from ColorMatrix2 resembles matrix A (R and B rows)", np.abs(inv - a)[[0, 2]].max() < 0.2, "largest difference %.2f" % np.abs(inv - a)[[0, 2]].max())
    out["dng_srgb"] = inv.round(3).tolist()

    spare = []
    for i in (1, 2, 3, 5, 4, 6):
        blob = im.read(CEQ[i], 0x120)
        a = CEQ[i] + 0x120
        lim = a + 0x400
        while a < lim and im.read(a, 0x120) != blob:
            a += 4
        run = []
        while im.read(a, 0x120) == blob:
            run.append(a)
            a += 0x120
        spare.append((i, run))
    out["spare"] = spare
    check("each CEQ base table is followed by 10 byte-identical copies", all(len(r) == 10 for _, r in spare),
          "; ".join("index %d: 0x%08X..0x%08X" % (i, r[0], r[-1] + 0x120) for i, r in spare if r))
    return out


def report(o):
    print("\nMatrices in R,G,B order")
    for n, m in (("A (luma path), all modes", o["mat"][0]), ("B (chroma path) Standard/Portrait", o["mat"][1]), ("B Vivid", o["modes"]["Vivid"]["mat_b"])):
        print("  %-36s %s" % (n, " | ".join(" ".join("%7.3f" % v for v in r) for r in rgb_order(m))))
    print("YC matrix (rows Y, Cb, Cr)")
    for n, c in (("default (JPEG)", o["defaults"]["yc"]), ("Standard, Portrait, BW", o["modes"]["Standard"]["yc"]), ("Vivid", o["modes"]["Vivid"]["yc"])):
        print("  %-24s raw %-44s %s" % (n, c, " | ".join(" ".join("%6.3f" % v for v in r) for r in yc_plain(c))))
    print("Colour equaliser nodes: hue (deg, atan2(Cr,Cb)), then target hue shift, chroma ratio, luma ratio")
    s, v = o["modes"]["Standard"]["arrays"], o["modes"]["Vivid"]["arrays"]
    print("  node | Standard hue  shift chroma luma | Vivid hue   shift chroma luma")
    for i in range(24):
        r = []
        for a in (s, v):
            d = ((a[5][i] - a[2][i] + 0x8000) & 0xFFFF) - 0x8000
            r += [a[2][i] * 360 / 65536, d * 360 / 65536, a[4][i] / a[1][i], a[3][i] / a[0][i]]
        print("  %4d | %8.1f %8.1f %6.3f %5.3f | %8.1f %8.1f %6.3f %5.3f" % ((i,) + tuple(r)))


# ------------------------------------------------------------------ JSON
def entry(name, va, size, element, count, indexed_by, selection, values, driver, register, meaning, status="verified", **more):
    seg, off = segment(va)
    d = {"name": name, "va": "0x%08X" % va, "segment": seg, "file_offset": off, "size_bytes": size, "element": element, "count": count,
         "indexed_by": indexed_by, "selection": selection, "meaning": meaning, "driver": driver, "register": register, "status": status, "values": values}
    d.update(more)
    return d


def build_json(o):
    T = []
    drv_g = "0x3E6D58 -> 0x22F7A0 (.bss 0xC1573F7C) -> 0x22F824 -> 0x2B1C30"
    reg_g = "SIGSEQ DMA pointer 0x30200094 (bank 0) / 0x30200194 (bank 1), 29-bit word address"
    T.append(entry("gamma_pointer_table", GAMMA_PTRS, 8, "u32 pointer", 2, "s16 index 0/1", "index 1 only for kind 1 with ctx+0x178 = 10", ["0x%08X" % x[0] for x in o["gamma"]], "0x3E6D58 (literal at 0x3E6DC4)", reg_g, "addresses of the two main gamma tables"))
    for k, (va, t) in enumerate(o["gamma"]):
        T.append(entry("main_gamma_%d" % k, va, 4096, "u16 little endian, 13-bit value", 2048, "11-bit input index", ["normal: every kind and every colour mode", "still capture exposed one stop under (extended range)"][k], t, drv_g, reg_g,
                       "main tone curve, one table for all channels, fetched from SDRAM by DMA, stored as is", plain="value / 8190", full_scale_from_index=t.index(8190)))
    T.append(entry("colour_mode_map", MODE_MAP, 5, "u8", 5, "setting value 0..4 of property 0xB", "0x41464; values above 4 give 0", list(im.read(MODE_MAP, 5)), "0x41464 -> u32 [0xC140108C]", "ctx+0x44 (cam_color_mode)", "colour mode number used by the imaging side", names=[n for n, _ in MODES]))
    use = {1: "0/1", 2: "2", 3: "3", 4: "4/7/9", 5: "5/8", 6: "6"}
    for i in (1, 2, 3, 5, 4, 6):
        sel = "provider index %s: %s" % (use[i], INDEX_USE[i])
        for nm, d, reg, st in (("a", MAT_A, "0x30115100-0x30115114", "luma path (inferred), not changed by the colour mode"), ("b", MAT_B, "0x30115118-0x3011512C", "chroma path (inferred), replaced for Vivid and zeroed for BW")):
            v = arr16(d[i], 9, True)
            T.append(entry("rgblmat_%s_index%d" % (nm, i), d[i], 0x14, "s16, 512 = 1.0, 11-bit register field", 9, "row own channel first: R(R,G,B) G(G,R,B) B(B,R,G)", sel, v, "0x3D748C; format 0x41C8A4 / 0x41CA14, write 0x41C980 / 0x41CADC", reg, st, plain_rgb_order=[[round(x, 4) for x in r] for r in rgb_order(v)]))
        if i != 2:
            v = arr16(YCM[i], 8, True)
            T.append(entry("ycmat_index%d" % i, YCM[i], 0x10, "s16; Y row 4096 = 1.0, chroma terms 256 = 1.0 (times 0.5)", 8, "YR YG YB c3 c4 c5 c6 0", sel if i != 1 else "provider index 0/1/2: still capture", v, "0x3D75FC; format 0x41D1A4, write 0x41D258", "0x30115A00-0x30115A18", "RGB to YCbCr matrix", plain=[[round(x, 4) for x in r] for r in yc_plain(v)]))
        b = ceq_table(CEQ[i])
        T.append(entry("ceq_index%d" % i, CEQ[i], 0x120, "u16", 144, "[6 arrays][24 hue nodes]: origin luma, chroma, hue; target luma, chroma, hue", sel, dict(zip(("org_luma", "org_chroma", "org_hue", "tgt_luma", "tgt_chroma", "tgt_hue"), b)), "0x3D77B8; format 0x41D3A4 (chroma arrays are shifted left by 2), write 0x41D944", "0x3011D020-0x3011D19C (nodes 0-15), 0x3011D500-0x3011D5BC (nodes 16-23)", "24-node colour equaliser; hue 65536 = 360 degrees, hue = atan2(Cr,Cb)", org_hue_degrees=[round(x * 360 / 65536, 1) for x in b[2]]))
    lev = {-4: (0x8774E6, 0x70, [0x71, 0x75, 0x86, 0x93, 0x9A, 0xD1]), -3: (0x877556, 0x84, [0xDC]), -2: (0x8775DA, 0x84, [0xC1]), -1: (0x87765E, 0x84, [0x94]),
           1: (0x8776E2, 0x64, [0x68, 0x37]), 2: (0x877746, 0x7C, [0x90, 0x4C, 0]), 3: (0x8777C2, 0x84, [5])}
    who = {-4: "program 5, evmode 8", 2: "program 5, evmode 5", 3: "program 5, evmode 10"}
    for k, (va, n, tail) in lev.items():
        c = o["levels"][k]["curve"]
        T.append(entry("ygam_level_%+d" % k, va, n, "s32 words", n // 4, "enable, y0..y15, 17 slopes%s" % ("" if k != 1 else " (table starts at y0; 7 words are repeated from registers)"), who.get(k, "present in the hook but no evmode selects it"), {"y": c[1:17], "slopes": c[17:34], "end": c[16] + c[32] + c[33]},
                       "0x3E664C; write 0x41E6E8", "0x3011D600-0x3011D644", "17-point luma curve, contrast level %+d" % k, tail_immediates=tail))
    c = o["modes"]["Vivid"]["curve"]
    T.append(entry("ygam_vivid", 0x87747E, 0x68, "s32 words", 26, "enable, y0..y15, first 9 slopes", "cam_color_mode 0x18 or 0x26", {"y": c[1:17], "slopes": c[17:34], "end": c[16] + c[32] + c[33]}, "0x3E664C; write 0x41E6E8", "0x3011D600-0x3011D644", "luma curve of Vivid and HContrastBW", tail_immediates="last 8 slopes come from code (0x3E6694-0x3E66A8)"))
    c = o["modes"]["Portrait"]["curve"]
    T.append(entry("ygam_portrait", 0x8773F6, 0x88, "s32 words", 34, "enable, y0..y15, 17 slopes", "cam_color_mode 0x27", {"y": c[1:17], "slopes": c[17:34], "end": c[16] + c[32] + c[33]}, "0x3E664C; write 0x41E6E8", "0x3011D600-0x3011D644", "luma curve of Portrait, complete table"))
    T.append(entry("vivid_origin_hue_nodes_4_15", 0x877386, 0x30, "u32", 12, "node 4..15", "cam_color_mode 0x18 or 0x26", arr32(0x877386, 12), "0x3E664C", "0x3011D0B0-0x3011D0DC", "equaliser origin hues for Vivid; the other nodes are code constants"))
    T.append(entry("vivid_target_hue_nodes_0_15", 0x8773B6, 0x40, "u32", 16, "node 0..15", "cam_color_mode 0x18 or 0x26", arr32(0x8773B6, 16), "0x3E664C", "0x3011D160-0x3011D19C", "equaliser target hues for Vivid; nodes 16..23 are code constants"))
    for k, (y, c, h) in o["clip"].items():
        (va, n), (va2, n2) = CLIP_PARTS[k]
        T.append(entry("ceq_gamut_limit_preset%d" % k, va, n, "u32", n // 4, "preset byte of the provider record", "used by every table index" if k == 0 else "not used by the stock firmware",
                       {"luma": y, "chroma": c, "hue": h}, "0x423058; write 0x423E78", "0x3011D700-0x3011D7BC",
                       "16 nodes of the gamut edge: luma (4096 = 1.0), chroma (16384 = 1.0), hue (65536 = 360 degrees)",
                       second_part={"va": "0x%08X" % va2, "size_bytes": n2}, note="the decoded list also contains values that are constants in the formatter"))
    T.append(entry("gain_levels", 0x877380, 6, "u8, 128 = 1.0", 6, "level -2..+3", "program 5: evmode 13 -> +3, 15 -> +2, 17 -> -2", list(im.read(0x877380, 6)), "0x3E69FC; write 0x423E78", "0x3011D7F8", "gain over the whole equaliser output, most likely chroma (inferred)"))
    dd = o["defaults"]
    for nm, va, n, vals, fill, reg, mean in (
            ("default_igamma_ctrl", 0xC09D2EAC, 0xC, dd["igamma_ctrl"], "0x22EE2C", "0x30115000-0x30115004", "IGAMMA control words"),
            ("default_igamma_curve", 0xC09D2EB8, 0x6C, dd["igamma"], "0x22EE44", "0x30115008-0x3011503C", "input curve, 27 values; its hook is empty, so always used"),
            ("default_rgblmat", 0xC09D2F24, 0x58, dd["rgblmat"], "0x22EEA8", "0x30115100-0x3011512C", "identity matrices"),
            ("default_pstigam", 0xC09D2F7C, 0x6C, dd["pstigam"], "0x22EE90", "0x30115200-0x30115234", "second input curve, 27 values; its hook is empty, so always used"),
            ("default_gamdec", 0xC09D2FE8, 0x10, dd["gamdec"], "0x22EEC0", "0x30115804-0x30115808", "gamma address decode"),
            ("default_ycmat", 0xC09D302C, 0x20, dd["yc"], "0x22EEF8", "0x30115A00-0x30115A18", "JPEG / BT.601 matrix, also used for kind 0x17"),
            ("default_rgbmat_pl", 0xC09D3060, 0x24, dd["rgbmat_pl"], "0x22EF34", "0x30115B80-0x30115BA0", "YCbCr to RGB, 128 = 1.0"),
            ("default_gamint", 0xC09D3084, 0xC, dd["gamint"], "0x3D7A5C path", "0x30115BB0", "GAMINT, three fields at bits 0, 8, 16"),
            ("default_y_gamma", 0xC09D7E74, 0x8C, dd["y_gamma"], "0x3D73E8 path", "0x30115E00-0x30115E44", "straight line, enable word first")):
        el = {"default_ycmat": "u32 words, raw register fields; words 4 and 7 are 10-bit two's complement, word 3 (always 0) is left out here",
              "default_rgbmat_pl": "u32 words, raw 9-bit two's complement register fields"}.get(nm, "s32 words")
        T.append(entry(nm, va, n, el, len(vals), "word", "when the provider flag is not 1 or no provider exists", vals, "fill " + fill, reg, mean))
    for nm, d in CURVE_BSS.items():
        fn, off = FMT_CURVE[nm]
        for i, va in d.items():
            T.append(entry("%s_points_index%d" % (nm.lower(), i), va, 0x24, "u16, 12-bit", 17, "point i at input 256*i", "provider index %d; provider flag is 0, so the curve is off" % i, "zero at boot; only the provider refers to it", "format 0x%X" % fn, {"CEQ_YGAM": "0x3011D600", "Y_GAMMA": "0x30115E00", "CURVE_D800": "0x3011D800"}[nm] + " (18 registers)", "run-time curve variable, unused in the stock firmware"))
    for i, run in o["spare"]:
        T.append(entry("ceq_unused_copies_index%d" % i, run[0], 0x120 * len(run), "u16[144] x %d" % len(run), len(run), "-", "no reader found (602 emulated configurations, literal scan)", "byte-identical to ceq_index%d" % i, "none found", "none", "unused initialised data, possible room for new tables", "inferred"))
    modes = {}
    for n, _ in MODES:
        v = o["modes"][n]
        modes[n] = {"cam_color_mode": "0x%02X" % v["cm"], "rgblmat_a": v["mat_a"], "rgblmat_b": v["mat_b"], "ycmat": v["yc"],
                    "ceq_register_units": dict(zip(("org_luma", "org_chroma", "org_hue", "tgt_luma", "tgt_chroma", "tgt_hue"), v["arrays"])),
                    "luma_curve": {"enable": v["curve"][0], "y": v["curve"][1:17], "slopes": v["curve"][17:34]}, "global_gain": 128, "main_gamma": "table 0 (table 1 only for the extended range still)"}
    doc = {
        "firmware": "YI M1 3.2-cn, unpacked main program",
        "made_by": "tools/isp_probe.py --json",
        "checks": [{"check": n, "pass": ok, "detail": d} for n, ok, d in CHECKS],
        "provider_index": {str(k): v for k, v in INDEX_USE.items()},
        "kinds": {hex(k): v for k, v in o["index"].items()},
        "provider_tables": {n: {"va": "0x%08X" % va, "functions": ["0x%X" % im.u32(va + 4 * i) for i in range(10)]} for n, va in PROVIDERS.items()},
        "provider_sources_iso200": {n: {str(i): [["0x%08X" % a, s] for a, s in x] for i, x in d.items()} for n, d in o["sources"].items()},
        "override_points": [{"block": n, "call_site": "0x%X" % a, "function": "0x%X" % f, "arguments": g, "stock_behaviour": d} for n, a, f, g, d in OVERRIDES],
        "apply_callers": [{"call_site": "0x%X" % a, "function": "0x%X" % f, "kind": k if k is not None else "variable", "note": n} for a, f, k, n in APPLY_CALLERS],
        "literal_pool_words": [{"address": "0x%X" % a, "value": "0x%X" % v, "use": d} for a, v, d in LITERALS],
        "enable_table": {"va": "0x%08X" % ENABLE, "columns": "slot 0 other kinds, 1 still, 2 live (kind 0), 3 kind 3, 4, 5, 6 kind 0x15, 7 kind 0x16, 8 kind 0x17",
                         "rows": {n: arr32(ENABLE + off, 9) for n, off in ENABLE_OFF.items()}},
        "shadow_registers": {"note": "drivers write shadow RAM; bank 1 is +0x30000", "map": [{"register": "0x%08X" % r, "shadow": "0x%08X" % s, "bytes": n} for r, s, n in SHADOW]},
        "curve_format": "points p0..p16 (12-bit) -> t0=(p1-p0+1)>>1, ti=(p[i+1]-p[i-1]+2)>>2, y0=p0, y[i+1]=y[i]+t[i]+t[i+1], t16=p16+1-y15-t15, every t clamped to 0..1023 before it is used and every y limited to 4095 (falling pieces become flat); with flag 0 only the enable word is written and the other 33 words stay undefined, so whoever switches a curve on must write all 34; words: enable, y0..y15, t0..t16; two 16-bit values per register, y15 and t16 alone",
        "effective_by_mode": modes,
        "gamut_limit_ratio_to_srgb_edge": o["clip_ratio"],
        "gain_levels": {str(k): v for k, v in o["gains"].items()},
        "dng_matrices": dict(o["dng"], camera_to_srgb_from_ColorMatrix2=o["dng_srgb"], source="code constants at 0xB8CF0 and 0xB8D8C"),
        "tables": T,
    }
    path = os.path.join(ROOT, "work", "isp_tables.json")
    txt = json.dumps(doc, indent=1, ensure_ascii=False)
    # keep number lists on one line so the file stays readable
    import re
    txt = re.sub(r"\[\s+((?:-?\d+(?:\.\d+)?,\s+)*-?\d+(?:\.\d+)?)\s+\]", lambda m: "[" + re.sub(r"\s+", " ", m.group(1)) + "]", txt)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(txt + "\n")
    json.loads(txt)
    print("wrote %s: %d tables" % (path, len(T)))


# ------------------------------------------------------------------ plot
INK, INK2, GRID, AXIS, SURF = "#191919", "#666666", "#e7e7e7", "#c2c2c2", "#ffffff"
BLUES = {-1: "#84b9f3", -2: "#519ced", -3: "#2370cd", -4: "#0f4a96"}
ORANGES = {1: "#f39a70", 2: "#d8581c", 3: "#963608"}
SS = 3                                       # supersampling


def plot(o):
    from PIL import Image as PImage, ImageDraw, ImageFont
    W, H = 1760, 1560
    img = PImage.new("RGB", (W * SS, H * SS), SURF)
    dr = ImageDraw.Draw(img)

    def font(size, bold=False):
        for f in (("seguisb.ttf", "segoeuib.ttf", "arialbd.ttf") if bold else ("segoeui.ttf", "arial.ttf")):
            try:
                return ImageFont.truetype(os.path.join("C:/Windows/Fonts", f), size * SS)
            except OSError:
                pass
        return ImageFont.load_default()
    F = {k: font(*v) for k, v in {"title": (30, True), "sub": (18,), "panel": (21, True), "note": (16,), "tick": (15,), "label": (16, True)}.items()}

    def text(x, y, s, f="note", fill=INK2, anchor="la"):
        dr.text((x * SS, y * SS), s, font=F[f], fill=fill, anchor=anchor)

    def line(pts, col, w=2.0):
        p = [(x * SS, y * SS) for x, y in pts]
        dr.line(p, fill=col, width=max(1, int(round(w * SS))), joint="curve")

    def panel(x0, y0, title, note, legend, xr, yr, xt, yt, xlab, ylab):
        text(x0, y0, title, "panel", INK)
        text(x0, y0 + 31, note)
        x = x0
        for col, name in legend:
            if isinstance(col, tuple):
                for k, c in enumerate(col):
                    line([(x + 9 * k, y0 + 71), (x + 9 * k + 9, y0 + 71)], c, 4)
                x += 9 * len(col) + 8
            elif col == "dash":
                for k in range(3):
                    line([(x + 10 * k, y0 + 71), (x + 10 * k + 6, y0 + 71)], INK2, 1.5)
                x += 36
            else:
                line([(x, y0 + 71), (x + 26, y0 + 71)], col, 4)
                x += 34
            text(x, y0 + 71, name, "note", INK, "lm")
            x += dr.textlength(name, font=F["note"]) / SS + 26
        L, T, R, B = x0 + 66, y0 + 124, x0 + 780, y0 + 612
        fx = lambda v: L + (v - xr[0]) / (xr[1] - xr[0]) * (R - L)                        # noqa: E731
        fy = lambda v: B - (v - yr[0]) / (yr[1] - yr[0]) * (B - T)                        # noqa: E731
        for v in yt:
            line([(L, fy(v)), (R, fy(v))], AXIS if v == 0 else GRID, 1)
            text(L - 10, fy(v), ("+" if ylab.startswith("output minus") and v > 0 else "\u2212" if v < 0 else "") + "{:,}".format(abs(v)), "tick", INK2, "rm")
        for v in xt:
            line([(fx(v), B), (fx(v), B + 5)], AXIS, 1)
            text(fx(v), B + 10, "{:,}".format(v), "tick", INK2, "ma")
        if yr[0] < 0:
            line([(L, B), (R, B)], AXIS, 1)
        text(L, T - 14, ylab, "tick", INK2, "ls")
        text((L + R) / 2, B + 34, xlab, "tick", INK2, "ma")
        return fx, fy, L, R

    text(60, 40, "Tone curves stored in YI M1 firmware 3.2-cn", "title", INK)
    text(60, 82, "Decoded from the firmware image and confirmed by running the firmware\u2019s own code in an emulator. Nothing here was measured on a camera.", "sub")

    # A: main gamma
    fx, fy, L, R = panel(60, 138, "Main gamma table", "One curve for all channels, 2,048 entries, 13-bit output. The colour mode never changes it.",
                         [(BLUES[-4], "Table 0, normal"), (BLUES[-2], "Table 1, still exposed one stop under")],
                         (0, 2048), (0, 8192), (0, 512, 1024, 1536, 2048), (0, 2000, 4000, 6000, 8000), "input index", "output value")
    for k, col in ((1, BLUES[-2]), (0, BLUES[-4])):
        t = o["gamma"][k][1]
        line([(fx(i), fy(v)) for i, v in enumerate(t)], col, 2)
    t0, t1 = o["gamma"][0][1], o["gamma"][1][1]
    text(fx(660), fy(t0[660]) + 24, "Table 0", "label", INK, "ls")
    text(fx(800), fy(t1[800]) + 22, "Table 1", "label", INK, "ls")

    X = np.arange(4097)
    xt = (0, 1024, 2048, 3072, 4096)
    viv, por = (curve_eval(c[1:17], c[17:34]) for c in (o["modes"]["Vivid"]["curve"], o["modes"]["Portrait"]["curve"]))
    OR, AQ = "#f47230", "#00b894"
    step = 16
    leg = [(OR, "Vivid, High-contrast BW"), (AQ, "Portrait"), ("dash", "Standard, Natural BW (curve off)")]

    def dashed(fx, fy, f):
        a = 0
        x0p, x1p = fx(0), fx(4096)
        while x0p + a < x1p:
            p, q = x0p + a, min(x0p + a + 6, x1p)
            vp, vq = [(z - x0p) / (x1p - x0p) * 4096 for z in (p, q)]
            line([(p, fy(f(vp))), (q, fy(f(vq)))], INK2, 1.5)
            a += 10

    # B: luma curve by mode
    fx, fy, L, R = panel(920, 138, "Luma curve by colour mode", "17 points, 12-bit, inside the colour equaliser (CEQ_YGAM).", leg,
                         (0, 4096), (0, 4096), xt, xt, "input luma", "output luma")
    dashed(fx, fy, lambda v: v)
    for c, col in ((viv, OR), (por, AQ)):
        line([(fx(x), fy(c[x])) for x in X[::step]], col, 2)
    text(fx(1300) - 14, fy(por[1300]) - 6, "Portrait", "label", INK, "rs")
    text(fx(1000) + 16, fy(viv[1000]) + 12, "Vivid", "label", INK, "ls")

    yr, yt = (-300, 450), (-300, -150, 0, 150, 300, 450)
    # C: change by mode
    fx, fy, L, R = panel(60, 850, "The same curves as a change from a straight line", "Positive is brighter than the input. 100 units are 2.4% of full scale.", leg,
                         (0, 4096), yr, xt, yt, "input luma", "output minus input")
    dashed(fx, fy, lambda v: 0)
    for c, col in ((viv, OR), (por, AQ)):
        line([(fx(x), fy(c[x] - x)) for x in X[::step]], col, 2)
    text(fx(2304), fy(por[2304] - 2304) - 12, "Portrait", "label", INK, "ms")
    text(fx(1480) + 8, fy(viv[1480] - 1480) + 20, "Vivid", "label", INK, "ls")
    text(fx(2700), fy(0) + 20, "Standard", "label", INK, "mm")

    # D: contrast levels
    fx, fy, L, R = panel(920, 850, "Contrast levels stored next to them", "Exposure program 5 uses \u22124, +2 and +3. Level +1 equals the Vivid curve. The rest are unused.",
                         [(tuple(BLUES[k] for k in (-1, -2, -3, -4)), "softer, \u22121 to \u22124"), (tuple(ORANGES[k] for k in (1, 2, 3)), "stronger, +1 to +3")],
                         (0, 4096), yr, xt, yt, "input luma", "output minus input")
    dev = {}
    for k in (-1, -2, -3, -4, 1, 2, 3):
        c = o["levels"][k]["curve"]
        dev[k] = curve_eval(c[1:17], c[17:34]) - X
        line([(fx(x), fy(dev[k][x])) for x in X[::step]], (BLUES if k < 0 else ORANGES)[k], 2)
    for k, x, dx, dy, an in ((3, 2800, -12, 0, "rs"), (2, 3584, -2, -11, "ms"), (1, 3500, 0, -10, "ms"), (-3, 780, 0, -11, "ms"), (-2, 800, 0, -9, "ms"), (-1, 1060, 0, -9, "ms")):
        text(fx(x) + dx, fy(dev[k][x]) + dy, ("+%d" if k > 0 else "\u2212%d") % abs(k), "label", INK, an)
    # level -4 crosses the others, so it gets a leader line
    ax, ay = fx(3200), fy(dev[-4][3200])
    line([(ax, ay), (ax - 40, fy(-262))], INK2, 1)
    text(ax - 46, fy(-262) + 1, "\u22124", "label", INK, "rm")

    out = img.resize((W, H), PImage.LANCZOS)
    path = os.path.join(ROOT, "work", "isp_tone_curves.png")
    out.save(path)
    print("wrote", path, out.size)


if __name__ == "__main__":
    res = analyse()
    report(res)
    bad = [n for n, ok, _ in CHECKS if not ok]
    print("\n%d checks, %d failed%s" % (len(CHECKS), len(bad), ": " + "; ".join(bad) if bad else ""))
    if "--json" in sys.argv:
        build_json(res)
    if "--plot" in sys.argv:
        plot(res)
    sys.exit(1 if bad else 0)
