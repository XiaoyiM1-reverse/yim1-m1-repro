"""Build and jointly verify ONE unified pure-3.1 M1PLUS candidate (epoch + wifi-guard + overlay-guard + pure-3.1 ADRP).
Offline simulation only — NOT for flashing until all hardware-readiness gates pass."""
import hashlib, json, struct, sys
from pathlib import Path
from unicorn.arm_const import *

ROOT = Path(__file__).resolve().parents[1]
LAB = ROOT / 'build/lab31'
RETRY = LAB / 'retry-lab'
EPOCH = LAB / 'epoch-experiment'
OUT = LAB / 'unified31'
OUT.mkdir(exist_ok=True)

if not __debug__:
    raise RuntimeError('assertions required')

import epoch_boot31 as eb
from retry_sealed31 import p, segments, trial, sha, image
from joint31 import test, sym, pack, uc
from guard_test31 import cc, src, offset, check
from guard_joint31 import exercise, results as gj_results
from overlay_model31 import model as adrp_31_raw, rows as adrp_rows, pairs as adrp_pairs, base as adrp_base
from overlay_cache31 import run as cache_run
import settings31, task31, playback31, extensionboot31, jobs31, tick31, firstboot31, resume31

# 1. Finalize pure-3.1 ADRP with +4 .rodata fixes and valid Word-2 32-bit checksum (sum == 0)
adrp31 = bytearray(adrp_31_raw)
assert len(adrp31) == 350692 and adrp31[:4] == b'ADRP' and struct.unpack_from('<I', adrp31, 4)[0] == 350692
for va_slot, old_ro, new_ro in [(0x0560eb90, 0x00803b15, 0x00803b19), (0x0560eb98, 0x0082ce11, 0x0082ce15), (0x0560eb9c, 0x00830b25, 0x00830b29)]:
    so = va_slot - adrp_base
    assert struct.unpack_from('<I', adrp31, so)[0] == old_ro, (hex(va_slot), hex(struct.unpack_from('<I', adrp31, so)[0]))
    struct.pack_into('<I', adrp31, so, new_ro)
adrp31[8:12] = bytes(4)
adrp31[8:12] = pack((-check(adrp31)) & 0xFFFFFFFF)
adrp31 = bytes(adrp31)
assert check(adrp31) == 0, 'ADRP checksum failed'

# 2. Assemble unified pure-3.1 M1PLUS:
#    - 0x00000..0x585FF: 3.1-relocated author main module (audio disabled)
#    - 0x58600..0x75EFF: epoch+wifi-guard extension + overlay guard worker at ext_end
#    - 0x75F00..0xCB8E3: pure-3.1 relocated ADRP (sum == 0)
ext = (EPOCH / 'extension31.partial.raw').read_bytes()
new_syms = json.loads((EPOCH / 'extension31.symbols.json').read_text())
start = new_syms['ext_end']
pos = start - 0x15da000
assert pos == 0x58600 + len(ext) and start % 4 == 0

guard_obj = cc.build(
    [str(src / 'guard_worker31.c'), str(src / 'compare_overlay31.c')],
    base=start,
    keep=['checked_worker', 'overlay_equal'],
)
job = guard_obj.sym['checked_worker']
assert start <= job < start + len(guard_obj.data) and not guard_obj.bss[1]
assert pos + len(guard_obj.data) <= offset - 64
remaining = offset - pos - len(guard_obj.data)

