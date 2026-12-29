"""Additional author records observed at the startup dispatcher, including conditional branches."""
import struct
GROUPS=[(0x16108a8,2),(0x160d50c,3),(0x1610044,19),(0x1610744,22),(0x16101b4,19),(0x16105e4,22),(0x160b7c4,3),(0x16102e4,6),(0x1610344,42),(0x160b7fc,3),(0x160ffd0,3)]
def inspect(r,m,base,d):
    old,new=[(d/f'text{v}.raw').read_bytes() for v in ['32','31']]
    data32,data31=[(d/f'data{v}.raw').read_bytes() for v in ['32','31']]
    pending=[];extra=[]
    for start,n in GROUPS:
        for slot in range(start,start+n*16,16):
            h,expected,kind,to=struct.unpack_from('<4I',m,slot-base)
            if slot in r.writes:continue
            assert not any(a in r.ind.f.occupied for a in range(slot,slot+16,2))
            if start==0x1610344:
                assert h==0x45da50+(slot-start)//4 and kind==0
                assert all(struct.unpack_from('<I',b,h-0x43f800)[0]==expected for b in [r.mapper.r,r.mapper.s])
                continue
            if h>=0xc09b0000:
                assert h==0xc09bbfd0 and expected==struct.unpack_from('<I',data32,h-0xc09b0000)[0]
                revised=struct.unpack_from('<I',data31,h-0xc09b0000)[0];assert r.mapped(expected)==revised
                dst=h
            else:
                assert expected==struct.unpack_from('<I',old,h-8192)[0],hex(slot)
                if h==0x25c08:
                    dst=0x25bbc
                    assert r.mapped(expected)==0x1272a4 and struct.unpack_from('<I',new,dst-8192)[0]==0x1272a4
                elif h==0x2f92a4:
                    dst=0x2f9268
                    assert old[h-8204:h-8188]==new[dst-8204:dst-8188] and expected==0x1afffff9
                else:dst=r.mapped(h)
                if dst is None:pending.append(hex(h));continue
                revised=struct.unpack_from('<I',new,dst-8192)[0]
                if h!=0x25c08 and expected!=revised and (kind==0 or expected>>24!=revised>>24):pending.append((hex(h),hex(dst),hex(expected),hex(revised)));continue
            extra.append((slot,h,dst,expected,revised))
    print('additional records',len(extra),'pending',pending)
    assert not pending
    for slot,h,dst,expected,revised in extra:
        r.schedule(slot,h,dst);r.schedule(slot+4,expected,revised)
