#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ARM patch that turns four colour modes of the YI M1 into table-driven looks.

The firmware prepares the imaging parameters of every frame (live view, still,
movie) in 0x3D7FA0.  After the standard tables are loaded it calls small
"override" functions with r0 = kind, r1 = parameter block, r2 = context; the
colour mode is u32 [ctx+0x44].  Official behaviour of the four that look at it:

  0x3E5B6C  chroma contrast        0x18 (Vivid) differs from the rest
  0x3E5C18  RGB matrices           0x18: own chroma matrix; 0x01, 0x26: zero
  0x3E5C8C  RGB -> chroma factors  0x18 differs
  0x3E664C  hue table, Y curve     0x18, 0x26: own tables; 0x27: own curve

This patch keeps mode 0 (Standard) on exactly the official path.  The code that
built the Vivid / high-contrast tables from immediates is replaced by a loader
and, behind it, the compact records it reads.  All records are bytes, so there
is no alignment to respect.  Everything stays inside the replaced code; .rodata
is not touched.  Left-over words of the old code become "bx lr".

The colour table works as a ratio, target / origin.  (Read as an absolute gain,
the official Vivid mode would come out at a quarter of the normal colour; read
as a ratio it gives skin x 1.04, foliage x 1.3, sky x 1.4.)

Colour record (89 bytes)
  0   24 x (u8 luminance, u8 chroma, s8 hue)  colour table, first the 16 nodes
               of the main table, then the 8 of the second one; 128 = 1.0 for
               luminance and chroma, hue in 32/65536 of a turn
  72  17 x u8  slope of the Y curve at 0, 256 ... 4096; 128 = 1.0
Monochrome record (17 bytes)
  0   17 x u8  slope of the Y curve as above

The colour looks keep the camera's own RGB matrices.  The monochrome look sets
the luminance matrix to one mixture of R, G, B in all three rows (the effect of
a colour filter in front of a black and white film) and, like the official
black and white mode, the chroma matrix to zero.

