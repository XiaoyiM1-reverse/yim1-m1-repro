"""calendar icon of the DATE label, 26x26, 2 bits per pixel: 0 nothing, 1 dark edge, 2 half, 3 full; first icon with a slash = off.  python tools/icon_date.py -> src/module/dateicon.h
(same way as icon_live.py for the LIVE rings)"""
import math, os
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
N, C, SS = 26, 12.5, 8
def cov(f): return [[sum(f(x + (i + .5) / SS - .5, y + (j + .5) / SS - .5) for i in range(SS) for j in range(SS)) / SS / SS for x in range(N)] for y in range(N)]
def rrect(x, y, x0, y0, x1, y1, r):
    dx, dy = max(x0 + r - x, 0, x - x1 + r), max(y0 + r - y, 0, y - y1 + r); return x0 <= x <= x1 and y0 <= y <= y1 and math.hypot(dx, dy) <= r
def cal(x, y):
    if any(abs(x - a) <= 1.0 and .6 <= y <= 5.2 for a in (6.5, 15.5)): return 1                        # rings
    if rrect(x, y, 1.0, 3.0, 21.0, 23.5, 3.0) and not rrect(x, y, 3.0, 5.0, 19.0, 21.5, 1.5):           # frame; a gap around the rings
        return 0 if y < 7 and any(abs(x - a) <= 2.2 for a in (6.5, 15.5)) else 1
    if 8.5 <= y <= 10.5 and 2.5 < x < 19.5: return 1                                                         # line under the head
    if any(abs(x - a) <= 1.05 and abs(y - b) <= 1.05 for a in (6.5, 11, 15.5) for b in (13.6, 17.8) if (a, b) != (15.5, 17.8)): return 1   # days
    return 0
def seg(x, y, w): return abs((x - 11) - (y - 12.5)) / math.sqrt(2) <= w and abs((x - 11) + (y - 12.5)) / math.sqrt(2) <= 14.8
q = lambda c: 3 if c > .62 else 2 if c > .28 else 0
on = cov(cal); a = [[q(v) for v in r] for r in on]
sl, gap = cov(lambda x, y: seg(x, y, 1.15)), cov(lambda x, y: seg(x, y, 3.0))
b = [[q(sl[y][x]) or (0 if gap[y][x] > .45 else a[y][x]) for x in range(N)] for y in range(N)]
def edge(m): return [[m[y][x] or (1 if any(0 <= x + i < N and 0 <= y + j < N and m[y + j][x + i] >= 2 for i, j in ((1, 0), (-1, 0), (0, 1), (0, -1))) else 0) for x in range(N)] for y in range(N)]
a, b = edge(a), edge(b)
def word(row): v = sum(p << (2 * i) for i, p in enumerate(row)); return v & 0xFFFFFFFF, v >> 32
with open('src/module/dateicon.h', 'w', newline='\n') as f:
    f.write('/* made by tools/icon_date.py (calendar): 26 rows of 26 pixels, 2 bits each from bit 0 on: 0 nothing, 1 dark edge, 2 half, 3 full; first with a slash */\nstatic const u32 date_icons[2][ICON][2] = {\n')
    for m in (b, a): f.write('  {' + ', '.join('{0x%08X, 0x%05X}' % word(r) for r in m) + '},\n')
    f.write('};\n')
for m in (a, b): print('\n'.join(''.join(' .o#'[p] for p in r) for r in m)); print('-' * N)
