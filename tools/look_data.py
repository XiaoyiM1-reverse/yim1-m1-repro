#!/usr/bin/env python3
"""look_data.h from a list of looks: everything look.c has to know about them.

    python tools/look_data.py data/looks/looks.json [OUT.h]          default OUT: src/module/look_data.h

LIST.json: {"looks": [{"file": numbers of the look (as cube2look.py writes them: variant B, else A; "variant" chooses),
  "number": number of the imaging side 0x28..0x2F, "word": four letters for the settings store,
  "zh", "zht", "en": names, "picture": official sample picture 0..15 (table 6B9264) that is shown through the look,
  "cube": LUT for the picture (without it the camera model in lut_sheet.py computes it), "quality": JPEG quality of it (88),
  "image": own drawing 200 x 133 instead of a sample picture,
  "mark": small change of all numbers, for tests only}, ...]}
A look is added, removed or moved by editing the list; nothing else has to be changed (at most 4 fit on the page).

As a module: load(LIST) -> list of dict(node, slope, black, chroma, gamma, tables, number, word, ...) in units of the firmware."""
import io, json, os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path[:0] = [HERE]
import f2image as lib, nd1res as R
FONT = os.environ.get('M1_FONT', 'C:/Windows/Fonts/msyhl.ttc')
STYLES = (1, 3)                                                                       # text of a button: normal, disabled
PICTURES = 0x6B9264

def variant(spec):
    d = json.load(open(os.path.join(ROOT, spec['file']), encoding='utf-8'))
    n = spec.get('variant') or ('B' if 'B' in d else 'A')
    return n, d[n]

def data(spec):
    n, v = variant(spec)
    out = dict(source='%s variant %s' % (spec['file'], n), node=[(int(x['luma']), int(x['chroma']), int(x['turn'])) for x in v['nodes']],
               slope=[int(x) for x in v['slopes']], black=int(v.get('black', 0)), chroma=v.get('matrix_B_words'), gamma=v.get('gamma_slopes'))
    m = spec.get('mark', 0)
    if m:                                                                             # numbers that tests can tell apart; curve and gamma table keep their ends
        out['source'] += ', TEST MARK %d' % m
        out['node'] = [(l + m, c - m, h - 2 * m) for l, c, h in out['node']]
        s = out['slope']; s[0] += m; s[16] -= m
        if out['chroma']: out['chroma'] = [x + 3 * m for x in out['chroma']]
        if out['gamma']: g = out['gamma'] = list(out['gamma']); g[0] += 2 * m; g[16] -= 2 * m
    assert len(out['node']) == 24 and len(out['slope']) == 17 and 0 <= out['black'] <= 255, spec['file']
    assert all(0 <= a <= 255 and 0 <= b <= 255 and -128 <= c <= 127 for a, b, c in out['node']) and all(0 <= x <= 255 for x in out['slope']), spec['file']
    end = out['black'] + sum(out['slope'][i] + out['slope'][i + 1] for i in range(16))
    assert end <= 4095, 'the luma curve of %s ends at %d, more than the 4095 of the hardware' % (spec['file'], end)
    out['curve_end'] = end
    if out['chroma']: assert len(out['chroma']) == 9 and all(-1024 <= x <= 1023 for x in out['chroma']), spec['file']
    out['tables'] = [gamma_table(lib.image().read(a, 4096), out['gamma']) for a in (0xC09EF75C, 0xC09F075C)] if out['gamma'] else None
    out['number'], out['word'] = int(str(spec['number']), 0), int.from_bytes(spec['word'].encode('ascii'), 'little')
    assert 0x28 <= out['number'] <= 0x2F and len(spec['word']) == 4, spec
    out.update({k: spec[k] for k in ('zh', 'zht', 'en')}); return out

