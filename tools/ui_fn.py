#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ui_fn.py VA [MAXINS] [-x]   print a function with outlined fragments expanded in place.

A bl whose target returns with "mov pc, lr" or "mov pc, rN" (rN = saved lr) is an
outlined fragment, not a function: its body is printed indented under the call.
-x : do not expand fragments
Symbol names are read from data/names.txt  (hex<space>name).
"""
import os, sys, re
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from m1img import Image, ROOT
im = Image()
SYM = {}
p = os.path.join(ROOT, "data", "names.txt")
if os.path.exists(p):
    for l in open(p, encoding="utf-8"):
        l = l.split("#")[0].strip()
        if l:
            a, n = l.split(None, 1)
            SYM[int(a, 16)] = n.strip()
CC = {}
import capstone
from capstone.arm import *
im.arm.detail = True
cache = {}


def ins(va):
    if va in cache:
        return cache[va]
    b = im.read(va, 4)
    r = None
    if b and len(b) == 4:
        l = list(im.arm.disasm(b, va, 1))
        if l:
            r = l[0]
    cache[va] = r
    return r


def btarget(i):
    m = re.match(r"#(0x[0-9a-f]+|\d+)$", i.op_str)
    return int(m.group(1), 0) if m else None


def is_uncond(i):
    return i.cc in (ARM_CC_AL, ARM_CC_INVALID)


def classify(va, depth=0):
    """'frag' if the code at va is an outlined fragment, else 'func'"""
    if va in CC:
        return CC[va]
    CC[va] = "func"
    saved = {"lr"}
    a = va
    res = "func"
    for _ in range(80):
        i = ins(a)
        if i is None:
            break
        m, o = i.mnemonic, i.op_str
        if m == "push" and "lr" in o and a == va:
            break
        mm = re.match(r"(\w+), lr$", o)
        if m == "mov" and mm:
            saved.add(mm.group(1))
        if m.startswith("mov") and o.startswith("pc, "):
            if o[4:] in saved:
                res = "frag"
                break
        if is_uncond(i):
            if m == "b":
                t = btarget(i)
                if t is None:
                    break
                if abs(t - a) > 0x4000 and False:
                    break
                a = t
                continue
            if m == "bx" or (m in ("pop", "ldm") and "pc" in o) or (m == "ldr" and o.startswith("pc")):
                break
        a += 4
    CC[va] = res
    return res


def note(i):
    m, o = i.mnemonic, i.op_str
    mm = re.search(r"\[pc, #(-?0x[0-9a-f]+|-?\d+)\]", o)
    if mm and m.startswith("ldr"):
        a = i.address + 8 + int(mm.group(1), 0)
        v = im.u32(a)
        s = "=0x%x" % v
        t = im.text_at(v) if v else None
        if t:
            s += " %r" % t
        if v in SYM:
            s += " <%s>" % SYM[v]
        return s
    if m.startswith("b"):
        t = btarget(i)
        if t in SYM:
            return "<%s>" % SYM[t]
    mm = re.match(r"(add|sub)\w*$", m)
    mm2 = re.match(r"\w+, pc, #(0x[0-9a-f]+|\d+)(?:, #(\d+))?$", o)
    if mm and mm2:
        v = int(mm2.group(1), 0)
        if mm2.group(2):
            r = int(mm2.group(2))
            v = ((v >> r) | (v << (32 - r))) & 0xFFFFFFFF
        a = i.address + 8 + (v if mm.group(1) == "add" else -v)
        t = im.text_at(a)
        return "=0x%x%s" % (a, " %r" % t if t else "")
    return ""


def show(i, ind, tag=""):
    n = note(i)
    print("%s%08x  %-7s %-34s%s%s" % ("   | " * ind, i.address, i.mnemonic, i.op_str, ("; " + n) if n else "", tag))


def expand(va, ind, seen, budget):
    a = va
    saved = {"lr"}
    while budget[0] > 0:
        i = ins(a)
        if i is None:
            print("   | " * ind + "%08x ???" % a)
            return
        m, o = i.mnemonic, i.op_str
        budget[0] -= 1
        mm = re.match(r"(\w+), lr$", o)
        if m == "mov" and mm:
            saved.add(mm.group(1))
        show(i, ind)
        if m.startswith("bl") and not m.startswith("blx") and btarget(i) is not None and m not in ("bls", "blt", "ble", "blo"):
            t = btarget(i)
            if not NOX and classify(t) == "frag" and ind < 6:
                expand(t, ind + 1, seen, budget)
        if m.startswith("mov") and o.startswith("pc, ") and is_uncond(i):
            return
        if is_uncond(i):
            if m == "b":
                a = btarget(i)
                continue
            if m == "bx" or (m in ("pop", "ldm") and "pc" in o) or (m == "ldr" and o.startswith("pc")):
                return
        a += 4


def function(start, maxins):
    todo = [start]
    done = set()
    blocks = {}
    starts = []
    n = 0
    # discover
    while todo and n < maxins:
        a = todo.pop()
        while a not in done and n < maxins:
            i = ins(a)
            if i is None:
                break
            done.add(a)
            n += 1
            m, o = i.mnemonic, i.op_str
            cond = not is_uncond(i)
            if m.startswith("b") and not (m.startswith("bl") and m not in ("bls", "blt", "ble", "blo")) and m not in ("bx", "bic", "bics") and btarget(i) is not None:
                t = btarget(i)
                ti = ins(t)
                tail = ti is not None and ((ti.mnemonic in ("push", "stmdb") and "lr" in ti.op_str) or (ti.mnemonic == "str" and ti.op_str.startswith("lr, [sp, #-4]!")))
                if tail and t != start:
                    pass
                else:
                    todo.append(t)
                if not cond:
                    break
            if not cond:
                if m == "bx" or (m in ("pop", "ldm") and "pc" in o) or (m == "ldr" and o.startswith("pc,")) or (m in ("mov", "add", "sub", "ldrls") and o.startswith("pc,")):
                    break
            a += 4
    prev = None
    budget = [6000]
    targets = set()
    for a in done:
        i = ins(a)
        if i.mnemonic.startswith("b") and btarget(i) is not None:
            targets.add(btarget(i))
    for a in sorted(done):
        if prev is not None and a != prev + 4:
            print("  ...")
        i = ins(a)
        if a in targets:
            print("L_%x:" % a)
        show(i, 0)
        m = i.mnemonic
        if m.startswith("bl") and m not in ("bls", "blt", "ble", "blo", "blx") and btarget(i) is not None:
            t = btarget(i)
            if not NOX and classify(t) == "frag":
                expand(t, 1, set(), budget)
        prev = a


NOX = "-x" in sys.argv
if __name__ == "__main__":
    av = [x for x in sys.argv[1:] if x != "-x"]
    function(int(av[0], 16), int(av[1]) if len(av) > 1 else 400)
