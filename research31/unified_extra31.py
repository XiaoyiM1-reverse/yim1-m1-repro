"""Extra hardware-readiness checks on the SINGLE unified pure-3.1 pair:
  1. 6 Wi-Fi handoff guard scenarios on unified M1PLUS (7bf62a88...)
  2. 16 USB 4x4 cross-mode transitions on unified M1PLUS (7bf62a88...)
  3. 3.1-cn software .data suspend decoder (0x323928) on 3.1-l1 .data stream
"""
import json, struct, sys
from pathlib import Path
from unicorn.arm_const import *

ROOT = Path(__file__).resolve().parents[1]
LAB = ROOT / 'build/lab31'
RETRY = LAB / 'retry-lab'
EPOCH = LAB / 'epoch-experiment'
OUT = LAB / 'unified31'

if not __debug__:
    raise RuntimeError('assertions required')

from retry_sealed31 import p, segments, sha, image
from joint31 import test, sym, pack, uc
import playback31, extensionboot31, jobs31, tick31

unified = (OUT / 'M1PLUS-31.NOT-FOR-FLASH.bin').read_bytes()
urep = json.loads((OUT / 'unified31.json').read_text())
assert sha(image) == urep['firmware'] and sha(unified) == urep['module']

syms = json.loads((RETRY / 'symbols.json').read_text())
new_syms = json.loads((EPOCH / 'extension31.symbols.json').read_text())
sym.update(new_syms)
for unit in (playback31, extensionboot31, jobs31, tick31):
    unit.d = OUT

# 1. 6 Wi-Fi handoff guard scenarios on unified M1PLUS
wifi_results = {}
for scenario in ('busy', 'page', 'mode', 'replacement', 'other-id', 'negative'):
    def observe_wifi(u, events, scen=scenario):
        state = 0xc1434550; page = 0xc09bc0dc; steps = []; waiting = False
        def rd(a): return int.from_bytes(u.mem_read(a, 4), 'little')
        def force(u, pc, n, _):
            nonlocal waiting
            if pc == sym['dev_wifi_force_stop']:
                assert not waiting; waiting = True; u.mem_write(state, pack(2)); return
            if not waiting: return
            assert not rd(sym['dev_keep_wifi']); u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))
        def delay(t):
            if not waiting: return
            assert t == 250; u.mem_write(state, pack(2 if scen == 'busy' else 0))
            if scen == 'page': u.mem_write(page, pack(0))
            if scen == 'replacement':
                u.mem_write(0x1d01000, pack(0x4004)); u.mem_write(page, pack(0x1d01000))
            if scen == 'other-id': u.mem_write(0x1d00000, pack(0xa00))
            if scen == 'negative': u.mem_write(state, pack(0xffffffff))
            if scen == 'mode': u.mem_write(sym['g_pb_mode'], pack(0))
        def boundary(name):
            if name in ('scan', 'enter'):
                assert not waiting and rd(state) == 0; steps.append(name)
        def retry(name, tap, x):
            nonlocal waiting
            assert waiting and len(steps) == (0 if name == 'scan' else 1)
            assert rd(sym['g_pb_mode']) == (0 if scen == 'mode' else 1)
            u.mem_write(0x1d00000, pack(0x4004))
            waiting = False; u.mem_write(page, pack(0x1d00000)); u.mem_write(sym['g_pb_mode'], pack(1))
            u.mem_write(state, pack(0)); u.lab_ms += 500
            u.hook_del(handle); tap(0x400d1, x, 390); assert steps[-1] == name
            install()
        def install():
            nonlocal handle
            handle = u.hook_add(uc.UC_HOOK_CODE, force, begin=sym['dev_wifi_force_stop'], end=sym['dev_wifi_force_stop'])
        handle = None; install()
        for pc in (0x1639b0, 0x1625dc):
            u.hook_add(uc.UC_HOOK_CODE, force, begin=pc, end=pc)
        u.lab_retry_tap = retry; u.lab_delay_observer = delay; u.lab_transfer_observer = boundary
        def install_epoch(invoke, draw, plane, size):
            slot = 0xc1417dcc; u.mem_write(slot, bytes(24)); u.mem_write(0xc140e558, pack(33)); u.lab_native_request = True
            u.mmio_map(0x22810000, 4096, lambda u, o, n, _: 0, None, None, None)
            u.mem_map(0x42ef4000, 12 * 0x64800)
            def kret(u, pc, n, _):
                u.reg_write(UC_ARM_REG_R0, 0); u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))
            for h in (0x198e8c, 0x198d04, 0x28620, 0x321ff0):
                u.hook_add(uc.UC_HOOK_CODE, kret, begin=h, end=h)
            u.lab_consume = lambda label, inv: inv(0x5a42c, 0)
        u.lab_native_epoch = install_epoch
        playback31.playback(u, events); assert steps == ['scan', 'enter']; wifi_results[scen] = steps
    test('valid', observe_wifi, module=unified, decoded=segments, loader_symbols=syms)
print('6/6 Wi-Fi handoff guard scenarios PASSED:', wifi_results)