The Y curve is a quadratic spline: in every official curve the difference of
two neighbouring points is the sum of the two slopes.  The loader therefore
adds the points up from the slopes, starting at 0; the two can never disagree.
"""
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

REC = 89                        # size of a colour record
MONO = 17                       # size of the monochrome record
MODE_SLOTS = (0x18, 0x27, 0x01)  # stored menu values 1, 2, 3 -> records 0, 1, 2
MONO_MODE = 0x26                # stored menu value 4; the built-in templates use it for black and white

F1 = 0x3E5B98                   # cmp r2, #0x18
F2, F2_END = 0x3E5C18, 0x3E5C8C
F3, F3_END = 0x3E5C8C, 0x3E5CB4
F4, F4_END = 0x3E6664, 0x3E686C
F4_DONE = 0x3E68A4              # continues behind "colour management"
FILL = 0xE12FFF1E               # bx lr

EQ, NE, AL = 0, 1, 14
LR, PC, SP, IP = 14, 15, 13, 12


# ------------------------------------------------------------- tiny assembler
class Asm:
    def __init__(self, base):
        self.base, self.w, self.lab, self.fix = base, [], {}, []

    @property
    def here(self):
        return self.base + 4 * len(self.w)

    def label(self, name):
        if name in self.lab:
            raise ValueError("label " + name)
        self.lab[name] = self.here

    def emit(self, w):
        self.w.append(w & 0xFFFFFFFF)

    @staticmethod
    def imm(v):
        v &= 0xFFFFFFFF
        for r in range(16):
            x = ((v << (2 * r)) | (v >> (32 - 2 * r))) & 0xFFFFFFFF if r else v
            if x < 256:
                return r << 8 | x
        raise ValueError("no ARM immediate: %#x" % v)

    def dpi(self, op, rd, rn, v, s=0, c=AL):
        self.emit(c << 28 | 1 << 25 | op << 21 | s << 20 | rn << 16 | rd << 12 | self.imm(v))

    def dpr(self, op, rd, rn, rm, lsl=0, s=0, c=AL):
        self.emit(c << 28 | op << 21 | s << 20 | rn << 16 | rd << 12 | lsl << 7 | rm)

    def mov(self, rd, v, c=AL): self.dpi(13, rd, 0, v, 0, c)
    def movr(self, rd, rm, lsl=0, c=AL): self.dpr(13, rd, 0, rm, lsl, 0, c)
    def add(self, rd, rn, v, c=AL): self.dpi(4, rd, rn, v, 0, c)
    def addr(self, rd, rn, rm, lsl=0, c=AL): self.dpr(4, rd, rn, rm, lsl, 0, c)
    def subs(self, rd, rn, v): self.dpi(2, rd, rn, v, 1)
    def cmp(self, rn, v, c=AL): self.dpi(10, 0, rn, v, 1, c)

    def mem(self, load, byte, rd, rn, off=0, post=False, c=AL):
        u = 1 if off >= 0 else 0
        p = 0 if post else 1
        self.emit(c << 28 | 1 << 26 | p << 24 | u << 23 | byte << 22 | load << 20 | rn << 16 | rd << 12 | abs(off))

    def ldr(self, rd, rn, off=0, c=AL): self.mem(1, 0, rd, rn, off, False, c)
    def str(self, rd, rn, off=0): self.mem(0, 0, rd, rn, off)
    def str_p(self, rd, rn, step): self.mem(0, 0, rd, rn, step, True)
    def ldrb(self, rd, rn, off=0): self.mem(1, 1, rd, rn, off)
    def ldrb_p(self, rd, rn, step): self.mem(1, 1, rd, rn, step, True)

    def str_r(self, rd, rn, rm, lsl=0):
        self.emit(AL << 28 | 3 << 25 | 1 << 24 | 1 << 23 | rn << 16 | rd << 12 | lsl << 7 | rm)

    def ldrsb_p(self, rd, rn, step):
        self.emit(AL << 28 | 1 << 23 | 1 << 22 | 1 << 20 | rn << 16 | rd << 12 | (step >> 4) << 8 | 0xD0 | step & 15)

    def stmia_w(self, rn, regs): self.emit(0xE8A00000 | rn << 16 | sum(1 << r for r in regs))
    def bx_lr(self, c=AL): self.emit(c << 28 | 0x012FFF1E)

    def b(self, target, c=AL, link=0):
        self.fix.append((len(self.w), target, c, link))
        self.emit(0)

    def bl(self, target, c=AL): self.b(target, c, 1)

    def adr(self, rd, name):
        self.fix.append((len(self.w), name, AL, ("adr", rd)))
        self.emit(0)

    def data(self, b):
        b = bytes(b) + b"\0" * (-len(b) % 4)
        for i in range(0, len(b), 4):
            self.emit(struct.unpack_from("<I", b, i)[0])

    def fill(self, end):
        if self.here > end:
            raise ValueError("%d bytes too long" % (self.here - end))
        while self.here < end:
            self.emit(FILL)

    def finish(self):
        for i, t, c, kind in self.fix:
            t = self.lab[t] if isinstance(t, str) else t
            d = t - (self.base + 4 * i + 8)
            if isinstance(kind, tuple):          # add rd, pc, #d
                if d < 0:
                    raise ValueError("adr backwards")
                self.w[i] = c << 28 | 1 << 25 | 4 << 21 | PC << 16 | kind[1] << 12 | self.imm(d)
                continue
            if d % 4 or not -0x2000000 <= d < 0x2000000:
                raise ValueError("branch")
            self.w[i] = c << 28 | 5 << 25 | kind << 24 | (d >> 2) & 0xFFFFFF
        return struct.pack("<%dI" % len(self.w), *self.w)


# ------------------------------------------------------------------- the code
def block4(table):
    """0x3E6664..: r7 = colour block, r8 = mode; r0-r6, r9, r12 are free, the
    function's prologue has saved r4-r11 and lr."""
    a = Asm(F4)
    a.movr(0, 8)
    a.bl("film")                         # r0 -> record
    a.b(F4_END, NE)                      # any other mode: official path
    a.movr(4, 0)
    a.cmp(8, MONO_MODE)
    a.b("curve", EQ)
    a.add(1, 7, 0x9C)                    # hue of the 16 main nodes
    a.mov(5, 16)
    a.mov(6, 0x40)
    a.bl("nodes")
    a.add(1, 7, 0x1F8)                   # hue of the 8 nodes of the second table
    a.mov(5, 8)
    a.mov(6, 0x20)
    a.bl("nodes")
    a.label("curve")                     # r4 -> 17 slopes
    a.mov(0, 1)
    a.str(0, 7, 0x278)                   # curve on
    a.add(1, 7, 0x27C)                   # points; the slopes are 0x40 further
    a.mov(0, 0)                          # first point
    a.mov(5, 16)
    a.label("point")
    a.ldrb_p(2, 4, 1)
    a.ldrb(3, 4)
    a.str(2, 1, 0x40)
    a.str_p(0, 1, 4)
    a.addr(0, 0, 2)
    a.addr(0, 0, 3)
    a.subs(5, 5, 1)
    a.b("point", NE)
    a.str(3, 1, 0x40)
    a.b(F4_DONE)

    a.label("nodes")                     # r1 hue array, r5 count, r6 distance
    a.ldrb_p(2, 4, 1)
    a.movr(2, 2, 2)
    a.str_r(2, 1, 6)                     # luminance target
    a.ldrb_p(2, 4, 1)
    a.movr(2, 2, 5)
    a.str_r(2, 1, 6, 1)                  # chroma target
    a.ldrsb_p(2, 4, 1)
    a.ldr(3, 1)
    a.addr(2, 3, 2, 5)
    a.addr(3, 6, 6, 1)
    a.str_r(2, 1, 3)                     # hue target
    a.add(1, 1, 4)
    a.subs(5, 5, 1)
    a.b("nodes", NE)
    a.bx_lr()

    a.label("film")                      # r0 mode -> r0 record, Z=1; or Z=0
    a.adr(IP, "table")
    a.cmp(0, MODE_SLOTS[0])
    a.b("found", EQ)
    a.add(IP, IP, REC)
    a.cmp(0, MODE_SLOTS[1])
    a.b("found", EQ)
    a.add(IP, IP, REC)
    a.cmp(0, MODE_SLOTS[2])
    a.b("found", EQ)
    a.add(IP, IP, REC)
    a.cmp(0, MONO_MODE)
    a.label("found")
    a.movr(0, IP)
    a.bx_lr()
    a.label("table")
    a.data(table)
    a.fill(F4_END)
    return a.finish()


