"""ring icon of the LIVE label, 26x26, 2 bits per pixel: 0 nothing, 1 dark edge, 2 half, 3 full.  Writes src/module/liveicon.h; second icon = with a slash"""
import math, os
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
N=26; C=12.5; SS=8
def cov(f):
    return [[sum(f(x+(i+.5)/SS-.5,y+(j+.5)/SS-.5) for i in range(SS) for j in range(SS))/SS/SS for x in range(N)] for y in range(N)]
def rings(x,y):
    dx,dy=x-C,y-C; r=math.hypot(dx,dy)
    if r<=2.9 or 5.3<=r<=7.1: return 1
    if 9.7<=r<=11.7:
        a=(math.atan2(dy,dx)/(2*math.pi)*18)%1
        return 1 if a<.58 else 0
    return 0
def seg(x,y,w):                                    # slash from the upper left to the lower right
    d=abs((x-C)-(y-C))/math.sqrt(2); l=abs((x-C)+(y-C))/math.sqrt(2)
    return d<=w and l<=13.6
def q(c): return 3 if c>.62 else 2 if c>.28 else 0
on=cov(rings); a=[[q(v) for v in r] for r in on]
sl=cov(lambda x,y:1 if seg(x,y,1.15) else 0); gap=cov(lambda x,y:1 if seg(x,y,3.0) else 0)
b=[[ (q(sl[y][x]) or (0 if gap[y][x]>.45 else a[y][x])) for x in range(N)] for y in range(N)]
def edge(m):
    r=[row[:] for row in m]
    for y in range(N):
        for x in range(N):
            if m[y][x]==0 and any(0<=x+i<N and 0<=y+j<N and m[y+j][x+i]>=2 for i,j in ((1,0),(-1,0),(0,1),(0,-1))): r[y][x]=1
    return r
a,b=edge(a),edge(b)
def runs(m): return sum(sum(1 for x in range(N) if m[y][x] and (x==0 or m[y][x-1]!=m[y][x])) for y in range(N))
def word(row): v=sum(p<<(2*i) for i,p in enumerate(row)); return v&0xFFFFFFFF,v>>32
with open('src/module/liveicon.h','w',newline='\n') as f:
    f.write('/* made by tools/icon_live.py: 26 rows of 26 pixels, 2 bits each from bit 0 on: 0 nothing, 1 dark edge, 2 half, 3 full */\n#define ICON 26u\nstatic const u32 icons[2][ICON][2] = {\n')
    for m in (b,a): f.write('  {'+', '.join('{0x%08X, 0x%05X}'%word(r) for r in m)+'},\n')
    f.write('};\n')
for m in (a,b): print('runs',runs(m)); print('\n'.join(''.join(' .o#'[p] for p in r) for r in m))
