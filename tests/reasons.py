"""every reason why a roll cannot start / 2 in 1 or a filter rests: reasons.py CHS|ENG -> work/test/reasons_LANG.png (bottom of the film page, middle of the 2 in 1 page, bottom of the filter page)"""
import os, sys; ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); os.chdir(ROOT); os.makedirs('work/test', exist_ok=True); sys.dont_write_bytecode = True
sys.path[:0] = [os.path.join(ROOT, d) for d in ('sim', 'tests', 'tools')]
LANG = sys.argv[1]
exec(open('tests/base2.py', encoding='utf-8').read())
from PIL import Image
s = Q(LANG); e = s.e
C = {'raw': lambda: (e.w8(FORMAT, 1),), 'rawjpg': lambda: (e.w8(FORMAT, 2),), '50M': lambda: (e.w8(0xC140113D, 0x10),), 'hdr': lambda: (e.w8(0xC140112D, 0x31),), 'burst': lambda: (s.props.__setitem__(0x64, 1),), 'bracket': lambda: (s.props.__setitem__(0x64, 2), s.props.__setitem__(0x6A, 4)), 'wbbracket': lambda: (s.props.__setitem__(0x64, 2), s.props.__setitem__(0x6B, 1)), 'lapse': lambda: (s.props.__setitem__(0x15, 1),), 'aspect': lambda: (e.w8(0xC14011CC, 1), e.w32(SETUP, e.r32(SETUP) | 0x40))}
rows = []; P = []
W = sys.argv[2:]                                      # some of them only: reasons.py LANG raw hdr -> reasons_LANG_raw.png
for n, f in C.items():
    if W and n not in W: continue
    s.fresh(more=0x7A << 12 | 0x100); e.w8(0xC14011CC, 0); e.w8(0xC140112D, 0); e.w8(0xC140113D, 0xE); s.down(); f(); s.tick(100, 2)
    s.swipe(360, 400, 360, 200) if 0 else None
    a = s.shot(None).convert('RGB'); s.ptap(170, 30); s.tick(100, 2); b = s.shot(None).convert('RGB'); s.ptap(270, 30); s.tick(100, 2); g = s.shot(None).convert('RGB'); s.tick()
    o = Image.new('RGB', (3 * 726, 126), (90, 90, 90)); o.paste(a.crop((0, 360, 720, 480)), (0, 0)); o.paste(b.crop((0, 270, 720, 390)), (726, 0)); o.paste(g.crop((0, 300, 720, 420)), (1452, 0)); rows.append(o); P.append(s.page()); print(n, hex(s.page()), flush=True)
o = Image.new('RGB', (3 * 726, 126 * len(rows)), (90, 90, 90)); [o.paste(r, (0, 126 * k)) for k, r in enumerate(rows)]; o.save('work/test/reasons_%s%s.png' % (LANG, ''.join('_' + w for w in W))); print('RESULT reasons', 'all ok' if rows and not any(x != 0x4000 for x in P) else 'FAIL')