def block2(weights):
    """0x3E5C18: r0 = kind, r1 = matrix block, r2 = context.  Uses r0-r3 only."""
    if sum(weights) != 512 or min(weights) < 0:
        raise ValueError("the grey weights must be positive and add up to 512")
    a = Asm(F2)
    a.ldr(0, 2, 0x44)
    a.cmp(0, MONO_MODE)
    a.bx_lr(NE)                          # every other mode: the camera's matrices
    a.mov(0, weights[0])
    a.mov(2, weights[1])
    a.mov(3, weights[2])
    a.stmia_w(1, (0, 2, 3))              # R row: R G B
    a.str_p(2, 1, 4)                     # G row: G R B (order: see 0x3562F8)
    a.str_p(0, 1, 4)
    a.str_p(3, 1, 4)
    a.str_p(3, 1, 4)                     # B row: B R G
    a.str_p(0, 1, 4)
    a.str_p(2, 1, 4)
    a.mov(0, 0)
    a.mov(2, 0)
    a.mov(3, 0)
    for _ in range(3):
        a.stmia_w(1, (0, 2, 3))          # chroma matrix = 0
    a.bx_lr()
    a.fill(F2_END)
    return a.finish()


def patches(records, mono, weights):
    """[(segment, va, new bytes, what)] for three colour records, the Y curve of
    the monochrome look and its R, G, B weights."""
    if len(records) != 3 or any(len(r) != REC for r in records) or len(mono) != MONO:
        raise ValueError("record sizes")
    f3 = Asm(F3)
    f3.fill(F3_END)
    return [
        ("text", F1, struct.pack("<I", 0xE35200FF), "chroma contrast: always the Standard value"),
        ("text", F2, block2(weights), "grey mixture for the monochrome look"),
        ("text", F3, f3.finish(), "chroma factors: always the Standard value"),
        ("text", F4, block4(b"".join(records) + mono), "hue table and curve loader, film records"),
    ]


def disassemble(va, b):
    import capstone
    md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_ARM)
    md.skipdata = True
    for i in md.disasm(bytes(b), va):
        yield "%08x  %-8s %s" % (i.address, i.mnemonic, i.op_str)


if __name__ == "__main__":
    for seg, va, b, what in patches([bytes(REC)] * 3, bytes(MONO), (224, 256, 32)):
        print("==", seg, hex(va), len(b), what)
        if seg == "text":
            print("\n".join(disassemble(va, b)))