# 2. 16 USB 4x4 cross-mode transitions on unified M1PLUS
fw_modes = [4, 8, 5, 13]
usb_transitions = []
def observe_usb(u, events):
    jobs31.jobs(u, events)
    cur = 0xc146184c; want = sym['g_uvc_want']; mode = sym['dev_usb_mode']; log = []
    def rd(a): return int.from_bytes(u.mem_read(a, 4), 'little')
    def intercept(u, a, n, _):
        arg = u.reg_read(UC_ARM_REG_R0); assert rd(want) == 0
        if a == 0x159ac: log.append('encoder-stop')
        elif a == sym['stop_result31']:
            assert arg == rd(cur) and arg in fw_modes; log.append(['stop', arg]); u.mem_write(cur, pack(0))
        else:
            assert arg == fw_modes[rd(mode)] and not rd(cur); log.append(['open', arg]); u.mem_write(cur, pack(arg))
        u.reg_write(UC_ARM_REG_R0, 0); u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))
    for pc in (0x159ac, sym['stop_result31'], 0xb4cc4):
        u.hook_add(uc.UC_HOOK_CODE, intercept, begin=pc, end=pc)
    u.lab_delay_observer = lambda t: log.append(t)
    def invoke(name, expected, pending):
        log.clear(); u.reg_write(UC_ARM_REG_LR, 0x1f10000)
        u.emu_start(sym[name], 0x1f10000, count=350000)
        assert u.reg_read(UC_ARM_REG_PC) == 0x1f10000 and u.reg_read(UC_ARM_REG_SP) == 0x1f00000
        assert log == expected and rd(want) == pending, (name, log, expected, rd(want))
    def stop_seq(n): return (['encoder-stop', 50] if n == 8 else []) + [['stop', n]]
    def verify_usb(n):
        assert rd(cur) == rd(sym['g_usb_nb_mode']) == n and rd(sym['g_uvc_nonblock']) == int(bool(n))
        assert u.mem_read(0xc14c76d7, 1)[0] == int(bool(n))
        if n:
            for addr in [0xc14619e0, 0xc1461b6c]:
                assert u.mem_read(addr, 24) == bytes([12, 3]) + 'YI-M1'.encode('utf-16le') + bytes(12)
    plug = 'dev_usb_plug_hook'; unplug = 'dev_usb_unplug_hook'; tick = 'ext_tick'
    for i, old in enumerate(fw_modes):
        for j, new in enumerate(fw_modes):
            u.mem_write(mode, pack(i)); invoke(plug, [], 1); invoke(tick, [['open', old]], 0); verify_usb(old)
            u.mem_write(mode, pack(j)); u.mem_write(want, pack(3)); invoke(tick, stop_seq(old) + [100, ['open', new]], 0); verify_usb(new)
            usb_transitions.append([i, j, log.copy()]); invoke(unplug, [], 2); invoke(tick, stop_seq(new), 0); verify_usb(0)
            invoke(plug, [], 1); invoke(unplug, [], 2); invoke(tick, [], 0); verify_usb(0)
test('valid', observe_usb, module=unified, decoded=segments, loader_symbols=syms)
assert len(usb_transitions) == 16
print('16/16 USB 4x4 cross-mode transitions PASSED')

# 3. 3.1-cn software .data suspend decoder (0x323928) on 3.1-l1's own .data stream
sys.path.insert(0, str(ROOT / 'tools'))
import m1codec as mc
fc = mc.Firmware(image)
main_body = bytes(fc.rec('MAIN').body)
data_off = 0x6ea800
data_clen = struct.unpack_from('<I', main_body, 0x1270)[0]
data_size = struct.unpack_from('<I', main_body, 0x1398)[0]
data_stream = main_body[data_off:data_off + data_clen]
expected_data = (LAB / 'data31.raw').read_bytes()[:data_size]

u_dec = uc.Uc(uc.UC_ARCH_ARM, uc.UC_MODE_ARM)
u_dec.ctl_set_cpu_model(UC_CPU_ARM_946)
u_dec.mem_map(0, 0xA00000, 5)
for va, seg_buf in segments:
    if va < 0xA00000:
        u_dec.mem_write(va, seg_buf)
u_dec.mem_map(0x2000000, 0x100000)
src_va = 0x2010000; dst_va = 0x2040000; sp_va = 0x2008000; end_va = 0x2009000
u_dec.mem_write(src_va, data_stream)
u_dec.reg_write(UC_ARM_REG_SP, sp_va); u_dec.reg_write(UC_ARM_REG_LR, end_va)
u_dec.reg_write(UC_ARM_REG_R0, dst_va); u_dec.reg_write(UC_ARM_REG_R1, src_va)
u_dec.reg_write(UC_ARM_REG_R2, data_clen)
u_dec.emu_start(0x323928, end_va, count=60000000)
assert u_dec.reg_read(UC_ARM_REG_PC) == end_va and u_dec.reg_read(UC_ARM_REG_SP) == sp_va
ret_n = u_dec.reg_read(UC_ARM_REG_R0)
assert ret_n - data_size in (0, 1), (hex(ret_n), hex(data_size))
got_data = bytes(u_dec.mem_read(dst_va, data_size))
assert got_data == expected_data, '0x323928 suspend decode mismatch'
print('3.1-cn .data suspend decoder (0x323928) PASSED:', hex(data_size), 'bytes exact match')

extra_rep = dict(
    firmware=sha(image),
    module=sha(unified),
    wifi_guard_cases=wifi_results,
    usb_transitions=len(usb_transitions),
    suspend_decoder=dict(entry='0x323928', clen=data_clen, size=data_size, sha256=sha(got_data)),
    scope='unified pure-3.1 pair: 6 Wi-Fi guard + 16 USB 4x4 transitions + real 3.1-cn .data suspend decoder',
)
(OUT / 'unified-extra31.json').write_text(json.dumps(extra_rep, indent=2))
print('ALL EXTRA UNIFIED CHECKS PASSED!')
