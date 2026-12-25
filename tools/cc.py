#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""C for the camera: compile, link at a fixed address, hand out bytes and symbols.

    import cc
    code = cc.build(["my.c"], base=0x6E8000, symbols={"now_ms": 0x191BF0})
    code.data, code.base, code.sym["name"], code.bss (address, size)

Uses the clang inside zig 0.13.0 (Python package ziglang; its caches go to
work/cache).  Target: ARMv5T, ARM state,
soft float, no library.  The result must consist of one read-only blob; written
data (.data) is refused because .rodata cannot be written on the camera, and
zero-initialised variables get the RAM address given by `ram`.

Checks on the finished code: every word of the code sections must be a valid
ARM instruction for an independent disassembler, no Thumb, no coprocessor or
unaligned tricks, all branches inside the blob or to a known symbol."""
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
CACHE = os.path.join(os.path.dirname(HERE), "work", "cache")       # can be deleted at any time
FLAGS = ("-target arm-freestanding-eabi -mcpu=arm10tdmi -marm -Os -ffreestanding -nostdlib -fno-pic -fno-builtin "
         "-fwrapv -ffunction-sections -fdata-sections -fno-stack-protector -fno-unwind-tables -fno-asynchronous-unwind-tables "
         "-g -fno-sanitize=all -mno-unaligned-access -fno-jump-tables -fno-strict-aliasing -Wall -Wextra -Werror").split()


class CcError(Exception):
    pass


class Blob:
    pass


def zig():
    """the compiler: environment variable M1_ZIG (path of zig.exe), else the Python package ziglang, else zig in the PATH"""
    found = [os.environ.get("M1_ZIG", "")]
    try:
        import ziglang
        found.append(os.path.join(os.path.dirname(ziglang.__file__), "zig.exe" if os.name == "nt" else "zig"))
    except ImportError:
        pass
    for z in found + [shutil.which("zig") or ""]:
        if z and os.path.exists(z):
            return z
    raise CcError("no C compiler found.  Install it with:  python -m pip install ziglang==0.13.0")


def sections(b):
    off, n, si = struct.unpack_from("<I", b, 32)[0], *struct.unpack_from("<HH", b, 48)
    s = [struct.unpack_from("<10I", b, off + 40 * i) for i in range(n)]
    st = s[si][4]
    return [(b[st + x[0]:b.index(b"\0", st + x[0])].decode(), x) for x in s]


def build(files, base, symbols=None, ram=None, ram_size=0, defines=None, keep=None):
    """files: C sources; keep: names of the entry points (everything else that
    is unused is dropped)."""
    tmp = tempfile.mkdtemp(prefix="m1cc_")
    try:
        ld = os.path.join(tmp, "l.ld")
        with open(ld, "w") as f:
            f.write("SECTIONS {\n . = %#x;\n .text : { KEEP(*(.text.entry)) *(.text*) }\n .rodata : ALIGN(4) { *(.rodata*) }\n"
                    " .data : { *(.data*) }\n" % base)
            if ram:
                f.write(" .bss %#x (NOLOAD) : { *(.bss*) *(COMMON) }\n" % ram)
            else:
                f.write(" .bss (NOLOAD) : { *(.bss*) *(COMMON) }\n")
            f.write(" /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) *(.comment*) *(.ARM.attributes*) *(.note*) }\n}\n")
            for k, v in (symbols or {}).items():
                f.write("%s = %#x;\n" % (k, v))
        elf = os.path.join(tmp, "o.elf")
        cmd = [zig(), "cc"] + FLAGS + ["-D%s=%s" % kv for kv in (defines or {}).items()]
        cmd += ["-Wl,-T," + ld, "-Wl,--gc-sections"] + ["-Wl,-u," + k for k in keep or []]
        cmd += (["-Wl,-e," + keep[0]] if keep else []) + ["-o", elf] + list(files)
        env = dict(os.environ, ZIG_GLOBAL_CACHE_DIR=os.path.join(CACHE, "g"), ZIG_LOCAL_CACHE_DIR=os.path.join(CACHE, "l"))
        r = subprocess.run(cmd, capture_output=True, text=True, env=env)
        if r.returncode:
            raise CcError(r.stderr or r.stdout)
        with open(elf, "rb") as f:
            b = f.read()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    out = Blob()
    secs = sections(b)
    img = bytearray()
    out.bss, out.sym, out.code = (0, 0), {}, []
    for name, x in secs:
        _, ty, fl, addr, off, size = x[:6]
        if not fl & 2 or not size:                                 # not loaded
            continue
        if ty == 8:
            out.bss = (addr, size)
            if not ram:
                raise CcError("there are variables, but no RAM address was given")
            if size > ram_size:
                raise CcError("variables need %d bytes, %d allowed" % (size, ram_size))
            continue
        if fl & 1:
            raise CcError("section %s would have to be writable" % name)
        if fl & 4:
            out.code.append((addr, size))
        if addr < base:
            raise CcError("section below the base address")
        img += b"\0" * (addr - base - len(img)) + b[off:off + size]
    out.base, out.data = base, bytes(img) + b"\0" * (-len(img) % 4)
    sy = [x for n, x in secs if n == ".symtab"][0]
    st = secs[sy[6]][1][4]
    out.map = []
    for i in range(sy[5] // 16):
        nm, val, size, info, _, shn = struct.unpack_from("<IIIBBH", b, sy[4] + 16 * i)
        n = b[st + nm:b.index(b"\0", st + nm)].decode()
        if n and shn:
            out.sym[n] = val
            out.map.append((val, size, info & 15, n))
    out.map.sort()
    check(out, symbols or {})
    return out


def check(out, symbols):
    import capstone
    md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_ARM)
    known = set(symbols.values())
    pools = {a for a, _, _, n in out.map if n[:2] == "$d"}
    codes = {a for a, _, _, n in out.map if n[:2] == "$a"}
    if any(n[:2] == "$t" for *_, n in out.map):
        raise CcError("Thumb code")
    for a0, size in out.code:
        data = False
        for a in range(a0, a0 + size, 4):
            data = True if a in pools else False if a in codes else data
            if data:
                continue
            w = out.data[a - out.base:a - out.base + 4]
            d = list(md.disasm(w, a))
            if len(d) != 1 or re.match(r"(ldrd|strd|mcr|mrc|cdp|ldc|stc|vld|vst|vm|swi|svc|bkpt|movw|movt|ldrex|dmb|rbit|ubfx|bfi|sdiv|udiv)", d[0].mnemonic):
                raise CcError("%08x: unexpected instruction %s %s" % (a, w.hex(), d[0].mnemonic if d else ""))
            v = struct.unpack("<I", w)[0]
            if v >> 25 & 7 == 5 and v >> 28 != 15:
                t = a + 8 + ((v & 0xFFFFFF) ^ 0x800000) * 4 - 0x2000000
                if not (out.base <= t < out.base + len(out.data)) and t not in known:
                    raise CcError("%08x: branch to unknown address %#x" % (a, t))


def listing(out):
    import capstone
    md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_ARM)
    names = {}
    for a, _, _, n in out.map:
        names.setdefault(a, []).append(n)
    r, data = [], False
    for a0, size in out.code:
        for a in range(a0, a0 + size, 4):
            for n in names.get(a, []):
                data = n[:2] == "$d" if n[:2] in ("$a", "$d") else data
                if n[0] != "$":
                    r.append("%s:" % n)
            w = out.data[a - out.base:a - out.base + 4]
            d = [] if data else list(md.disasm(w, a))
            r.append("  %08x  %s  %s" % (a, w[::-1].hex(), "%s %s" % (d[0].mnemonic, d[0].op_str) if d else ".word"))
    return "\n".join(r)
