#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Write a full annotated ARM listing of .text plus call / data xref tables.

Output (listing/):
  text.lst    one line per word:  VA  bytes  mnemonic operands   ; annotation
  calls.tsv   callee<TAB>caller<TAB>kind (bl/b)
  lits.tsv    value<TAB>insn VA<TAB>pool VA      (ldr rX,[pc,#n])
  adrs.tsv    target<TAB>insn VA                 (add/sub rX,pc,#imm)
  funcs.txt   the lines with function starts and callers alone
"""
import os
import struct
import sys
import time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from m1img import Image, ROOT, ror

im = Image()
name, base, text = im.segs[1]
N = len(text) & ~3
words = struct.unpack("<%dI" % (N // 4), text[:N])
end = base + N
calls, lits, adrs = [], [], []
pool = set()
for i, w in enumerate(words):
    a = base + i * 4
    cond = w >> 28
    if cond == 0xF:
        continue
    if (w >> 25 & 7) == 5:
        off = w & 0xFFFFFF
        if off & 0x800000:
            off -= 0x1000000
        t = a + 8 + off * 4
        if base <= t < end:
            calls.append((t, a, ("bl" if w >> 24 & 1 else "b") + ("" if cond == 14 else ".c")))
    elif (w & 0x0F7F0000) == 0x051F0000:
        imm = w & 0xFFF
        p = a + 8 + (imm if w >> 23 & 1 else -imm)
        v = im.u32(p) if not (w >> 22 & 1) else None
        if v is not None:
            lits.append((v, a, p))
            pool.add(p)
    elif (w & 0x0FEF0000) in (0x028F0000, 0x024F0000):
        imm = ror(w & 0xFF, (w >> 8 & 0xF) * 2)
        t = a + 8 + (imm if (w & 0x0FEF0000) == 0x028F0000 else -imm)
        adrs.append((t & 0xFFFFFFFF, a))
os.makedirs(os.path.join(ROOT, "listing"), exist_ok=True)
with open(os.path.join(ROOT, "listing", "calls.tsv"), "w") as f:
    for t, a, k in sorted(calls):
        f.write(f"{t:08x}\t{a:08x}\t{k}\n")
with open(os.path.join(ROOT, "listing", "lits.tsv"), "w") as f:
    for v, a, p in sorted(lits):
        f.write(f"{v:08x}\t{a:08x}\t{p:08x}\n")
with open(os.path.join(ROOT, "listing", "adrs.tsv"), "w") as f:
    for t, a in sorted(adrs):
        f.write(f"{t:08x}\t{a:08x}\n")

callers = {}
for t, a, k in calls:
    if k.startswith("bl"):
        callers.setdefault(t, []).append(a)

t0 = time.time()
md = im.arm
md.skipdata = True
with open(os.path.join(ROOT, "listing", "text.lst"), "w", encoding="utf-8", newline="\n") as f:
    CH = 0x4000
    for off in range(0, N, CH):
        for (addr, size, mn, op) in md.disasm_lite(text[off:off + CH], base + off):
            w = struct.unpack_from("<I", text, addr - base)[0] if addr - base + 4 <= len(text) else 0
            if addr in callers:
                c = callers[addr]
                f.write(f"\n;---- sub_{addr:x}  callers({len(c)}): {' '.join('%x' % x for x in c[:12])}\n")
            ann = ""
            if addr in pool:
                s = im.text_at(w)
                f.write(f"{addr:08x}  .word 0x{w:08x}" + (f"   ; \"{s}\"" if s else "") + "\n")
                continue
            if mn == "ldr" and "[pc" in op:
                imm = w & 0xFFF
                p = addr + 8 + (imm if w >> 23 & 1 else -imm)
                v = im.u32(p)
                if v is not None:
                    s = im.text_at(v)
                    ann = f"   ; =0x{v:x}" + (f" \"{s}\"" if s else "")
            elif (w & 0x0FEF0000) in (0x028F0000, 0x024F0000):
                imm = ror(w & 0xFF, (w >> 8 & 0xF) * 2)
                t = (addr + 8 + (imm if (w & 0x0FEF0000) == 0x028F0000 else -imm)) & 0xFFFFFFFF
                s = im.text_at(t)
                ann = f"   ; &0x{t:x}" + (f" \"{s}\"" if s else "")
            f.write(f"{addr:08x}  {w:08x}  {mn:8s}{op}{ann}\n")
with open(os.path.join(ROOT, "listing", "funcs.txt"), "w", encoding="utf-8", newline="\n") as f:
    for addr in sorted(callers):
        f.write(";---- sub_%x  callers(%d): %s\n" % (addr, len(callers[addr]), " ".join("%x" % x for x in callers[addr][:12])))
print("calls", len(calls), "lits", len(lits), "adrs", len(adrs), "listing %.0fs" % (time.time() - t0))