buf = bytearray(trial)
# Fix 3.1 +4 .rodata pointers, 0x262AC fail-path cache drop, 0x4008F96C, & 15E118C/15E1F68 patch tables in author main module
for va_slot, old_w, new_w in [
    (0x015da600, 0x00877dc8, 0x00877dcc),  # [0xC09EF75C, 0xC09F075C] pointer table (was NULL!)
    (0x015dc83c, 0x40834674, 0x40834678),  # "3.1-cn " version string uncached write (ARM)
    (0x015dc844, 0x00834674, 0x00834678),  # "3.1-cn " version string (ARM)
    (0x015ec740, 0x00834674, 0x00834678),  # "3.1-cn " version string (Thumb)
    (0x015eb3ac, 0x00833b00, 0x00833b04),  # [0,4,5,6,0,1,2,3] index table (was 52!)
    (0x0160b20c, 0xe3a00fbe, 0xe3a00fab),  # mov r0, #0x2f8 -> mov r0, #0x2ac (0x262AC dcache_drop)
    (0x015dc9dc, 0x4008f9bc, 0x4008f96c),  # 3.1 RAM slot 0x4008F96C (was 3.2 0x4008F9BC)
    (0x0160ca64, 0x00145a04, 0x001459dc),  # 15E118C[8] addr: 3.1 0x1459DC (0x0A00002E)
    (0x0160ca70, 0x00145b2c, 0x00145b04),  # 15E118C[8] dst:  3.1 0x145B04
    (0x0160cb74, 0x00121ad4, 0x00121aa8),  # 15E1F68[1] addr: 3.1 0x121AA8 (0x1BFFFE2B)
    (0x01610174, 0x00183fc4, 0x00183f90),  # 1607CF0[0] addr: 3.1 0x183F90 (0x1BFFFDB3)
    (0x01607bb8, 0x00184ae4, 0x00184ab0),  # 1607CF0 orig [0xC09CCC04] call: 3.1 0x184AB0
    (0x01607dcc, 0x00184ae4, 0x00184ab0),  # 1607CF0 expect [0xC09CCC04]: 3.1 0x184AB0
    (0x01607dd0, 0x00185130, 0x001850fc),  # 1607CF0 expect [0xC09CCC1C]: 3.1 0x1850FC
    (0x015edd9c, 0x00043a40, 0x000439f4),  # file_job callback: 3.1 0x439F4
    (0x015edda4, 0x0007781c, 0x000777cc),  # file_job callback: 3.1 0x777CC
    (0x015edf50, 0x00077a9c, 0x00077a4c),  # file_job callback: 3.1 0x77A4C
    (0x015e9214, 0x0012d834, 0x0012d7fc),  # handler cmp: 3.1 0x12D7FC
    (0x015e9340, 0x00168ea8, 0x00168e70),  # handler cmp: 3.1 0x168E70
    (0x015f942c, 0x0012ca74, 0x0012ca3c),  # handler cmp: 3.1 0x12CA3C
    (0x015f9438, 0x0012d834, 0x0012d7fc),  # handler cmp: 3.1 0x12D7FC
    (0x0160807c, 0x00416b20, 0x00416af8),  # 3.1 0x416AF8
    (0x016086e0, 0x00416b20, 0x00416af8),  # 3.1 0x416AF8
    (0x0160883c, 0x00416b20, 0x00416af8),  # 3.1 0x416AF8
    (0x01608d64, 0x00416b20, 0x00416af8),  # 3.1 0x416AF8
    (0x01608e60, 0x00416b20, 0x00416af8),  # 3.1 0x416AF8
    (0x01608f38, 0x00416b20, 0x00416af8),  # 3.1 0x416AF8
    (0x01609a84, 0x003f9b10, 0x003f9b18),  # 0x1609fb4 range: 3.1 0x3F9B18
    (0x01609a88, 0x003f9cbc, 0x003f9cc4),  # 0x1609fb4 range: 3.1 0x3F9CC4
    (0x01609d58, 0x0043d7fc, 0x0043d7d4),  # .text bound: 3.1 0x43D7D4
    (0x01609f9c, 0x0010f200, 0x0010f1d0),  # 0x1609fb4 target: 3.1 0x10F1D0
    (0x01609fa4, 0x001266c4, 0x0012668c),  # 0x1609fb4 target: 3.1 0x12668C
    (0x01609fa8, 0x00126b00, 0x00126ac8),  # 0x1609fb4 target: 3.1 0x126AC8
    (0x01609fac, 0x000b5428, 0x000b53ec),  # 0x1609fb4 target: 3.1 0x0B53EC
    (0x015e0a00, 0xc15149d4, 0xc15149c8),  # RAM -12: 3.1 0xC15149C8
    (0x015ef2a8, 0xc151482c, 0xc1514820),  # RAM -12: 3.1 0xC1514820
    (0x015f9804, 0xc151482c, 0xc1514820),  # RAM -12: 3.1 0xC1514820
    # Firmware Info page draw (0x00178E20 -> 0x00178DE8) & "切换新UI" button
    (0x015e8d58, 0xe3a01ee2, 0xe244195e),  # sub r1, r4, #0x178000 (was mov r1, #0xe20)
    (0x015e8d5c, 0xe381195e, 0xe2411c0d),  # sub r1, r1, #0xd00 (was orr r1, #0x178000)
    (0x015e8dd8, 0xe1540001, 0xe35100e8),  # cmp r1, #0xe8 (was cmp r4, r1)
    (0x015e90d4, 0xe3a00ee2, 0xe244095e),  # sub r0, r4, #0x178000 (was mov r0, #0xe20)
    (0x015e90d8, 0xe380095e, 0xe2400c0d),  # sub r0, r0, #0xd00 (was orr r0, #0x178000)
    (0x015e90dc, 0xe1540000, 0xe35000e8),  # cmp r0, #0xe8 (was cmp r4, r0)
    # 0x015E9244 OSD / UI page handler dispatcher (6 missed 3.2-cn literals)
    (0x015e931c, 0x00131868, 0x00131830),  # handler cmp: 3.1 0x131830
    (0x015e9320, 0x001491a0, 0x00149168),  # handler cmp: 3.1 0x149168
    (0x015e9334, 0x001490d8, 0x001490a0),  # handler cmp: 3.1 0x1490A0
    (0x015e9338, 0x0013982c, 0x00139808),  # handler cmp: 3.1 0x139808
    (0x015e933c, 0x00139db0, 0x00139d90),  # handler cmp: 3.1 0x139D90
    (0x015e9344, 0x00168c78, 0x00168c3c),  # handler cmp: 3.1 0x168C3C
    # Version string check "3.2-" -> "3.1-" so "3.1-cn" becomes "3.1+"
    (0x015dc840, 0x2d322e33, 0x2d312e33),  # "3.2-" -> "3.1-"
    # Live Photo uncached .text buffer-base literal (0x4008F9BC -> 0x4008F96C x4)
    (0x015e267c, 0x4008f9bc, 0x4008f96c),  # Live Photo RAM switch wait/verify
    (0x015e28a0, 0x4008f9bc, 0x4008f96c),  # Live Photo capture active check
    (0x015e2ebc, 0x4008f9bc, 0x4008f96c),  # Live Photo buffer addr calc #1
    (0x015e2f04, 0x4008f9bc, 0x4008f96c),  # Live Photo buffer addr calc #2
    # 0x015DC9EC pre-check, ARM trampolines, and watchdog/stack bounds
    (0x015dcab4, 0x4007d564, 0x4007d520),  # 0x015DC9EC uncached opcode check: 3.1 0x4007D520
    (0x015dcac0, 0x0091bc5c, 0x0091bc60),  # 0x015DC9EC task name rodata (+4): 3.1 0x0091BC60
    (0x015db45c, 0xebaef638, 0xebaef628),  # bl give_sem: 3.1 0x00198D04
    (0x015db574, 0xe28eee3b, 0xe28eefd9),  # add lr, lr, #0x364 (3.1 0x0001F364)
    (0x01609fa0, 0x00110420, 0x001103f0),  # 0x1609fb4 range end #1: 3.1 0x1103F0
    (0x01609fb0, 0x000b56dc, 0x000b56a0),  # 0x1609fb4 range end #3: 3.1 0x0B56A0
    (0x0160b028, 0xebae2def, 0xebae2ddf),  # bl dly_tsk: 3.1 0x001967AC
    # SD-format M1PLUS.BIN preservation file I/O
    (0x015eddfc, 0xebac0a33, 0xebac0a27),  # bl file_open: 3.1 0x000F06A0
    (0x015ede0c, 0xeba8b398, 0xeba8b385),  # bl file_size: 3.1 0x0001AC28
    (0x015ede28, 0xeba8b39f, 0xeba8b38c),  # bl file_read: 3.1 0x0001AC60
    (0x015ede50, 0xeba8b379, 0xeba8b366),  # bl file_close: 3.1 0x0001ABF0
    (0x015edf54, 0x0017a428, 0x0017a3f4),  # THM@0x15EDECE blx r1: 3.1 0x0017A3F4
    (0x015edf98, 0xeba8ec4c, 0xeba8ec39),  # bl whole_file: 3.1 0x00029084
    (0x015edfb0, 0xeba8dd4c, 0xeba8dd39),  # bl file_delete: 3.1 0x0002549C
    # 0x015DFA60/64 burst_v sound address: 3.2 0x00016448 -> 3.1 0x000163F0
    (0x015dfa60, 0xe3a00048, 0xe3a00b58),  # mov r0, #0x16000
    (0x015dfa64, 0xe3800b59, 0xe3800e3f),  # orr r0, r0, #0x3f0
]:
    so = va_slot - 0x015da000
    assert struct.unpack_from('<I', buf, so)[0] == old_w, (hex(va_slot), hex(struct.unpack_from('<I', buf, so)[0]))
    struct.pack_into('<I', buf, so, new_w)

