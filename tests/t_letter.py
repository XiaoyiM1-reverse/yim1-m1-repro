"""letters that the font has not: text walker 4853C and the glyph pictures, with the module against without it, all styles that exist; two Chinese languages.
   python tests/t_letter.py CHS|CHT"""
import os, sys; ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); os.chdir(ROOT); os.makedirs('work/test', exist_ok=True); sys.dont_write_bytecode = True
sys.path[:0] = [os.path.join(ROOT, d) for d in ('sim', 'tests', 'tools')]
from tap import *
import look_data, nd1res
code = sys.argv[1]; base = new(code); base.max_insn = 20_000_000
mod = base.copy(); o = put(mod); install(mod)
own = look_data.letters(LOOKS); bad = n = 0
print('styles with a table', [s for s in range(8) if base.r32(0xC1414B98 + 4 * s)])
# the official drawing function 14D6D0 (plane, x, y, w, h, object; object + 4 = text number, + 18 = style) on both cameras
def draw(e, style, text):
    clear(e); m = e.alloc(0x40); s = e.alloc(2 * len(text) + 4); e.write_bytes(s, text.encode('utf-16-be') + b'\0\0')
    regs = []; e.code_hooks[0x487B4] = lambda m: regs.append((m.r[0], tuple(m.r[3:12]), m.r[13]))
    f = e.code_hooks.get(0x2EB70)
    # text number 1 stands for our text: the answer of 2EB70 is replaced behind its last word
    e.hooks[0x2EB70] = lambda m: (m.r.__setitem__(0, s), True)[1]
    for i in range(16): e.w32(m + 4 * i, 0)
    e.w32(m + 4, 1); e.w32(m + 0x18, style)
    try: e.call(0x14D6D0, 3, 40, 60, 300, 40, m); r = 'ok'
    except Exception as x: r = str(x)[:80]
    del e.code_hooks[0x487B4], e.hooks[0x2EB70]
    return regs, r, {p: e.read_bytes(a, 720 * 480) for p, a in planes(e).items()}
def chk(ok, *t):
    global bad, n
    n += 1
    if not ok: bad += 1; print('FAIL', *[str(x)[:300] for x in t])
for style in range(1, 8):
    if not base.r32(0xC1414B98 + 4 * style): continue
    for text in ('标准 1A', 'A丂B', '丂', '经典\u4e02\u4e05x', '全 400', 'Hello 123', '\U0002000b1'):
        b, m = draw(base, style, text), draw(mod, style, text)
        chk([(x[0], x[1], x[2]) for x in b[0]] == [(x[0], x[1], x[2]) for x in m[0]] and b[1:] == m[1:], 'style', style, repr(text), b[:2], m[:2])
    for c in own:
        t = 'A' + c + '1'; b, m = draw(base, style, t), draw(mod, style, t)
        empty = b[0][1][0]; g = m[0][1][0]; rec = own[c][0 if style == 1 else 1] if style in (1, 3) else None
        ok = b[1] == m[1] == 'ok' and len(b[0]) == len(m[0]) == 3 and b[0][0] == m[0][0] and b[0][2][0] == m[0][2][0] and b[0][2][1][1:] == m[0][2][1][1:] and b[0][2][2] == m[0][2][2] and b[0][1][1:] == m[0][1][1:]      # r3 = width of the letter before
        if rec: ok = ok and mod.read_bytes(g, len(rec)) == rec and g != empty
        else: ok = ok and g == empty and b[2] == m[2]
        chk(ok, 'style', style, c, b[:2], m[:2], hex(g), hex(empty))
        if rec:
            h, w, px = nd1res.decode_glyph(rec)[:3]
            chk(any(m[2][p] != b[2][p] for p in m[2]), 'nothing drawn', c, style)
if bad == 0:
    from PIL import Image
    W = Image.new('RGB', (420, 44 * 4), (70, 90, 110)); y = 0
    for style in (1, 3):
        for text in ('我的 LUT 炮塔 400 全能 400 金 200', '标准 经典负片 银盐黑白'):
            draw(mod, style, text); a = shot(mod, (), (70, 90, 110)).crop((36, 40, 456, 84)); W.paste(a, (0, y)); y += 44
    W.save('work/test/letters_%s.png' % code)
print(code, 'own letters', ''.join(own), 'checks', n, 'wrong', bad)
