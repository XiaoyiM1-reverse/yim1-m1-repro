#!/usr/bin/env python3
"""Random and film-table-like edits through m1patch; every result is decoded again."""
import os, random, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); os.chdir(ROOT); os.makedirs('work/test', exist_ok=True); sys.dont_write_bytecode = True
sys.path[:0] = [os.path.join(ROOT, d) for d in ('sim', 'tests', 'tools')]
import m1codec as mc, m1patch as mp
from m1img import ROOT
fw = mc.Firmware(open(os.path.join(ROOT, "official", "firmware_3.2-cn.bin"), "rb").read())
random.seed(20261222)
which = sys.argv[1:] or ["data", "text", "rodata"]
for name in which:
    t0 = time.time()
    st = mp.Stream(name, fw.stream(name))
    print(name, "loaded %.1fs" % (time.time() - t0), "tokens", len(st.toks), "overlap pairs", len(st.overlaps))
    for case in range(6):
        eds = []
        for _ in range(random.choice([1, 1, 2, 4])):
            ln = random.choice([1, 2, 4, 12, 34, 68])
            off = random.randrange(0, st.size - ln)
            if case % 2:                       # smooth curve like data
                v = random.randrange(40)
                nb = bytes(min(255, v + 3 * k) for k in range(ln))
            else:
                nb = bytes(random.randrange(256) for _ in range(ln))
            eds.append((off, nb))
        t1 = time.time()
        try:
            blob, rep = mp.patch(st, sorted(eds), verbose=False)
        except mp.PatchError as e:
            print("  FAIL", e, [(hex(o), len(b)) for o, b in eds]); continue
        diff = [i for i in range(len(blob)) if blob[i] != st.blob[i]]
        print("  ok %d edits, %d bytes -> %d stream bytes differ, %d group(s), %.1fs" % (
            len(eds), sum(len(b) for _, b in eds), len(diff), len(rep), time.time() - t1), [r["note"] for r in rep])
