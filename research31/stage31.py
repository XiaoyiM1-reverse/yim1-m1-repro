"""Stage C sources only in build/lab31. No writes to the 3.2 tree."""
import re,struct,shutil,json
from pathlib import Path
import source31 as s

def stage(files):
    target=s.d/'staging';src=s.src
    for folder in ['mta','module']:
        dst=target/folder;dst.mkdir(parents=True,exist_ok=True)
        for header in (src.parent/folder).glob('*.h'):shutil.copyfile(header,dst/header.name)
    mapping={int(a,16):int(b,16) for a,b,*_ in s.rows}
    assert len(mapping)==122
    ext=(src/'ext32plus.c').read_text(encoding='utf8')
    defs=dict(re.findall(r'#define\s+(OLD_\w+)\s+(0x[0-9a-fA-F]+)u',ext))
    changes={};checks=[]
    for h,k in re.findall(r'(?:\{|patch_br\()(0x[0-9a-fA-F]+)u,\s*(OLD_\w+|0x[0-9A-Fa-f]+)',ext[ext.index('static const u32 k_wp'):]):
        h=int(h,16);j=mapping[h];old=struct.unpack_from('<I',s.m.x,h-8192)[0];new=struct.unpack_from('<I',s.m.y,j-8192)[0]
        assert old==int(defs.get(k,k),16)
        if old!=new:
            assert old>>24==new>>24==0xeb and old not in changes
            changes[old]=new
        checks.append([hex(h),hex(j),hex(old),hex(new)])
    assert len(checks)==29 and len(changes)==6
    for h,op in [(0x14e198,0xea000085),(0xb4c00,0xea00000c),(0x129138,0xea000015),(0x128e38,0xea000005),(0x12a3f8,0xeaffff5a),(0x12aac8,0xea000001),(0x2ad98,0xea00000d)]:
        distance=8+4*((op&0x7fffff)-(op&0x800000))
        assert s.signature(s.m.x,h+distance)[:3]==s.signature(s.m.y,mapping[h]+distance)[:3],hex(h)
    import rammap31
    ram={}
    staged=[];applied=set()
    for file in files:
        f=Path(file);out=target/'mta'/f.name;data=f.read_text(encoding='utf8')
        if f.stem in ('ext32plus','mta_ble','mta_dev','mta_ui','mta_wifi','mta_sock'):
            def replace(match):
                val=match[0]
                if not val.startswith('0x'):return val
                n=int(val,16)
                if rammap31.resolve(n)!=n:
                    ram[hex(n)]=hex(rammap31.resolve(n));return '0x%08X'%rammap31.resolve(n)
                if n in mapping:applied.add(n);return '0x%08X'%mapping[n]
                if f.stem=='ext32plus' and n in changes:return '0x%08X'%changes[n]
                if f.stem=='mta_dev' and n==0x32662d32:return '0x314C3133'
                return val
            data=re.sub(r'/\*.*?\*/|//[^\n]*|0x[0-9a-fA-F]+',replace,data,flags=re.S)
        if f.stem=='ext32plus' and __import__('os').environ.get('M1_WIFI_GUARD31')=='1':
            # Gate the chooser only. Keep the author overlay and its entry intact.
            first=data.index('if (g_pb_mode == 1u && y >= 340')
            last=data.index('} else if (g_pb_mode == 2u)',first)
            block=data[first:last];assert block.count('dev_wifi_force_stop();')==2
            block=block.replace('dev_wifi_force_stop();','''u32 origin31 = PAGE_NOW;
                dev_wifi_force_stop();
                if (!origin31 || PAGE_NOW != origin31 || MEM32(origin31) != PAGE_PLAYBACK ||
                    g_pb_mode != 1u || m1_wifi_state() != 0) return;''')
            data=data[:first]+block+data[last:]
            if __import__('os').environ.get('M1_EPOCH31')=='1':
                redraw=data.index('static void request_pb_redraw(void) {');end=data.index('\n}',redraw)+2
                assert 'q[0] = (u32)ext_4004_draw;' in data[redraw:end]
                data=data[:redraw]+'''extern u32 enter31(void), leave31(void), submit31(u32), reconcile31(void);
static void request_pb_redraw(void) {
    if (retiring31 || g_pb_mode != 2u) return;
    reconcile31();
    submit31(15u);
}'''+data[end:]
                data=data.replace('extern u32 enter31(void),','static volatile u32 retiring31;\nvoid ext_4004_exit(void);\nextern u32 enter31(void),')
                for key,repl in [('void ext_4004_enter(void) {','if (retiring31 || !enter31()) return;'),
                                 ('void ext_4004_exit(void) {','retiring31 = 1u; if (!leave31()) return;'),
                                 ('void ext_4004_draw(u32 arg) {','if (retiring31) return;'),
                                 ('void ext_4004_msg(u32 ctx, const u32 *msg) {','if (retiring31) return;'),
                                 ('void ext_tick(void) {','if (retiring31) ext_4004_exit();')]:
                    assert data.count(key)==1
                    data=data.replace(key,key+'\n    '+repl)
                finish=data.index('\n}',data.index('void ext_4004_exit(void) {'))
                data=data[:finish]+'\n    retiring31 = 0u;'+data[finish:]
                first=data.index('                u32 q[3];',data.index('AUTHOR_4004_ENTER();'))
                last=data.index('osd_request(q);',first)+len('osd_request(q);')
                assert '0x015F7875u' in data[first:last]
                data=data[:first]+'                reconcile31(); submit31(g_pb_airdrop_arg);'+data[last:]
        if f.stem=='mta_dev':
            # A detach can supersede an unprocessed plug before USB_OPEN ran.
            # Clear the flag even on the idle early return. Preserve stop ordering.
            idle='if (!g_uvc_nonblock && MEM32(0xC146184Cu) == 0u) return;'
            assert data.count(idle)==1
            data=data.replace(idle,idle[:-7]+'{ *(volatile uint8_t *)0xC14C76D7u = 0u; return; }')
            # Full stock queue returns apparent success without running cleanup.
            # Retain cleanup separately so a new plug cannot supersede a deferred stop.
            stop='static void dev_stop_usb_nb(void) {'
            gate='if (g_uvc_want == 1u) {'
            reopen='dly_tsk(100);\n        dev_start_usb_nb();'
            assert all(data.count(k)==1 for k in (stop,gate,reopen))
            data=data.replace(stop,'''static volatile uint32_t cleanup_pending31;
static int queue_full31(void) {
    return *(volatile uint8_t *)0xC159C750u >= 8u;
}
static void dev_stop_usb_nb(void) {
    if (queue_full31()) { cleanup_pending31 = 1u; return; }
    cleanup_pending31 = 0u;''')
            data=data.replace('    if (fwm != 0u && MEM32(0xC146184Cu) != 0u)', '''    if (queue_full31()) { cleanup_pending31 = 1u; return; }
    if (fwm != 0u && MEM32(0xC146184Cu) != 0u)''')
            # A full dispatcher can return success without consuming the request.
            # Defer reopening if capacity disappeared during the stop wrapper.
            call_stop='        FW_USB_STOP(fwm);'
            assert data.count(call_stop)==1
            data=data.replace(call_stop,'''    {
        extern int stop_result31(uint32_t);
        int dispatch_rc = stop_result31(fwm);
        if (dispatch_rc != 0 || queue_full31() || *(volatile uint16_t *)0xC14C4BAEu != 0u) {
            cleanup_pending31 = 1u;
            return;
        }
    }''')
            data=data.replace(gate,'''if (cleanup_pending31) {
        if (queue_full31()) return;
        uint32_t resume31 = cleanup_pending31;
        dev_stop_usb_nb();
        if (resume31 == 2u) {
            if (cleanup_pending31) cleanup_pending31 = 2u;
            else if (!g_uvc_want) {
                dly_tsk(100);
                if (!g_uvc_want) g_uvc_want = 1u;
            }
        }
        return;
    }
    if (g_uvc_want && queue_full31()) {
        if (g_uvc_want == 2u || g_uvc_want == 3u) {
            cleanup_pending31 = g_uvc_want - 1u;
            g_uvc_want = 0u;
        }
        return;
    }
    '''+gate)
            data=data.replace(reopen,'''if (cleanup_pending31) {
            cleanup_pending31 = 2u;
            return;
        }
        dly_tsk(100);
        if (g_uvc_want) return;
        if (queue_full31()) { g_uvc_want = 1u; return; }
        dev_start_usb_nb();''')
            # Stock publishes the mode before lower-level initialization can fail.
            opened='int rc = FW_USB_OPEN(fwm);'
            assert data.count(opened)==1
            data=data.replace(opened,opened+'\n    if (rc != 0) { dev_stop_usb_nb(); dev_log_line("USB_NB", "open failed", 1); return; }')
        out.write_text(data,encoding='utf8');staged.append(str(out))
    assert len(ram)==15,ram
    (s.d/'ram-source31.json').write_text(json.dumps(ram,indent=2))
    assert applied==mapping.keys()
    (s.d/'init31.json').write_text(json.dumps(checks,indent=2))
    return staged
