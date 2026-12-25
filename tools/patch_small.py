#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Proposal A: show the 1440x1080 picture that every M1 file carries at its end; the big one is read for zoom only.
(playfast.py takes HOOK from here.)

  0x796F4, 0x7A0D4   bl 0xC605C -> bl HOOK
  0x79820, 0x7B88C   bl 0x793B4 -> bl 0x796E0   (picture type 2, never requested by the GUI)
  0x793B4..0x795AC   the unused loader of type 2 -> HOOK (127 words available)

HOOK returns to lr      = official way (whole file, full size), nothing changed, or
             to lr+0x48 = small picture decoded, r4 x r5 = its size."""
import os, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [HERE]
from film_code import Asm, EQ, NE, AL, LR, PC, SP, IP
HI, LS = 8, 9
BASE, END = 0x793B4, 0x795B0


class A2(Asm):
    """literal pool, halfword and block transfers"""
    def __init__(self, base): super().__init__(base); self.pool = []
    def lit(self, rd, v):
        self.pool.append((len(self.w), rd, v)); self.emit(0)
    def ldrh(self, rd, rn, off): self.emit(0xE1D000B0 | rn << 16 | rd << 12 | (off >> 4) << 8 | off & 15)
    def strb(self, rd, rn, off=0): self.mem(0, 1, rd, rn, off)
    def push(self, regs): self.emit(0xE92D0000 | sum(1 << r for r in regs))
    def pop(self, regs): self.emit(0xE8BD0000 | sum(1 << r for r in regs))
    def sub(self, rd, rn, v): self.dpi(2, rd, rn, v)
    def cmn(self, rn, v): self.dpi(11, 0, rn, v, 1)
    def tst(self, rn, v, c=AL): self.dpi(8, 0, rn, v, 1, c)
    def lsr(self, rd, rm, n): self.emit(0xE1A00020 | rd << 12 | n << 7 | rm)
    def lsl(self, rd, rm, n): self.emit(0xE1A00000 | rd << 12 | n << 7 | rm)
    def flush(self):
        done = {}
        for i, rd, v in self.pool:
            if v not in done: done[v] = self.here; self.emit(v)
            self.w[i] = 0xE59F0000 | rd << 12 | (done[v] - (self.base + 4 * i + 8))


def hook(base=BASE, limit=0x100000, thumb=False):
    """thumb=True: files without a second picture show their EXIF thumbnail (variant A2)"""
    a = A2(base)
    a.push((4, 5, 6, 7, 8, 9, 10, LR))      # [sp+0]=w [sp+4]=h ... [sp+0x1C]=lr
    a.sub(SP, SP, 16)                        # [sp] 5th argument, [sp+4] colour format, [sp+8] saved word
    a.bl(0xC605C)                            # official: forget the picture in memory
    a.lit(7, 0xC14093E8)                     # position in the folder
    a.sub(0, 7, 0x18)                        # 0xC14093D0, name of the file
    a.bl(0xF0EF8)                            # 1 = JPG
    a.cmp(0, 1)
    a.b("no", NE)
    a.ldr(8, 6, 0x64)                        # kind of file (upper half); 76B6C clears it
    a.ldr(0, 7)
    a.bl(0x76B6C)                            # look for the second picture: 0 = found
    a.str(8, 6, 0x64)
    a.lit(1, 0xC1409628)
    a.ldr(9, 1, 0)                           # offset in the file
    a.ldr(10, 1, 4)                          # length
    a.cmp(0, 0)
    if thumb:
        a.ldr(9, 6, 0x54, NE)                # EXIF thumbnail
        a.ldr(10, 6, 0x18, NE)
        a.cmp(10, 0)
        a.b("no", EQ)
    else:
        a.b("no", NE)
    a.cmp(10, limit)
    a.b("no", HI)
    a.lit(1, 0xC09B0498)                     # order of the listing
    a.ldr(0, 7)
    a.ldr(1, 1)
    a.emit(0xE7911100)                       # ldr r1,[r1,r0,lsl #2]
    a.mov(0, 0x20)
    a.mov(2, 0)                              # do not read the header again
    a.bl(0xF1BA4)                            # open
    a.cmp(0, 1)
    a.b("no", NE)
    a.movr(0, 9)
    a.mov(1, 0)
    a.bl(0xF1084)                            # seek
    a.bl(0xFD9C8)                            # buffer for compressed data (word address)
    a.lsl(5, 0, 2)
    a.add(5, 5, 0x40000000)                  # uncached
    a.movr(0, 5)
    a.movr(1, 10)
    a.bl(0xF2000)                            # read, 1 = ok
    a.movr(4, 0)
    a.mov(0, 0x20)
    a.bl(0xF1EF8)                            # close
    a.cmp(4, 1)
    a.b("no", NE)
    a.movr(0, 5)
    a.add(1, SP, 4)
    a.mov(2, 0)
    a.bl(0x2832E4)                           # height << 16 | width, -1 = not a picture
    a.cmn(0, 1)
    a.b("no", EQ)
    a.lsr(3, 0, 16)                          # height
    a.lsl(2, 0, 16)
    a.lsr(2, 2, 16)                          # width
    a.tst(2, 15)                             # width a multiple of 16, height of 8: the official test (0xBDC5C)
    a.tst(3, 7, EQ)
    a.b("no", NE)
    a.lit(4, 0xC14020AC)                     # tell 7698C that the picture is already in memory
    a.str(5, 4)
    a.str(10, 4, 0x320)
    a.str(3, 4, 0x708)
    a.str(2, 4, 0xA28)
    a.mov(0, 2)
    a.strb(0, 4, 0x640)
    a.ldr(9, 6, 0x5C)                        # size of the big picture, both halves
    a.ldrb(0, 6, 0x41)
    a.str(0, SP)
    a.ldr(0, 7)
    a.mov(1, 0)
    a.bl(0x7698C)                            # decode r2 x r3, 1 = ok
    a.str(9, 6, 0x5C)                        # the size of the big picture stays valid
    a.movr(5, 0)
    a.bl(0xC605C)
    a.cmp(5, 1)
    a.b("no", NE)
    a.mov(0, 0)
    a.str(0, 6, 0x68)                        # thumbnail size 0 0: the official state after a view
    a.str(0, 6, 0x6C)
    a.ldr(2, 4, 0xA28)
    a.ldr(3, 4, 0x708)
    a.str(2, SP, 16)                         # becomes r4: width
    a.str(3, SP, 20)                         # becomes r5: height
    a.ldr(0, SP, 0x2C)
    a.add(0, 0, 0x48)
    a.str(0, SP, 0x2C)                       # continue behind the official loading
    a.label("no")
    a.add(SP, SP, 16)
    a.pop((4, 5, 6, 7, 8, 9, 10, PC))
    a.flush()
    return a


def words(base=BASE, **kw):
    """list of (address, old, new)"""
    from m1img import Image
    im = Image()
    code = hook(base, **kw).finish()
    out = []
    if base == BASE:
        assert len(code) <= END - BASE, "%d words too long" % ((len(code) - (END - BASE)) // 4)
        code += b"\x1e\xff\x2f\xe1" * ((END - BASE - len(code)) // 4)
    for i in range(0, len(code), 4):
        out.append((base + i, im.u32(base + i), struct.unpack_from("<I", code, i)[0]))
    def bl(at, to): return 0xEB000000 | ((to - at - 8) >> 2) & 0xFFFFFF
    for at, to in ((0x796F4, base), (0x7A0D4, base), (0x79820, 0x796E0), (0x7B88C, 0x796E0)):
        out.append((at, im.u32(at), bl(at, to)))
    return out


def apply(e, base=BASE, **kw):
    for a, old, new in words(base, **kw): e.w32(a, new)


if __name__ == "__main__":
    a = hook(); print(len(a.w), "words of", (END - BASE) // 4)
    from capstone import Cs, CS_ARCH_ARM, CS_MODE_ARM
    cs = Cs(CS_ARCH_ARM, CS_MODE_ARM)
    n = len(a.w); pool = len({v for _, _, v in a.pool})
    for k, (ad, old, new) in enumerate(words()):
        t = "%s %s" % (lambda i: (i.mnemonic, i.op_str))(next(iter(cs.disasm(struct.pack("<I", new), ad)), None)) if not (n - pool <= k < n) else ".word"
        print("%06x %08x -> %08x  %s" % (ad, old, new, t))