def gamma_table(official, s):
    """a gamma table of the hardware: the official one with a contrast curve of 17 slopes behind it, whole numbers only"""
    f = np.frombuffer(official, '<u2').astype(int); s = [int(x) for x in s]
    p = np.concatenate([[0], np.cumsum([2 * (s[k] + s[k + 1]) for k in range(16)])])
    out = []
    for v in f:
        v = int(v); i = min(v >> 9, 15); d = v - (i << 9)
        out.append(min(8190, int(p[i]) + ((s[i] * d + ((s[i + 1] - s[i]) * d * d >> 10)) >> 7)))
    assert len(out) == 2048 and all(0 <= a <= b for a, b in zip(out, out[1:]))
    return out

def letters(looks):
    """letters of the names that the camera's font has not: {letter: record for style 1, record for style 3}"""
    rec, out = lib.nd1(), {}
    for code, k in (('CHS', 'zh'), ('CHT', 'zht')):
        text = ''.join(l[k] for l in looks)
        for c in sorted(set(''.join(R.missing(rec, code, text, STYLES).values()))):
            r = [R.encode_glyph(*R.draw_glyph(rec, code, s, c, FONT)) for s in STYLES]
            if os.environ.get('M1_BLANK_LETTERS'): r = [bytes(8)] * len(STYLES)       # for the comparison with the reference only (build_all.py)
            assert out.get(c, r) == r, 'the letter %s looks different in the two Chinese languages' % c
            out[c] = r
    for l in R.languages(rec):
        n = l.code if hasattr(l, 'code') else l[0] if isinstance(l, tuple) else l
        if n not in ('CHS', 'CHT'):
            m = ''.join(R.missing(rec, n, ''.join(l['en'] for l in looks), STYLES).values()); assert not m, 'font of %s has no %s' % (n, m)
    return out

def picture(spec):
    """an official sample picture seen through the look: 200x133, baseline JPEG 4:2:2 like the official ones"""
    from PIL import Image
    if spec.get('image'):                                                             # own drawing (film box)
        a = np.asarray(Image.open(os.path.join(ROOT, spec['image'])).convert('RGB')); assert a.shape == (133, 200, 3)
        f = io.BytesIO(); Image.fromarray(a).save(f, 'JPEG', quality=spec.get('quality', 92), subsampling='4:2:2', optimize=False, progressive=False); return f.getvalue()
    im = lib.image(); t = PICTURES + 8 * spec['picture']
    a = np.asarray(Image.open(io.BytesIO(im.read(im.u32(t), im.u32(t + 4)))).convert('RGB'), float) / 255
    if spec.get('cube'):
        import lut
        b = lut.Cube.read(os.path.join(ROOT, spec['cube']))(a)
    else:
        import lut_sheet as sheet                                                     # forward model of the colour part of the camera
        b = sheet.look_of(variant(spec)[1])(a, '25')
    f = io.BytesIO()
    Image.fromarray(np.uint8(np.round(np.clip(b, 0, 1) * 255))).save(f, 'JPEG', quality=spec.get('quality', 88), subsampling='4:2:2', optimize=False, progressive=False)
    return f.getvalue()

def load(path):
    l = json.load(open(path, encoding='utf-8'))['looks']; d = [data(s) for s in l]
    assert 1 <= len(d) <= 4 and len({x['number'] for x in d}) == len({x['word'] for x in d}) == len(d), 'numbers and words must differ'
    return l, d

def array(name, typ, v, per=20):
    return '__attribute__((aligned(4))) static const %s %s[] = {\n%s};\n' % (typ, name, ''.join('    ' + ', '.join('%d' % x for x in v[i:i + per]) + ',\n' for i in range(0, len(v), per)))

