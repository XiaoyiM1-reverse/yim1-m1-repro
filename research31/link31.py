"""Re-link extension only. Not a complete M1PLUS or device release."""
import sys,csv,json,hashlib
from pathlib import Path
p=Path(__file__).resolve().parent
root=p.parent
d=root/'build/lab31'
sys.path[:0]=[str(root/'tools'),str(root/'build/py31')]
import build_32plus_mta as b
import map31 as matcher
if not __debug__:raise RuntimeError('assertions required')
syms={};rows=[]
for name,h in b.SYMS.items():
    if name.startswith('author_') and 0x15da000<=h<0x1632600:
        dst,why=h,'module-local'
    elif name=='photo_work_end' and h==0x12200c:
        dst=0x121fe0;why='same 8-byte tail stub; five BL and one BLEQ'
        assert matcher.x[h-8192:h-8184]==matcher.y[dst-8192:dst-8184]
        for data,target,sites in [(matcher.x,h,[0x33170,0x7ee70,0x93694,0xcf168,0xee758,0xc2f50]),(matcher.y,dst,[0x33128,0x7ee2c,0x93638,0xcf130,0xee728,0xc2f14])]:
            for i,a in enumerate(sites):
                op=int.from_bytes(data[a-8192:a-8188],'little')
                assert op>>24==(0xeb if i<5 else 0x0b) and a+8+4*(op&0xffffff)==target
    else:
        assert 8192<=h<0x43f438 and not h%4,(name,h)
        j,why=matcher.lookup(h-8192)
        dst=None if j is None else 8192+j
    rows.append((name,hex(h),hex(dst) if dst else '',why))
    if dst:syms[name]=dst
    else:print('unresolved',name,hex(h))
with (d/'link31.csv').open('w',encoding='utf-8-sig',newline='') as f:
    w=csv.writer(f);w.writerow(['symbol','32','31 candidate','basis']);w.writerows(rows)
print('resolved',len(syms),'of',len(rows))
assert len(syms)==len(rows)
defines=dict(MTA_RAM=hex(b.MTA_RAM)+'u',EXT32PLUS='1',HAVE_MTA='1',BSS=hex(b.EXT_BSS)+'u',BSS_SIZE=hex(b.EXT_BSS_SZ)+'u')
from stage31 import stage
sources=stage(b.SRC)
# Separate link prevents additional long-call veneers from shifting author ABI slots.
adapter=b.cc.build([str(p/'stop_result31.c')],base=0x164fcc0 if __import__('os').environ.get('M1_EPOCH31')=='1' else 0x164e400,symbols=dict(stop_msc31=0x30f8d8,mode_release31=0x3eae70,stream_release31=0x309ccc,ptp_cleanup31=0x2ffc40,dispatch_stop31=0x3eafb0),keep=['stop_result31'])
assert not adapter.bss[1] and adapter.base<=adapter.sym['stop_result31']<adapter.base+len(adapter.data)
syms['stop_result31']=adapter.sym['stop_result31']
sources=sources+[str(p/'dump31.c')]
syms.update(blk_read=0x3121e0,blk_size=0x312228,clock_now=0x109f20,card_state=0x14e73c,file_folder=0x33374)
epoch=__import__('os').environ.get('M1_EPOCH31')=='1'
if epoch:
    assert __import__('os').environ.get('M1_WIFI_GUARD31')=='1'
    sources=sources+[str(p/'osd_epoch31.c')]
    syms.update(request31=0x5692c,take31=0x198e8c,give31=0x198d04)
    defines['deliver31']='ext_4004_draw'
end=b.EXT_BASE+b.EXT_MAX
for _ in range(5):
    obj=b.cc.build(sources,b.EXT_BASE,dict(syms,ext_end=end),ram=b.EXT_BSS,ram_size=b.EXT_BSS_SZ,defines=defines,keep=b.KEEP)
    assert b.EXT_BASE+len(obj.data)<=adapter.base,hex(b.EXT_BASE+len(obj.data))
    obj.data=obj.data.ljust(adapter.base-b.EXT_BASE,b'\0')+adapter.data
    obj.sym['stop_result31']=adapter.sym['stop_result31']
    if end==b.EXT_BASE+len(obj.data):break
    end=b.EXT_BASE+len(obj.data)
else:raise RuntimeError('unstable end')
assert len(obj.data)<=b.EXT_MAX and obj.data[:4]==b'3-f3' and obj.sym['ext_entry']==b.EXT_BASE+4
assert obj.bss[0]==b.EXT_BSS and obj.bss[1]<=b.EXT_BSS_SZ and b.EXT_BSS+b.EXT_BSS_SZ<=b.MTA_RAM and b.MTA_RAM+0x8800<=0x416b0000
dest=d/'wifi-experiment' if __import__('os').environ.get('M1_WIFI_GUARD31')=='1' else d
if epoch:dest=d/'epoch-experiment'
dest.mkdir(exist_ok=True)
(dest/'extension31.partial.raw').write_bytes(obj.data)
(dest/'extension31.symbols.json').write_text(json.dumps(obj.sym,indent=2))
print('extension ONLY',len(obj.data),obj.bss,hashlib.sha256(obj.data).hexdigest())
