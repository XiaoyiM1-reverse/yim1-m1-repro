"""Run real 3.1-cn second-stage IPL boot check on retry-lab/31-l1.NOT-FOR-FLASH.img."""
import hashlib, json, os, struct, sys, tempfile, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'build/py31'), str(ROOT / 'tools')]
import bulk, m1codec as mc, iplemu as I

if not __debug__:
    raise RuntimeError('assertions required')

STOCK_ZIP = Path(sys.argv[1]).resolve(strict=True)
LAB = ROOT / 'build/lab31'
RETRY = LAB / 'retry-lab'
CAND_PATH = RETRY / '31-l1.NOT-FOR-FLASH.img'
cand = CAND_PATH.read_bytes()

with zipfile.ZipFile(STOCK_ZIP) as z:
    names = [n for n in z.namelist() if n.endswith('/firmware.bin') or n == 'firmware.bin']
    assert len(names) == 1, names
    stock = z.read(names[0])

assert mc.sha256(stock) == '97dfa394efc91f8643c3b1a0673be2dd96590754b29080ce60d3498ebe3d15be'
fc = mc.Firmware(cand)
fs = mc.Firmware(stock)
assert len(cand) == len(stock) == 11704832
assert all(a == b for _, a, b in fc.check()), 'SUM mismatch'
assert fc.rec('ND1').body == fs.rec('ND1').body
assert fc.rec('IPL').body == fs.rec('IPL').body
assert fc.rec('PTBL').body == fs.rec('PTBL').body
assert fc.rec('MAIN').body[:0x2000] == fs.rec('MAIN').body[:0x2000]

main_body = bytes(fc.rec('MAIN').body)
ipl_body = bytes(fc.rec('IPL').body)
ptbl_body = bytes(fc.rec('PTBL').body)

def u32(off):
    return struct.unpack_from('<I', main_body, off)[0]

segs = [
    ('text',   0x2000,   u32(0x1228), u32(0x1100), u32(0x10fc)),
    ('rodata', 0x2fb800, u32(0x124c), u32(0x1120), u32(0x111c)),
    ('data',   0x6ea800, u32(0x1270), u32(0x1398), u32(0x1394)),
]
ref = {}
seg_info = {}
for name, off, clen, size, va in segs:
    out, used, stats = bulk.ring_decode(main_body[off:off + clen], size)
    assert len(out) == size and not stats['unwritten'], (name, len(out), size, stats)
    ref[name] = (va, size, out)
    seg_info[name] = dict(off=hex(off), clen=hex(clen), size=hex(size), va=hex(va), used=hex(used), sha256=mc.sha256(out))

# Run real 3.1-cn second-stage IPL in iplemu using a temporary img/ipl.bin
with tempfile.TemporaryDirectory() as td:
    img_dir = Path(td) / 'img'
    img_dir.mkdir()
    (img_dir / 'ipl.bin').write_bytes(ipl_body)
    old_root = I.ROOT
    try:
        I.ROOT = td
        bd = I.Board(main_body, ptbl_body, verbose=False)
        res = bd.boot_now()
    finally:
        I.ROOT = old_root

assert res.startswith('jump to MAIN'), res
for name, (va, size, expected) in ref.items():
    got = bd.e.read_bytes(va, size)
    assert got == expected, f'IPL RAM mismatch in .{name}'
assert bd.e.read_bytes(0, 0x44) == main_body[:0x44]
starved = [s for s in bd.log if s.startswith('decoder') and 'STARVED' in s]
assert not starved, starved

report = dict(
    firmware=mc.sha256(cand),
    stock=mc.sha256(stock),
    ipl_result=res,
    segments=seg_info,
    starved=starved,
    scope='real 3.1-cn second-stage IPL unpack into simulated DRAM; no hardware flash',
)
(RETRY / 'boot-check31.json').write_text(json.dumps(report, indent=2))
print('3.1-l1 REAL IPL BOOT CHECK PASSED:', res, 'firmware=', report['firmware'])