# Restore ALL 11 flag=1 runtime binary patches in 0x01610B8C (wiped to NOP by strict31.py), relocated to 3.1-cn:
#   - [1] 0x076428: rsb r0, r7, #1
#   - [2] 0x079364 (127w): playback fast-decode with all 11 internal BLs relocated to 3.1-cn
#   - [3..6] 0x0796A4, 0x0797D0, 0x07A084, 0x07B83C: branch redirects to 0x079364 / 0x079690
#   - [9,10,11,13,14] 0x08F96C, 0x090878, 0x09118C, 0x09D508, 0x09F358: Live Photo DRAM ceiling 0x1D54E400 -> 0x1D203C00
_orig_32p = (ROOT / 'out/7_3.2+增强版/M1PLUS.BIN').read_bytes()
_rec2_bl31 = {
    0x008: 0x0c601c, 0x014: 0x0f0ec8, 0x028: 0x076b18, 0x064: 0x0f1b74,
    0x078: 0x0f1054, 0x07c: 0x0fd998, 0x090: 0x0f1fd0, 0x09c: 0x0f1ec8,
    0x0b4: 0x2832a4, 0x108: 0x076938, 0x114: 0x0c601c,
}
_rec_single31 = {
    1:  (0x076428, 0xe3a00000, 0xe2670001),
    3:  (0x0796a4, 0xeb01325c, 0xebffff2e),  # bl 0x079364
    4:  (0x0797d0, 0xebfffee3, 0xebffffae),  # bl 0x079690
    5:  (0x07a084, 0xeb012fe4, 0xebfffcb6),  # bl 0x079364
    6:  (0x07b83c, 0xebfff6c8, 0xebfff793),  # bl 0x079690
    9:  (0x08f96c, 0x1d54e400, 0x1d203c00),  # Live Photo RING ceiling
    10: (0x090878, 0x1d54e400, 0x1d203c00),  # Live Photo RING ceiling
    11: (0x09118c, 0x07553900, 0x07480f00),  # Live Photo RING >> 2
    13: (0x09d508, 0x07553900, 0x07480f00),  # Live Photo RING >> 2
    14: (0x09f358, 0x07553900, 0x07480f00),  # Live Photo RING >> 2
}
_p_off = 0x01610b8c - 0x015da000
_p_idx = 0
_restored_f1 = 0
while True:
    _hdr, _n = struct.unpack_from('<II', buf, _p_off)
    if _hdr == 0:
        break
    _va31, _flag = _hdr & ~3, _hdr & 3
    _arr2_off = _p_off + 8 + 4 * _n
    if _flag == 1:
        if _p_idx == 2:
            assert _va31 == 0x079364 and _n == 127
            _orig_arr2 = bytearray(_orig_32p[_arr2_off : _arr2_off + 4 * _n])
            for _boff, _tgt31 in _rec2_bl31.items():
                _w0 = struct.unpack_from('<I', _orig_arr2, _boff)[0]
                assert (_w0 & 0x0f000000) == 0x0b000000, hex(_boff)
                _bl31 = 0xeb000000 | (((_tgt31 - (0x079364 + _boff) - 8) >> 2) & 0xffffff)
                struct.pack_into('<I', _orig_arr2, _boff, _bl31)
            buf[_arr2_off : _arr2_off + 4 * _n] = _orig_arr2
            _restored_f1 += 1
        else:
            _exp_va, _exp_old, _new_w = _rec_single31[_p_idx]
            assert _va31 == _exp_va and _n == 1
            assert struct.unpack_from('<I', buf, _p_off + 8)[0] == _exp_old
            assert struct.unpack_from('<I', buf, _arr2_off)[0] == _exp_old
            struct.pack_into('<I', buf, _arr2_off, _new_w)
            _restored_f1 += 1
    _p_off += 8 + 8 * _n
    _p_idx += 1
