"""Read back sealed lab image independently from the builder; no device access."""
from compare import A,out,mc,word
import bulk,capstone,json,struct
if not __debug__: raise RuntimeError('assertions required')
original=A.build(); candidate=(out/'31-l1.NOT-FOR-FLASH.img').read_bytes()
loader=(out/'loader.raw').read_bytes(); assert 0<len(loader)<=1024
cs=capstone.Cs(capstone.CS_ARCH_ARM,capstone.CS_MODE_ARM)
def audit(image,*,loader=loader):
    assert 0<len(loader)<=1024
    f=mc.Firmware(image)
    assert len(image)==len(original) and f.build()==image
    assert all(a==b for _,a,b in f.check())
    assert f.records[0].rid=='MAIN'
    old=A.records[0];new=f.records[0]
    assert new.header==old.header.replace(b'SUM=%d'%old.calc_sum(),b'SUM=%d'%new.calc_sum(),1)
    assert image[256+len(old.body):]==original[256+len(old.body):]
    rest=bytearray(old.body); report={'base':mc.sha256(original),'candidate':mc.sha256(image),'loader':mc.sha256(loader)}
    for name,start,sz,cl,va in [('text',8192,0x1100,0x1228,8192),('rodata',0x2fb800,0x1120,0x124c,0x43f800),('data',0x6ea800,0x1398,0x1270,0xc09b0000)]:
        size=word(old.body,sz);end=start+word(old.body,cl);assert va==word(old.body,sz-4)
        def read(rec):
            data,used,stats=bulk.ring_decode(rec.body[start:end],size)
            assert not stats['unwritten'] and len(data)==size
            return data,used
        before,n=read(old); after,m=read(new);assert n==m
        expected=bytearray(before)
        if name=='text':
            i=0x26288-va
            assert word(before,i)==0xeb0b7cd8
            expected[i:i+4]=struct.pack('<I',0xeb000000|((0x91b864-0x26288-8)//4))
            report['calls']=[list(cs.disasm_lite(v[i:i+4],0x26288))[0] for v in (before,after)]
        if name=='rodata':
            i=0x834678-va;j=0x91b864-va
            assert before[i:i+8]==b'3.1-cn \0'
            expected[i:i+8]=b'3.1-l1 \0';expected[j:j+len(loader)]=loader
            report['resource_unique']=before.count(before[j:j+1024])==1
        assert expected==after,name
        if name!='data':rest[start:end]=new.body[start:end]
        report[name]={'raw_diff':sum(a!=b for a,b in zip(before,after)),'consumed':m,'compressed_diff':sum(a!=b for a,b in zip(old.body[start:end],new.body[start:end]))}
    assert rest==new.body
    return report
if __name__=='__main__':
    report=audit(candidate); report['release']='HOLD';print(report)
    (out/'audit31.json').write_text(json.dumps(report,indent=2))
