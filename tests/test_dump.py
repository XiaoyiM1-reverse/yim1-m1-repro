"""Tests for the flash backup tab ("设置 / Setup") and PROBE.LOG in M1PLUS.BIN.
    python tests/test_dump.py
"""
import os
import struct
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
os.makedirs("work/test", exist_ok=True)
sys.dont_write_bytecode = True
sys.path[:0] = [os.path.join(ROOT, d) for d in ("sim", "tests", "tools")]

from modscr import *  # noqa: F403,E402

bad = 0


def chk(ok, *w):
    global bad
    print("  ok  " if ok else "  FAIL", *w, flush=True)
    bad += not ok


def dump_words(s):
    a = s.S["dump"] & 0x0FFFFFFF | 0x40000000
    keys = ("state", "done", "total", "ok", "bad", "sec_done", "sec_total", "stop", "kick")
    return dict(zip(keys, (s.e.r32(a + 4 * i) for i in range(len(keys)))))


def open_setup(s):
    s.swipe(360, 120, 360, 360)
    s.tick()
    s.tap(370, 30)
    s.tick(100, 2)


def pic(s, name):
    s.shot(None).save("work/test/dump_%s.png" % name)


# ------------------------------------------------------------------ 1. UI & tabs (CHS and ENG)
print("== 1. UI and tab coordinates (CHS & ENG)")
for lang in ("CHS", "ENG"):
    s = Mod(lang)
    s.swipe(360, 120, 360, 360)
    s.tick()
    chk(s.page() == 0x4000, lang, "page 4000 opened")
    s.tap(70, 30); s.tick()
    chk(s.e.r32(s.S["tab"] & 0x0FFFFFFF | 0x40000000) == 0, lang, "tab 0 unchanged")
    s.tap(170, 30); s.tick()
    chk(s.e.r32(s.S["tab"] & 0x0FFFFFFF | 0x40000000) == 1, lang, "tab 1 unchanged")
    s.tap(270, 30); s.tick()
    chk(s.e.r32(s.S["tab"] & 0x0FFFFFFF | 0x40000000) == 2, lang, "tab 2 unchanged")
    s.tap(370, 30); s.tick(100, 2)
    chk(s.e.r32(s.S["tab"] & 0x0FFFFFFF | 0x40000000) == 3, lang, "tab 3 Setup opened")
    pic(s, lang + "_idle")
    s.tap(670, 30); s.tick()
    chk(s.page() == 0, lang, "close button returns to photo page")

# ------------------------------------------------------------------ 2. Refusals
print("== 2. Precondition refusals")
s = Mod("CHS")
open_setup(s)
checks = [
    ("no_card", lambda: setattr(s, "card", 2), lambda: setattr(s, "card", 1), 1),
    ("low_bat", lambda: s.e.w32(0xC14010C4, 25), lambda: s.e.w32(0xC14010C4, 80), 4),
    ("wifi_on", lambda: setattr(s, "net", 1), lambda: setattr(s, "net", 0), 3),
    ("no_room", lambda: s.e.w32(0xC14010E4, 100000), lambda: s.e.w32(0xC14010E4, 60000000), 6),
    ("saving",  lambda: s.e.w32(s.S["job"] & 0x0FFFFFFF | 0x40000000, 1), lambda: s.e.w32(s.S["job"] & 0x0FFFFFFF | 0x40000000, 0), 5),
]
for name, on, undo, want in checks:
    on()
    s.tick(100, 2)
    r = s.e.call(s.S["dump_refused"])
    s.tap(360, 400)
    s.tick()
    st = dump_words(s)
    chk(r == want and st["state"] == 0 and not s.jobs, "refused", name, "code=%d" % r, st)
    pic(s, "ref_" + name)
    undo()
    s.tick(100, 2)

# ------------------------------------------------------------------ 3. Full backup
print("== 3. Full backup (all partitions + PROBE.LOG)")
s = Mod("CHS")
s.e.max_insn = 800_000_000
open_setup(s)
s.tap(360, 400)
st0 = dump_words(s)
chk(st0["state"] == 1 and len(s.jobs) == 1, "started DUMP_BUSY", st0)
s.work(limit=2)
s.tick(100, 1)
st1 = dump_words(s)
chk(st1["state"] == 1 and st1["done"] >= 1, "in progress after 2 slices", st1)
pic(s, "busy")

# Run to completion (allow up to 500 slices; FIRM is 70.75 MiB = 2264 chunks = ~283 slices)
s.work(limit=600)
s.tick(100, 2)
st2 = dump_words(s)
chk(st2["state"] == 2 and st2["ok"] == 15 and st2["bad"] == 0 and st2["done"] == 16, "completed DUMP_DONE", st2)
pic(s, "done")

expected_sizes = {
    "\\DUMP\\PTBL.BIN":     4096,
    "\\DUMP\\IPL.BIN":      0x100 * 512,
    "\\DUMP\\BOOT.BIN":     0x400 * 512,
    "\\DUMP\\CAMADJ.BIN":   0x200 * 512,
    "\\DUMP\\CAMDEF.BIN":   0x200 * 512,
    "\\DUMP\\USER.BIN":     0x1000 * 512,
    "\\DUMP\\DATA1.BIN":    0x800 * 512,
    "\\DUMP\\DATA2.BIN":    0x800 * 512,
    "\\DUMP\\DATA3.BIN":    0x800 * 512,
    "\\DUMP\\ARM926_1.BIN": 0x1000 * 512,
    "\\DUMP\\ARM926_2.BIN": 0x1000 * 512,
    "\\DUMP\\ARM9.BIN":     0x1000 * 512,
    "\\DUMP\\DEBUG.BIN":    0x5000 * 512,
    "\\DUMP\\DATA0.BIN":    0x5000 * 512,
    "\\DUMP\\FIRM.BIN":     0x23600 * 512,
}
for p, sz in expected_sizes.items():
    chk(p in s.files and len(s.files[p]) == sz, "file", p, len(s.files.get(p, b"")), "==", sz)
