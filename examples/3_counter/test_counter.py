#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""the counter of example 3 in the screen emulator: the official program draws its photo screen, our functions run in between.   python examples/3_counter/test_counter.py"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.chdir(ROOT)
sys.path[:0] = [os.path.join(ROOT, d) for d in ("sim", "tests", "tools")]
os.makedirs("work/test", exist_ok=True)
from disp import *                                               # noqa: E402,F403  fresh(), task(), display(), screen(), SYM

if "counter_draw" not in SYM:
    sys.exit("先运行 examples/3_counter/apply.py")
BOX = (392, 447, 140, 28)
bad = 0


def check(ok, what):
    global bad
    print("  ok   " if ok else "  FAIL ", what, flush=True)
    bad += not ok


def outside(a, b):
    """changed pixels that do not lie in our box"""
    x, y, w, h = BOX
    return sum(p != q and not (x <= i % 720 < x + w and y <= i // 720 < y + h) for i, (p, q) in enumerate(zip(a, b)))


def tick():
    """one round of the main loop; what it asks the screen task to draw is drawn; -> how many single drawings (the page's own repeated one is not counted)"""
    asked = []
    e.hooks[0x56984] = lambda m: (asked.append([m.r32(m.r[0] + 4 * i) for i in range(3)]), m.r.__setitem__(0, 0), True)[2]
    e.call(SYM["gui_tick"])
    for q in asked:
        task(e, q[0], q[1], q[2] & 255)
    return sum(q[2] & 255 == 0 for q in asked)


e = fresh()                                                      # official program with the module, photo screen open
for a, v in ((0xC15147B4, 0), (0xC15147C0, 0), (0xC09C306C, 1), (0xC09BBF58 + 0x184, 0xC09B8088)):
    e.w32(a, v)
e.w8(0xC1514787, 0)
R.clear(e, 0x18)
full = e.r32(LV + 0x41C)                                         # the official full redraw
task(e, full, 0xF)
first = display(e, 3)
check(tick() == 0, "nothing to draw as long as no photo was taken")
e.call(SYM["counter_shot"])
check(tick() == 1, "after one photo the number is drawn once")
one = display(e, 3)
check(one != first and not outside(first, one), "only the box at x %d, y %d changes" % BOX[:2])
check(tick() == 0, "and not again as long as it stays the same")
for _ in range(11):
    e.call(SYM["counter_shot"])
tick()
twelve = display(e, 3)
check(twelve != one and not outside(first, twelve), "twelve photos")
R.clear(e, 0x18)
task(e, full, 0xF)
check(display(e, 3) == twelve, "a full redraw of the page shows the same")
screen(e).save("work/test/counter.png")
print("work/test/counter.png")
print("RESULT", "all ok" if not bad else "%d FAIL" % bad)
sys.exit(bool(bad))