assert _restored_f1 == 11, _restored_f1
buf[0x58600:0x75f00] = ext.ljust(0x1d900, b'\0')
for off_slot, name in [(0x27fc, 'enter'), (0x27f4, 'draw'), (0x27f8, 'msg'), (0x2800, 'exit')]:
    k = 'ext_4004_' + name
    buf[off_slot:off_slot + 4] = pack(new_syms[k])
assert buf[0x1d864:0x1d868] == pack(0x15f7a35) and buf[0x1db22:0x1db28] == bytes.fromhex('0020786205a8')
buf[pos:pos + len(guard_obj.data)] = guard_obj.data
buf[0x1d864:0x1d868] = pack(job)
buf[0x1db22:0x1db24] = b'\x06\x20'
buf[offset:] = adrp31
buf[20:24] = bytes(4)
buf[20:24] = pack((-check(buf)) & 0xFFFFFFFF)
unified = bytes(buf)

# Strict static invariants
assert len(unified) == 833764 == 0xcb8e4 <= 0xfd000
assert check(unified) == 0 and check(unified[offset:]) == 0
assert unified[:4] == b'M1PL' and struct.unpack_from('<I', unified, 24)[0] == 0x314c3133  # "31L1"
entry = struct.unpack_from('<I', unified, 16)[0]
assert unified[entry - 0xc15da000 - 4:entry - 0xc15da000] == b'3-f3'
assert all(unified[a - 0x15da000:a - 0x15da000 + 4] == pack(0xe12fff1e) for a in (0x15dfa84, 0x15e053c))
(OUT / 'M1PLUS-31.NOT-FOR-FLASH.bin').write_bytes(unified)
print('Unified pure-3.1 M1PLUS built:', sha(unified), 'ADRP31:', sha(adrp31), 'remaining:', remaining)