chk("\\DUMP\\FIRM2.BIN" not in s.files, "FIRM2 (0 sectors) skipped")
chk(s.files["\\DUMP\\PTBL.BIN"][:4] == b"@PEI", "PTBL header @PEI")
chk(s.files["\\DUMP\\IPL.BIN"][:0x1000] == bytes(s.nand_ipl[:0x1000]), "IPL bytes match")
chk(s.files["\\DUMP\\BOOT.BIN"][:16] == b"BOOT_SIM_HDR\x00\x01\x02\x03", "BOOT head16 matches")
chk(s.files["\\DUMP\\CAMADJ.BIN"][:16] == b"CAMADJ_SIM_56789", "CAMADJ head16 matches")
chk(s.files["\\DUMP\\CAMDEF.BIN"][:16] == b"CAMDEF_SIM_01234", "CAMDEF head16 matches")
chk(s.files["\\DUMP\\FIRM.BIN"][:16] == b"FIRM_MAIN_SIM_00", "FIRM head16 matches")

log_txt = s.files.get("\\DUMP\\PROBE.LOG", b"").decode("ascii", errors="replace")
for sec in ("[ENV]", "[PTBL_RAW]", "[DRIVER_SLOTS]", "[DRIVE_PROBE]", "[PARTITIONS]", "[SUMMARY]"):
    chk(sec in log_txt, "PROBE.LOG has", sec)
chk("FIRM2 drv=0x74 SKIP sectors=0" in log_txt, "PROBE.LOG logs FIRM2 SKIP")
chk("[SUMMARY] ok=15 bad=0" in log_txt, "PROBE.LOG summary ok=15 bad=0")
chk("fw_ver=3.2-" in log_txt, "PROBE.LOG records fw_ver 3.2-*")
print("  PROBE.LOG size:", len(log_txt), "bytes")

# Tap OK button returns to photo page and resets state to IDLE
s.tap(360, 400); s.tick()
chk(s.page() == 0 and dump_words(s)["state"] == 0, "OK button returns home and resets state")

# ------------------------------------------------------------------ 4. Fault injection (BOOT denied, DEBUG single bad sector)
print("== 4. Fault injection: BOOT READ_DENIED & DEBUG single ECC error")
s = Mod("CHS")
s.e.max_insn = 800_000_000
def fail_fn(kind, lba, n):
    if kind == "rd":
        # BOOT spans LBA 0x200..0x5FF
        if lba < 0x600 and lba + n > 0x200:
            return -1
        # DEBUG single bad sector at LBA 0x1605
        if lba <= 0x1605 < lba + n:
            return -100
    return 0
s.nand_fail = fail_fn
open_setup(s)
s.tap(360, 400)
s.work(limit=600)
s.tick(100, 2)
st3 = dump_words(s)
chk(st3["state"] == 3 and st3["ok"] == 13 and st3["bad"] == 2 and st3["done"] == 16, "completed with 2 bad partitions", st3)
pic(s, "fail")
chk("\\DUMP\\BOOT.BIN" not in s.files, "BOOT.BIN not created when READ_DENIED")
dbg = s.files.get("\\DUMP\\DEBUG.BIN", b"")
chk(len(dbg) == 0x5000 * 512, "DEBUG.BIN still full size", len(dbg))
chk(dbg[5 * 512:6 * 512] == b"\xff" * 512, "DEBUG sector 5 filled with 0xFF")
log2 = s.files.get("\\DUMP\\PROBE.LOG", b"").decode("ascii", errors="replace")
chk("BOOT drv=0x66 READ_DENIED" in log2, "PROBE.LOG records BOOT READ_DENIED")
chk("DEBUG drv=0x6B PARTIAL" in log2 and "bad=1" in log2, "PROBE.LOG records DEBUG PARTIAL bad=1")
chk("first_lba=0x000005" in log2 and "e1=0xFFFFFFF6" in log2, "PROBE.LOG records bad sector 5 and driver error 0xFFFFFFF6")
chk("[SUMMARY] ok=13 bad=2" in log2, "PROBE.LOG summary ok=13 bad=2")

# ------------------------------------------------------------------ 5. Mid-dump STOP
print("== 5. Mid-dump STOP button")
s = Mod("CHS")
s.e.max_insn = 800_000_000
open_setup(s)
s.tap(360, 400)
s.work(limit=3)
s.tick(100, 1)
chk(dump_words(s)["state"] == 1, "still busy after 3 slices")
s.tap(360, 400)
s.work(limit=50)
s.tick(100, 2)
st4 = dump_words(s)
chk(st4["state"] == 4, "DUMP_STOPPED after STOP tap", st4)
pic(s, "stopped")
log3 = s.files.get("\\DUMP\\PROBE.LOG", b"").decode("ascii", errors="replace")
chk("[ABORT] reason=STOPPED" in log3, "PROBE.LOG records STOPPED abort")

print("RESULT dump", "FAIL %d" % bad if bad else "all ok")
sys.exit(1 if bad else 0)
