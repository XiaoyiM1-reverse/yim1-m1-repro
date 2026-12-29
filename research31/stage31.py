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
                if f.stem=='mta_ui' and n==0x00834674:return '0x00834678'
                if f.stem=='ext32plus' and 0x0085d950<=n<=0x0085d95f:return '0x%08X'%(n+4)
                return val
            data=re.sub(r'/\*.*?\*/|//[^\n]*|0x[0-9a-fA-F]+',replace,data,flags=re.S)
        if f.stem=='ext32plus':
            # 1. Append-only \EXTBOOT.LOG (never overwrites previous boots; flushes only new delta)
            old_flush='static void blog_flush(void) {\n    if (g_blen > 0u) whole_file("\\\\EXTBOOT.LOG", g_blog, g_blen);\n}'
            assert data.count(old_flush)==1
            new_flush='''extern int dev_sd_append_log(const char *path, const void *data, u32 len);
static u32 g_bflushed;
static void blog_flush(void) {
    if (g_blen > g_bflushed) {
        if (dev_sd_append_log("\\\\EXTBOOT.LOG", g_blog + g_bflushed, g_blen - g_bflushed) > 0)
            g_bflushed = g_blen;
    }
}'''
            data=data.replace(old_flush,new_flush)
            # 2. Step-by-step pre-author diagnostic tracer appended to \EXTBOOT.LOG (replaces redundant 0xC15DA024 call)
            old_call='    "  ldr r3, =0xC15DA024\\n"             /* Run author\'s 3.2+ entry first */\n    "  mov lr, pc\\n"\n    "  bx r3\\n"\n'
            assert data.count(old_call)==1
            data=data.replace(old_call,'    "  ldr r3, =ext_pre_author\\n"\n    "  mov lr, pc\\n"\n    "  bx r3\\n"\n')
            anchor='void ext_begin(void) {'
            assert data.count(anchor)==1
            data=data.replace(anchor,'''static __attribute__((noinline)) void dlog(const char *tag, u32 val) {
    blog_str(tag); blog_hex(val); blog_nl(); blog_flush();
}
void ext_pre_author(void) {
    for (volatile u32 *p = (volatile u32 *)EXT_BSS; p < (volatile u32 *)(EXT_BSS + EXT_BSS_SIZE); p++) *p = 0u;
    dlog("\\r\\n=== 31L1 ===\\r\\n[0A]", MEM32(VIEW + 0x000262ACu));
    dcache_drop(0x015DA000u, 0x01610B8Bu);
    u32 r = ((u32 (*)(void))0x015DC848u)();
    dlog("[0B]", r); if (!r) return;
    dcache_drop(0xC16B0000u, 0xC16D1A4Fu);
    {
        const volatile u32 *s = (const volatile u32 *)0x41610B8Cu;
        volatile u32 *d = (volatile u32 *)0x416B0000u;
        for (u32 i = 0; i < 0x8694u; i++) d[i] = s[i];
        for (u32 a = 0x416D3000u; a < 0x416D7000u; a += 4u) MEM32(a) = 0u;
    }
    u32 r2 = ((u32 (*)(void))0x01609B85u)();
    dlog("[0D]", r2); if (r2 >= 3u) { MEM32(0x416D6954u) = 3u; return; }
    dlog("[0E]", ((u32 (*)(u32, u32))0x015DC214u)(0x01610A3Cu, 0x15u));
    MEM32(0x416D6954u) = 1u;
    u32 r4 = ((u32 (*)(void))0x0160B2F4u)();
    dlog("[0F]", r4);
    if (r4 != 0u) {
        MEM32(0x416D6960u) = r4;
        MEM32(VIEW + 0x000262ACu) = encode_branch(BL_OP, 0x000262ACu, 0x015DB620u);
        dcache_drop(0x000262ACu, 0x000262AFu); icache_flush();
        return;
    }
    u32 r5 = ((u32 (*)(void))0x015DC8E9u)();
    dlog("[0G]", r5); if (!r5) { MEM32(0x416D6960u) = 5u; return; }
    u32 r6 = ((u32 (*)(void))0x0160B2F4u)();
    dlog("[0H]", r6); if (r6 != 0u) { MEM32(0x416D6960u) = r6; return; }
    MEM32(VIEW + 0x000262ACu) = 0xEB003629u;
    dcache_drop(0x000262ACu, 0x000262AFu); icache_flush();
    ((void (*)(void))0x015DC37Cu)();
    dlog("[0I]", 1u);
    MEM32(0x416D6954u) = 2u;
    MEM32(0x416D696Cu) = ((u32 (*)(void))0x00191BB4u)();
    ((void (*)(u32, u32))0x001957ACu)(MEM32(0xC140E350u), 1u);
    dlog("[0J]", 1u);
}

'''+anchor)
            # 3. Tick dump31 in ext_tick + add 存储 DUMP row to 扩展功能 panel (Row 2, right under USB / HDMI)
            pane_anchor='static void draw_settings_pane(void) {'
            assert data.count(pane_anchor)==1
            data=data.replace(pane_anchor,'struct dump31_st { volatile u32 state, done, total, ok, bad, sec_done, sec_total, stop, kick; };\nextern struct dump31_st dump31;\nextern u32 dump31_refused(void);\nextern void dump31_start(void);\nextern void dump31_stop(void);\nextern void dump31_tick(void);\nstatic u32 g_drawn_dmp_sig, g_dmp_err;\n'+pane_anchor)
            tick_anchor='void ext_tick(void) {'
            assert data.count(tick_anchor)==1
            data=data.replace(tick_anchor,tick_anchor+'\n    dump31_tick();')

            # Shift draw_settings_pane rows: Row 2 = 存储 DUMP, Row 3 = 安卓互传, Row 4 = 附近手机 #1
            old_rows='''    /* Row 2: ANDROID MTA SCAN / STOP */
    const char *m_val = "扫描设备 >";
    if (mta_st.state == 1) m_val = "扫描中 [停止]";
    else if (mta_st.state == 2 || mta_st.state == 3) m_val = "连接中 [停止]";
    else if (mta_st.state == 4) m_val = "发送中 [停止]";
    else if (mta_st.state == 5 && mta_st.dev_count == 0) m_val = "未发现 [重扫]";
    else if (mta_st.state == 5) m_val = "重新扫描 >";
    else if (mta_st.state == 6) m_val = "重试 >";
    draw_row(2, "安卓互传", m_val, k_ramp_amber);

    /* Row 3 & 4: Top 2 discovered Android phone cards */
    for (u32 i = 0; i < 2; i++) {
        char lbl[40];
        int ok = mta_get_dev_label(i, lbl, (int)sizeof(lbl));
        if (ok) {
            draw_row((int)(3 + i), lbl, "发送 >", k_ramp_amber);
        } else {
            draw_row((int)(3 + i), i == 0 ? "附近手机 #1" : "附近手机 #2", "---", k_ramp_grey);
        }
    }'''
            assert data.count(old_rows)==1
            new_rows='''    /* Row 2: NAND DUMP */
    {
        static char d_buf[32];
        u32 st = dump31.state, dn = dump31.done, sd = dump31.sec_done, stot = dump31.sec_total;
        g_drawn_dmp_sig = (st << 24) ^ (dn << 16) ^ (sd >> 8) ^ (g_dmp_err << 28);
        const char *d_val = "开启 >";
        if (st == 1u) {
            u32 pct = 0u, num = (sd >> 4) * 100u, den = (stot >> 4) ? (stot >> 4) : 1u;
            while (num >= den && pct < 99u) { num -= den; pct++; }
            char *p = d_buf;
            if (dn >= 10u) { *p++ = '1'; dn -= 10u; }
            *p++ = (char)('0' + dn);
            *p++ = '/'; *p++ = '1'; *p++ = '6'; *p++ = ' ';
            u32 tens = 0u; while (pct >= 10u) { pct -= 10u; tens++; }
            if (tens) *p++ = (char)('0' + tens);
            *p++ = (char)('0' + pct);
            *p++ = '%'; *p++ = ' ';
            const char *s = "[停止]";
            while (*s) *p++ = *s++;
            *p = 0;
            d_val = d_buf;
        } else if (st == 2u) d_val = "完成 >";
        else if (st == 3u) d_val = "ERR 重试 >";
        else if (st == 4u) d_val = "停止 重试 >";
        else if (g_dmp_err) d_val = "ERR 重试 >";
        draw_row(2, "存储 DUMP", d_val, k_ramp_amber);
    }

    /* Row 3: ANDROID MTA SCAN / STOP */
    const char *m_val = "扫描设备 >";
    if (mta_st.state == 1) m_val = "扫描中 [停止]";
    else if (mta_st.state == 2 || mta_st.state == 3) m_val = "连接中 [停止]";
    else if (mta_st.state == 4) m_val = "发送中 [停止]";
    else if (mta_st.state == 5 && mta_st.dev_count == 0) m_val = "未发现 [重扫]";
    else if (mta_st.state == 5) m_val = "重新扫描 >";
    else if (mta_st.state == 6) m_val = "重试 >";
    draw_row(3, "安卓互传", m_val, k_ramp_amber);

    /* Row 4: Top discovered Android phone card */
    {
        char lbl[40];
        if (mta_get_dev_label(0u, lbl, (int)sizeof(lbl)))
            draw_row(4, lbl, "发送 >", k_ramp_amber);
        else
            draw_row(4, "附近手机 #1", "---", k_ramp_grey);
    }'''
            data=data.replace(old_rows,new_rows)

            old_click='''    } else if (row == 2) {
        if (mta_st.state >= 1 && mta_st.state <= 4) {
            dev_log_line("UI", "MTA_STOP", 1);
            mta_stop();
        } else {
            dev_log_line("UI", "MTA_SCAN", 1);
            dev_wifi_force_stop();
            mta_start_scan();
        }
        request_redraw();
    } else if (row == 3 || row == 4) {
        u32 idx = (u32)(row - 3);
        char tmp[8];
        if (mta_get_dev_label(idx, tmp, (int)sizeof(tmp))) {
            dev_log_begin("UI");
            dev_log_str("MTA_SEND dev="); dev_log_u32(idx);
            dev_log_end(1);
            mta_start_send_dev(0u, idx);
            request_redraw();
        }
    }'''
            assert data.count(old_click)==1
            new_click='''    } else if (row == 2) {
        if (dump31.state == 1u) {
            dump31_stop();
        } else {
            u32 why = dump31_refused();
            g_dmp_err = why;
            if (why == 0u) dump31_start();
        }
        request_redraw();
    } else if (row == 3) {
        if (mta_st.state >= 1 && mta_st.state <= 4) {
            dev_log_line("UI", "MTA_STOP", 1);
            mta_stop();
        } else {
            dev_log_line("UI", "MTA_SCAN", 1);
            dev_wifi_force_stop();
            mta_start_scan();
        }
        request_redraw();
    } else if (row == 4) {
        char tmp[8];
        if (mta_get_dev_label(0u, tmp, (int)sizeof(tmp))) {
            dev_log_line("UI", "MTA_SEND dev=0", 1);
            mta_start_send_dev(0u, 0u);
            request_redraw();
        }
    }'''
            data=data.replace(old_click,new_click)

            old_redraw='''                wst_now != g_drawn_wst) {
                request_redraw();'''
            assert data.count(old_redraw)==1
            new_redraw='''                wst_now != g_drawn_wst ||
                (((dump31.state << 24) ^ (dump31.done << 16) ^ (dump31.sec_done >> 8) ^ (g_dmp_err << 28)) != g_drawn_dmp_sig)) {
                request_redraw();'''
            data=data.replace(old_redraw,new_redraw)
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
            # Add /dump (NAND flash backup to \DUMP\), /bootlog (\EXTBOOT.LOG), and dump fields in /status
            top_anchor='void dev_log_line('
            assert data.count(top_anchor)>=1
            data=data.replace(top_anchor,'struct dump31_st { volatile uint32_t state, done, total, ok, bad, sec_done, sec_total, stop, kick; };\nextern struct dump31_st dump31;\nextern uint32_t dump31_refused(void);\nextern void dump31_start(void);\nextern void dump31_stop(void);\n'+top_anchor,1)
            # Pause \EXT.LOG SD flush while dump31 holds an open SD write handle (same guard as ota_fh_open)
            fl_guard='    if (ota_active || ota_fh_open || ota_st == 1u || g_usb_nb_mode == 4u) return;'
            assert data.count(fl_guard)==1
            data=data.replace(fl_guard,'    if (ota_active || ota_fh_open || ota_st == 1u || g_usb_nb_mode == 4u || dump31.state == 1u) return;')
            fl_wrk='static void ext_log_flush_worker(u32 *arg) {\n    (void)arg;'
            assert data.count(fl_wrk)==1
            data=data.replace(fl_wrk,fl_wrk+'\n    if (dump31.state == 1u) { g_extlog_flushing = 0u; return; }')
            st_anchor='        rsp_str(&p, ",\\"wkeep\\":"); rsp_u32(&p, dev_keep_wifi);'
            assert data.count(st_anchor)==1
            data=data.replace(st_anchor,st_anchor+'''
        {
            rsp_str(&p, ",\\"dump\\":"); rsp_u32(&p, dump31.state);
            rsp_str(&p, ",\\"dump_done\\":"); rsp_u32(&p, dump31.done);
            rsp_str(&p, ",\\"dump_tot\\":"); rsp_u32(&p, dump31.total);
            rsp_str(&p, ",\\"dump_ok\\":"); rsp_u32(&p, dump31.ok);
            rsp_str(&p, ",\\"dump_bad\\":"); rsp_u32(&p, dump31.bad);
            rsp_str(&p, ",\\"dump_sd\\":"); rsp_u32(&p, dump31.sec_done);
            rsp_str(&p, ",\\"dump_st\\":"); rsp_u32(&p, dump31.sec_total);
        }''')
            http_anchor='    if (mta_strcmp(uri, "/mta") == 0) {'
            assert data.count(http_anchor)==1
            data=data.replace(http_anchor,'''    if (mta_strcmp(uri, "/dump") == 0 || (uri[0]=='/' && uri[1]=='d' && uri[2]=='u' && uri[3]=='m' && uri[4]=='p' && uri[5]=='?')) {
        if (uri[5] == '?' && query_param(uri + 6, "stop")) {
            dump31_stop();
            send_text(handle, "OK DUMP_STOP\\n", 13, 1);
            return 1;
        }
        if (dump31.state == 1u) {
            send_text(handle, "OK DUMP_BUSY\\n", 13, 1);
            return 1;
        }
        uint32_t why = dump31_refused();
        if (why != 0u) {
            size_t p = 0; http_resp[0] = 0;
            rsp_str(&p, "ERR DUMP_REFUSED="); rsp_u32(&p, why); rsp_ch(&p, '\\n');
            send_text(handle, http_resp, (uint32_t)p, 1);
            return 1;
        }
        dev_log_line("HTTP", "/dump", 1);
        dump31_start();
        send_text(handle, "OK DUMP\\n", 8, 1);
        return 1;
    }
    if (mta_strcmp(uri, "/bootlog") == 0) {
        if (ota_fh_open || ota_st == 1u) {
            send_text(handle, "busy\\n", 5, 1);
            return 1;
        }
        uint8_t *rbuf = (uint8_t *)OTA_STREAM_BUF;
        u32 fh[4] = {0, 0, 0, 0};
        if (file_open(fh, "\\\\EXTBOOT.LOG", 0u) != 0) {
            send_text(handle, "no EXTBOOT.LOG\\n", 16, 1);
            return 1;
        }
        uint32_t fsz = file_size(fh);
        if (fsz > 4096u) {
            u32 res = 0u;
            fh[1] = fsz - 4096u; fh[2] = 0u;
            file_seek(fh, 0u, &res);
        }
        file_read(fh, rbuf, 4096u);
        uint32_t got = fh[3];
        file_close(fh);
        if (got > 0u) send_text(handle, rbuf, got, 1);
        else send_text(handle, "empty EXTBOOT.LOG\\n", 19, 1);
        return 1;
    }
'''+http_anchor)
        out.write_text(data,encoding='utf8');staged.append(str(out))
    assert len(ram)==15,ram
    (s.d/'ram-source31.json').write_text(json.dumps(ram,indent=2))
    assert applied==mapping.keys()
    (s.d/'init31.json').write_text(json.dumps(checks,indent=2))
    return staged