def header(path):
    specs, d = load(path); g = letters(d); o = ['/* made by %s from %s: do not edit */\n#define LOOKS %d\n' % (os.path.relpath(__file__, ROOT).replace(os.sep, '/'), os.path.relpath(path, ROOT).replace(os.sep, '/'), len(d))]
    pics = [picture(s) for s in specs]
    for i, (x, p) in enumerate(zip(d, pics)):
        o.append('\n/* ---- %s: %s */\n' % (x['en'], x['source']))
        if x['chroma']: o.append('/* matrix of the chroma path, 512 = 1.0, eleven bits with sign, order RR RG RB GG GR GB BB BR BG */\n' + array('look_chroma%d' % i, 'u16', [v & 0x7FF for v in x['chroma']]))
        if x['tables']: o.append('/* own gamma tables (normal, exposed one stop under), full scale 8190; the hardware reads them by itself, address / 4 */\n' + array('look_gamma%d' % i, 'u16', x['tables'][0] + x['tables'][1], 32))
        for k in ('zh', 'zht', 'en'):
            if k != 'zht' or x['zht'] != x['zh']: o.append(array('look_name%d_%s' % (i, k), 'u8', x[k].encode('utf-16-be') + b'\0\0', 32))
        o.append('/* sample picture of the button, 200x133, baseline JPEG 4:2:2, %d bytes */\n' % len(p) + array('look_jpeg%d' % i, 'u8', p, 40))
    o.append('\n/* letters that the camera has not: records of its font, 19 x 19 */\n')
    for c, r in g.items():
        for s, b in zip(STYLES, r): o.append('/* %s */ ' % c + array('look_letter_%04x_%d' % (ord(c), s), 'u8', b, 32))
    o.append('const struct { u32 code; const u8 *normal, *disabled; } look_letters[] = {\n' + ''.join('    {0x%04X, look_letter_%04x_%d, look_letter_%04x_%d},\n' % (ord(c), ord(c), STYLES[0], ord(c), STYLES[1]) for c in g) + '    {0, 0, 0},\n};\n')
    o.append('\n/* 24 hues x (luma /128, chroma /128, turn x 32/65536) | 17 slopes of the luma curve /128 | its first point /4096 | tables | number, word | names | picture */\nconst struct look looks[LOOKS] = {\n')
    for i, (x, p) in enumerate(zip(d, pics)):
        o.append('    {{' + ',\n      '.join(', '.join('{%d, %d, %d}' % n for n in x['node'][j:j + 8]) for j in range(0, 24, 8)) + '},\n     {' + ', '.join(map(str, x['slope'])) + '}, {0}, %d,\n' % x['black'])
        o.append('     %s, %s, 0x%02X, 0x%08X /* %s */,\n' % ('look_chroma%d' % i if x['chroma'] else '0', 'look_gamma%d' % i if x['tables'] else '0', x['number'], x['word'], specs[i]['word']))
        o.append('     look_name%d_zh, look_name%d_%s, look_name%d_en, look_jpeg%d, sizeof look_jpeg%d},\n' % (i, i, 'zh' if x['zht'] == x['zh'] else 'zht', i, i, i))
    o.append('};\n/* by number, from 0x28 on */\nconst struct look *const look_by_number[8] = {' + ', '.join(next(('&looks[%d]' % i for i, x in enumerate(d) if x['number'] == n), '0') for n in range(0x28, 0x30)) + '};\n')
    return ''.join(o), d, pics, g

def main():
    src = os.path.abspath(sys.argv[1]); out = os.path.abspath(sys.argv[2]) if len(sys.argv) > 2 else os.path.join(ROOT, 'src', 'module', 'look_data.h')
    s, d, pics, g = header(src)
    open(out, 'w', encoding='utf-8', newline='\n').write(s)
    print(os.path.relpath(out, ROOT), '%d looks, drawn letters %s' % (len(d), ''.join(g)))
    for x, p in zip(d, pics): print('  %02X %-13s %s, black %d, curve end %d, matrix %s, gamma %s, picture %d bytes' % (x['number'], x['en'], x['source'], x['black'], x['curve_end'], x['chroma'], x['gamma'], len(p)))
    return d, pics

if __name__ == '__main__':
    main()
