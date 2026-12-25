#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Annotated listing of the second-stage boot loader (img/ipl.bin).

IPL layout (established from the code itself, see notes/boot_safety.md):
  file 0x00000..0x006FF  first stage ("boot block"), position 0, 4 copies at 0x1000 steps
  file 0x04000..0x113FF  second stage, linked at 0x23000000 (VA = file + 0x22FFC000)
  file 0x1F000           "@HDI" hardware descriptor

Output: listing/ipl_arm.lst  (ARM view), listing/ipl_thumb.lst (Thumb view)
"""
import os, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from capstone import Cs, CS_ARCH_ARM, CS_MODE_ARM, CS_MODE_THUMB
d = open(os.path.join(ROOT, "img", "ipl.bin"), "rb").read()
B2 = 0x23000000
F2, E2 = 0x4000, 0x11400
seg2 = d[F2:E2]


def u32(va):
    if B2 <= va < B2 + len(seg2) - 3:
        return struct.unpack_from("<I", seg2, va - B2)[0]
    return None


def cstr(va):
    if not (B2 <= va < B2 + len(seg2)):
        return None
    o = va - B2
    e = seg2.find(b"\0", o)
    s = seg2[o:e]
    if len(s) >= 3 and all(32 <= c < 127 or c in (9, 10, 13) for c in s):
        return s.decode("latin1").replace("\n", "\\n").replace("\r", "\\r")
    return None


def ann(v):
    s = cstr(v)
    return f'0x{v:x}' + (f' "{s}"' if s else '')


callers = {}
n = len(seg2) // 4
W = struct.unpack("<%dI" % n, seg2[:n * 4])
for i, w in enumerate(W):
    a = B2 + i * 4
    if (w >> 25 & 7) == 5:
        off = w & 0xFFFFFF
        if off & 0x800000:
            off -= 0x1000000
        t = a + 8 + off * 4
        if w >> 28 == 0xF:
            t += (w >> 24 & 1) * 2
            callers.setdefault(t, []).append((a, "blx"))
        elif w >> 24 & 1:
            callers.setdefault(t, []).append((a, "bl"))
if __name__ == "__main__":
    os.makedirs(os.path.join(ROOT, "listing"), exist_ok=True)
    md = Cs(CS_ARCH_ARM, CS_MODE_ARM)
    md.skipdata = True
    with open(os.path.join(ROOT, "listing", "ipl_arm.lst"), "w", encoding="utf-8", newline="\n") as f:
        for i, w in enumerate(W):
            a = B2 + i * 4
            if a in callers:
                f.write(f"\n;---- sub_{a:x} callers({len(callers[a])}): {' '.join('%x' % x for x, _ in callers[a][:14])}\n")
            l = list(md.disasm_lite(seg2[i * 4:i * 4 + 4], a))
            mn, op = (l[0][2], l[0][3]) if l else (".word", "0x%08x" % w)
            t = ""
            if mn.startswith("ldr") and "[pc" in op and (w & 0x0F7F0000) == 0x051F0000:
                imm = w & 0xFFF
                p = a + 8 + (imm if w >> 23 & 1 else -imm)
                v = u32(p)
                if v is not None:
                    t = "   ; =" + ann(v)
            elif (w & 0x0FEF0000) in (0x028F0000, 0x024F0000):
                r = (w >> 8 & 0xF) * 2
                im = w & 0xFF
                im = ((im >> r) | (im << (32 - r))) & 0xFFFFFFFF if r else im
                v = (a + 8 + (im if (w & 0x0FEF0000) == 0x028F0000 else -im)) & 0xFFFFFFFF
                t = "   ; &" + ann(v)
            else:
                s = cstr(w)
                if s:
                    t = "   ; ->" + ann(w)
            f.write(f"{a:08x}  {w:08x}  {mn:8s}{op}{t}\n")
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
    md.skipdata = True
    with open(os.path.join(ROOT, "listing", "ipl_thumb.lst"), "w", encoding="utf-8", newline="\n") as f:
        for (addr, size, mn, op) in md.disasm_lite(seg2, B2):
            if addr in callers or (addr | 1) in callers:
                c = callers.get(addr) or callers.get(addr | 1)
                f.write(f"\n;---- sub_{addr:x} callers: {' '.join('%x' % x for x, _ in c[:14])}\n")
            t = ""
            if mn == "ldr" and "[pc" in op and size == 2:
                h = struct.unpack_from("<H", seg2, addr - B2)[0]
                p = ((addr + 4) & ~3) + (h & 0xFF) * 4
                v = u32(p)
                if v is not None:
                    t = "   ; =" + ann(v)
            f.write(f"{addr:08x}  {seg2[addr-B2:addr-B2+size].hex():8s}  {mn:8s}{op}{t}\n")
    print("ok", len(W))