# 3. Verify ALL 28 ADRP dispatch trampolines & 5 arithmetic pairs point to 3.1 targets
u_chk = uc.Uc(uc.UC_ARCH_ARM, uc.UC_MODE_ARM)
u_chk.ctl_set_cpu_model(UC_CPU_ARM_946)
u_chk.mem_map(adrp_base, 0x56000)
u_chk.mem_write(adrp_base, adrp31)
u_chk.mem_protect(adrp_base, 0x56000, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
u_chk.mem_map(0, 0x440000, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
for row in adrp_rows:
    pc = int(row['pc'], 16)
    dest = int(row['candidate'], 16)
    u_chk.emu_start(pc, dest, count=1)
    assert u_chk.reg_read(UC_ARM_REG_PC) == dest
for s_pc, e_pc, reg, _, new_val in adrp_pairs:
    u_chk.emu_start(s_pc, e_pc + 4, count=(e_pc - s_pc) // 4 + 1)
    assert u_chk.reg_read(UC_ARM_REG_R0 + reg) == new_val
print('ADRP pure-3.1 dispatch (28) + arithmetic (5): 100% VERIFIED')

# 4. Run all 7 boot/regression paths on the unified candidate
syms = json.loads((RETRY / 'symbols.json').read_text())
sym.update(new_syms)
(OUT / 'init31.json').write_bytes((LAB / 'init31.json').read_bytes())
for unit in (settings31, task31, playback31, extensionboot31, jobs31, tick31, firstboot31, resume31):
    unit.d = OUT

ref_suite = json.loads((LAB / 'suite31.json').read_bytes())
paths_ok = {}
for key, fn in [
    ('settings', settings31.settings),
    ('worker', task31.worker),
    ('playback', eb.run),
    ('bad-initializer', lambda u, v: firstboot31.run(u, v, True)),
    ('timeout', lambda u, v: extensionboot31.check(u, v, True)),
    ('old', None),
    ('tail-corrupt', None),
]:
    eb.cut = 0
    eb.delayed = False
    events = test('valid' if fn else key, fn, module=unified, decoded=segments, loader_symbols=syms)
    assert events == ref_suite['events'][key], key
    paths_ok[key] = len(events)
print('7/7 regression paths PASSED:', paths_ok)

# 5. Overlay guard pairing tests: old (3), mixed-with-3.2-ADRP (5), matching-pure-3.1-ADRP (0)
mixed_32 = bytearray(unified[:offset] + trial[offset:])
mixed_32[20:24] = bytes(4)
mixed_32[20:24] = pack((-check(mixed_32)) & 0xFFFFFFFF)
mixed_32 = bytes(mixed_32)
assert check(mixed_32) == 0 and mixed_32[:32] == unified[:32] and mixed_32[offset:] != unified[offset:]
gj_results.clear()
seq = [('old', bytes(eb.mod), 3), ('mixed-32-adrp', mixed_32, 5), ('match-31-adrp', unified, 0)]
def pairing(u, events):
    exercise(u, events, resident=unified, posted=job, scenarios=seq)
    assert u.mem_read(0x55f0000, len(unified) - offset) == adrp31
test('valid', pairing, module=unified, decoded=segments, loader_symbols=syms)
assert [gj_results[k]['status'][-1] for k, _, _ in seq] == [3, 5, 0]
print('3/3 overlay guard pairing tests PASSED:', {k: gj_results[k]['status'][-1] for k, _, _ in seq})

# 6. All 8 UI epoch preemption interleavings on the unified candidate
expected_cuts = eb.cuts.copy()
eb.cuts.clear()
eb.delayed = True
for case in expected_cuts:
    eb.choice = case['choice']
    eb.cut = int(case['pc'], 16)
    try:
        test('valid', eb.run, module=unified, decoded=segments, loader_symbols=syms)
    except eb.Observed:
        continue
    raise AssertionError('missing preemption')
assert len(expected_cuts) == 8 and eb.cuts == expected_cuts
print('8/8 UI epoch preemption interleavings PASSED')

# 7. Full ADRP init continuation (0x55F6310 -> 0x37FCC -> 0x215EB0 -> 0x55F6728) on the UNIFIED candidate!
ref37 = json.loads((RETRY / 'service-complete31.json').read_bytes())
ref21 = json.loads((RETRY / 'service-215eb0-31.json').read_bytes())
MMIO_PAGES = (0x30001000, 0x30002000, 0x30100000, 0x30190000, 0x30191000, 0x30192000)
ALLOWED_21 = ((0xc09cffcc, 0xc09cffcf), (0xc14c4db6, 0xc14c4db9), (0xc15719a8, 0xc15719b3), (0xc15719e0, 0xc15719e3), (0xc15736b0, 0xc157374f), (0xc1573aac, 0xc1573ad7))
FB_BASE = 0x463be000; FB_SIZE = 0x158000
adrp_init_rows = []
prefix = {}
def in_ranges(addr, n, ranges):
    return any(lo <= addr and addr + n - 1 <= hi for lo, hi in ranges)
def trace_adrp(u, stack, hardware, writes):
    src_b = 0x45545000; length = 0x4000
    u.mem_map(src_b, length, uc.UC_PROT_READ); u.mem_write(src_b, bytes(range(256)) * 64)
    u.mem_map(FB_BASE, FB_SIZE); u.mem_write(FB_BASE, bytes(FB_SIZE))
    u.emu_start(0x55f6310, 0x37fcc, count=9000000)
    assert u.reg_read(UC_ARM_REG_PC) == 0x37fcc and u.reg_read(UC_ARM_REG_LR) == 0x55f63a4 and u.reg_read(UC_ARM_REG_SP) == stack - 232
    ctx = u.context_save(); obj = stack - 196; sp = stack - 232; initial = bytes(u.mem_read(stack - 3584, 3584))
    addr37 = 0xc14010f4; prior37 = bytes(u.mem_read(addr37, 4)); assert prior37 == bytes(4)
    phase = ['init']; regs = {}; io = []; writes37 = []; writes21 = []; fb_writes = [0]; kcalls = []
    def mk_mmio(base_a):
        def mr(u, o, n, _):
            a = base_a + o; v = regs.get(a, 0); io.append(['r', hex(a), n, v]); return v
        def mw(u, o, n, v, _):
            a = base_a + o; regs[a] = v; io.append(['w', hex(a), n, v])
        return mr, mw
    for mb in MMIO_PAGES:
        mr, mw = mk_mmio(mb); u.mmio_map(mb, 4096, mr, None, mw, None)
    def permitted(addr, n, value):
        if phase[0] == '37fcc':
            if addr == addr37 and n == 4: writes37.append([hex(addr), n, value]); return True
            if 0x30190000 <= addr < 0x30191000 and n == 4: return True
            return False
        if phase[0] == '215eb0':
            if any(mb <= addr < mb + 4096 for mb in MMIO_PAGES): return True
            if in_ranges(addr, n, ALLOWED_21): writes21.append([hex(addr), n, value]); return True
            return False
        if phase[0] == 'post215':
            if FB_BASE <= addr and addr + n <= FB_BASE + FB_SIZE: fb_writes[0] += 1; return True
            return False
        return False
    u.lab_service_write = permitted
    saved_21 = {lo: bytes(u.mem_read(lo, hi - lo + 1)) for lo, hi in ALLOWED_21}
    def halt(u, pc, n, _): u.emu_stop()
    for r37, r21 in zip(ref37['rows'], ref21['rows']):
        u.context_restore(ctx); u.mem_write(stack - 3584, initial); u.mem_write(addr37, prior37)
        for lo, sb in saved_21.items(): u.mem_write(lo, sb)
        u.mem_write(FB_BASE, bytes(FB_SIZE))
        regs.clear(); regs[0x30190004] = r37['word']; io.clear(); writes37.clear(); writes21.clear(); fb_writes[0] = 0; kcalls.clear()
        phase[0] = '37fcc'
        tk = u.hook_add(uc.UC_HOOK_CODE, halt, begin=0x55f63a4, end=0x55f63a4)
        u.emu_start(0x37fcc, 0x55f63a4, count=50000); u.hook_del(tk)
        assert u.reg_read(UC_ARM_REG_PC) == 0x55f63a4 and u.reg_read(UC_ARM_REG_R0) == 0
        assert [[k, hex(int(a, 16) - 0x30190000), v] for k, a, _, v in io] == r37['trace'] and writes37 == r37['writes']
        phase[0] = 'handoff'
        original = bytes(u.mem_read(obj, 160))
        tk = u.hook_add(uc.UC_HOOK_CODE, halt, begin=0x215eb0, end=0x215eb0)
        u.emu_start(0x55f63a4, 0x215eb0, count=24); u.hook_del(tk)
        assert u.reg_read(UC_ARM_REG_PC) == 0x215eb0 and u.reg_read(UC_ARM_REG_LR) == 0x55f63c4 and u.reg_read(UC_ARM_REG_R0) == obj
        desc = bytes(u.mem_read(obj, 160)); assert desc == struct.pack('<4I', *[0x18ef800] * 4) + original[16:]
        phase[0] = '215eb0'; io.clear()
        tk = u.hook_add(uc.UC_HOOK_CODE, halt, begin=0x55f63c4, end=0x55f63c4)
        u.emu_start(0x215eb0, 0x55f63c4, count=200000); u.hook_del(tk)
        assert u.reg_read(UC_ARM_REG_PC) == 0x55f63c4 and u.reg_read(UC_ARM_REG_R0) == 0
        assert io == r21['trace'] and writes21 == r21['writes'] and bytes(u.mem_read(obj, 160)) == desc
        phase[0] = 'post215'
        def watch_k(u, pc, n, _):
            r0, r1 = u.reg_read(UC_ARM_REG_R0), u.reg_read(UC_ARM_REG_R1)
            if pc in (0x55f6618, 0x55f6664, 0x55f66a4):
                kcalls.append(['cre_tsk', hex(struct.unpack('<I', u.mem_read(r0 + 8, 4))[0])])
            elif pc in (0x55f6700, 0x55f6710, 0x55f671c):
                kcalls.append(['sta_tsk', r0, r1])
        kh = [u.hook_add(uc.UC_HOOK_CODE, watch_k, begin=a, end=a) for a in (0x55f6618, 0x55f6664, 0x55f66a4, 0x55f6700, 0x55f6710, 0x55f671c)]
        tk = u.hook_add(uc.UC_HOOK_CODE, halt, begin=0x55f6728, end=0x55f6728)
        u.emu_start(0x55f63c4, 0x55f6728, count=20000000)
        u.hook_del(tk)
        for h in kh: u.hook_del(h)
        assert u.reg_read(UC_ARM_REG_PC) == 0x55f6728 and u.reg_read(UC_ARM_REG_SP) == stack - 36 and u.reg_read(UC_ARM_REG_R0) == 0
        assert kcalls[:3] == [['cre_tsk', '0x55f1068'], ['cre_tsk', '0x55f14b8'], ['cre_tsk', '0x55f2e7c']]
        assert len(kcalls) == 6 and all(c[0] == 'sta_tsk' and c[1] > 0 and c[2] == 0 for c in kcalls[3:])
        adrp_init_rows.append(dict(word=r37['word'], mmio215=len(io), writes215=len(writes21), fb_writes=fb_writes[0], kcalls=kcalls))
    del u.lab_service_write

# Guarded cache + ADRP init continuation using the UNIFIED candidate's guard worker (`job`)
def run_unified_adrp(u, events):
    exercise(u, events, resident=unified, posted=job, scenarios=[('retry', unified, 0)])
    # Now continue from 0x15f783e with cache_run's exact checks? Let's call cache_run directly with patched posted=job!
    pass

# Patch guard_joint31.worker default for overlay_cache31.run to use `job`
import overlay_cache31 as oc
orig_exercise = oc.exercise
def exercise_unified(u, events, *, resident=unified, scenarios=None):
    return orig_exercise(u, events, resident=resident, posted=job, scenarios=scenarios)
oc.exercise = exercise_unified
try:
    def observe_adrp(u, events):
        cache_run(u, events, resident=unified, firmware=image, output=prefix, after_clock=trace_adrp)
    test('valid', observe_adrp, module=unified, decoded=segments, loader_symbols=syms)
finally:
    oc.exercise = orig_exercise

assert len(adrp_init_rows) == 16 and prefix['module'] == sha(unified) and prefix['firmware'] == sha(image)
print('16/16 UNIFIED ADRP INIT CONTINUATION PASSED (0x55F6310 -> 0x37FCC -> 0x215EB0 -> 0x55F6728)!')

report = dict(
    firmware=sha(image),
    module=sha(unified),
    adrp31=sha(adrp31),
    guard_worker=hex(job),
    guard_sha256=sha(guard_obj.data),
    remaining_ext_bytes=remaining,
    adrp_trampolines=len(adrp_rows),
    adrp_arith_pairs=len(adrp_pairs),
    regression_paths=paths_ok,
    pairing={k: gj_results[k]['status'][-1] for k, _, _ in seq},
    epoch_preempt_count=len(expected_cuts),
    adrp_init_cases=len(adrp_init_rows),
    scope='UNIFIED pure-3.1 candidate (retry-lab firmware + epoch/wifi-guard ext + overlay-guard + checksummed pure-3.1 ADRP); offline simulation only',
)
(OUT / 'unified31.json').write_text(json.dumps(report, indent=2))
print('ALL UNIFIED PURE-3.1 CHECKS PASSED!', json.dumps(report, indent=2))
