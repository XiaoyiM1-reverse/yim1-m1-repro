#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build clean-room 3.2-l1 firmware.bin from official 3.2-cn + src/l1/loader.c.

Produces a minimal, functionally identical equivalent of 3.2-f3:
  - .text  : single branch hook at 0x000262D4 (`bl 0x0091B860`)
  - .rodata: version string "3.2-l1" at 0x00834674 + compiled loader at 0x0091B860
  - ND1, .data, vec, IPL, PTBL: 100% untouched (identical to official 3.2-cn)

Outputs:
  build/8_l1/firmware.bin
  build/8_l1/program.lst
  out/8_3.2-l1/firmware.bin
"""
import hashlib
import os
import shutil
import struct
import sys
import zipfile

if not __debug__:
    raise RuntimeError("firmware integrity checks cannot be disabled with python -O")

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path[:0] = [HERE]

import cc                  # noqa: E402
import m1codec as mc       # noqa: E402
import m1patch as mp       # noqa: E402

AREA = 0x0091B860
AREA_MAX = 0x400
RAM = 0xC14C21DC
RAM_SIZE = 64

HOOK_VA = 0x000262D4
HOOK_ORIG = 0xEB0B7CD0
VER_VA = 0x00834674
VER_OLD = b"3.2-cn\0"
VER_NEW = b"3.2-l1\0"

SYMS = {
    "orig_262d4": 0x0030561C,
    "work_post": 0x00026C8C,
    "file_open": 0x000F06D0,
    "file_size": 0x0001AC74,
    "file_read": 0x0001ACAC,
    "file_close": 0x0001AC3C,
    "dcache_clean": 0x00002C9C,
    "dcache_drop": 0x00002CE8,
    "icache_flush": 0x00002D40,
}

KEEP = ["loader_v", "hook_tick", "plus_load"]


def load_official_32cn():
    p = os.path.join(ROOT, "official", "firmware_3.2-cn.bin")
    if os.path.exists(p):
        raw = open(p, "rb").read()
        if mc.sha256(raw) == mc.OFFICIAL_SHA256:
            return raw
    zp = os.path.join(ROOT, "official", "3.2-cn.zip")
    assert os.path.exists(zp), f"missing {p} and {zp}"
    with zipfile.ZipFile(zp) as z:
        for info in z.infolist():
            if info.file_size == 11704832:
                b = z.read(info)
                if mc.sha256(b) == mc.OFFICIAL_SHA256:
                    os.makedirs(os.path.dirname(p), exist_ok=True)
                    with open(p, "wb") as f:
                        f.write(b)
                    return b
    sys.exit("official 3.2-cn firmware not found or bad hash")


def main():
    raw = load_official_32cn()
    fw = mc.Firmware(raw)

    o = cc.build(
        [os.path.join(ROOT, "src", "l1", "loader.c")],
        base=AREA,
        symbols=SYMS,
        ram=RAM,
        ram_size=RAM_SIZE,
        keep=KEEP,
    )
    assert o.sym["loader_v"] == AREA, f"loader_v=0x{o.sym['loader_v']:08x}, expected 0x{AREA:08x}"
    assert len(o.data) <= AREA_MAX, f"loader too large: {len(o.data)} > {AREA_MAX}"
    assert o.bss[1] <= RAM_SIZE, f".bss too large: {o.bss[1]} > {RAM_SIZE}"

    # 1. Patch .text: single hook at 0x000262D4 -> bl 0x0091B860
    t_st = mp.Stream("text", bytes(fw.stream("text")))
    got_orig = struct.unpack_from("<I", t_st.raw, HOOK_VA - t_st.va)[0]
    assert got_orig == HOOK_ORIG, f"0x{HOOK_VA:08x}: got 0x{got_orig:08x}, expected 0x{HOOK_ORIG:08x}"
    d = AREA - HOOK_VA - 8
    assert d % 4 == 0 and abs(d) < 0x2000000
    bl_insn = 0xEB000000 | ((d >> 2) & 0xFFFFFF)
    t_out, _ = mp.patch(t_st, [(HOOK_VA - t_st.va, struct.pack("<I", bl_insn))])
    assert len(t_out) == mc.STREAMS["text"]["clen"]

    # 2. Patch .rodata: version string + loader blob
    r_st = mp.Stream("rodata", bytes(fw.stream("rodata")))
    assert bytes(r_st.raw[VER_VA - r_st.va : VER_VA - r_st.va + len(VER_OLD)]) == VER_OLD
    r_items = [
        (VER_VA - r_st.va, VER_NEW),
        (AREA - r_st.va, o.data),
    ]
    method = "mp.patch"
    try:
        r_out, _ = mp.patch(r_st, r_items)
    except mp.PatchError:
        import bulk
        method = "bulk.fit"
        r_out, _, _ = bulk.fit(r_st, AREA - r_st.va, 0x9AFDEA - r_st.va, o.data)
        r_st2 = mp.Stream("rodata", r_out)
        r_out, _ = mp.patch(r_st2, [(VER_VA - r_st2.va, VER_NEW)])
    assert len(r_out) == mc.STREAMS["rodata"]["clen"]

    main_rec = fw.rec("MAIN")
    tp = mc.STREAMS["text"]
    rp = mc.STREAMS["rodata"]
    main_rec.body[tp["off"] : tp["off"] + tp["clen"]] = t_out
    main_rec.body[rp["off"] : rp["off"] + rp["clen"]] = r_out

    build_dir = os.path.join(ROOT, "build", "8_l1")
    out_dir = os.path.join(ROOT, "out", "8_3.2-l1")
    os.makedirs(build_dir, exist_ok=True)
    os.makedirs(out_dir, exist_ok=True)

    data = fw.build()
    build_fw = os.path.join(build_dir, "firmware.bin")
    out_fw = os.path.join(out_dir, "firmware.bin")
    with open(build_fw, "wb") as f:
        f.write(data)
    with open(os.path.join(build_dir, "program.lst"), "w", encoding="utf-8") as f:
        f.write(cc.listing(o))
    shutil.copy2(build_fw, out_fw)

    print(f"3.2-l1 built ({method}): {out_fw}")
    print(f"  size   : {len(data)} bytes")
    print(f"  sha256 : {mc.sha256(data)}")
    print(f"  .text  : 0x{HOOK_VA:08X}  0x{HOOK_ORIG:08X} -> 0x{bl_insn:08X} (bl #0x{AREA:x})")
    print(f"  .rodata: 0x{VER_VA:08X}  {VER_OLD!r} -> {VER_NEW!r}")
    print(f"  loader : 0x{AREA:08X}  {len(o.data)} bytes  .bss @ 0x{o.bss[0]:08X} ({o.bss[1]} bytes)")
    print(f"  syms   : " + ", ".join(f"{k}=0x{o.sym[k]:08X}" for k in KEEP))


if __name__ == "__main__":
    main()
