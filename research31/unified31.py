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

# 1. Finalize pure-3.1 ADRP with valid Word-2 32-bit checksum (sum == 0)
adrp31 = bytearray(adrp_31_raw)
assert len(adrp31) == 350692 and adrp31[:4] == b'ADRP' and struct.unpack_from('<I', adrp31, 4)[0] == 350692
adrp31[8:12] = bytes(4)
adrp31[8:12] = pack((-check(adrp31)) & 0xFFFFFFFF)
adrp31 = bytes(adrp31)
assert check(adrp31) == 0, 'ADRP checksum failed'

# 2. Assemble unified pure-3.1 M1PLUS:
#    - 0x00000..0x585FF: 3.1-relocated author main module (audio disabled)
#    - 0x58600..0x75EFF: epoch+wifi-guard extension + overlay guard worker at ext_end
#    - 0x75F00..0xCB8E3: pure-3.1 relocated ADRP (sum == 0)
ext = (EPOCH / 'extension31.partial.raw').read_bytes()
assert sha(ext) == '06df32c132272ae9c1f99faf472eba6cd7ccbc472acef870858bcd797d722a47'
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
