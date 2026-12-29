"""Find RAM pointer deltas via unique ARM literal-load contexts, not numeric ranges."""
import numpy as np,collections,csv
from pathlib import Path
p=Path(__file__).resolve().parents[1]/'build/lab31'
def sites(v):
 w=np.fromfile(p/('text'+v+'.raw'),'<u4');n=w.copy();n[(n&0xe000000)==0xa000000]&=0xff000000
 loads=(w&0x0f7f0000)==0x051f0000;n[loads]&=0xff7ff000
 found=collections.defaultdict(list)
 for i in np.flatnonzero(loads):
  op=int(w[i]);j=int(i)+2+(1 if op&0x800000 else -1)*(op&4095)//4
  if op%4 or not 0<=j<len(w) or not 0xc1400000<=w[j]<0xc15da000:continue
  found[n[i-5:i+6].tobytes()].append((int(w[j]),8192+int(i)*4,8192+j*4))
 return found
x,y=sites('32'),sites('31');pairs=[]
for k in x.keys()&y.keys():
 if len(x[k])==len(y[k])==1:
  (a,i,j),(b,l,m)=x[k][0],y[k][0];pairs.append((a,b,b-a,i,l,j,m))
pairs.sort()
with (p/'ram-deltas31.csv').open('w',newline='') as fp:
 w=csv.writer(fp);w.writerow(['32','31','delta','load32','load31','pool32','pool31']);w.writerows([[hex(a),hex(b),delta,*map(hex,v)] for a,b,delta,*v in pairs])
for page in sorted({a>>16 for a,*_ in pairs}):
 group=[t for t in pairs if t[0]>>16==page];print(hex(page),collections.Counter(t[2] for t in group).most_common(4))
for delta in [-12,0]:
 vals=sorted(set(a for a,_,k,*_ in pairs if k==delta));print(delta,len(vals),hex(min(vals)),hex(max(vals)))
