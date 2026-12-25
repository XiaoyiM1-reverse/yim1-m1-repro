#!/usr/bin/env python3
"""ui_field.py BASE OFF [OFF2 ..]   find accesses to a struct field: a literal load of BASE (or of an
address inside +-0x1000 so that lit+imm == BASE+OFF) into a register followed (linear scan, 60 insns,
register not overwritten; bl clobbers r0-r3,ip only if target is a real function) by ldr/str with
the matching offset. Also reports direct literals BASE+OFF."""
import sys, os, re
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from m1img import Image, ROOT
import bisect
base = int(sys.argv[1], 16)
offs = [int(x, 16) for x in sys.argv[2:]]
im = Image()
want = {base + o for o in offs}
lits = []
for l in open(os.path.join(ROOT, "listing", "lits.tsv")):
    p = l.split("\t")
    v = int(p[0], 16)
    if base - 0x1000 <= v <= base + 0x1000 or v in want:
        lits.append((v, int(p[1], 16)))
hits = {}
arm = im.arm
for v, a in lits:
    b = im.read(a, 4 * 70)
    regs = {}
    first = True
    for i in arm.disasm(b, a):
        m, o = i.mnemonic, i.op_str
        if first:
            r = o.split(",")[0]
            regs[r] = v
            first = False
            continue
        mm = re.match(r"(\w+), \[(\w+)(?:, #(-?0x[0-9a-f]+|-?\d+))?\](!)?(?:, #(-?0x[0-9a-f]+|-?\d+))?$", o)
        if mm and mm.group(2) in regs and m[:3] in ("ldr", "str"):
            off = int(mm.group(3), 0) if mm.group(3) else 0
            t = regs[mm.group(2)] + off
            if t in want:
                hits.setdefault(i.address, "%-6s %s   ; base lit %x at %x" % (m, o, v, a))
        # add reg, base, #imm
        mm = re.match(r"(\w+), (\w+), #(0x[0-9a-f]+|\d+)$", o)
        dst = None
        if m in ("add", "addne", "addeq") and mm and mm.group(2) in regs:
            t = regs[mm.group(2)] + int(mm.group(3), 0)
            regs[mm.group(1)] = t
            if t in want:
                hits.setdefault(i.address, "%-6s %s   ; address-of, base lit %x at %x" % (m, o, v, a))
            continue
        mm = re.match(r"(\w+), (\w+)$", o)
        if m == "mov" and mm and mm.group(2) in regs:
            regs[mm.group(1)] = regs[mm.group(2)]
            continue
        # kill
        d = o.split(",")[0]
        if m[:3] not in ("str", "cmp", "cmn", "tst", "teq") and not m.startswith("b") and m not in ("push", "stm"):
            if d in regs:
                del regs[d]
            if m.startswith("ldm") or m.startswith("pop"):
                for x in re.findall(r"\w+", o):
                    regs.pop(x, None)
        if m == "bx" or (m == "b") or (m in ("pop", "ldm") and "pc" in o) or (m == "mov" and o.startswith("pc")):
            break
        if not regs:
            break
for l in open(os.path.join(ROOT, "listing", "lits.tsv")):
    p = l.split("\t")
    v = int(p[0], 16)
    if v in want:
        hits.setdefault(int(p[1], 16), "literal %x" % v)
# function starts
fs = [int(l[10:].split()[0], 16) for l in open(os.path.join(ROOT, "listing", "funcs.txt"))]
for a in sorted(hits):
    k = bisect.bisect(fs, a) - 1
    print("%08x in sub_%x: %s" % (a, fs[k], hits[a]))
