#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Round trip: disassemble a large part of the official program, assemble the
text again and compare the words."""
import os
import random
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); os.chdir(ROOT); os.makedirs('work/test', exist_ok=True); sys.dont_write_bytecode = True
sys.path[:0] = [os.path.join(ROOT, d) for d in ('sim', 'tests', 'tools')]
import asm                                                        # noqa: E402
import capstone                                                   # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
b = open(os.path.join(ROOT, "img", "text.bin"), "rb").read()
md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_ARM)
random.seed(5)
ok = skip = bad = 0
seen = {}
for at in random.sample(range(0x10000, 0x43D000, 4), 120000):
    w = b[at:at + 4]
    pc = 0x2000 + at
    d = list(md.disasm(w, pc))
    if len(d) != 1 or w[3] >> 4 == 15:
        skip += 1
        continue
    m, o = d[0].mnemonic, d[0].op_str
    if m not in asm.NAMES or re.search(r"\bc\d|\bp\d|spsr|cpsr|\^|rrx", o):
        skip += 1
        continue
    try:
        r = asm.assemble("%s %s" % (m, o), pc, verify=False).data[:4]
    except asm.AsmError as x:
        bad += 1
        seen.setdefault("error " + re.sub(r"0x[0-9a-f]+|\d+", "N", str(x))[:70], (hex(pc), m, o))
        continue
    if r == w:
        ok += 1
    elif list(md.disasm(r, pc))[0].op_str == o and list(md.disasm(r, pc))[0].mnemonic == m:
        ok += 1                                        # other encoding of the same instruction
    else:
        bad += 1
        seen.setdefault("differs " + m, (hex(pc), m, o, w.hex(), r.hex()))
print("same %d, not covered %d, different %d" % (ok, skip, bad))
for k, v in list(seen.items())[:20]:
    print("  ", k, v)
sys.exit(bad > ok // 1000)
