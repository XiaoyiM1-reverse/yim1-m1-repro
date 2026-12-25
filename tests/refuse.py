#!/usr/bin/env python3
"""The module on a card that does not belong to the firmware in the camera (src/f2 was changed, the old M1PLUS.BIN is still on the card):
one of the places that the module wants to change holds another word than it expects.  Then nothing at all may be changed.
    python tests/refuse.py"""
import os, sys; ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); os.chdir(ROOT); sys.dont_write_bytecode = True
sys.path[:0] = [os.path.join(ROOT, d) for d in ('sim', 'tests', 'tools')]
from modscr import *
f, o = built(); PLACES = {p[0]: p[1] for p in o.patches}; FIRST = [p[0] for p in o.patches[:17]]; bad = 0
def start(other=None):
    """-> places that were changed, after the module was loaded and started like after a half press"""
    e = Scr('CHS').e
    for v in (0, 0x40000000, 0xC0000000): e.write_bytes(v | LOW, f)
    e.write_bytes(o.vars, b'\xA5' * o.varsz); e.alias(); e.dcache.clear()
    if other: e.w32(other, 0xE1A00000)                   # mov r0, r0 instead of the expected instruction
    for a in (0x26C8C, 0x26CF0): e.hooks[a] = lambda m: (m.r.__setitem__(0, 1), True)[1]                # jobs for other tasks are taken, not run
    was = {a: e.r32(a) for a in PLACES}; e.call(o.sym['begin']); e.dcache.clear()
    return [a for a in PLACES if e.r32(a) != was[a]]
def say(ok, what):
    global bad; bad += not ok; print('  ok   ' if ok else '  FAIL ', what, flush=True)
n = len(start()); say(n == len(PLACES), 'the right firmware: %d of %d places lead to the module' % (n, len(PLACES)))
for a in FIRST: c = start(a); say(not c, 'another word at %06X: %s' % (a, 'nothing changed' if not c else '%d places changed all the same: %s' % (len(c), ' '.join('%X' % x for x in c[:6]))))
print('RESULT', 'all ok' if not bad else '%d FAIL' % bad); sys.exit(bool(bad))
