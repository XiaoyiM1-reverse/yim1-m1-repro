from audit31 import audit,candidate,original,out,mc,word,cs
import json
report=audit(candidate)
for name,raw in [('stock',original),('trial',candidate)]:
    main=mc.Firmware(raw).rec('MAIN').body
    sections=[]
    for off,cl,sz in [(8192,0x1228,0x1100),(0x2fb800,0x124c,0x1120)]:
        blob=main[off:off+word(main,cl)]
        sections.append(mc.decode(mc.parse(blob)[0],limit=word(main,sz)))
    code,ro=sections
    assert len(code)==0x43d410 and len(ro)==0x57061c
    # Padding represents a gap in the static mapping, not measured RAM.
    buf=code.ljust(0x43f800-8192,b'\0')+ro
    (out/(name+'.arm')).write_bytes(buf)
    report[name+'_mapped_sha256']=mc.sha256(buf)
    i=0x26288-8192
    (out/(name+'.asm')).write_text('\n'.join(f'{a:08x} {m} {s}' for a,_,m,s in cs.disasm_lite(buf[i-32:i+48],0x26288-32)))
(out/'mapped.json').write_text(json.dumps(report,indent=2))
